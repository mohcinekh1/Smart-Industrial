package com.siip.platform;

import static org.assertj.core.api.Assertions.*;

import java.net.CookieManager;
import java.net.CookiePolicy;
import java.net.HttpCookie;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.UUID;
import java.util.regex.Pattern;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestInstance;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.boot.tomcat.TomcatWebServer;
import org.springframework.boot.web.server.servlet.context.ServletWebServerApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;

@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties={"spring.main.web-application-type=servlet","server.servlet.session.cookie.secure=false"})
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@EnabledIfEnvironmentVariable(named="SIIP_INTEGRATION_DB",matches="true")
class SecurityIntegrationTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;
    @Autowired PasswordEncoder encoder;
    @Autowired ServletWebServerApplicationContext serverContext;
    UUID user,site,otherSite,operator,admin;
    String email;
    final String password="fixture-password-2026";
    CookieManager cookies;
    HttpClient client;

    @BeforeAll void requireDedicatedDatabase() {
        assertThat(jdbc.queryForObject("SELECT current_database()",String.class)).startsWith("siip_test_backend_");
    }

    @BeforeEach void fixture() {
        user=UUID.randomUUID(); site=UUID.randomUUID(); otherSite=UUID.randomUUID(); email=user+"@example.invalid";
        UUID solar=jdbc.queryForObject("SELECT id FROM siip.industrial_domain WHERE code='SOLAR_PV'",UUID.class);
        operator=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='OPERATOR'",UUID.class);
        admin=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='PLATFORM_ADMIN'",UUID.class);
        jdbc.update("INSERT INTO siip.app_user(id,normalized_email,display_name) VALUES(?,?,'Test fixture')",user,email);
        jdbc.update("INSERT INTO siip.user_credential(user_id,password_hash) VALUES(?,?)",user,encoder.encode(password));
        jdbc.update("INSERT INTO siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) VALUES(?,?,?,'Fixture DEMO','UTC','TEST',1)",site,solar,"test-"+site);
        jdbc.update("INSERT INTO siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) VALUES(?,?,?,'Fixture DEMO','UTC','TEST',1)",otherSite,solar,"test-"+otherSite);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id) VALUES(?,?,?)",user,site,operator);
        cookies=new CookieManager(null,CookiePolicy.ACCEPT_ALL);
        client=HttpClient.newBuilder().cookieHandler(cookies).connectTimeout(Duration.ofSeconds(10)).build();
    }

    @AfterEach void cleanup() {
        jdbc.update("DELETE FROM siip.installation_access WHERE user_id=?",user);
        jdbc.update("DELETE FROM siip.user_role WHERE user_id=?",user);
        jdbc.update("DELETE FROM siip.user_credential WHERE user_id=?",user);
        jdbc.update("DELETE FROM siip.app_user WHERE id=?",user);
        jdbc.update("DELETE FROM siip.installation WHERE id IN (?,?)",site,otherSite);
    }

    URI uri(String path) { return URI.create("http://127.0.0.1:"+port+path); }
    HttpResponse<String> get(String path) throws Exception {
        return client.send(HttpRequest.newBuilder(uri(path)).GET().build(),HttpResponse.BodyHandlers.ofString());
    }
    HttpResponse<String> post(String path,String body,String csrf) throws Exception {
        var builder=HttpRequest.newBuilder(uri(path)).header("Content-Type","application/x-www-form-urlencoded")
            .POST(HttpRequest.BodyPublishers.ofString(body));
        if (csrf!=null) builder.header("X-CSRF-TOKEN",csrf);
        return client.send(builder.build(),HttpResponse.BodyHandlers.ofString());
    }
    String csrf() throws Exception {
        var response=get("/api/security/csrf");
        assertThat(response.statusCode()).isEqualTo(200);
        var match=Pattern.compile("\\\"token\\\"\\s*:\\s*\\\"([^\\\"]+)\\\"").matcher(response.body());
        assertThat(match.find()).isTrue();
        return match.group(1);
    }
    HttpResponse<String> login(String who,String pass,String token) throws Exception {
        return post("/api/security/login","username="+URLEncoder.encode(who,StandardCharsets.UTF_8)+"&password="+URLEncoder.encode(pass,StandardCharsets.UTF_8),token);
    }
    String sessionId() {
        return cookies.getCookieStore().getCookies().stream().filter(c -> c.getName().equals("JSESSIONID")).map(HttpCookie::getValue).findFirst().orElseThrow();
    }
    void loggedIn() throws Exception { assertThat(login(email,password,csrf()).statusCode()).isEqualTo(204); }

    @Test void anonymousAndUnknownRoutesAreDenied() throws Exception {
        assertThat(get("/api/security/me").statusCode()).isEqualTo(401);
        assertThat(get("/api/security/installations/"+site+"/access").statusCode()).isEqualTo(401);
        assertThat(get("/unknown").statusCode()).isIn(401,403);
    }

    @Test void csrfIsRequiredAndLoginFailureIsGeneric() throws Exception {
        assertThat(login(email,password,null).statusCode()).isEqualTo(403);
        String token=csrf();
        var wrong=login(email,"wrong-password",token);
        var missing=login("missing@example.invalid","wrong-password",token);
        assertThat(wrong.statusCode()).isEqualTo(401);
        assertThat(missing.statusCode()).isEqualTo(401);
        assertThat(missing.body()).isEqualTo(wrong.body());
        assertThat(get("/api/security/me").statusCode()).isEqualTo(401);
    }

    @Test void localRolesAreScopedAndRevocationAppliesImmediately() throws Exception {
        loggedIn();
        assertThat(get("/api/security/me").body()).contains(user.toString());
        assertThat(get("/api/security/installations/"+site+"/access").statusCode()).isEqualTo(204);
        assertThat(get("/api/security/installations/"+otherSite+"/access").statusCode()).isEqualTo(403);
        assertThat(get("/api/security/admin-check").statusCode()).isEqualTo(403);
        jdbc.update("UPDATE siip.installation_access SET granted_at=clock_timestamp()+interval '1 day' WHERE user_id=? AND installation_id=?",user,site);
        assertThat(get("/api/security/installations/"+site+"/access").statusCode()).isEqualTo(403);
        jdbc.update("UPDATE siip.installation_access SET granted_at=clock_timestamp()-interval '1 minute' WHERE user_id=? AND installation_id=?",user,site);
        jdbc.update("UPDATE siip.installation_access SET revoked_at=clock_timestamp() WHERE user_id=? AND installation_id=?",user,site);
        assertThat(get("/api/security/installations/"+site+"/access").statusCode()).isEqualTo(403);
    }

    @Test void platformAdminStillNeedsExplicitInstallationGrant() throws Exception {
        jdbc.update("INSERT INTO siip.user_role(user_id,role_id) VALUES(?,?)",user,admin);
        loggedIn();
        assertThat(get("/api/security/admin-check").statusCode()).isEqualTo(204);
        assertThat(get("/api/security/installations/"+otherSite+"/access").statusCode()).isEqualTo(403);
        jdbc.update("UPDATE siip.user_role SET revoked_at=clock_timestamp() WHERE user_id=? AND role_id=?",user,admin);
        assertThat(get("/api/security/admin-check").statusCode()).isEqualTo(403);
    }

    @Test void disabledAccountAndChangedPasswordInvalidateExistingSession() throws Exception {
        loggedIn();
        jdbc.update("UPDATE siip.app_user SET status='DISABLED' WHERE id=?",user);
        assertThat(get("/api/security/me").statusCode()).isEqualTo(401);
        assertThat(login(email,password,csrf()).statusCode()).isEqualTo(401);
        jdbc.update("UPDATE siip.app_user SET status='ACTIVE' WHERE id=?",user);
        loggedIn();
        String nextPassword="new-fixture-password-2026";
        jdbc.update("UPDATE siip.user_credential SET password_hash=?,password_version=password_version+1 WHERE user_id=?",encoder.encode(nextPassword),user);
        assertThat(get("/api/security/me").statusCode()).isEqualTo(401);
        assertThat(login(email,password,csrf()).statusCode()).isEqualTo(401);
        assertThat(login(email,nextPassword,csrf()).statusCode()).isEqualTo(204);
    }

    @Test void sessionRotatesAndLogoutNeedsCsrf() throws Exception {
        var csrfResponse=get("/api/security/csrf");
        assertThat(csrfResponse.headers().allValues("Set-Cookie")).anySatisfy(value -> {
            assertThat(value.toLowerCase()).contains("httponly");
            assertThat(value.toLowerCase()).contains("samesite=strict");
        });
        String token=csrf();
        String before=sessionId();
        assertThat(login(email,password,token).statusCode()).isEqualTo(204);
        String authenticatedSession=sessionId();
        assertThat(authenticatedSession).isNotEqualTo(before);
        assertThat(post("/api/security/logout","",null).statusCode()).isEqualTo(403);
        assertThat(post("/api/security/logout","",csrf()).statusCode()).isEqualTo(204);
        assertThat(get("/api/security/me").statusCode()).isEqualTo(401);
        var old=HttpClient.newHttpClient().send(HttpRequest.newBuilder(uri("/api/security/me"))
            .header("Cookie","JSESSIONID="+authenticatedSession).GET().build(),HttpResponse.BodyHandlers.ofString());
        assertThat(old.statusCode()).isEqualTo(401);
    }

    @Test void crossOriginRequestWithoutCsrfIsRejectedAndCorsIsNotGranted() throws Exception {
        var malicious=HttpRequest.newBuilder(uri("/api/security/login"))
            .header("Origin","https://outside.example.invalid")
            .header("Content-Type","application/x-www-form-urlencoded")
            .POST(HttpRequest.BodyPublishers.ofString("username=x&password=y")).build();
        assertThat(client.send(malicious,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(403);
        var preflight=HttpRequest.newBuilder(uri("/api/security/me"))
            .header("Origin","https://outside.example.invalid")
            .header("Access-Control-Request-Method","GET").method("OPTIONS",HttpRequest.BodyPublishers.noBody()).build();
        var response=client.send(preflight,HttpResponse.BodyHandlers.ofString());
        assertThat(response.headers().firstValue("Access-Control-Allow-Origin")).isEmpty();
    }

    @Test void maintenanceRoleCanAccessAssignedInstallation() throws Exception {
        UUID maintenance=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='MAINTENANCE_MANAGER'",UUID.class);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id) VALUES(?,?,?)",user,otherSite,maintenance);
        loggedIn();
        assertThat(get("/api/security/installations/"+otherSite+"/access").statusCode()).isEqualTo(204);
    }

    @Test void expiredServerSessionCannotBeReused() throws Exception {
        loggedIn();
        String id=sessionId();
        var tomcat=(TomcatWebServer)serverContext.getWebServer();
        var context=(org.apache.catalina.Context)tomcat.getTomcat().getHost().findChild("");
        var session=context.getManager().findSession(id);
        assertThat(session).isNotNull();
        session.setMaxInactiveInterval(1);
        Thread.sleep(2200);
        assertThat(get("/api/security/me").statusCode()).isEqualTo(401);
    }

    @Test void deletedAndRecreatedCredentialCannotReviveOldSession() throws Exception {
        loggedIn();
        String originalHash=jdbc.queryForObject("SELECT password_hash FROM siip.user_credential WHERE user_id=?",String.class,user);
        jdbc.update("DELETE FROM siip.user_credential WHERE user_id=?",user);
        jdbc.update("INSERT INTO siip.user_credential(user_id,password_hash) VALUES(?,?)",user,originalHash);
        assertThat(get("/api/security/me").statusCode()).isEqualTo(401);
        assertThat(login(email,password,csrf()).statusCode()).isEqualTo(204);
    }
}
