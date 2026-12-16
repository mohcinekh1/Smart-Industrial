package com.siip.platform.diagnostics;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** DEMO software fixtures in an isolated database. No values are scientific evaluation results. */
@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,properties={
    "spring.main.web-application-type=servlet","spring.datasource.url=${SIIP_API_JDBC_URL}",
    "server.servlet.session.cookie.secure=false","siip.security.login-limit=1000","spring.datasource.hikari.maximum-pool-size=3"})
@EnabledIfEnvironmentVariable(named="SIIP_INTEGRATION_DB",matches="true")
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class AnalysisHistoryIntegrationTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;
    @Autowired JsonMapper mapper;
    @Autowired PasswordEncoder encoder;
    @MockitoBean PvDiagnosticsRepository measurements;
    @MockitoBean PvInferenceClient anomaly;
    @MockitoBean SolarModelClient solar;
    UUID user,admin,role,site,other,source;
    final String email="history-"+UUID.randomUUID()+"@example.invalid",password="fixture-history-only-2026";
    final String at="2024-09-01T15:45:00Z",minute="2022-04-19T12:00:00+04:00",hash="a".repeat(64);
    HttpClient client;
    @BeforeAll void accounts(){
        assertThat(jdbc.queryForObject("SELECT current_database()",String.class)).startsWith("siip_test_api_");
        user=UUID.randomUUID();admin=UUID.randomUUID();role=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='OPERATOR'",UUID.class);
        for(var id:List.of(user,admin)){
            jdbc.update("INSERT INTO siip.app_user(id,normalized_email,display_name) VALUES(?,?,?)",id,id.equals(user)?email:"admin-"+email,"Fixture historique");
            jdbc.update("INSERT INTO siip.user_credential(user_id,password_hash) VALUES(?,?)",id,encoder.encode(password));
        }
        jdbc.update("INSERT INTO siip.user_role(user_id,role_id) SELECT ?,id FROM siip.app_role WHERE code='PLATFORM_ADMIN'",admin);
    }
    @BeforeEach void fixture()throws Exception{
        site=UUID.randomUUID();other=UUID.randomUUID();source=UUID.randomUUID();
        UUID domain=jdbc.queryForObject("SELECT id FROM siip.industrial_domain WHERE code='SOLAR_PV'",UUID.class);
        for(var id:List.of(site,other))jdbc.update("INSERT INTO siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) VALUES(?,?,?,'Fixture historique','UTC','TEST',1)",id,domain,"history-"+id);
        jdbc.update("INSERT INTO siip.data_source(id,installation_id,code,configuration_version,source_kind,generation_method,timestamp_time_zone) VALUES(?,?,?,1,'DEMO','DEMO_FIXTURE','UTC')",source,site,"fixture-"+source);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id) VALUES(?,?,?)",user,site,role);
        when(measurements.source(site)).thenReturn(new PvDiagnosticsRepository.Source(source,"fixture-history-not-real-data"));
        var rows=new ArrayList<Map<String,String>>();
        for(int i=3;i>=0;i--)rows.add(Map.of("interval_start_utc",Instant.parse(at).minusSeconds(i*900L).toString(),"ac_power_kw","120","poa_irradiance_w_m2","600","ambient_temperature_c","20"));
        when(measurements.window(eq(site),eq(source),any())).thenReturn(new PvDiagnosticsRepository.Window(rows,null));
        when(anomaly.analyze(any())).thenAnswer(call->{assertThat(TransactionSynchronizationManager.isActualTransactionActive()).isFalse();return mapper.readTree("""
          {"status":"SCORED","model_sha256":"%s","correlation_id":"fixture-correlation","observed_power_kw":120,
           "expected_power_kw":150,"relative_power_deficit":0.2,"mean_relative_power_deficit":0.2,"score":0.8,
           "score_threshold":0.7,"is_anomaly":true,"baseline_flag":true}
          """.formatted(hash));});
        when(solar.verifiedHash(any(),any())).thenReturn(true);
        when(solar.call(anyString(),any())).thenAnswer(call->{
            assertThat(TransactionSynchronizationManager.isActualTransactionActive()).isFalse();
            return call.getArgument(0,String.class).contains("classification")?mapper.readTree("""
              {"model_id":"model2_pv_reunion_v1","model_sha256":"%s","dataset_sha256":"%s",
               "scope":"PV_REUNION_INVERTER_1_EXPERIMENT_ONLY","minute":"%s","source_quality":"eligible",
               "prediction":{"classe":"ombrage","score":0.8},"measurements":{"ac_power_w":120},"decision_path":[],"score_threshold":0.65}
              """.formatted(hash,hash,minute)):mapper.readTree("""
              {"model_id":"pvdaq2107-forecast-v1","model_sha256":"%s","status":"FORECASTED",
               "target_start_utc":"2024-09-01T16:00:00Z","target_end_utc":"2024-09-01T16:15:00Z",
               "forecast_kw":130,"persistence_kw":120,"empirical_lower_kw":110,"empirical_upper_kw":150}
              """.formatted(hash));
        });
        client=client();login(email);
    }
    HttpClient client(){return HttpClient.newBuilder().cookieHandler(new CookieManager(null,CookiePolicy.ACCEPT_ALL)).build();}
    URI uri(String path){return URI.create("http://127.0.0.1:"+port+path);}
    HttpResponse<String> get(String path)throws Exception{return client.send(HttpRequest.newBuilder(uri(path)).GET().build(),HttpResponse.BodyHandlers.ofString());}
    String token()throws Exception{return mapper.readTree(get("/api/security/csrf").body()).path("token").asString();}
    void login(String name)throws Exception{
        String data="username="+URLEncoder.encode(name,StandardCharsets.UTF_8)+"&password="+URLEncoder.encode(password,StandardCharsets.UTF_8);
        assertThat(client.send(HttpRequest.newBuilder(uri("/api/security/login")).header("Content-Type","application/x-www-form-urlencoded")
            .header("X-CSRF-TOKEN",token()).POST(HttpRequest.BodyPublishers.ofString(data)).build(),HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(204);
    }
    String path(){return "/api/v1/installations/"+site+"/diagnostics";}
    String body(){return "{\"sourceId\":\""+source+"\",\"windowLastInterval\":\""+at+"\"}";}
    HttpResponse<String> post(String suffix,String body,UUID key)throws Exception{
        return client.send(HttpRequest.newBuilder(uri(path()+"/pv"+suffix)).header("Content-Type","application/json")
            .header("X-CSRF-TOKEN",token()).header("Idempotency-Key",key.toString()).POST(HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString());
    }
    JsonNode run(String suffix,String body)throws Exception{var response=post(suffix,body,UUID.randomUUID());assertThat(response.statusCode()).as(response.body()).isEqualTo(200);return mapper.readTree(response.body());}
    long count(){return jdbc.queryForObject("SELECT count(*) FROM siip.diagnostic_analysis WHERE installation_id=?",Long.class,site);}
    @Test void allThreeTasksSaveInputsVersionsAuthorAndSeparateExternalScope()throws Exception{
        var m1=run("",body());var m2=run("/classification","{\"minute\":\""+minute+"\"}");var m3=run("/forecast",body());
        assertThat(count()).isEqualTo(3);
        for(var result:List.of(m1,m2,m3))assertThat(result.path("analysisId").asString()).matches("[a-f0-9-]{36}");
        var snapshot=mapper.readTree(get(path()+"/history/"+m1.path("analysisId").asString()).body());
        assertThat(snapshot.path("inputs").path("observations").size()).isEqualTo(4);
        assertThat(snapshot.path("analysis").path("requestedBy").asString()).isEqualTo(user.toString());
        assertThat(snapshot.path("analysis").path("modelSha256").asString()).isEqualTo(hash);
        assertThat(snapshot.path("inputSha256").asString()).matches("[a-f0-9]{64}");
        var external=mapper.readTree(get(path()+"/history/"+m2.path("analysisId").asString()).body()).path("analysis");
        assertThat(external.path("inputScope").asString()).isEqualTo("PV_REUNION_EXPERIMENT");assertThat(external.path("sourceId").isNull()).isTrue();
        assertThat(external.path("dataStart").asString()).isEqualTo("2022-04-19T08:00:00Z");
        assertThat(snapshot.path("analysis").path("recordedAt").asString()).isNotEqualTo(snapshot.path("analysis").path("dataStart").asString());
    }
    @Test void replayIsIdempotentAndAChangedRequestWithTheSameKeyConflicts()throws Exception{
        var key=UUID.randomUUID();var first=post("",body(),key);var second=post("",body(),key);
        assertThat(first.statusCode()).isEqualTo(200);assertThat(second.statusCode()).isEqualTo(200);
        assertThat(mapper.readTree(second.body()).path("analysisId")).isEqualTo(mapper.readTree(first.body()).path("analysisId"));
        assertThat(mapper.readTree(second.body()).path("archivedReplay").asBoolean()).isTrue();
        assertThat(post("",body().replace("15:45","16:00"),key).statusCode()).isEqualTo(409);
        assertThat(count()).isEqualTo(1);verify(anomaly,times(1)).analyze(any());
    }
    @Test void concurrentIdenticalRequestsKeepOneArchive()throws Exception{
        var key=UUID.randomUUID();String csrf=token();var request=HttpRequest.newBuilder(uri(path()+"/pv")).header("Content-Type","application/json")
            .header("X-CSRF-TOKEN",csrf).header("Idempotency-Key",key.toString()).POST(HttpRequest.BodyPublishers.ofString(body())).build();
        var first=client.sendAsync(request,HttpResponse.BodyHandlers.ofString());var second=client.sendAsync(request,HttpResponse.BodyHandlers.ofString());
        var a=first.get(20,TimeUnit.SECONDS);var b=second.get(20,TimeUnit.SECONDS);
        assertThat(a.statusCode()).as(a.body()).isEqualTo(200);assertThat(b.statusCode()).as(b.body()).isEqualTo(200);
        assertThat(mapper.readTree(a.body()).path("analysisId")).isEqualTo(mapper.readTree(b.body()).path("analysisId"));assertThat(count()).isEqualTo(1);
    }
    @Test void abstentionsAndControlledFailuresAreSavedWithoutInventingValues()throws Exception{
        when(measurements.window(eq(site),eq(source),any())).thenReturn(new PvDiagnosticsRepository.Window(List.of(),"MISSING_WINDOW"));
        var abstained=run("",body());assertThat(abstained.path("historyStatus").asString()).isEqualTo("ABSTAINED");assertThat(abstained.path("isAnomaly").isNull()).isTrue();
        when(measurements.window(eq(site),eq(source),any())).thenReturn(new PvDiagnosticsRepository.Window(List.of(Map.of("ac_power_kw","120")),null));
        when(anomaly.analyze(any())).thenThrow(new PvInferenceClient.Unavailable());
        var failure=post("",body(),UUID.randomUUID());assertThat(failure.statusCode()).isEqualTo(503);assertThat(failure.body()).contains("analysisId");
        assertThat(count()).isEqualTo(2);
        var counts=mapper.readTree(get(path()+"/history").body()).path("counts");
        assertThat(counts.path("abstained").asInt()).isEqualTo(1);assertThat(counts.path("failed").asInt()).isEqualTo(1);
    }
    @Test void historySurvivesEstimatorUnavailabilityAndIsImmutable()throws Exception{
        var result=run("",body());String id=result.path("analysisId").asString();clearInvocations(anomaly,solar);
        when(anomaly.analyze(any())).thenThrow(new PvInferenceClient.Unavailable());when(solar.call(anyString(),any())).thenThrow(new PvInferenceClient.Unavailable());
        assertThat(get(path()+"/history/"+id).statusCode()).isEqualTo(200);assertThat(get(path()+"/history").statusCode()).isEqualTo(200);verifyNoInteractions(anomaly,solar);
        assertThatThrownBy(()->jdbc.update("UPDATE siip.diagnostic_analysis SET reason='tamper' WHERE id=?",UUID.fromString(id))).isInstanceOf(org.springframework.dao.DataAccessException.class);
        assertThatThrownBy(()->jdbc.update("DELETE FROM siip.diagnostic_analysis WHERE id=?",UUID.fromString(id))).isInstanceOf(org.springframework.dao.DataAccessException.class);
        assertThat(count()).isEqualTo(1);
    }
    @Test void filtersUseExecutionTimeAndKeysetPaginationDoesNotRepeatEntries()throws Exception{
        run("",body());run("/forecast",body());run("/classification","{\"minute\":\""+minute+"\"}");
        var first=mapper.readTree(get(path()+"/history?size=1").body());String cursor=first.path("nextCursor").asString();
        var second=mapper.readTree(get(path()+"/history?size=1&cursor="+URLEncoder.encode(cursor,StandardCharsets.UTF_8)).body());
        assertThat(first.path("items").get(0).path("id")).isNotEqualTo(second.path("items").get(0).path("id"));
        assertThat(mapper.readTree(get(path()+"/history?task=FORECAST").body()).path("counts").path("total").asInt()).isEqualTo(1);
        assertThat(mapper.readTree(get(path()+"/history?from=2024-09-01T00:00:00Z&to=2024-09-02T00:00:00Z").body()).path("items").size()).isZero();
        for(String invalid:List.of("size=51","task=RUL","status=UNKNOWN","cursor=garbage","from=2026-12-31T00:00:00Z&to=2026-01-01T00:00:00Z"))assertThat(get(path()+"/history?"+invalid).statusCode()).isEqualTo(400);
    }
    @Test void sessionCsrfInstallationScopeAndGlobalAdminAreEnforced()throws Exception{
        var result=run("",body());String id=result.path("analysisId").asString();
        var getOther="/api/v1/installations/"+other+"/diagnostics/history";assertThat(get(getOther).statusCode()).isEqualTo(403);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id) VALUES(?,?,?)",user,other,role);
        assertThat(get(getOther+"/"+id).statusCode()).isEqualTo(404);
        var noCsrf=client.send(HttpRequest.newBuilder(uri(path()+"/pv")).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(body())).build(),HttpResponse.BodyHandlers.ofString());assertThat(noCsrf.statusCode()).isEqualTo(403);
        jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=?",user,site);
        assertThat(get(path()+"/history/"+id).statusCode()).isEqualTo(403);
        client=client();assertThat(get(path()+"/history").statusCode()).isEqualTo(401);
        login("admin-"+email);assertThat(get(path()+"/history").statusCode()).isEqualTo(403);
    }
    @Test void revocationDuringCalculationPreventsSavingTheResult()throws Exception{
        when(anomaly.analyze(any())).thenAnswer(call->{jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=?",user,site);return mapper.createObjectNode();});
        assertThat(post("",body(),UUID.randomUUID()).statusCode()).isEqualTo(403);assertThat(count()).isZero();
    }
    @Test void invalidCalendarDatesAreRejectedWithoutCallingTheModelOrSavingAnAnalysis()throws Exception{
        for(String invalid:List.of("2022-13-19T12:00:00+04:00","2022-02-30T12:00:00+04:00")){
            var response=post("/classification","{\"minute\":\""+invalid+"\"}",UUID.randomUUID());
            assertThat(response.statusCode()).as(response.body()).isEqualTo(400);
            assertThat(response.headers().firstValue("Cache-Control").orElse("")).contains("no-store");
        }
        assertThat(count()).isZero();verifyNoInteractions(solar);
    }
}
