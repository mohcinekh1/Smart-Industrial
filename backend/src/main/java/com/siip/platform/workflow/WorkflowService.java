package com.siip.platform.workflow;

import com.siip.platform.diagnostics.AnalysisHistoryRepository;
import com.siip.platform.security.InstallationAccessPolicy;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.*;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Service
@Transactional
public class WorkflowService {
    public static class NotFound extends RuntimeException{}
    public static class Conflict extends RuntimeException{}
    public static class NotAlertable extends RuntimeException{}
    public record Permissions(UUID userId,boolean canReview,boolean canManage){}
    public record Page<T>(List<T> items,int page,int size,long total,Map<String,Long> counts){}
    public record Creation<T>(T item,boolean alreadyExists){}
    public record AlertDetail(WorkflowRepository.Alert alert,AnalysisHistoryRepository.Entry analysis,JsonNode result,
        WorkflowRepository.Events history,List<WorkflowRepository.Intervention> interventions,boolean moreInterventions,Permissions permissions){}
    public record InterventionDetail(WorkflowRepository.Intervention intervention,WorkflowRepository.Alert alert,WorkflowRepository.Events history,Permissions permissions){}
    private final WorkflowRepository repository;
    private final InstallationAccessPolicy access;
    private final AnalysisHistoryRepository analyses;
    private final JsonMapper mapper;
    public WorkflowService(WorkflowRepository repository,InstallationAccessPolicy access,AnalysisHistoryRepository analyses,JsonMapper mapper){this.repository=repository;this.access=access;this.analyses=analyses;this.mapper=mapper;}
    private void read(UUID user,UUID site){if(!access.canRead(user,site))throw new AccessDeniedException("Accès refusé");}
    private void manage(UUID user,UUID site){if(!access.canManage(user,site))throw new AccessDeniedException("Responsable requis");}
    public Permissions permissions(UUID user,UUID site){read(user,site);return new Permissions(user,true,access.canManage(user,site));}
    private static String text(String value,int min,int max){if(value==null || value.strip().length()<min || value.strip().length()>max)throw new IllegalArgumentException();return value.strip();}
    private static void page(int page,int size){if(page<0 || page>10000 || size<1 || size>50)throw new IllegalArgumentException();}
    private static void state(String status,boolean maintenance){if(status!=null && !(maintenance?Set.of("PLANNED","IN_PROGRESS","COMPLETED","CANCELLED"):Set.of("OPEN","ACKNOWLEDGED","CLOSED")).contains(status))throw new IllegalArgumentException();}
    private static String hash(String value){try{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)));}catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}}
    private WorkflowRepository.Alert alert(UUID site,UUID id,boolean lock){var row=repository.alert(site,id,lock);if(row==null)throw new NotFound();return row;}
    private WorkflowRepository.Intervention intervention(UUID site,UUID id,boolean lock){var row=repository.intervention(site,id,lock);if(row==null)throw new NotFound();return row;}
    public Creation<WorkflowRepository.Alert> createAlert(UUID user,UUID site,UUID analysisId,String comment){
        read(user,site);comment=text(comment,10,2000);var stored=analyses.byId(site,analysisId);if(stored==null)throw new NotFound();var a=stored.analysis();
        if(!"ANOMALY".equals(a.task()) || !"SUCCEEDED".equals(a.status()) || !"PVDAQ_SITE".equals(a.inputScope())
            || !"pvdaq2107-model1-v2".equals(a.modelId()) || !stored.result().path("isAnomaly").isBoolean() || !stored.result().path("isAnomaly").asBoolean())throw new NotAlertable();
        String key=hash(a.sourceId()+"\n"+a.modelId()+"\n"+a.modelSha256()+"\n"+a.dataStart()+"\n"+a.dataEnd());
        read(user,site);UUID id=UUID.randomUUID();boolean created=repository.createAlert(id,site,analysisId,user,key,comment);
        var row=repository.byEvidence(site,key);if(created)repository.audit(site,user,"DIAGNOSTIC_ALERT",row.id(),"ALERT_CREATED",null,"OPEN",0,comment);
        read(user,site);return new Creation<>(row,!created);
    }
    public Page<WorkflowRepository.Alert> alerts(UUID user,UUID site,String status,int page,int size){
        read(user,site);page(page,size);state(status,false);var counts=repository.counts(site,false);var rows=repository.alerts(site,status,page,size);read(user,site);
        return new Page<>(rows,page,size,status==null?counts.values().stream().mapToLong(Long::longValue).sum():counts.get(status),counts);
    }
    public AlertDetail alertDetail(UUID user,UUID site,UUID id){
        read(user,site);var row=alert(site,id,false);var a=analyses.byId(site,row.analysisId());var items=repository.interventions(site,null,id,0,21);
        var detail=new AlertDetail(row,a.analysis(),a.result(),repository.events(site,"DIAGNOSTIC_ALERT",id),items.stream().limit(20).toList(),items.size()>20,permissions(user,site));read(user,site);return detail;
    }
    public WorkflowRepository.Alert alertAction(UUID user,UUID site,UUID id,String action,int expectedVersion,String comment){
        read(user,site);comment=text(comment,10,3000);if(expectedVersion<0)throw new IllegalArgumentException();
        if(!Set.of("ACKNOWLEDGE","CLOSE","REOPEN").contains(action))throw new IllegalArgumentException();if(!"ACKNOWLEDGE".equals(action))manage(user,site);
        var row=alert(site,id,true);if(row.version()!=expectedVersion)throw new Conflict();
        String next=switch(action){case "ACKNOWLEDGE"->{if(!"OPEN".equals(row.status()))throw new Conflict();yield "ACKNOWLEDGED";}
            case "CLOSE"->{if("CLOSED".equals(row.status()) || repository.hasActive(site,id))throw new Conflict();yield "CLOSED";}
            default->{if(!"CLOSED".equals(row.status()))throw new Conflict();yield "OPEN";}};
        read(user,site);if(!"ACKNOWLEDGE".equals(action))manage(user,site);
        if(!repository.alertStatus(site,id,expectedVersion,next))throw new Conflict();repository.audit(site,user,"DIAGNOSTIC_ALERT",id,action,row.status(),next,row.version()+1,comment);return alert(site,id,false);
    }
    public WorkflowRepository.Assignees assignees(UUID user,UUID site){manage(user,site);return repository.assignees(site);}
    public Creation<WorkflowRepository.Intervention> createIntervention(UUID user,UUID site,UUID key,UUID alertId,String title,String description,UUID assignee,Instant scheduled){
        manage(user,site);title=text(title,5,160);description=text(description,10,3000);if(scheduled==null || scheduled.isBefore(Instant.parse("2000-01-01T00:00:00Z")) || !scheduled.isBefore(Instant.parse("2100-01-01T00:00:00Z")))throw new IllegalArgumentException();
        if(key==null)throw new IllegalArgumentException();
        String fingerprint=hash(mapper.writeValueAsString(new TreeMap<>(Map.of("alertId",alertId.toString(),"title",title,"description",description,"assigneeId",assignee.toString(),"scheduledAt",scheduled.toString()))));
        var existing=repository.byRequest(site,user,key,fingerprint);if(existing!=null)return new Creation<>(existing,true);
        var alert=alert(site,alertId,true);existing=repository.byRequest(site,user,key,fingerprint);if(existing!=null)return new Creation<>(existing,true);
        if("CLOSED".equals(alert.status()) || repository.hasActive(site,alertId))throw new Conflict();
        if(!access.canRead(assignee,site))throw new IllegalArgumentException("Affectation invalide");
        manage(user,site);UUID id=UUID.randomUUID();repository.createIntervention(id,site,user,key,fingerprint,alertId,title,description,assignee,scheduled);
        repository.audit(site,user,"MAINTENANCE_INTERVENTION",id,"INTERVENTION_CREATED",null,"PLANNED",0,description);
        return new Creation<>(intervention(site,id,false),false);
    }
    public Page<WorkflowRepository.Intervention> interventions(UUID user,UUID site,String status,UUID alert,int page,int size){
        read(user,site);page(page,size);state(status,true);if(alert!=null)alert(site,alert,false);
        var rows=repository.interventions(site,status,alert,page,size);long total=repository.countInterventions(site,status,alert);var counts=repository.counts(site,true);read(user,site);return new Page<>(rows,page,size,total,counts);
    }
    public InterventionDetail interventionDetail(UUID user,UUID site,UUID id){
        read(user,site);var row=intervention(site,id,false);var detail=new InterventionDetail(row,alert(site,row.alertId(),false),repository.events(site,"MAINTENANCE_INTERVENTION",id),permissions(user,site));read(user,site);return detail;
    }
    public WorkflowRepository.Intervention interventionAction(UUID user,UUID site,UUID id,String action,int expectedVersion,String comment){
        read(user,site);comment=text(comment,10,3000);if(expectedVersion<0 || !Set.of("START","REPORT","COMPLETE","CANCEL").contains(action))throw new IllegalArgumentException();
        // All mutations lock alert then intervention, the same order as creation and alert closure.
        var initial=intervention(site,id,false);alert(site,initial.alertId(),true);var row=intervention(site,id,true);
        if(row.version()!=expectedVersion)throw new Conflict();boolean manager=access.canManage(user,site);
        if(!manager && (!row.assigneeId().equals(user) || !Set.of("START","REPORT").contains(action)))throw new AccessDeniedException("Affectation requise");
        String next=switch(action){case "START"->{if(!"PLANNED".equals(row.status()))throw new Conflict();yield "IN_PROGRESS";}
            case "REPORT"->{if(!"IN_PROGRESS".equals(row.status()))throw new Conflict();yield "IN_PROGRESS";}
            case "COMPLETE"->{if(!"IN_PROGRESS".equals(row.status()))throw new Conflict();yield "COMPLETED";}
            default->{if(!Set.of("PLANNED","IN_PROGRESS").contains(row.status()))throw new Conflict();yield "CANCELLED";}};
        read(user,site);if(manager)manage(user,site);
        // Approval is recorded in the audit history; it must not erase the technician's report.
        String report="REPORT".equals(action) || ("COMPLETE".equals(action) && (row.report()==null || row.report().isBlank())) ? comment : null;
        if(!repository.interventionStatus(site,id,expectedVersion,next,report))throw new Conflict();
        repository.audit(site,user,"MAINTENANCE_INTERVENTION",id,action,row.status(),next,row.version()+1,comment);return intervention(site,id,false);
    }
}
