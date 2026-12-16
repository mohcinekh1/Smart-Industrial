package com.siip.platform.diagnostics;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;

import com.siip.platform.security.InstallationAccessPolicy;

@Service
public class PvDiagnosticsService {
    private final InstallationAccessPolicy access;
    private final PvDiagnosticsRepository repository;
    private final PvInferenceClient inference;
    public PvDiagnosticsService(InstallationAccessPolicy access,PvDiagnosticsRepository repository,PvInferenceClient inference) {
        this.access=access; this.repository=repository; this.inference=inference;
    }
    public record Context(boolean available,boolean inferenceConfigured,UUID sourceId,String modelId,String scientificStatus,
        String sourceKind,String generationMethod,String datasetVersion,Instant recommendedWindowLastInterval,
        List<PvDiagnosticsRepository.Interval> intervals) {}
    public record Result(UUID installationId,UUID sourceId,Instant requestedLastInterval,String status,String reason,
        String modelId,String scientificStatus,String sourceKind,String generationMethod,String modelSha256,String correlationId,
        Instant windowStartUtc,Instant windowEndExclusiveUtc,Double observedPowerKw,Double expectedPowerKw,
        Double relativePowerDeficit,Double meanRelativePowerDeficit,Double score,Double scoreThreshold,Boolean isAnomaly,Boolean baselineFlag) {}
    public record Evaluation(Result result,java.util.Map<String,Object> inputs) {}
    private java.util.Map<String,Object> inputs(PvDiagnosticsRepository.Window window) {
        var values=new java.util.LinkedHashMap<String,Object>();
        values.put("observations",window.observations());values.put("units",PvDiagnosticsRepository.UNITS);
        values.put("datasetSha256",PvDiagnosticsRepository.DATASET_HASH);values.put("datasetVersion","pvdaq-2107-meter-2024-v1");
        if(window.abstentionReason()!=null)values.put("admissibilityReason",window.abstentionReason());
        return values;
    }

    void requireAccess(UUID user,UUID site) { if (!access.canRead(user,site)) throw new AccessDeniedException("Accès refusé"); }
    public Context context(UUID user,UUID site) {
        requireAccess(user,site); var source=repository.source(site);
        var intervals=source==null ? List.<PvDiagnosticsRepository.Interval>of() : repository.intervals(site,source.id());
        Instant previous=null,recommended=null; int consecutive=0;
        for (var item:intervals) {
            if (!item.complete() || item.irradiance()==null || item.irradiance()<100) consecutive=0;
            else {
                consecutive=previous!=null && item.lastIntervalUtc().equals(previous.plusSeconds(900)) ? consecutive+1 : 1;
                if (consecutive>=4 && recommended==null) recommended=item.lastIntervalUtc();
            }
            previous=item.lastIntervalUtc();
        }
        return new Context(source!=null,inference.configured(),source==null?null:source.id(),PvInferenceClient.MODEL_ID,
            PvInferenceClient.SCIENTIFIC_STATUS,"PUBLIC_DATASET","DATASET_REPLAY",source==null?null:source.datasetVersion(),recommended,intervals);
    }

    /** Fetch data under read authorization; the remote call runs outside a SQL transaction. */
    public Result analyze(UUID user,UUID site,UUID sourceId,Instant last) {
        return evaluate(user,site,sourceId,last).result();
    }
    public Evaluation evaluate(UUID user,UUID site,UUID sourceId,Instant last) {
        requireAccess(user,site);
        if (sourceId==null || last==null || last.getEpochSecond()%900!=0 || last.getNano()!=0
            || last.isBefore(Instant.parse("2024-09-01T07:00:00Z")) || !last.isBefore(Instant.parse("2024-09-03T07:00:00Z")))
            throw new IllegalArgumentException("Fenêtre hors de l’extrait qualifié");
        var source=repository.source(site);
        if (source==null || !source.id().equals(sourceId)) throw new IllegalArgumentException("Source non qualifiée pour cette installation");
        var window=repository.window(site,source.id(),last);
        if (window.abstentionReason()!=null) return new Evaluation(new Result(site,sourceId,last,"ABSTAINED",window.abstentionReason(),
            PvInferenceClient.MODEL_ID,PvInferenceClient.SCIENTIFIC_STATUS,"PUBLIC_DATASET","DATASET_REPLAY",null,
            UUID.randomUUID().toString(),last.minusSeconds(2700),last.plusSeconds(900),null,null,null,null,null,null,null,null),inputs(window));
        var result=inference.analyze(window);
        requireAccess(user,site); // Une révocation pendant le calcul interdit aussi la réponse.
        boolean scored="SCORED".equals(result.path("status").asString());
        return new Evaluation(new Result(site,sourceId,last,result.path("status").asString(),scored?null:result.path("reason").asString(),
            PvInferenceClient.MODEL_ID,PvInferenceClient.SCIENTIFIC_STATUS,"PUBLIC_DATASET","DATASET_REPLAY",
            result.path("model_sha256").asString(),result.path("correlation_id").asString(),last.minusSeconds(2700),last.plusSeconds(900),
            scored?result.path("observed_power_kw").asDouble():null,scored?result.path("expected_power_kw").asDouble():null,
            scored?result.path("relative_power_deficit").asDouble():null,scored?result.path("mean_relative_power_deficit").asDouble():null,
            scored?result.path("score").asDouble():null,scored?result.path("score_threshold").asDouble():null,
            scored?result.path("is_anomaly").asBoolean():null,scored?result.path("baseline_flag").asBoolean():null),inputs(window));
    }
}
