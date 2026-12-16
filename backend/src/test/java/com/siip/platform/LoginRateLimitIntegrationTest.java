package com.siip.platform;

import static org.assertj.core.api.Assertions.*;
import java.net.CookieManager;
import java.net.CookiePolicy;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.util.regex.Pattern;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestInstance;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;

@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,
    properties={"spring.main.web-application-type=servlet","server.servlet.session.cookie.secure=false",
                "siip.security.login-limit=3","siip.security.login-window-seconds=30"})
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@EnabledIfEnvironmentVariable(named="SIIP_INTEGRATION_DB",matches="true")
class LoginRateLimitIntegrationTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;
    @BeforeAll void requireDedicatedDatabase() {
        assertThat(jdbc.queryForObject("SELECT current_database()",String.class)).startsWith("siip_test_backend_");
    }

    @Test void throttlesRepeatedLogins() throws Exception {
        var client=HttpClient.newBuilder().cookieHandler(new CookieManager(null,CookiePolicy.ACCEPT_ALL)).build();
        URI csrfUri=URI.create("http://127.0.0.1:"+port+"/api/security/csrf");
        URI loginUri=URI.create("http://127.0.0.1:"+port+"/api/security/login");
        var csrf=client.send(HttpRequest.newBuilder(csrfUri).GET().build(),HttpResponse.BodyHandlers.ofString());
        assertThat(csrf.statusCode()).isEqualTo(200);
        var match=Pattern.compile("\\\"token\\\"\\s*:\\s*\\\"([^\\\"]+)\\\"").matcher(csrf.body());
        assertThat(match.find()).isTrue();
        var request=HttpRequest.newBuilder(loginUri).header("Content-Type","application/x-www-form-urlencoded")
            .header("X-CSRF-TOKEN",match.group(1))
            .POST(HttpRequest.BodyPublishers.ofString("username=unknown%40example.invalid&password=wrong")).build();
        for (int i=0;i<3;i++) assertThat(client.send(request,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(401);
        var limited=client.send(request,HttpResponse.BodyHandlers.ofString());
        assertThat(limited.statusCode()).isEqualTo(429);
        assertThat(limited.headers().firstValue("Retry-After")).hasValue("30");
    }
}
