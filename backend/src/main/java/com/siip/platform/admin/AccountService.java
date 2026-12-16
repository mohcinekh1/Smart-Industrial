package com.siip.platform.admin;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

@Service
@Transactional
public class AccountService {
    public static class NotFound extends RuntimeException{}
    public static class Conflict extends RuntimeException{final String code;public Conflict(String code){this.code=code;}}
    public record Context(UUID userId,String displayName,boolean administrator,boolean bootstrapAvailable){}
    public record Page<T>(List<T> items,int page,int size,long total){}
    public record Detail(AccountRepository.Account account,List<AccountRepository.Grant> grants,boolean moreGrants,AccountRepository.Events history,boolean self){}
    public record Creation(AccountRepository.Account account,boolean alreadyExists){}
    public record Mutation(Detail detail,boolean alreadyApplied){}
    private final AccountRepository repository;
    private final PasswordEncoder encoder;
    private final JsonMapper mapper;
    public AccountService(AccountRepository repository,PasswordEncoder encoder,JsonMapper mapper){this.repository=repository;this.encoder=encoder;this.mapper=mapper;}
    private void admin(UUID actor){if(!repository.isAdmin(actor))throw new AccessDeniedException("Administration requise");}
    private void lock(UUID actor){admin(actor);repository.lockAdministration();admin(actor);}
    private AccountRepository.Account account(UUID id,boolean lock){var account=repository.byId(id,lock);if(account==null)throw new NotFound();return account;}
    private static String text(String value,int min,int max){if(value==null || value.strip().length()<min || value.strip().length()>max)throw new IllegalArgumentException();return value.strip();}
    private static String email(String value){value=text(value,3,254).toLowerCase(Locale.ROOT);if(!value.matches("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$"))throw new IllegalArgumentException();return value;}
    private static void page(int page,int size){if(page<0 || page>10000 || size<1 || size>100)throw new IllegalArgumentException();}
    private static void password(String value){if(value==null || value.length()<12 || value.getBytes(StandardCharsets.UTF_8).length>72 || value.indexOf('\0')>=0)throw new IllegalArgumentException();}
    private static String digest(String value){try{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)));}catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}}
    private void role(String role,UUID site,boolean active){
        if(!Set.of("PLATFORM_ADMIN","OPERATOR","MAINTENANCE_MANAGER").contains(role))throw new IllegalArgumentException();
        if("PLATFORM_ADMIN".equals(role)){if(site!=null)throw new IllegalArgumentException();}
        else if(site==null || !repository.solarSite(site,active))throw new IllegalArgumentException();
    }
    private void version(AccountRepository.Account account,int expected){if(expected<0)throw new IllegalArgumentException();if(account.version()!=expected)throw new Conflict("ADMIN_VERSION_CONFLICT");}
    private void notSelf(UUID actor,UUID target){if(actor.equals(target))throw new AccessDeniedException("Un autre administrateur doit gérer cette action sur votre compte");}
    private void preserveAdmin(UUID target){if(repository.isAdmin(target)&&repository.adminCount()<=1)throw new Conflict("ADMIN_LAST_ADMIN");}
    public Context context(UUID actor){var a=account(actor,false);return new Context(actor,a.displayName(),repository.isAdmin(actor),repository.bootstrapAvailable());}
    public Page<AccountRepository.Account> list(UUID actor,String q,String status,int page,int size){
        admin(actor);page(page,size);q=q==null?"":q.strip();if(q.length()>120 || status!=null&&!Set.of("ACTIVE","DISABLED").contains(status))throw new IllegalArgumentException();
        var result=new Page<>(repository.list(q,status,page,size),page,size,repository.count(q,status));admin(actor);return result;
    }
    public Detail detail(UUID actor,UUID id){admin(actor);var a=account(id,false);var grants=repository.grants(id);var result=new Detail(a,grants.stream().limit(1000).toList(),grants.size()>1000,repository.events(id),actor.equals(id));admin(actor);return result;}
    public Page<AccountRepository.Installation> installations(UUID actor,int page,int size){admin(actor);page(page,size);var result=new Page<>(repository.installations(page,size),page,size,repository.installationCount());admin(actor);return result;}
    public Creation create(UUID actor,UUID key,String suppliedEmail,String suppliedName,String suppliedPassword,String initialRole,UUID site,String suppliedComment){
        admin(actor);String mail=email(suppliedEmail),name=text(suppliedName,1,120),comment=text(suppliedComment,10,2000);password(suppliedPassword);
        if(key==null || initialRole==null)throw new IllegalArgumentException();
        if(initialRole.equals("NONE")){if(site!=null)throw new IllegalArgumentException();}else role(initialRole,site,true);
        // Only non-secret fields enter the creation fingerprint. A retry never resets a password.
        var fields=new TreeMap<String,Object>();fields.put("email",mail);fields.put("name",name);fields.put("role",initialRole);fields.put("installationId",site);fields.put("comment",comment);
        String fingerprint=digest(mapper.writeValueAsString(fields));var existing=repository.byCreation(actor,key,fingerprint);if(existing!=null)return new Creation(existing,true);
        String encoded=encoder.encode(suppliedPassword);lock(actor);existing=repository.byCreation(actor,key,fingerprint);if(existing!=null)return new Creation(existing,true);
        if(!initialRole.equals("NONE"))role(initialRole,site,true);
        UUID id=UUID.randomUUID();repository.create(id,actor,key,fingerprint,mail,name,encoded);
        if(!initialRole.equals("NONE"))repository.role(id,actor,initialRole,site,true);
        repository.audit(actor,id,"ADMIN_ACCOUNT_CREATED",site,comment,Map.of("initialRole",initialRole,"version",0));return new Creation(account(id,false),false);
    }
    public Mutation profile(UUID actor,UUID target,int expected,String suppliedName,String suppliedComment){
        String name=text(suppliedName,1,120),comment=text(suppliedComment,10,2000);lock(actor);var a=account(target,true);version(a,expected);
        if(a.displayName().equals(name))return new Mutation(detail(actor,target),true);
        repository.profile(target,name);repository.version(target,expected);repository.audit(actor,target,"ADMIN_PROFILE_UPDATED",null,comment,Map.of("previousName",a.displayName(),"nextName",name,"version",expected+1));return new Mutation(detail(actor,target),false);
    }
    public Mutation status(UUID actor,UUID target,int expected,String status,String suppliedComment){
        String comment=text(suppliedComment,10,2000);if(status==null || !Set.of("ACTIVE","DISABLED").contains(status))throw new IllegalArgumentException();
        lock(actor);var a=account(target,true);version(a,expected);if(a.status().equals(status))return new Mutation(detail(actor,target),true);
        if(status.equals("DISABLED"))preserveAdmin(target);notSelf(actor,target);
        repository.status(target,status);repository.version(target,expected);repository.audit(actor,target,"ADMIN_STATUS_CHANGED",null,comment,Map.of("previousStatus",a.status(),"nextStatus",status,"version",expected+1));return new Mutation(detail(actor,target),false);
    }
    public Mutation role(UUID actor,UUID target,int expected,String code,UUID site,boolean grant,String suppliedComment){
        String comment=text(suppliedComment,10,2000);lock(actor);var a=account(target,true);version(a,expected);role(code,site,grant);
        if(code.equals("PLATFORM_ADMIN")&&!grant)preserveAdmin(target);notSelf(actor,target);
        if(grant && (!a.status().equals("ACTIVE") || !a.hasCredential()))throw new Conflict("ADMIN_ACCOUNT_NOT_ACTIVE");
        if(repository.roleActive(target,code,site)==grant)return new Mutation(detail(actor,target),true);
        repository.role(target,actor,code,site,grant);repository.version(target,expected);
        repository.audit(actor,target,grant?"ADMIN_ROLE_GRANTED":"ADMIN_ROLE_REVOKED",site,comment,Map.of("roleCode",code,"version",expected+1));return new Mutation(detail(actor,target),false);
    }
    public Mutation sessions(UUID actor,UUID target,int expected,String suppliedComment){
        String comment=text(suppliedComment,10,2000);lock(actor);notSelf(actor,target);var a=account(target,true);version(a,expected);
        repository.closeSessions(target);repository.version(target,expected);repository.audit(actor,target,"ADMIN_SESSIONS_CLOSED",null,comment,Map.of("version",expected+1));return new Mutation(detail(actor,target),false);
    }
    public Mutation resetPassword(UUID actor,UUID target,int expected,String suppliedPassword,String suppliedComment){
        admin(actor);notSelf(actor,target);password(suppliedPassword);String comment=text(suppliedComment,10,2000),encoded=encoder.encode(suppliedPassword);
        lock(actor);var a=account(target,true);version(a,expected);repository.password(target,encoded);repository.version(target,expected);
        repository.audit(actor,target,"ADMIN_PASSWORD_RESET",null,comment,Map.of("version",expected+1));return new Mutation(detail(actor,target),false);
    }
}
