package com.siip.platform.diagnostics;

import static org.assertj.core.api.Assertions.*;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

class PvInferenceClientTest {
    final String key="fixture-only-internal-key-not-for-real-use",hash="a".repeat(64);
    HttpServer server;String url;
    AtomicReference<String> reply=new AtomicReference<>(),receivedKey=new AtomicReference<>();
    @BeforeEach void start() throws Exception {
        server=HttpServer.create(new InetSocketAddress("127.0.0.1",0),0);
        reply.set("""
            {"status":"SCORED","model_id":"pvdaq2107-model1-v2","model_sha256":"%s",
             "scientific_status":"OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED","correlation_id":"test-request",
             "source_kind":"PUBLIC_DATASET","generation_method":"DATASET_REPLAY","score_method":"negative_score_samples",
             "window_start_utc":"2024-09-01T15:00:00Z","window_end_exclusive_utc":"2024-09-01T16:00:00Z",
             "expected_power_kw":150,"observed_power_kw":120,"relative_power_deficit":0.2,"mean_relative_power_deficit":0.2,
             "score":0.8,"score_threshold":0.7,"is_anomaly":true,"baseline_flag":true}
            """.formatted(hash));
        server.createContext("/v1/pv/anomaly/predict",exchange->{
            receivedKey.set(exchange.getRequestHeaders().getFirst("X-SIIP-AI-Key"));exchange.getRequestBody().readAllBytes();
            byte[] body=reply.get().getBytes(StandardCharsets.UTF_8);exchange.sendResponseHeaders(200,body.length);
            try(var stream=exchange.getResponseBody()){stream.write(body);}
        });
        server.start();url="http://127.0.0.1:"+server.getAddress().getPort();
    }
    @AfterEach void stop() { if(server!=null)server.stop(0); }
    PvDiagnosticsRepository.Window window() {
        return new PvDiagnosticsRepository.Window(List.of(Map.of("interval_start_utc","2024-09-01T15:45:00Z","ac_power_kw","120")),null);
    }
    @Test void validatesTheAuthenticatedReplyAgainstTheRequestedData() {
        var result=new PvInferenceClient(url,key,hash).analyze(window());
        assertThat(result.path("is_anomaly").asBoolean()).isTrue();assertThat(receivedKey.get()).isEqualTo(key);
    }
    @Test void wrongModelOrContradictoryNumbersAreRejected() {
        reply.set(reply.get().replace(hash,"b".repeat(64)));
        assertThatThrownBy(()->new PvInferenceClient(url,key,hash).analyze(window())).isInstanceOf(PvInferenceClient.InvalidResponse.class);
        reply.set(reply.get().replace("b".repeat(64),hash).replace("\"observed_power_kw\":120","\"observed_power_kw\":999"));
        assertThatThrownBy(()->new PvInferenceClient(url,key,hash).analyze(window())).isInstanceOf(PvInferenceClient.InvalidResponse.class);
    }
    @Test void refusedConnectionAndMissingConfigurationFailClosed() {
        assertThatThrownBy(()->new PvInferenceClient(url,"",hash).analyze(window())).isInstanceOf(PvInferenceClient.Unavailable.class);
        server.stop(0);
        assertThatThrownBy(()->new PvInferenceClient(url,key,hash).analyze(window())).isInstanceOf(PvInferenceClient.Unavailable.class);
    }
    @Test void externalEndpointsAreNotAcceptedByTheLocalProfile() {
        assertThatThrownBy(()->new PvInferenceClient("https://example.invalid",key,hash)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(()->new PvInferenceClient("http://ai.example.invalid:8001",key,hash)).isInstanceOf(IllegalArgumentException.class);
        assertThat(new PvInferenceClient("http://ai:8001",key,hash).configured()).isTrue();
    }
}
