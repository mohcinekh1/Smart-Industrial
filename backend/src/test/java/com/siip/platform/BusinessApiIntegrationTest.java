package com.siip.platform;

import static org.assertj.core.api.Assertions.*;
import java.net.CookieManager;
import java.net.CookiePolicy;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.io.BufferedReader;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.UUID;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.regex.Pattern;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestInstance;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;

@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties={"spring.main.web-application-type=servlet","server.servlet.session.cookie.secure=false",
                "spring.datasource.url=${SIIP_API_JDBC_URL}","siip.security.login-limit=100"})
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@EnabledIfEnvironmentVariable(named="SIIP_INTEGRATION_DB",matches="true")
class BusinessApiIntegrationTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;
    @Autowired PasswordEncoder encoder;
    UUID site,otherSite,equipment,otherEquipment,sensor,source,otherSource,operator,manager,admin;
    UUID operatorRole,managerRole;
    String password="fixture-only-password-2026";
    HttpClient client;

    @BeforeAll void fixture() {
        assertThat(jdbc.queryForObject("SELECT current_database()",String.class)).startsWith("siip_test_api_");
        UUID solar=jdbc.queryForObject("SELECT id FROM siip.industrial_domain WHERE code='SOLAR_PV'",UUID.class);
        operatorRole=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='OPERATOR'",UUID.class);
        managerRole=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='MAINTENANCE_MANAGER'",UUID.class);
        UUID adminRole=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='PLATFORM_ADMIN'",UUID.class);
        operator=account("operator"); manager=account("manager"); admin=account("admin");
        site=UUID.randomUUID(); otherSite=UUID.randomUUID(); equipment=UUID.randomUUID(); otherEquipment=UUID.randomUUID();
        sensor=UUID.randomUUID(); source=UUID.randomUUID(); otherSource=UUID.randomUUID();
        UUID type=UUID.randomUUID(), definition=UUID.randomUUID();
        for (UUID id : new UUID[]{site,otherSite})
            jdbc.update("INSERT INTO siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) VALUES(?,?,?,'Site de test','UTC','TEST',1)",id,solar,"test-"+id);
        jdbc.update("INSERT INTO siip.equipment_type(id,domain_id,code,name) VALUES(?,?,?,'Fixture')",type,solar,"type-"+type);
        jdbc.update("INSERT INTO siip.equipment(id,installation_id,domain_id,equipment_type_id,code,name) VALUES(?,?,?,?, 'meter','Fixture')",equipment,site,solar,type);
        jdbc.update("INSERT INTO siip.equipment(id,installation_id,domain_id,equipment_type_id,code,name) VALUES(?,?,?,?, 'meter','Autre site')",otherEquipment,otherSite,solar,type);
        jdbc.update("INSERT INTO siip.component(id,equipment_id,code,name,component_type_code) VALUES(?,?,'component','Fixture','TEST')",UUID.randomUUID(),equipment);
        jdbc.update("INSERT INTO siip.measurement_definition(id,domain_id,code,version,name,value_kind,dimension,canonical_unit,aggregation) VALUES(?,?,?,1,'Fixture','NUMERIC','POWER','kW','INSTANT')",definition,solar,"power-"+definition);
        jdbc.update("INSERT INTO siip.sensor(id,installation_id,domain_id,equipment_id,measurement_definition_id,value_kind,code,name) VALUES(?,?,?,?,?,'NUMERIC','power','Fixture')",sensor,site,solar,equipment,definition);
        for (UUID id : new UUID[]{source,otherSource}) {
            UUID owner=id.equals(source) ? site : otherSite;
            jdbc.update("INSERT INTO siip.data_source(id,installation_id,code,configuration_version,source_kind,generation_method,timestamp_time_zone) VALUES(?,?,?,1,'DEMO','DEMO_FIXTURE','UTC')",id,owner,"source-"+id);
        }
        jdbc.update("INSERT INTO siip.source_channel(id,installation_id,data_source_id,sensor_id,external_signal,source_unit) VALUES(?,?,?,?, 'power','kW')",UUID.randomUUID(),site,source,sensor);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id) VALUES(?,?,?),(?,?,?)",operator,site,operatorRole,manager,site,managerRole);
        jdbc.update("INSERT INTO siip.user_role(user_id,role_id) VALUES(?,?)",admin,adminRole);
        for (String[] point : new String[][]{{"2024-01-01T00:00:00Z","0"},{"2024-01-01T00:15:00Z","null"},{"2024-01-01T00:30:00Z","3"}}) {
            String body="""
              {"contract_version":1,"points":[{"external_signal":"power","observed_at":"%s","value":%s,"source_unit":"kW"}]}
              """.formatted(point[0],point[1]);
            assertThat(jdbc.queryForObject("SELECT status FROM siip.admit_message(?,?,?)",String.class,source,UUID.randomUUID().toString(),body.getBytes(StandardCharsets.UTF_8))).isEqualTo("ACCEPTED");
        }
    }

    UUID account(String name) {
        UUID id=UUID.randomUUID();
        jdbc.update("INSERT INTO siip.app_user(id,normalized_email,display_name) VALUES(?,?,?)",id,name+"@example.invalid","Fixture " + name);
        jdbc.update("INSERT INTO siip.user_credential(user_id,password_hash) VALUES(?,?)",id,encoder.encode(password));
        return id;
    }

    @BeforeEach void client() { client=HttpClient.newBuilder().cookieHandler(new CookieManager(null,CookiePolicy.ACCEPT_ALL)).build(); }
    @Test void diagnosticsEnforceSessionInstallationAndCsrf() throws Exception {
        String path="/api/v1/installations/"+site+"/diagnostics/pv";
        assertThat(get(path+"/context").statusCode()).isEqualTo(401);
        login("operator");
        var context=get(path+"/context");
        assertThat(context.statusCode()).isEqualTo(200);
        assertThat(context.body()).contains("\"available\":false", "OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED");
        assertThat(get(path.replace(site.toString(),otherSite.toString())+"/context").statusCode()).isEqualTo(403);
        var post=HttpRequest.newBuilder(uri(path)).header("Content-Type","application/json")
            .POST(HttpRequest.BodyPublishers.ofString("{\"sourceId\":\""+source+"\",\"windowLastInterval\":\"2024-09-01T15:45:00Z\"}")).build();
        assertThat(client.send(post,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(403);
        var match=Pattern.compile("\\\"token\\\"\\s*:\\s*\\\"([^\\\"]+)\\\"").matcher(get("/api/security/csrf").body());
        assertThat(match.find()).isTrue();
        var protectedPost=HttpRequest.newBuilder(uri(path)).header("Content-Type","application/json").header("X-CSRF-TOKEN",match.group(1))
            .POST(HttpRequest.BodyPublishers.ofString("{\"sourceId\":\""+source+"\",\"windowLastInterval\":\"2024-09-01T15:45:00Z\"}")).build();
        assertThat(client.send(protectedPost,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(400);
        client();login("admin");assertThat(get(path+"/context").statusCode()).isEqualTo(403);
    }
    @Test void allSolarModelRoutesRequireSessionInstallationAndCsrf() throws Exception {
        String path="/api/v1/installations/"+site+"/diagnostics/pv";
        assertThat(get(path+"/laboratory").statusCode()).isEqualTo(401);
        login("operator");
        assertThat(get(path.replace(site.toString(),otherSite.toString())+"/laboratory").statusCode()).isEqualTo(403);
        for(String action:new String[]{"classification","forecast"}){
            var request=HttpRequest.newBuilder(uri(path+"/"+action)).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString("{}")).build();
            assertThat(client.send(request,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(403);
        }
        client();login("admin");assertThat(get(path+"/laboratory").statusCode()).isEqualTo(403);
    }
    URI uri(String path) { return URI.create("http://127.0.0.1:"+port+path); }
    HttpResponse<String> get(String path) throws Exception { return client.send(HttpRequest.newBuilder(uri(path)).GET().build(),HttpResponse.BodyHandlers.ofString()); }
    void login(String name) throws Exception {
        var response=get("/api/security/csrf");
        var match=Pattern.compile("\\\"token\\\"\\s*:\\s*\\\"([^\\\"]+)\\\"").matcher(response.body());
        assertThat(response.statusCode()).isEqualTo(200); assertThat(match.find()).isTrue();
        String data="username="+URLEncoder.encode(name+"@example.invalid",StandardCharsets.UTF_8)+"&password="+URLEncoder.encode(password,StandardCharsets.UTF_8);
        var request=HttpRequest.newBuilder(uri("/api/security/login")).header("Content-Type","application/x-www-form-urlencoded")
            .header("X-CSRF-TOKEN",match.group(1)).POST(HttpRequest.BodyPublishers.ofString(data)).build();
        assertThat(client.send(request,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(204);
    }
    String measurements(UUID target,UUID sourceId,UUID sensorId,String extra) {
        return "/api/v1/installations/"+target+"/measurements?sourceId="+sourceId+"&sensorId="+sensorId+
            "&from=2024-01-01T00:00:00Z&to=2024-01-02T00:00:00Z"+extra;
    }

    @Test void unauthenticatedBusinessRequestsAndWritesAreRejected() throws Exception {
        assertThat(get("/api/v1/installations").statusCode()).isEqualTo(401);
        assertThat(get("/api/v1/installations/"+site).statusCode()).isEqualTo(401);
        var post=HttpRequest.newBuilder(uri("/api/v1/installations")).POST(HttpRequest.BodyPublishers.noBody()).build();
        assertThat(client.send(post,HttpResponse.BodyHandlers.ofString()).statusCode()).isIn(401,403);
    }

    @Test void operatorReadsOnlyGrantedSiteAndItsEquipmentAndSources() throws Exception {
        login("operator");
        var list=get("/api/v1/installations?size=10");
        assertThat(list.statusCode()).isEqualTo(200);
        assertThat(list.body()).contains(site.toString()).doesNotContain(otherSite.toString());
        assertThat(get("/api/v1/installations/"+site).statusCode()).isEqualTo(200);
        assertThat(get("/api/v1/installations/"+otherSite).statusCode()).isEqualTo(403);
        assertThat(get("/api/v1/installations/"+site+"/equipment").body()).contains(equipment.toString()).doesNotContain(otherEquipment.toString());
        assertThat(get("/api/v1/installations/"+site+"/equipment/"+equipment+"/components").body()).contains("component");
        assertThat(get("/api/v1/installations/"+site+"/equipment/"+equipment+"/sensors").body()).contains(sensor.toString()).contains("kW");
        assertThat(get("/api/v1/installations/"+site+"/sources").body()).contains(source.toString()).doesNotContain(otherSource.toString());
        assertThat(get("/api/v1/installations/"+site+"/equipment/"+otherEquipment+"/sensors").statusCode()).isEqualTo(400);
    }

    @Test void measurementPagesPreserveZeroMissingProvenanceAndContext() throws Exception {
        login("operator");
        var first=get(measurements(site,source,sensor,"&size=2"));
        assertThat(first.statusCode()).isEqualTo(200);
        assertThat(first.body()).contains("\"valueNumeric\":0.0","\"qualityStatus\":\"MISSING\"","\"valueNumeric\":null","DEMO","DEMO_FIXTURE");
        var match=Pattern.compile("\\\"nextAfter\\\":\\\"([^\\\"]+)\\\"").matcher(first.body());
        assertThat(match.find()).isTrue();
        var second=get(measurements(site,source,sensor,"&size=2&after="+match.group(1)));
        assertThat(second.statusCode()).isEqualTo(200);
        assertThat(second.body()).contains("\"valueNumeric\":3.0","\"nextAfter\":null");
        assertThat(get(measurements(site,otherSource,sensor,"&size=2")).statusCode()).isEqualTo(400);
        assertThat(get(measurements(otherSite,source,sensor,"&size=2")).statusCode()).isEqualTo(403);
    }

    @Test void sensorSourcesRequireSessionAndStayWithinInstallationEquipmentAndSensor() throws Exception {
        String path="/api/v1/installations/"+site+"/equipment/"+equipment+"/sensors/"+sensor+"/sources";
        assertThat(get(path).statusCode()).isEqualTo(401);
        login("operator");
        var result=get(path);
        assertThat(result.statusCode()).isEqualTo(200);
        assertThat(result.body()).contains(source.toString(),"DEMO","DEMO_FIXTURE").doesNotContain(otherSource.toString());
        assertThat(get("/api/v1/installations/"+otherSite+"/equipment/"+equipment+"/sensors/"+sensor+"/sources").statusCode()).isEqualTo(403);
        assertThat(get("/api/v1/installations/"+site+"/equipment/"+otherEquipment+"/sensors/"+sensor+"/sources").body()).doesNotContain(source.toString());
        assertThat(get(path+"?size=101").statusCode()).isEqualTo(400);
        jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=?",operator,site);
        try { assertThat(get(path).statusCode()).isEqualTo(403); }
        finally { jdbc.update("UPDATE siip.installation_access SET revoked_at=NULL WHERE user_id=? AND installation_id=?",operator,site); }
    }

    @Test void monitoringSnapshotIsAuthorizedUncachedAndDoesNotRegressOnLatePoints() throws Exception {
        String path="/api/v1/installations/"+site+"/equipment/"+equipment+"/sensors/"+sensor+"/monitoring?sourceId="+source;
        assertThat(get(path).statusCode()).isEqualTo(401);
        login("operator");
        var initial=get(path);
        assertThat(initial.statusCode()).isEqualTo(200);
        assertThat(initial.headers().firstValue("Cache-Control")).hasValueSatisfying(value -> assertThat(value).contains("no-store"));
        assertThat(initial.body()).contains("\"observedAt\":\"2024-01-01T00:30:00Z\"", "\"valueNumeric\":3.0", "\"qualityStatus\":\"VALID\"", "DEMO_FIXTURE", "\"receivedAt\":");
        String late="""
            {"contract_version":1,"points":[{"external_signal":"power","observed_at":"2023-12-31T23:45:00Z","value":7,"source_unit":"kW"}]}
            """;
        assertThat(jdbc.queryForObject("SELECT status FROM siip.admit_message(?,?,?)",String.class,source,
            UUID.randomUUID().toString(),late.getBytes(StandardCharsets.UTF_8))).isEqualTo("ACCEPTED");
        assertThat(get(path).body()).contains("\"observedAt\":\"2024-01-01T00:30:00Z\"", "\"valueNumeric\":3.0");
        assertThat(get(path.replace("sourceId="+source,"sourceId="+otherSource)).statusCode()).isEqualTo(400);
        assertThat(get(path.replace("/installations/"+site,"/installations/"+otherSite)).statusCode()).isEqualTo(403);
        assertThat(get(path.replace("/equipment/"+equipment,"/equipment/"+otherEquipment)).statusCode()).isEqualTo(400);
        jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=?",operator,site);
        try { assertThat(get(path).statusCode()).isEqualTo(403); }
        finally { jdbc.update("UPDATE siip.installation_access SET revoked_at=NULL WHERE user_id=? AND installation_id=?",operator,site); }
    }

    @Test void monitoringWithoutAnyMeasurementReturnsAnExplicitEmptyObservation() throws Exception {
        UUID emptySource=UUID.randomUUID();
        jdbc.update("INSERT INTO siip.data_source(id,installation_id,code,configuration_version,source_kind,generation_method,timestamp_time_zone) VALUES(?,?,?,1,'DEMO','DEMO_FIXTURE','UTC')",emptySource,site,"empty-"+emptySource);
        jdbc.update("INSERT INTO siip.source_channel(id,installation_id,data_source_id,sensor_id,external_signal,source_unit) VALUES(?,?,?,?, 'power','kW')",UUID.randomUUID(),site,emptySource,sensor);
        login("operator");
        var response=get("/api/v1/installations/"+site+"/equipment/"+equipment+"/sensors/"+sensor+"/monitoring?sourceId="+emptySource);
        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.body()).contains("\"observation\":null", "DEMO_FIXTURE");
    }

    @Test void eventStreamReadsCommittedStateAndStopsAfterRevocation() throws Exception {
        UUID streamSource=UUID.randomUUID();
        jdbc.update("INSERT INTO siip.data_source(id,installation_id,code,configuration_version,source_kind,generation_method,timestamp_time_zone) VALUES(?,?,?,1,'DEMO','DEMO_FIXTURE','UTC')",streamSource,site,"stream-"+streamSource);
        jdbc.update("INSERT INTO siip.source_channel(id,installation_id,data_source_id,sensor_id,external_signal,source_unit) VALUES(?,?,?,?, 'power','kW')",UUID.randomUUID(),site,streamSource,sensor);
        String prefix="/api/v1/installations/"+site+"/equipment/"+equipment+"/sensors/"+sensor+"/monitoring/events?sourceId=";
        assertThat(get(prefix+streamSource).statusCode()).isEqualTo(401);
        login("operator");
        assertThat(get(prefix+otherSource).statusCode()).isEqualTo(400);
        var wrongStream=HttpRequest.newBuilder(uri(prefix+otherSource)).header("Accept","text/event-stream").GET().build();
        assertThat(client.send(wrongStream,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(400);
        assertThat(get(prefix.replace("/installations/"+site,"/installations/"+otherSite)+streamSource).statusCode()).isEqualTo(403);
        var request=HttpRequest.newBuilder(uri(prefix+streamSource)).timeout(Duration.ofSeconds(15)).header("Accept","text/event-stream").GET().build();
        var response=client.send(request,HttpResponse.BodyHandlers.ofInputStream());
        assertThat(response.statusCode()).isEqualTo(200);
        assertThat(response.headers().firstValue("Content-Type")).hasValueSatisfying(value -> assertThat(value).contains("text/event-stream"));
        var events=new LinkedBlockingQueue<String>();
        InputStream body=response.body();
        Thread reader=Thread.ofVirtual().start(() -> {
            try (var lines=new BufferedReader(new InputStreamReader(body,StandardCharsets.UTF_8))) {
                String line; StringBuilder event=new StringBuilder();
                while ((line=lines.readLine())!=null) {
                    if (line.isEmpty()) {
                        String text=event.toString();
                        if (text.contains("event:snapshot_changed") || text.contains("event:access_revoked")) events.offer(text);
                        event.setLength(0);
                    }
                    else if (!line.startsWith(":")) event.append(line).append('\n');
                }
            } catch (Exception ignored) { }
        });
        try {
            String initial=events.poll(10,TimeUnit.SECONDS);
            assertThat(initial).contains("event:snapshot_changed", "\"entityVersion\":null", "\"sourceKind\":\"DEMO\"");
            String message="""
                {"contract_version":1,"points":[{"external_signal":"power","observed_at":"2024-02-01T00:00:00Z","value":42,"source_unit":"kW"}]}
                """;
            try (var connection=jdbc.getDataSource().getConnection()) {
                connection.setAutoCommit(false);
                try (var statement=connection.prepareStatement("SELECT status FROM siip.admit_message(?,?,?)")) {
                    statement.setObject(1,streamSource); statement.setString(2,UUID.randomUUID().toString()); statement.setBytes(3,message.getBytes(StandardCharsets.UTF_8));
                    try (var rows=statement.executeQuery()) { assertThat(rows.next()).isTrue(); assertThat(rows.getString(1)).isEqualTo("ACCEPTED"); }
                }
                assertThat(events.poll(4,TimeUnit.SECONDS)).as("aucune diffusion avant commit").isNull();
                connection.commit();
            }
            String committed=events.poll(10,TimeUnit.SECONDS);
            assertThat(committed).contains("event:snapshot_changed", "2024-02-01T00:00:00Z", "\"qualityStatus\":\"VALID\"");
            String older=message.replace("2024-02-01T00:00:00Z","2024-01-31T23:45:00Z");
            assertThat(jdbc.queryForObject("SELECT status FROM siip.admit_message(?,?,?)",String.class,streamSource,
                UUID.randomUUID().toString(),older.getBytes(StandardCharsets.UTF_8))).isEqualTo("ACCEPTED");
            assertThat(events.poll(4,TimeUnit.SECONDS)).as("un ancien point ne regresse pas le dernier etat").isNull();
            jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=?",operator,site);
            try { assertThat(events.poll(10,TimeUnit.SECONDS)).contains("event:access_revoked"); }
            finally { jdbc.update("UPDATE siip.installation_access SET revoked_at=NULL WHERE user_id=? AND installation_id=?",operator,site); }
        } finally { body.close(); reader.join(3000); }
    }

    @Test void managerHasReadAccessAndAdminNeedsLocalRole() throws Exception {
        login("manager");
        assertThat(get("/api/v1/installations/"+site).statusCode()).isEqualTo(200);
        client(); login("admin");
        assertThat(get("/api/v1/installations").body()).doesNotContain(site.toString());
        assertThat(get("/api/v1/installations/"+site).statusCode()).isEqualTo(403);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id) VALUES(?,?,?) ON CONFLICT DO NOTHING",admin,site,operatorRole);
        try { assertThat(get("/api/v1/installations/"+site).statusCode()).isEqualTo(200); }
        finally { jdbc.update("DELETE FROM siip.installation_access WHERE user_id=? AND installation_id=?",admin,site); }
    }

    @Test void invalidParamsAndExcessiveWindowsReturnStableBadRequest() throws Exception {
        login("operator");
        var page=get("/api/v1/installations?size=101");
        assertThat(page.statusCode()).isEqualTo(400);
        assertThat(page.body()).contains("INVALID_REQUEST");
        assertThat(get("/api/v1/installations/not-a-uuid").statusCode()).isEqualTo(400);
        assertThat(get("/api/v1/installations/"+site+"/measurements").statusCode()).isEqualTo(400);
        String path="/api/v1/installations/"+site+"/measurements?sourceId="+source+"&sensorId="+sensor+
            "&from=2024-01-01T00:00:00Z&to=2024-03-01T00:00:00Z";
        assertThat(get(path).statusCode()).isEqualTo(400);
    }

    @Test void revokedRoleAndDisabledAccountLoseBusinessAccess() throws Exception {
        login("operator");
        jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=?",operator,site);
        try {
            assertThat(get("/api/v1/installations/"+site).statusCode()).isEqualTo(403);
            assertThat(get("/api/v1/installations").body()).doesNotContain(site.toString());
        } finally { jdbc.update("UPDATE siip.installation_access SET revoked_at=NULL WHERE user_id=? AND installation_id=?",operator,site); }
        jdbc.update("UPDATE siip.app_user SET status='DISABLED' WHERE id=?",operator);
        try { assertThat(get("/api/v1/installations").statusCode()).isEqualTo(401); }
        finally { jdbc.update("UPDATE siip.app_user SET status='ACTIVE' WHERE id=?",operator); }
    }
}
