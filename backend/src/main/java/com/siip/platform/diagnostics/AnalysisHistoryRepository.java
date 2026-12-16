package com.siip.platform.diagnostics;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Repository
public class AnalysisHistoryRepository {
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper;
    public AnalysisHistoryRepository(JdbcTemplate jdbc,JsonMapper mapper){this.jdbc=jdbc;this.mapper=mapper;}
    public record Entry(UUID id,UUID contextInstallationId,UUID requestedBy,String authorName,String task,String status,
        String inputScope,UUID sourceId,String datasetReference,String modelId,String modelSha256,String scientificStatus,
        String reason,Instant startedAt,Instant recordedAt,Instant dataStart,Instant dataEnd,JsonNode preview){}
    public record Stored(Entry analysis,UUID requestKey,String requestSha256,JsonNode request,JsonNode inputs,JsonNode result,
        String inputSha256,String resultSha256,int schemaVersion){}
    public record Counts(long total,long succeeded,long abstained,long failed){}
    private static final String SELECT="SELECT h.*,u.display_name AS author_name FROM siip.diagnostic_analysis h JOIN siip.app_user u ON u.id=h.requested_by ";
    private static Instant instant(ResultSet rs,String name)throws SQLException{return rs.getTimestamp(name).toInstant();}
    private Stored row(ResultSet rs,int n)throws SQLException{
        JsonNode result=mapper.readTree(rs.getString("result_snapshot"));
        var preview=mapper.createObjectNode();
        for(String key:List.of("isAnomaly","observedPowerKw","expectedPowerKw","meanRelativePowerDeficit","forecast_kw","target_start_utc","target_end_utc"))
            if(result.has(key))preview.set(key,result.get(key));
        if(result.path("prediction").isObject())preview.set("prediction",result.path("prediction"));
        return new Stored(new Entry(rs.getObject("id",UUID.class),rs.getObject("installation_id",UUID.class),rs.getObject("requested_by",UUID.class),
            rs.getString("author_name"),rs.getString("task"),rs.getString("status"),rs.getString("input_scope"),rs.getObject("data_source_id",UUID.class),
            rs.getString("dataset_reference"),rs.getString("model_id"),rs.getString("model_sha256"),rs.getString("scientific_status"),rs.getString("reason"),
            instant(rs,"started_at"),instant(rs,"recorded_at"),instant(rs,"data_start"),instant(rs,"data_end"),preview),
            rs.getObject("request_key",UUID.class),rs.getString("request_sha256"),mapper.readTree(rs.getString("request_payload")),
            mapper.readTree(rs.getString("input_snapshot")),result,rs.getString("input_sha256"),rs.getString("result_sha256"),rs.getInt("schema_version"));
    }
    public Stored byKey(UUID site,UUID user,UUID key){
        var rows=jdbc.query(SELECT+"WHERE h.installation_id=? AND h.requested_by=? AND h.request_key=?",this::row,site,user,key);
        return rows.isEmpty()?null:rows.getFirst();
    }
    public Stored byId(UUID site,UUID id){
        var rows=jdbc.query(SELECT+"WHERE h.installation_id=? AND h.id=?",this::row,site,id);return rows.isEmpty()?null:rows.getFirst();
    }
    public Stored insert(UUID site,UUID user,UUID key,String fingerprint,AnalysisHistoryService.Task task,String status,String reason,
        String modelHash,String scientificStatus,Instant started,JsonNode request,JsonNode inputs,JsonNode result){
        UUID source=task==AnalysisHistoryService.Task.CLASSIFICATION?null:UUID.fromString(request.path("sourceId").asString());
        Instant last=Instant.parse(request.path(task==AnalysisHistoryService.Task.CLASSIFICATION?"minute":"windowLastInterval").asString());
        Instant begin=task==AnalysisHistoryService.Task.CLASSIFICATION?last:last.minusSeconds(2700);
        Instant end=last.plusSeconds(task==AnalysisHistoryService.Task.CLASSIFICATION?60:900);
        jdbc.update("""
            INSERT INTO siip.diagnostic_analysis(installation_id,requested_by,request_key,request_sha256,task,status,input_scope,
              data_source_id,dataset_reference,model_id,model_sha256,scientific_status,reason,started_at,data_start,data_end,
              request_payload,input_snapshot,result_snapshot)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?::jsonb,?::jsonb,?::jsonb)
            ON CONFLICT (installation_id,requested_by,request_key) DO NOTHING
            """,site,user,key,fingerprint,task.name(),status,task.scope,source,task.dataset,task.model,modelHash,scientificStatus,reason,
            Timestamp.from(started),Timestamp.from(begin),Timestamp.from(end),request.toString(),inputs.toString(),result.toString());
        return byKey(site,user,key);
    }
    private record Filter(String where,List<Object> args){}
    private Filter filter(UUID site,String task,String status,Instant from,Instant to){
        var sql=new StringBuilder("WHERE h.installation_id=?");var args=new ArrayList<Object>();args.add(site);
        if(task!=null){sql.append(" AND h.task=?");args.add(task);}
        if(status!=null){sql.append(" AND h.status=?");args.add(status);}
        if(from!=null){sql.append(" AND h.recorded_at>=?");args.add(Timestamp.from(from));}
        if(to!=null){sql.append(" AND h.recorded_at<?");args.add(Timestamp.from(to));}
        return new Filter(sql.toString(),args);
    }
    public List<Stored> page(UUID site,String task,String status,Instant from,Instant to,Instant before,UUID beforeId,int size){
        var f=filter(site,task,status,from,to);var args=new ArrayList<>(f.args());String where=f.where();
        if(before!=null){where+=" AND (h.recorded_at,h.id)<(?,?)";args.add(Timestamp.from(before));args.add(beforeId);}
        args.add(size+1);
        return jdbc.query(SELECT+where+" ORDER BY h.recorded_at DESC,h.id DESC LIMIT ?",this::row,args.toArray());
    }
    public Counts counts(UUID site,String task,String status,Instant from,Instant to){
        var f=filter(site,task,status,from,to);
        return jdbc.queryForObject("SELECT count(*) AS total,count(*) FILTER(WHERE status='SUCCEEDED') AS succeeded,"+
            "count(*) FILTER(WHERE status='ABSTAINED') AS abstained,count(*) FILTER(WHERE status='FAILED') AS failed FROM siip.diagnostic_analysis h "+f.where(),
            (rs,n)->new Counts(rs.getLong("total"),rs.getLong("succeeded"),rs.getLong("abstained"),rs.getLong("failed")),f.args().toArray());
    }
}
