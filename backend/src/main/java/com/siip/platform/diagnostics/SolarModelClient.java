package com.siip.platform.diagnostics;

import java.net.URI;
import java.net.http.*;
import java.time.Duration;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Fixed internal routes only. Public datasets remain explicitly separate experiments. */
@Component
public class SolarModelClient {
    private final URI base;
    private final String key;
    private final String forecastHash;
    private final JsonMapper mapper=JsonMapper.builder().build();
    private final Semaphore slots=new Semaphore(3);
    private final HttpClient http=HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(2)).followRedirects(HttpClient.Redirect.NEVER).build();
    public SolarModelClient(@Value("${siip.ai.url:http://127.0.0.1:8001}") String url,@Value("${siip.ai.key:}") String key,
        @Value("${siip.ai.forecast-sha256:}") String forecastHash) {
        base=URI.create(url);this.key=key;this.forecastHash=forecastHash;
        if (!"http".equals(base.getScheme()) || !java.util.Set.of("127.0.0.1","localhost","ai").contains(base.getHost())
            || base.getUserInfo()!=null || base.getQuery()!=null || base.getFragment()!=null) throw new IllegalArgumentException("Service local attendu");
    }
    boolean verifiedHash(JsonNode result,String model) {
        String expected="model2_pv_reunion_v1".equals(model)?"1968ce57a88ceffe4a84c6fcc4ea3c61bbafeb2346c090a1d3598dd1f7f7cad4":forecastHash;
        return expected.matches("[a-f0-9]{64}") && expected.equals(result.path("model_sha256").asString());
    }
    JsonNode call(String path,Object payload) {
        if (key.length()<32 || !slots.tryAcquire()) throw new PvInferenceClient.Unavailable();
        try {
            var builder=HttpRequest.newBuilder(base.resolve(path)).timeout(Duration.ofSeconds(8)).header("X-SIIP-AI-Key",key);
            if(payload==null)builder.GET();
            else builder.header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(payload)));
            var response=http.sendAsync(builder.build(),HttpResponse.BodyHandlers.ofString()).orTimeout(8,TimeUnit.SECONDS).join();
            if (response.statusCode()==422)throw new IllegalArgumentException("Observation non qualifiée");
            if (response.statusCode()!=200)throw new PvInferenceClient.Unavailable();
            if (response.body().length()>800000)throw new PvInferenceClient.InvalidResponse();
            var result=mapper.readTree(response.body());
            if(!result.isObject())throw new PvInferenceClient.InvalidResponse();
            return result;
        }catch(PvInferenceClient.Unavailable|PvInferenceClient.InvalidResponse|IllegalArgumentException error){throw error;}
        catch(java.util.concurrent.CompletionException error){throw new PvInferenceClient.Unavailable();}
        catch(RuntimeException error){throw new PvInferenceClient.InvalidResponse();}
        finally{slots.release();}
    }
}
