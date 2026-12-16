package com.siip.platform.workflow;

import java.sql.*;
import java.time.Instant;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import tools.jackson.databind.json.JsonMapper;

@Repository
public class WorkflowRepository {
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper;
    public WorkflowRepository(JdbcTemplate jdbc,JsonMapper mapper){this.jdbc=jdbc;this.mapper=mapper;}
    public record Alert(UUID id,UUID installationId,UUID analysisId,String status,String ruleVersion,
        UUID createdBy,String authorName,String creationComment,Instant createdAt,Instant updatedAt,int version,
        Instant observedStart,Instant observedEnd,String modelId){}
    public record Intervention(UUID id,UUID installationId,UUID alertId,String title,String description,
        UUID assigneeId,String assigneeName,Instant scheduledAt,String status,String report,UUID createdBy,
        Instant createdAt,Instant updatedAt,int version){}
    public record Event(UUID id,String action,UUID actorId,String actorName,Instant occurredAt,
        String fromStatus,String toStatus,int version,String comment){}
    public record Assignee(UUID id,String name){}
    public record Assignees(List<Assignee> items,boolean hasMore){}
    public record Events(List<Event> items,boolean hasMore){}
    private static final String ALERT="SELECT a.*,u.display_name AS author_name,x.data_start,x.data_end,x.model_id FROM siip.diagnostic_alert a JOIN siip.app_user u ON u.id=a.created_by JOIN siip.diagnostic_analysis x ON x.id=a.analysis_id AND x.installation_id=a.installation_id ";
    private static final String INTERVENTION="SELECT m.*,u.display_name AS assignee_name FROM siip.maintenance_intervention m JOIN siip.app_user u ON u.id=m.assignee_id ";
    private static Instant at(ResultSet rs,String field)throws SQLException{return rs.getTimestamp(field).toInstant();}
    private Alert alert(ResultSet rs,int n)throws SQLException{
        return new Alert(rs.getObject("id",UUID.class),rs.getObject("installation_id",UUID.class),rs.getObject("analysis_id",UUID.class),rs.getString("status"),rs.getString("rule_version"),
            rs.getObject("created_by",UUID.class),rs.getString("author_name"),rs.getString("creation_comment"),at(rs,"created_at"),at(rs,"updated_at"),rs.getInt("version"),at(rs,"data_start"),at(rs,"data_end"),rs.getString("model_id"));
    }
    private Intervention intervention(ResultSet rs,int n)throws SQLException{
        return new Intervention(rs.getObject("id",UUID.class),rs.getObject("installation_id",UUID.class),rs.getObject("alert_id",UUID.class),rs.getString("title"),rs.getString("description"),
            rs.getObject("assignee_id",UUID.class),rs.getString("assignee_name"),at(rs,"scheduled_at"),rs.getString("status"),rs.getString("report"),rs.getObject("created_by",UUID.class),
            at(rs,"created_at"),at(rs,"updated_at"),rs.getInt("version"));
    }
    public Alert alert(UUID site,UUID id,boolean lock){
        var rows=jdbc.query(ALERT+"WHERE a.installation_id=? AND a.id=?"+(lock?" FOR UPDATE OF a":""),this::alert,site,id);
        return rows.isEmpty()?null:rows.getFirst();
    }
    public Alert byEvidence(UUID site,String key){var rows=jdbc.query(ALERT+"WHERE a.installation_id=? AND a.evidence_key=?",this::alert,site,key);return rows.isEmpty()?null:rows.getFirst();}
    public boolean createAlert(UUID id,UUID site,UUID analysis,UUID user,String key,String comment){
        return jdbc.update("INSERT INTO siip.diagnostic_alert(id,installation_id,analysis_id,created_by,evidence_key,creation_comment) VALUES(?,?,?,?,?,?) ON CONFLICT(installation_id,evidence_key) DO NOTHING",id,site,analysis,user,key,comment)==1;
    }
    public boolean alertStatus(UUID site,UUID id,int version,String next){
        return jdbc.update("UPDATE siip.diagnostic_alert SET status=?,version=version+1,updated_at=clock_timestamp() WHERE installation_id=? AND id=? AND version=?",next,site,id,version)==1;
    }
    public List<Alert> alerts(UUID site,String status,int page,int size){
        return jdbc.query(ALERT+"WHERE a.installation_id=? AND (CAST(? AS text) IS NULL OR a.status=?) ORDER BY a.created_at DESC,a.id DESC LIMIT ? OFFSET ?",this::alert,site,status,status,size,page*size);
    }
    public Map<String,Long> counts(UUID site,boolean maintenance){
        String table=maintenance?"maintenance_intervention":"diagnostic_alert";var counts=new LinkedHashMap<String,Long>();
        for(String state:maintenance?List.of("PLANNED","IN_PROGRESS","COMPLETED","CANCELLED"):List.of("OPEN","ACKNOWLEDGED","CLOSED"))counts.put(state,0L);
        jdbc.query("SELECT status,count(*) AS n FROM siip."+table+" WHERE installation_id=? GROUP BY status",(org.springframework.jdbc.core.RowCallbackHandler)rs->counts.put(rs.getString("status"),rs.getLong("n")),site);
        return counts;
    }
    public long countInterventions(UUID site,String status,UUID alert){
        return jdbc.queryForObject("SELECT count(*) FROM siip.maintenance_intervention WHERE installation_id=? AND (CAST(? AS text) IS NULL OR status=?) AND (CAST(? AS uuid) IS NULL OR alert_id=?)",Long.class,site,status,status,alert,alert);
    }
    public Intervention intervention(UUID site,UUID id,boolean lock){
        var rows=jdbc.query(INTERVENTION+"WHERE m.installation_id=? AND m.id=?"+(lock?" FOR UPDATE OF m":""),this::intervention,site,id);return rows.isEmpty()?null:rows.getFirst();
    }
    public Intervention byRequest(UUID site,UUID user,UUID key,String hash){
        var rows=jdbc.query("SELECT id,request_sha256 FROM siip.maintenance_intervention WHERE installation_id=? AND created_by=? AND request_key=?",(rs,n)->Map.entry(rs.getObject("id",UUID.class),rs.getString("request_sha256")),site,user,key);
        if(rows.isEmpty())return null;if(!rows.getFirst().getValue().equals(hash))throw new WorkflowService.Conflict();return intervention(site,rows.getFirst().getKey(),false);
    }
    public List<Intervention> interventions(UUID site,String status,UUID alert,int page,int size){
        return jdbc.query(INTERVENTION+"WHERE m.installation_id=? AND (CAST(? AS text) IS NULL OR m.status=?) AND (CAST(? AS uuid) IS NULL OR m.alert_id=?) ORDER BY m.created_at DESC,m.id DESC LIMIT ? OFFSET ?",this::intervention,site,status,status,alert,alert,size,page*size);
    }
    public boolean hasActive(UUID site,UUID alert){return jdbc.queryForObject("SELECT EXISTS(SELECT 1 FROM siip.maintenance_intervention WHERE installation_id=? AND alert_id=? AND status IN ('PLANNED','IN_PROGRESS'))",Boolean.class,site,alert);}
    public void createIntervention(UUID id,UUID site,UUID user,UUID key,String hash,UUID alert,String title,String description,UUID assignee,Instant scheduled){
        jdbc.update("INSERT INTO siip.maintenance_intervention(id,installation_id,created_by,request_key,request_sha256,alert_id,title,description,assignee_id,scheduled_at) VALUES(?,?,?,?,?,?,?,?,?,?)",id,site,user,key,hash,alert,title,description,assignee,Timestamp.from(scheduled));
    }
    public boolean interventionStatus(UUID site,UUID id,int version,String next,String report){
        return jdbc.update("UPDATE siip.maintenance_intervention SET status=?,report=COALESCE(?,report),version=version+1,updated_at=clock_timestamp() WHERE installation_id=? AND id=? AND version=?",next,report,site,id,version)==1;
    }
    public Assignees assignees(UUID site){
        var rows=jdbc.query("""
            SELECT u.id,u.display_name FROM siip.app_user u WHERE u.status='ACTIVE' AND EXISTS(
              SELECT 1 FROM siip.installation_access a JOIN siip.app_role r ON r.id=a.role_id
              WHERE a.user_id=u.id AND a.installation_id=? AND a.revoked_at IS NULL AND a.granted_at<=now()
              AND r.scope='INSTALLATION' AND r.code IN ('OPERATOR','MAINTENANCE_MANAGER'))
            ORDER BY u.display_name,u.id LIMIT 201
            """,(rs,n)->new Assignee(rs.getObject("id",UUID.class),rs.getString("display_name")),site);
        return new Assignees(rows.stream().limit(200).toList(),rows.size()>200);
    }
    public void audit(UUID site,UUID user,String type,UUID id,String action,String from,String to,int version,String comment){
        var details=mapper.createObjectNode().put("fromStatus",from).put("toStatus",to).put("version",version).put("comment",comment);
        jdbc.update("INSERT INTO siip.audit_event(installation_id,actor_kind,actor_user_id,action_code,target_type,target_reference,correlation_id,details) VALUES(?,'USER',?,?,?,?::jsonb,?,?::jsonb)",
            site,user,action,type,mapper.createObjectNode().put("id",id.toString()).toString(),UUID.randomUUID(),details.toString());
    }
    public Events events(UUID site,String type,UUID id){
        var rows=jdbc.query("""
            SELECT e.*,u.display_name AS actor_name FROM siip.audit_event e JOIN siip.app_user u ON u.id=e.actor_user_id
            WHERE e.installation_id=? AND e.target_type=? AND e.target_reference->>'id'=?
              AND e.action_code IN ('ALERT_CREATED','ACKNOWLEDGE','CLOSE','REOPEN','INTERVENTION_CREATED','START','REPORT','COMPLETE','CANCEL')
            ORDER BY e.occurred_at DESC,e.id DESC LIMIT 101
            """,(rs,n)->{var d=mapper.readTree(rs.getString("details"));return new Event(rs.getObject("id",UUID.class),rs.getString("action_code"),rs.getObject("actor_user_id",UUID.class),rs.getString("actor_name"),at(rs,"occurred_at"),
                d.path("fromStatus").isNull()?null:d.path("fromStatus").asString(),d.path("toStatus").asString(),d.path("version").asInt(),d.path("comment").asString());},site,type,id.toString());
        return new Events(rows.stream().limit(100).toList(),rows.size()>100);
    }
}
