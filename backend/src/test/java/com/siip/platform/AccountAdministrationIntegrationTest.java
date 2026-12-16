package com.siip.platform;

import static org.assertj.core.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Isolated software fixtures. No personal account or production database is modified. */
@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,properties={
    "spring.main.web-application-type=servlet","spring.datasource.url=${SIIP_API_JDBC_URL}",
    "server.servlet.session.cookie.secure=false","siip.security.login-limit=1000","spring.datasource.hikari.maximum-pool-size=3"})
@EnabledIfEnvironmentVariable(named="SIIP_INTEGRATION_DB",matches="true")
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class AccountAdministrationIntegrationTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;
    @Autowired JsonMapper mapper;
    @Autowired PasswordEncoder encoder;
    UUID admin,target,manager,site;
    String encoded;
    final String password="fixture-accounts-only-2026",nextPassword="fixture-changed-only-2026",comment="Recette logicielle des comptes dans une base isolée.";
    HttpClient client;
    @BeforeAll void dedicated(){assertThat(jdbc.queryForObject("select current_database()",String.class)).startsWith("siip_test_api_");encoded=encoder.encode(password);}
    String email(UUID id){return "accounts-"+id+"@example.invalid";}
    void seed(UUID id){jdbc.update("insert into siip.app_user(id,normalized_email,display_name) values(?,?,?)",id,email(id),"Compte de recette "+id);jdbc.update("insert into siip.user_credential(user_id,password_hash) values(?,?)",id,encoded);}
    void admin(UUID id){jdbc.update("insert into siip.user_role(user_id,role_id) select ?,id from siip.app_role where code='PLATFORM_ADMIN'",id);}
    @BeforeEach void fixture()throws Exception{
        admin=UUID.randomUUID();target=UUID.randomUUID();manager=UUID.randomUUID();site=UUID.randomUUID();for(UUID id:List.of(admin,target,manager))seed(id);admin(admin);
        jdbc.update("insert into siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) select ?,id,?,'DEMO administration fixture','UTC','TEST',1 from siip.industrial_domain where code='SOLAR_PV'",site,"accounts-"+site);
        jdbc.update("insert into siip.installation_access(user_id,installation_id,role_id) select ?,?,id from siip.app_role where code='MAINTENANCE_MANAGER'",manager,site);client=login(admin,password);
    }
    URI uri(String path){return URI.create("http://127.0.0.1:"+port+path);}
    HttpClient anonymous(){return HttpClient.newBuilder().cookieHandler(new CookieManager(null,CookiePolicy.ACCEPT_ALL)).build();}
    HttpResponse<String> get(HttpClient c,String path)throws Exception{return c.send(HttpRequest.newBuilder(uri(path)).GET().build(),HttpResponse.BodyHandlers.ofString());}
    String token(HttpClient c)throws Exception{return mapper.readTree(get(c,"/api/security/csrf").body()).path("token").asString();}
    int authenticate(HttpClient c,UUID id,String pwd)throws Exception{
        String body="username="+URLEncoder.encode(email(id),StandardCharsets.UTF_8)+"&password="+URLEncoder.encode(pwd,StandardCharsets.UTF_8);
        return c.send(HttpRequest.newBuilder(uri("/api/security/login")).header("Content-Type","application/x-www-form-urlencoded").header("X-CSRF-TOKEN",token(c)).POST(HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString()).statusCode();
    }
    HttpClient login(UUID id,String pwd)throws Exception{var c=anonymous();assertThat(authenticate(c,id,pwd)).isEqualTo(204);return c;}
    HttpRequest request(HttpClient c,String path,Object body,UUID key,String csrf){var b=HttpRequest.newBuilder(uri(path)).header("Content-Type","application/json");if(csrf!=null)b.header("X-CSRF-TOKEN",csrf);if(key!=null)b.header("Idempotency-Key",key.toString());return b.POST(HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(body))).build();}
    HttpResponse<String> post(HttpClient c,String path,Object body,UUID key)throws Exception{return c.send(request(c,path,body,key,token(c)),HttpResponse.BodyHandlers.ofString());}
    JsonNode tree(HttpResponse<String> response,int status){assertThat(response.statusCode()).as(response.body()).isEqualTo(status);return mapper.readTree(response.body());}
    String path(UUID id,String action){return "/api/admin/users/"+id+(action.isEmpty()?"":"/"+action);}
    Map<String,Object> change(int version,String key,Object value){var m=new HashMap<String,Object>();m.put("expectedVersion",version);m.put("comment",comment);if(key!=null)m.put(key,value);return m;}
    Map<String,Object> creation(UUID id){return new HashMap<>(Map.of("email",email(id),"displayName","Nouvel opérateur de recette","password",password,"initialRole","NONE","comment",comment));}
    Map<String,Object> role(int v,String code,UUID installation,boolean granted){var m=change(v,"roleCode",code);m.put("installationId",installation);m.put("granted",granted);return m;}
    int version(UUID id){return jdbc.queryForObject("select version from siip.app_user where id=?",Integer.class,id);}

    @Test void anonymousOperatorsAndManagersCannotAdministerAccounts()throws Exception{
        tree(get(anonymous(),"/api/admin/users"),401);
        for(UUID user:List.of(target,manager)){
            var c=login(user,password);assertThat(tree(get(c,"/api/admin/context"),200).path("administrator").asBoolean()).isFalse();
            for(String p:List.of("/api/admin/users",path(admin,""),"/api/admin/installations"))tree(get(c,p),403);
            tree(post(c,path(target,"profile"),change(0,"displayName","Usurpation de recette"),null),403);
            tree(post(c,"/api/admin/users",creation(UUID.randomUUID()),UUID.randomUUID()),403);
        }
        var noCsrf=request(client,path(target,"profile"),change(0,"displayName","Nom rejeté"),null,null);assertThat(client.send(noCsrf,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(403);
        assertThat(post(anonymous(),"/api/security/signup",creation(UUID.randomUUID()),null).statusCode()).isIn(401,403,404);
    }
    @Test void roleChangesAreScopedLiveAndVisibleInTheirOwnCommittedResponse()throws Exception{
        String route="/api/v1/installations/"+site+"/alerts";tree(get(client,route),403);var operator=login(target,password);tree(get(operator,route),403);
        var granted=tree(post(client,path(target,"roles"),role(0,"OPERATOR",site,true),null),200).path("detail");
        assertThat(granted.path("account").path("localAccessCount").asInt()).isEqualTo(1);assertThat(granted.path("grants").get(0).path("active").asBoolean()).isTrue();tree(get(operator,route),200);
        tree(post(client,path(target,"roles"),role(1,"OPERATOR",site,false),null),200);tree(get(operator,route),403);
        tree(post(client,path(target,"roles"),role(2,"PLATFORM_ADMIN",site,true),null),400);tree(post(client,path(target,"roles"),role(2,"OPERATOR",null,true),null),400);
        var global=tree(post(client,path(target,"roles"),role(2,"PLATFORM_ADMIN",null,true),null),200).path("detail");assertThat(global.path("account").path("platformAdmin").asBoolean()).isTrue();tree(get(operator,"/api/admin/users"),200);tree(get(operator,route),403);
        tree(post(client,path(target,"roles"),role(3,"PLATFORM_ADMIN",null,false),null),200);tree(get(operator,"/api/admin/users"),403);
    }
    @Test void disableThenReactivateDoesNotResurrectAnUnusedOldSession()throws Exception{
        var old=login(target,password);tree(post(client,path(target,"status"),change(0,"status","DISABLED"),null),200);
        tree(post(client,path(target,"roles"),role(1,"OPERATOR",site,true),null),409);assertThat(authenticate(anonymous(),target,password)).isEqualTo(401);
        tree(post(client,path(target,"status"),change(1,"status","ACTIVE"),null),200);tree(get(old,"/api/admin/context"),401);tree(get(login(target,password),"/api/admin/context"),200);
    }
    @Test void revokingSessionsAndResettingPasswordInvalidateCookiesAndOldPasswords()throws Exception{
        var old=login(target,password);tree(post(client,path(target,"sessions"),change(0,null,null),null),200);tree(get(old,"/api/admin/context"),401);
        var next=login(target,password);tree(post(client,path(target,"password"),change(1,"password",nextPassword),null),200);tree(get(next,"/api/admin/context"),401);
        assertThat(authenticate(anonymous(),target,password)).isEqualTo(401);tree(get(login(target,nextPassword),"/api/admin/context"),200);
        String response=tree(get(client,path(target,"")),200).toString();assertThat(response).doesNotContain(password,nextPassword,"password_hash","passwordHash","credentialId","$2a$");
        String details=jdbc.queryForObject("select string_agg(details::text,' ') from siip.audit_event where target_type='USER_ACCOUNT' and target_reference->>'id'=?",String.class,target.toString());assertThat(details).doesNotContain(password,nextPassword,"$2a$");
    }
    @Test void accountCreationIsIdempotentWithoutPasswordFingerprintOrReset()throws Exception{
        UUID id=UUID.randomUUID(),key=UUID.randomUUID();var body=creation(id);body.put("email"," ACCOUNTS-"+id+"@EXAMPLE.INVALID ");body.put("initialRole","OPERATOR");body.put("installationId",site);
        var created=tree(post(client,"/api/admin/users",body,key),200);UUID actual=UUID.fromString(created.path("account").path("id").asString());assertThat(created.path("account").path("localAccessCount").asInt()).isEqualTo(1);
        body.put("password",nextPassword);var repeated=tree(post(client,"/api/admin/users",body,key),200);assertThat(repeated.path("alreadyExists").asBoolean()).isTrue();assertThat(repeated.path("account").path("id")).isEqualTo(created.path("account").path("id"));
        String hash=jdbc.queryForObject("select password_hash from siip.user_credential where user_id=?",String.class,actual);assertThat(encoder.matches(password,hash)).isTrue();assertThat(encoder.matches(nextPassword,hash)).isFalse();
        body.put("displayName","Changement de demande");tree(post(client,"/api/admin/users",body,key),409);tree(post(client,"/api/admin/users",body,UUID.randomUUID()),409);
        assertThat(jdbc.queryForObject("select count(*) from siip.audit_event where action_code='ADMIN_ACCOUNT_CREATED' and target_reference->>'id'=?",Integer.class,actual.toString())).isEqualTo(1);
    }
    @Test void missingVersionsWeakPasswordsUnknownRolesAndInactiveSitesAreRejected()throws Exception{
        tree(post(client,path(target,"profile"),Map.of("displayName","Nom","comment",comment),null),400);tree(post(client,path(target,"profile"),change(0,"displayName"," "),null),400);
        for(String pwd:List.of("short","é".repeat(37),"a".repeat(12)+"\0")){var body=creation(UUID.randomUUID());body.put("password",pwd);tree(post(client,"/api/admin/users",body,UUID.randomUUID()),400);}
        tree(post(client,path(target,"roles"),role(0,"SUPERUSER",null,true),null),400);jdbc.update("update siip.installation set active=false where id=?",site);tree(post(client,path(target,"roles"),role(0,"OPERATOR",site,true),null),400);
        tree(post(client,path(target,"profile"),change(0,"displayName","Nom validé"),null),200);tree(post(client,path(target,"profile"),change(0,"displayName","Nom périmé"),null),409);assertThat(version(target)).isEqualTo(1);
    }
    @Test void concurrentProfileWritesCommitExactlyOneVersionAndOneAudit()throws Exception{
        String csrf=token(client);var req=request(client,path(target,"profile"),change(0,"displayName","Nom concurrent validé"),null,csrf);
        var x=client.sendAsync(req,HttpResponse.BodyHandlers.ofString());var y=client.sendAsync(req,HttpResponse.BodyHandlers.ofString());assertThat(List.of(x.get(20,TimeUnit.SECONDS).statusCode(),y.get(20,TimeUnit.SECONDS).statusCode())).containsExactlyInAnyOrder(200,409);
        assertThat(version(target)).isEqualTo(1);assertThat(tree(get(client,path(target,"")),200).path("history").path("items").size()).isEqualTo(1);
    }
    @Test void ownSensitiveActionsAreForbiddenButOwnNameCanBeEdited()throws Exception{
        for(String action:List.of("sessions","password","roles","status")){
            Object body=switch(action){case "password"->change(0,"password",nextPassword);case "roles"->role(0,"OPERATOR",site,true);case "status"->change(0,"status","DISABLED");default->change(0,null,null);};
            assertThat(post(client,path(admin,action),body,null).statusCode()).isIn(403,409);
        }
        tree(post(client,path(admin,"profile"),change(0,"displayName","Administrateur renommé"),null),200);tree(get(client,"/api/admin/users"),200);
    }
    @Test void theLastAdminCannotBeLostEvenWhenTwoAdminsDisableEachOtherConcurrently()throws Exception{
        // Temporarily suspend unrelated software fixtures, then restore them even on failure.
        var others=jdbc.queryForList("select user_id from siip.user_role g join siip.app_role r on r.id=g.role_id where r.code='PLATFORM_ADMIN' and revoked_at is null and user_id<>?",UUID.class,admin);
        jdbc.update("update siip.user_role g set revoked_at=now() from siip.app_role r where r.id=g.role_id and r.code='PLATFORM_ADMIN' and g.revoked_at is null and g.user_id<>?",admin);
        try{
            tree(post(client,path(admin,"status"),change(0,"status","DISABLED"),null),409);tree(post(client,path(admin,"roles"),role(0,"PLATFORM_ADMIN",null,false),null),409);
            admin(target);var second=login(target,password);
            var a=client.sendAsync(request(client,path(target,"status"),change(0,"status","DISABLED"),null,token(client)),HttpResponse.BodyHandlers.ofString());
            var b=second.sendAsync(request(second,path(admin,"status"),change(0,"status","DISABLED"),null,token(second)),HttpResponse.BodyHandlers.ofString());
            assertThat(List.of(a.get(20,TimeUnit.SECONDS).statusCode(),b.get(20,TimeUnit.SECONDS).statusCode())).containsExactlyInAnyOrder(200,403);
            assertThat(jdbc.queryForObject("select count(*) from siip.app_user where id in (?,?) and status='ACTIVE'",Integer.class,admin,target)).isEqualTo(1);
        }finally{for(UUID other:others)jdbc.update("update siip.user_role g set revoked_at=null from siip.app_role r where r.id=g.role_id and r.code='PLATFORM_ADMIN' and g.user_id=?",other);}
    }
    @Test void auditFailureRollsBackRoleStatusAndPasswordChanges()throws Exception{
        String guard="admin_test_"+UUID.randomUUID().toString().replace("-","");
        jdbc.execute("CREATE FUNCTION siip."+guard+"() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.target_type='USER_ACCOUNT' AND NEW.target_reference->>'id'='"+target+"' THEN RAISE EXCEPTION 'fixture audit unavailable'; END IF; RETURN NEW; END $$");jdbc.execute("CREATE TRIGGER "+guard+" BEFORE INSERT ON siip.audit_event FOR EACH ROW EXECUTE FUNCTION siip."+guard+"()");
        try{
            tree(post(client,path(target,"status"),change(0,"status","DISABLED"),null),503);tree(post(client,path(target,"roles"),role(0,"OPERATOR",site,true),null),503);tree(post(client,path(target,"password"),change(0,"password",nextPassword),null),503);
            assertThat(version(target)).isZero();assertThat(jdbc.queryForObject("select status from siip.app_user where id=?",String.class,target)).isEqualTo("ACTIVE");assertThat(jdbc.queryForObject("select count(*) from siip.installation_access where user_id=?",Integer.class,target)).isZero();assertThat(encoder.matches(password,jdbc.queryForObject("select password_hash from siip.user_credential where user_id=?",String.class,target))).isTrue();
        }finally{jdbc.execute("DROP TRIGGER "+guard+" ON siip.audit_event");jdbc.execute("DROP FUNCTION siip."+guard+"()");}
    }
    @Test void searchesPaginationNoOpsAndHistoryKeepTheirActualMeaning()throws Exception{
        assertThat(tree(get(client,"/api/admin/users?q="+URLEncoder.encode(email(target),StandardCharsets.UTF_8)),200).path("total").asInt()).isEqualTo(1);
        for(String q:List.of("%25","_"))assertThat(tree(get(client,"/api/admin/users?q="+q),200).path("total").asInt()).isZero();
        for(String q:List.of("size=101","page=-1","status=INVENTED"))tree(get(client,"/api/admin/users?"+q),400);
        var one=tree(get(client,"/api/admin/users?size=1"),200);var two=tree(get(client,"/api/admin/users?size=1&page=1"),200);assertThat(one.path("items").get(0).path("id")).isNotEqualTo(two.path("items").get(0).path("id"));
        var response=post(client,path(target,"status"),change(0,"status","ACTIVE"),null);assertThat(tree(response,200).path("alreadyApplied").asBoolean()).isTrue();assertThat(response.headers().firstValue("Cache-Control").orElse("")).contains("no-store");assertThat(version(target)).isZero();
        tree(get(client,path(UUID.randomUUID(),"")),404);tree(get(client,"/api/admin/installations?size=1"),200);
    }
}
