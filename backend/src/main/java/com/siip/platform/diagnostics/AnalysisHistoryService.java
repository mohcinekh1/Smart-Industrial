package com.siip.platform.diagnostics;

import com.siip.platform.security.InstallationAccessPolicy;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.*;
import java.util.function.Supplier;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Service
public class AnalysisHistoryService {
    public enum Task {
        ANOMALY("pvdaq2107-model1-v2","PVDAQ_SITE","pvdaq-2107-meter-2024-v1"),
        CLASSIFICATION("model2_pv_reunion_v1","PV_REUNION_EXPERIMENT","pv-reunion-zenodo-7828879"),
        FORECAST("pvdaq2107-forecast-v1","PVDAQ_SITE","pvdaq-2107-meter-2024-v1");
        final String model,scope,dataset;Task(String model,String scope,String dataset){this.model=model;this.scope=scope;this.dataset=dataset;}
    }
    public record Outcome(JsonNode result,JsonNode inputs){}
    public record Page(List<AnalysisHistoryRepository.Entry> items,String nextCursor,AnalysisHistoryRepository.Counts counts){}
    public record Detail(AnalysisHistoryRepository.Entry analysis,JsonNode request,JsonNode inputs,JsonNode result,
        String inputSha256,String resultSha256,int schemaVersion){}
    public static class Conflict extends RuntimeException {}
    public static class NotFound extends RuntimeException {}
    public static class ExecutionFailure extends RuntimeException {
        final AnalysisHistoryRepository.Entry entry;final String code;final int http;
        ExecutionFailure(AnalysisHistoryRepository.Entry e,String code,int http){entry=e;this.code=code;this.http=http;}
    }
    private final InstallationAccessPolicy access;
    private final AnalysisHistoryRepository repository;
    private final JsonMapper mapper;
    private final TransactionTemplate transaction;
    public AnalysisHistoryService(InstallationAccessPolicy access,AnalysisHistoryRepository repository,JsonMapper mapper,PlatformTransactionManager manager){
        this.access=access;this.repository=repository;this.mapper=mapper;this.transaction=new TransactionTemplate(manager);
    }
    private void requireAccess(UUID user,UUID site){if(!access.canRead(user,site))throw new AccessDeniedException("Accès refusé");}
    public JsonNode json(Object value){return mapper.valueToTree(value);}
    public JsonNode request(String source,Instant at){return json(new TreeMap<>(Map.of("sourceId",source,"windowLastInterval",at.toString())));}
    public JsonNode request(String minute){
        try{return json(Map.of("minute",java.time.OffsetDateTime.parse(minute).toInstant().toString()));}
        catch(java.time.DateTimeException e){throw new IllegalArgumentException("Minute invalide");}
    }
    private static String digest(String value){
        try{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value.getBytes(StandardCharsets.UTF_8)));}
        catch(java.security.NoSuchAlgorithmException e){throw new IllegalStateException(e);}
    }
    /** No transaction spans the inference call. Only the final append is transactional. */
    public JsonNode execute(UUID user,UUID site,Task task,UUID suppliedKey,JsonNode request,Supplier<Outcome> operation){
        requireAccess(user,site);UUID key=suppliedKey==null?UUID.randomUUID():suppliedKey;
        String fingerprint=digest(task.name()+"\n"+request);
        var existing=repository.byKey(site,user,key);
        if(existing!=null){if(!fingerprint.equals(existing.requestSha256()))throw new Conflict();requireAccess(user,site);return reply(existing,true);}
        Instant start=Instant.now();Outcome outcome;String failure=null;
        try{outcome=operation.get();}
        catch(PvInferenceClient.Unavailable e){failure="AI_UNAVAILABLE";outcome=new Outcome(json(Map.of("status","FAILED","reason",failure)),json(Map.of("captureStatus","UNAVAILABLE_BEFORE_FAILURE")));}
        catch(PvInferenceClient.InvalidResponse e){failure="AI_INVALID_RESPONSE";outcome=new Outcome(json(Map.of("status","FAILED","reason",failure)),json(Map.of("captureStatus","RESPONSE_REJECTED")));}
        JsonNode result=outcome.result();
        String modelId=result.path(task==Task.ANOMALY?"modelId":"model_id").asString();
        if(failure==null && !task.model.equals(modelId))throw new PvInferenceClient.InvalidResponse();
        boolean abstained="ABSTAINED".equals(result.path("status").asString()) || "indéterminé".equals(result.path("prediction").path("classe").asString());
        String state=failure!=null?"FAILED":abstained?"ABSTAINED":"SUCCEEDED";
        String reason=failure!=null?failure:abstained?result.path("reason").asString():null;
        if(abstained && (reason==null || reason.isBlank()))reason=result.path("prediction").path("motif").asString();
        if(abstained && (reason==null || reason.isBlank()))throw new PvInferenceClient.InvalidResponse();
        String hash=result.path(task==Task.ANOMALY?"modelSha256":"model_sha256").asString();
        if(hash==null || hash.isBlank())hash=null;
        if("SUCCEEDED".equals(state) && (hash==null || !hash.matches("[a-f0-9]{64}")))throw new PvInferenceClient.InvalidResponse();
        String scientific=task==Task.ANOMALY?PvInferenceClient.SCIENTIFIC_STATUS:"EXPERIMENTAL_NOT_OPERATIONALLY_VALIDATED";
        Outcome savedOutcome=outcome;String savedHash=hash,savedReason=reason;
        var stored=transaction.execute(tx->{
            requireAccess(user,site);
            var row=repository.insert(site,user,key,fingerprint,task,state,savedReason,savedHash,scientific,start,request,savedOutcome.inputs(),savedOutcome.result());
            if(!fingerprint.equals(row.requestSha256()))throw new Conflict();return row;
        });
        requireAccess(user,site);return reply(Objects.requireNonNull(stored),false);
    }
    private JsonNode reply(AnalysisHistoryRepository.Stored stored,boolean replay){
        var entry=stored.analysis();
        if("FAILED".equals(entry.status()))throw new ExecutionFailure(entry,entry.reason(),"AI_UNAVAILABLE".equals(entry.reason())?503:502);
        var result=stored.result().deepCopy();
        ((tools.jackson.databind.node.ObjectNode)result).put("analysisId",entry.id().toString()).put("recordedAt",entry.recordedAt().toString())
            .put("historyStatus",entry.status()).put("archivedReplay",replay);
        return result;
    }
    public Page list(UUID user,UUID site,String task,String status,Instant from,Instant to,String cursor,int size){
        requireAccess(user,site);
        if(task!=null)Task.valueOf(task);
        if(status!=null && !Set.of("SUCCEEDED","ABSTAINED","FAILED").contains(status))throw new IllegalArgumentException();
        if(size<1 || size>50 || (from!=null && to!=null && !to.isAfter(from)))throw new IllegalArgumentException();
        Instant before=null;UUID beforeId=null;
        if(cursor!=null){
            try{if(cursor.length()>220)throw new IllegalArgumentException();var parts=new String(Base64.getUrlDecoder().decode(cursor),StandardCharsets.UTF_8).split("\n",-1);
                if(parts.length!=2)throw new IllegalArgumentException();before=Instant.parse(parts[0]);beforeId=UUID.fromString(parts[1]);
            }catch(RuntimeException e){throw new IllegalArgumentException("Curseur invalide");}
        }
        var rows=repository.page(site,task,status,from,to,before,beforeId,size);
        String next=null;if(rows.size()>size){var last=rows.get(size-1).analysis();next=Base64.getUrlEncoder().withoutPadding().encodeToString((last.recordedAt()+"\n"+last.id()).getBytes(StandardCharsets.UTF_8));}
        var counts=repository.counts(site,task,status,from,to);requireAccess(user,site);
        return new Page(rows.stream().limit(size).map(AnalysisHistoryRepository.Stored::analysis).toList(),next,counts);
    }
    public Detail detail(UUID user,UUID site,UUID id){
        requireAccess(user,site);var row=repository.byId(site,id);if(row==null)throw new NotFound();requireAccess(user,site);
        return new Detail(row.analysis(),row.request(),row.inputs(),row.result(),row.inputSha256(),row.resultSha256(),row.schemaVersion());
    }
}
