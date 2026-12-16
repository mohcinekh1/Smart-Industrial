package com.siip.platform.diagnostics;

import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Duration;
import java.util.Map;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Internal client only: no endpoint, token, measurements or model path from the browser. */
@Component
public class PvInferenceClient {
    public static final String SCIENTIFIC_STATUS="OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED";
    public static final String MODEL_ID="pvdaq2107-model1-v2";
    private final HttpClient http=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).followRedirects(HttpClient.Redirect.NEVER).build();
    private final JsonMapper mapper=JsonMapper.builder().build();
    private final Semaphore slots=new Semaphore(4);
    private final URI endpoint;
    private final String key,modelHash;
    public PvInferenceClient(@Value("${siip.ai.url:http://127.0.0.1:8001}") String url,
        @Value("${siip.ai.key:}") String key,@Value("${siip.ai.model-sha256:}") String modelHash) {
        var base=URI.create(url);
        if (!"http".equals(base.getScheme()) || !java.util.Set.of("127.0.0.1","localhost","ai").contains(base.getHost())
            || base.getUserInfo()!=null || base.getQuery()!=null || base.getFragment()!=null)
            throw new IllegalArgumentException("Service IA interne attendu (localhost ou service Docker ai)");
        this.endpoint=base.resolve("/v1/pv/anomaly/predict"); this.key=key; this.modelHash=modelHash;
    }
    public static class Unavailable extends RuntimeException {}
    public static class InvalidResponse extends RuntimeException {}
    public boolean configured() { return key.length()>=32 && modelHash.matches("[0-9a-f]{64}"); }

    public JsonNode analyze(PvDiagnosticsRepository.Window window) {
        if (!configured() || !slots.tryAcquire()) throw new Unavailable();
        try {
            var payload=Map.of("system_id",2107,"units",PvDiagnosticsRepository.UNITS,"observations",window.observations());
            var body=mapper.writeValueAsString(payload);
            if (body.length()>16000) throw new InvalidResponse();
            var request=HttpRequest.newBuilder(endpoint).timeout(Duration.ofSeconds(8)).header("Content-Type","application/json")
                .header("X-SIIP-AI-Key",key).POST(HttpRequest.BodyPublishers.ofString(body)).build();
            var response=http.sendAsync(request,HttpResponse.BodyHandlers.ofString()).orTimeout(8,TimeUnit.SECONDS).join();
            if (response.statusCode()!=200) throw new Unavailable();
            if (response.body().length()>65536) throw new InvalidResponse();
            var result=mapper.readTree(response.body());
            if (!MODEL_ID.equals(result.path("model_id").asString(""))
                || !modelHash.equals(result.path("model_sha256").asString(""))
                || !SCIENTIFIC_STATUS.equals(result.path("scientific_status").asString(""))
                || !result.path("correlation_id").isTextual()) throw new InvalidResponse();
            if ("ABSTAINED".equals(result.path("status").asString(""))) {
                if (!result.path("is_anomaly").isNull() || !result.path("reason").isTextual()) throw new InvalidResponse();
                return result;
            }
            if (!"SCORED".equals(result.path("status").asString("")) || !result.path("is_anomaly").isBoolean()
                || !result.path("baseline_flag").isBoolean() || !"PUBLIC_DATASET".equals(result.path("source_kind").asString(""))
                || !"DATASET_REPLAY".equals(result.path("generation_method").asString(""))
                || !"negative_score_samples".equals(result.path("score_method").asString(""))) throw new InvalidResponse();
            for (String field:new String[]{"expected_power_kw","observed_power_kw","relative_power_deficit","mean_relative_power_deficit","score","score_threshold"})
                if (!result.path(field).isNumber() || !Double.isFinite(result.path(field).asDouble())) throw new InvalidResponse();
            var last=window.observations().getLast();
            var lastAt=java.time.Instant.parse(last.get("interval_start_utc"));
            double expected=result.path("expected_power_kw").asDouble(),observed=result.path("observed_power_kw").asDouble();
            if (expected<=0 || Math.abs(observed-Double.parseDouble(last.get("ac_power_kw")))>1e-8
                || !lastAt.minusSeconds(2700).equals(java.time.Instant.parse(result.path("window_start_utc").asString("")))
                || !lastAt.plusSeconds(900).equals(java.time.Instant.parse(result.path("window_end_exclusive_utc").asString("")))
                || Math.abs((expected-observed)/expected-result.path("relative_power_deficit").asDouble())>1e-8)
                throw new InvalidResponse();
            boolean flag=result.path("score").asDouble()>=result.path("score_threshold").asDouble()
                && result.path("relative_power_deficit").asDouble()>0 && result.path("mean_relative_power_deficit").asDouble()>0;
            if (flag!=result.path("is_anomaly").asBoolean()) throw new InvalidResponse();
            return result;
        } catch (Unavailable|InvalidResponse error) { throw error; }
        catch (java.util.concurrent.CompletionException error) { throw new Unavailable(); }
        catch (RuntimeException error) { throw new InvalidResponse(); }
        finally { slots.release(); }
    }
}
