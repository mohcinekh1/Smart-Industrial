package com.siip.platform.admin;

import java.sql.*;
import java.time.Instant;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Repository
public class AccountRepository {
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper;
    public AccountRepository(JdbcTemplate jdbc,JsonMapper mapper){this.jdbc=jdbc;this.mapper=mapper;}
    public record Account(UUID id,String email,String displayName,String status,int version,Instant createdAt,Instant updatedAt,
        boolean hasCredential,Instant credentialUpdatedAt,boolean platformAdmin,long localAccessCount){}
    public record Grant(String roleCode,String roleName,String scope,UUID installationId,String installationName,
        Instant grantedAt,Instant revokedAt,boolean active,Boolean installationActive){}
    public record Installation(UUID id,String name,String code,boolean active){}
    public record Event(UUID id,String action,UUID actorId,String actorName,Instant occurredAt,String comment,JsonNode changes){}
    public record Events(List<Event> items,boolean hasMore){}
    private static final String SELECT="""
        SELECT u.*,c.user_id IS NOT NULL AS has_credential,c.updated_at AS credential_updated,
          EXISTS(SELECT 1 FROM siip.user_role g JOIN siip.app_role r ON r.id=g.role_id WHERE g.user_id=u.id
            AND r.code='PLATFORM_ADMIN' AND g.revoked_at IS NULL AND g.granted_at<=now()) AS platform_admin,
          (SELECT count(*) FROM siip.installation_access g WHERE g.user_id=u.id AND g.revoked_at IS NULL AND g.granted_at<=now()) AS local_count
        FROM siip.app_user u LEFT JOIN siip.user_credential c ON c.user_id=u.id
        """;
    private static Instant at(ResultSet rs,String field)throws SQLException{Timestamp value=rs.getTimestamp(field);return value==null?null:value.toInstant();}
    private Account account(ResultSet rs,int n)throws SQLException{
        return new Account(rs.getObject("id",UUID.class),rs.getString("normalized_email"),rs.getString("display_name"),rs.getString("status"),rs.getInt("version"),at(rs,"created_at"),at(rs,"updated_at"),rs.getBoolean("has_credential"),at(rs,"credential_updated"),rs.getBoolean("platform_admin"),rs.getLong("local_count"));
    }
    public boolean isAdmin(UUID id){
        return Boolean.TRUE.equals(jdbc.queryForObject("""
            SELECT EXISTS(SELECT 1 FROM siip.app_user u JOIN siip.user_credential c ON c.user_id=u.id
              JOIN siip.user_role g ON g.user_id=u.id JOIN siip.app_role r ON r.id=g.role_id
              WHERE u.id=? AND u.status='ACTIVE' AND r.code='PLATFORM_ADMIN' AND r.scope='PLATFORM'
              AND g.granted_at<=now() AND g.revoked_at IS NULL)
            """,Boolean.class,id));
    }
    public long adminCount(){return jdbc.queryForObject("""
        SELECT count(DISTINCT u.id) FROM siip.app_user u JOIN siip.user_credential c ON c.user_id=u.id
          JOIN siip.user_role g ON g.user_id=u.id JOIN siip.app_role r ON r.id=g.role_id
          WHERE u.status='ACTIVE' AND r.code='PLATFORM_ADMIN' AND g.granted_at<=now() AND g.revoked_at IS NULL
        """,Long.class);}
    public boolean bootstrapAvailable(){return jdbc.queryForObject("SELECT NOT EXISTS(SELECT 1 FROM siip.user_role g JOIN siip.app_role r ON r.id=g.role_id WHERE r.code='PLATFORM_ADMIN')",Boolean.class);}
    public void lockAdministration(){jdbc.execute("SELECT pg_advisory_xact_lock(20261203,4)");}
    public Account byId(UUID id,boolean lock){var rows=jdbc.query(SELECT+" WHERE u.id=?"+(lock?" FOR UPDATE OF u":""),this::account,id);return rows.isEmpty()?null:rows.getFirst();}
    public Account byCreation(UUID actor,UUID key,String fingerprint){
        var rows=jdbc.query("SELECT id,creation_fingerprint FROM siip.app_user WHERE created_by=? AND creation_key=?",(rs,n)->Map.entry(rs.getObject("id",UUID.class),rs.getString("creation_fingerprint")),actor,key);
        if(rows.isEmpty())return null;if(!rows.getFirst().getValue().equals(fingerprint))throw new AccountService.Conflict("ADMIN_REQUEST_CONFLICT");return byId(rows.getFirst().getKey(),false);
    }
    public List<Account> list(String q,String status,int page,int size){
        return jdbc.query(SELECT+" WHERE position(lower(?) in lower(u.normalized_email||' '||u.display_name))>0 AND (CAST(? AS text) IS NULL OR u.status=?) ORDER BY u.created_at DESC,u.id DESC LIMIT ? OFFSET ?",this::account,q,status,status,size,page*size);
    }
    public long count(String q,String status){return jdbc.queryForObject("SELECT count(*) FROM siip.app_user u WHERE position(lower(?) in lower(u.normalized_email||' '||u.display_name))>0 AND (CAST(? AS text) IS NULL OR u.status=?)",Long.class,q,status,status);}
    public void create(UUID id,UUID actor,UUID key,String fingerprint,String email,String name,String passwordHash){
        jdbc.update("INSERT INTO siip.app_user(id,normalized_email,display_name,created_by,creation_key,creation_fingerprint) VALUES(?,?,?,?,?,?)",id,email,name,actor,key,fingerprint);
        jdbc.update("INSERT INTO siip.user_credential(user_id,password_hash) VALUES(?,?)",id,passwordHash);
    }
    public List<Grant> grants(UUID id){
        return jdbc.query("""
            SELECT r.code,r.name,r.scope,NULL::uuid AS installation_id,NULL::text AS installation_name,g.granted_at,g.revoked_at,
              g.revoked_at IS NULL AND g.granted_at<=now() AS active,NULL::boolean AS installation_active
            FROM siip.user_role g JOIN siip.app_role r ON r.id=g.role_id WHERE g.user_id=?
            UNION ALL
            SELECT r.code,r.name,r.scope,i.id,i.name,g.granted_at,g.revoked_at,
              g.revoked_at IS NULL AND g.granted_at<=now(),i.active AND d.active
            FROM siip.installation_access g JOIN siip.app_role r ON r.id=g.role_id
              JOIN siip.installation i ON i.id=g.installation_id JOIN siip.industrial_domain d ON d.id=i.domain_id
            WHERE g.user_id=? ORDER BY scope,installation_name,code LIMIT 1001
            """,(rs,n)->new Grant(rs.getString("code"),rs.getString("name"),rs.getString("scope"),rs.getObject("installation_id",UUID.class),rs.getString("installation_name"),at(rs,"granted_at"),at(rs,"revoked_at"),rs.getBoolean("active"),(Boolean)rs.getObject("installation_active")),id,id);
    }
    public boolean roleActive(UUID id,String code,UUID site){
        if(site==null)return jdbc.queryForObject("SELECT EXISTS(SELECT 1 FROM siip.user_role g JOIN siip.app_role r ON r.id=g.role_id WHERE g.user_id=? AND r.code=? AND g.revoked_at IS NULL AND g.granted_at<=now())",Boolean.class,id,code);
        return jdbc.queryForObject("SELECT EXISTS(SELECT 1 FROM siip.installation_access g JOIN siip.app_role r ON r.id=g.role_id WHERE g.user_id=? AND r.code=? AND g.installation_id=? AND g.revoked_at IS NULL AND g.granted_at<=now())",Boolean.class,id,code,site);
    }
    public void role(UUID id,UUID actor,String code,UUID site,boolean grant){
        UUID role=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code=?",UUID.class,code);
        if(site==null){
            if(grant)jdbc.update("INSERT INTO siip.user_role(user_id,role_id,granted_by,granted_at) VALUES(?,?,?,now()) ON CONFLICT(user_id,role_id) DO UPDATE SET revoked_at=NULL,granted_at=now(),granted_by=EXCLUDED.granted_by",id,role,actor);
            else jdbc.update("UPDATE siip.user_role SET revoked_at=clock_timestamp() WHERE user_id=? AND role_id=? AND revoked_at IS NULL",id,role);
        }else{
            if(grant)jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id,granted_by,granted_at) VALUES(?,?,?,?,now()) ON CONFLICT(user_id,installation_id,role_id) DO UPDATE SET revoked_at=NULL,granted_at=now(),granted_by=EXCLUDED.granted_by",id,site,role,actor);
            else jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=? AND role_id=? AND revoked_at IS NULL",id,site,role);
        }
    }
    public boolean solarSite(UUID site,boolean requireActive){return jdbc.queryForObject("SELECT EXISTS(SELECT 1 FROM siip.installation i JOIN siip.industrial_domain d ON d.id=i.domain_id WHERE i.id=? AND d.code='SOLAR_PV' AND (?=false OR (i.active AND d.active)))",Boolean.class,site,requireActive);}
    public List<Installation> installations(int page,int size){return jdbc.query("SELECT i.id,i.name,i.code,i.active AND d.active AS active FROM siip.installation i JOIN siip.industrial_domain d ON d.id=i.domain_id WHERE d.code='SOLAR_PV' ORDER BY i.name,i.id LIMIT ? OFFSET ?",(rs,n)->new Installation(rs.getObject("id",UUID.class),rs.getString("name"),rs.getString("code"),rs.getBoolean("active")),size,page*size);}
    public long installationCount(){return jdbc.queryForObject("SELECT count(*) FROM siip.installation i JOIN siip.industrial_domain d ON d.id=i.domain_id WHERE d.code='SOLAR_PV'",Long.class);}
    public void profile(UUID id,String name){jdbc.update("UPDATE siip.app_user SET display_name=?,updated_at=clock_timestamp() WHERE id=?",name,id);}
    public void status(UUID id,String status){jdbc.update("UPDATE siip.app_user SET status=?,session_version=session_version+1,updated_at=clock_timestamp() WHERE id=?",status,id);}
    public void closeSessions(UUID id){jdbc.update("UPDATE siip.app_user SET session_version=session_version+1,updated_at=clock_timestamp() WHERE id=?",id);}
    public void password(UUID id,String hash){
        int count=jdbc.update("UPDATE siip.user_credential SET password_hash=?,password_version=password_version+1 WHERE user_id=?",hash,id);
        if(count==0)jdbc.update("INSERT INTO siip.user_credential(user_id,password_hash) VALUES(?,?)",id,hash);
    }
    public void version(UUID id,int expected){if(jdbc.update("UPDATE siip.app_user SET version=version+1,updated_at=clock_timestamp() WHERE id=? AND version=?",id,expected)!=1)throw new AccountService.Conflict("ADMIN_VERSION_CONFLICT");}
    public void audit(UUID actor,UUID target,String action,UUID site,String comment,Map<String,Object> changes){
        var details=mapper.createObjectNode().put("comment",comment).set("changes",mapper.valueToTree(changes));
        jdbc.update("INSERT INTO siip.audit_event(installation_id,actor_kind,actor_user_id,action_code,target_type,target_reference,correlation_id,details) VALUES(?,'USER',?,?,'USER_ACCOUNT',?::jsonb,?,?::jsonb)",site,actor,action,mapper.createObjectNode().put("id",target.toString()).toString(),UUID.randomUUID(),details.toString());
    }
    public Events events(UUID id){
        var rows=jdbc.query("""
            SELECT e.*,u.display_name AS actor_name FROM siip.audit_event e JOIN siip.app_user u ON u.id=e.actor_user_id
            WHERE e.target_type='USER_ACCOUNT' AND e.target_reference->>'id'=?
              AND e.action_code IN ('ADMIN_ACCOUNT_CREATED','ADMIN_PROFILE_UPDATED','ADMIN_STATUS_CHANGED','ADMIN_ROLE_GRANTED','ADMIN_ROLE_REVOKED','ADMIN_SESSIONS_CLOSED','ADMIN_PASSWORD_RESET')
            ORDER BY e.occurred_at DESC,e.id DESC LIMIT 101
            """,(rs,n)->{var d=mapper.readTree(rs.getString("details"));return new Event(rs.getObject("id",UUID.class),rs.getString("action_code"),rs.getObject("actor_user_id",UUID.class),rs.getString("actor_name"),at(rs,"occurred_at"),d.path("comment").asString(),d.path("changes"));},id.toString());
        return new Events(rows.stream().limit(100).toList(),rows.size()>100);
    }
}
