package com.siip.platform.diagnostics;

import com.siip.platform.security.SessionUser;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.time.Instant;
import java.util.Map;
import java.util.UUID;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;
import tools.jackson.databind.JsonNode;

@RestController
@RequestMapping("/api/v1/installations/{site}/diagnostics/pv")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class SolarModelsController {
    private final PvDiagnosticsService access;
    private final PvDiagnosticsRepository repository;
    private final SolarModelClient client;
    private final AnalysisHistoryService history;
    public SolarModelsController(PvDiagnosticsService access,PvDiagnosticsRepository repository,SolarModelClient client,AnalysisHistoryService history){
        this.access=access;this.repository=repository;this.client=client;this.history=history;
    }
    public record MinuteRequest(@NotBlank @Pattern(regexp="2022-\\d{2}-\\d{2}T\\d{2}:\\d{2}:00\\+04:00") String minute){}
    private ResponseEntity<JsonNode> reply(UUID user,UUID site,JsonNode result){
        access.requireAccess(user,site);
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(result);
    }
    @GetMapping("/laboratory")
    public ResponseEntity<JsonNode> evidence(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site){
        access.requireAccess(user.userId(),site);
        var result=client.call("/v1/pv/laboratory",null);
        if(result.path("schema_version").asInt()!=1 || !"HISTORICAL_SOLAR_LABORATORY_NOT_SELECTED_INSTALLATION".equals(result.path("scope").asString())
            || !client.verifiedHash(result.path("classification"),"model2_pv_reunion_v1") || !client.verifiedHash(result.path("forecast"),"pvdaq2107-forecast-v1")
            || !result.path("classification").path("cases").isArray() || result.path("classification").path("cases").size()>4000)
            throw new PvInferenceClient.InvalidResponse();
        return reply(user.userId(),site,result);
    }
    @PostMapping("/classification")
    public ResponseEntity<JsonNode> classify(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@Valid @RequestBody MinuteRequest body,
        @RequestHeader(value="Idempotency-Key",required=false) UUID requestKey){
        access.requireAccess(user.userId(),site);
        var recorded=history.execute(user.userId(),site,AnalysisHistoryService.Task.CLASSIFICATION,requestKey,history.request(body.minute()),()->classify(body));
        return reply(user.userId(),site,recorded);
    }
    private AnalysisHistoryService.Outcome classify(MinuteRequest body){
        var result=client.call("/v1/pv/classification/predict",Map.of("minute",body.minute()));
        if(!"model2_pv_reunion_v1".equals(result.path("model_id").asString()) || !body.minute().equals(result.path("minute").asString())
            || !client.verifiedHash(result,"model2_pv_reunion_v1")
            || !"PV_REUNION_INVERTER_1_EXPERIMENT_ONLY".equals(result.path("scope").asString())
            || !java.util.Set.of("normal","ombrage","indéterminé").contains(result.path("prediction").path("classe").asString())
            || !result.path("measurements").isObject())throw new PvInferenceClient.InvalidResponse();
        var inputs=history.json(Map.of("minute",body.minute(),"datasetSha256",result.path("dataset_sha256").asString(),
            "measurements",result.path("measurements"),"sourceQuality",result.path("source_quality").asString()));
        return new AnalysisHistoryService.Outcome(result,inputs);
    }
    @PostMapping("/forecast")
    public ResponseEntity<JsonNode> forecast(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@Valid @RequestBody PvDiagnosticsController.AnalyzeRequest body,
        @RequestHeader(value="Idempotency-Key",required=false) UUID requestKey){
        access.requireAccess(user.userId(),site);
        var recorded=history.execute(user.userId(),site,AnalysisHistoryService.Task.FORECAST,requestKey,
            history.request(body.sourceId().toString(),body.windowLastInterval()),()->forecast(site,body));
        return reply(user.userId(),site,recorded);
    }
    private AnalysisHistoryService.Outcome forecast(UUID site,PvDiagnosticsController.AnalyzeRequest body){
        var source=repository.source(site);Instant last=body.windowLastInterval();
        if(source==null || !source.id().equals(body.sourceId()) || last.getNano()!=0 || last.getEpochSecond()%900!=0
            || last.isBefore(Instant.parse("2024-09-01T07:00:00Z")) || !last.isBefore(Instant.parse("2024-09-03T07:00:00Z")))throw new IllegalArgumentException("Fenêtre non qualifiée");
        var window=repository.window(site,source.id(),last);
        if(window.abstentionReason()!=null){
            var mapper=tools.jackson.databind.json.JsonMapper.builder().build();
            return new AnalysisHistoryService.Outcome(mapper.valueToTree(Map.of("status","ABSTAINED","reason",window.abstentionReason(),"model_id","pvdaq2107-forecast-v1")),
                history.json(Map.of("observations",window.observations(),"admissibilityReason",window.abstentionReason(),"units",PvDiagnosticsRepository.UNITS,"datasetSha256",PvDiagnosticsRepository.DATASET_HASH)));
        }
        var result=client.call("/v1/pv/forecast/predict",Map.of("system_id",2107,"units",PvDiagnosticsRepository.UNITS,"observations",window.observations()));
        if(!"pvdaq2107-forecast-v1".equals(result.path("model_id").asString()) || !client.verifiedHash(result,"pvdaq2107-forecast-v1"))throw new PvInferenceClient.InvalidResponse();
        if("FORECASTED".equals(result.path("status").asString())){
            if(!last.plusSeconds(900).equals(Instant.parse(result.path("target_start_utc").asString()))
                || !last.plusSeconds(1800).equals(Instant.parse(result.path("target_end_utc").asString())))throw new PvInferenceClient.InvalidResponse();
            for(String field:new String[]{"forecast_kw","persistence_kw","empirical_lower_kw","empirical_upper_kw"})
                if(!result.path(field).isNumber() || !Double.isFinite(result.path(field).asDouble()) || result.path(field).asDouble()<0)throw new PvInferenceClient.InvalidResponse();
            if(Math.abs(result.path("persistence_kw").asDouble()-Double.parseDouble(window.observations().getLast().get("ac_power_kw")))>1e-8
                || result.path("empirical_lower_kw").asDouble()>result.path("forecast_kw").asDouble()
                || result.path("empirical_upper_kw").asDouble()<result.path("forecast_kw").asDouble())throw new PvInferenceClient.InvalidResponse();
        }else if(!"ABSTAINED".equals(result.path("status").asString()) || !result.path("reason").isTextual())throw new PvInferenceClient.InvalidResponse();
        return new AnalysisHistoryService.Outcome(result,history.json(Map.of("observations",window.observations(),"units",PvDiagnosticsRepository.UNITS,
            "datasetVersion",source.datasetVersion(),"datasetSha256",PvDiagnosticsRepository.DATASET_HASH)));
    }
}
