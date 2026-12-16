package com.siip.platform;

import static org.assertj.core.api.Assertions.*;

import com.siip.platform.security.BootstrapAdminService;
import java.nio.CharBuffer;
import java.util.UUID;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestInstance;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.test.context.TestPropertySource;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest
@Transactional
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@EnabledIfEnvironmentVariable(named="SIIP_INTEGRATION_DB",matches="true")
@TestPropertySource(properties="spring.main.web-application-type=none")
class BootstrapAdminIntegrationTest {
    @Autowired BootstrapAdminService bootstrap;
    @Autowired JdbcTemplate jdbc;
    @Autowired PasswordEncoder encoder;

    @BeforeAll void requireDedicatedDatabase() {
        assertThat(jdbc.queryForObject("SELECT current_database()",String.class)).startsWith("siip_test_backend_");
    }

    @Test void createsOnlyFirstAdminAndStoresHashAndAudit() {
        assertThat(jdbc.queryForObject("SELECT count(*) FROM siip.app_user",Integer.class)).isZero();
        char[] password="fixture-long-password".toCharArray();
        UUID id=bootstrap.createFirstAdmin(" Admin@Example.Invalid ","Fixture",password);
        String hash=jdbc.queryForObject("SELECT password_hash FROM siip.user_credential WHERE user_id=?",String.class,id);
        assertThat(hash).startsWith("{bcrypt}$2a$12$").doesNotContain("fixture-long-password");
        assertThat(encoder.matches(CharBuffer.wrap(password),hash)).isTrue();
        assertThat(jdbc.queryForObject("SELECT normalized_email FROM siip.app_user WHERE id=?",String.class,id)).isEqualTo("admin@example.invalid");
        assertThat(jdbc.queryForObject("SELECT count(*) FROM siip.user_role WHERE user_id=?",Integer.class,id)).isEqualTo(1);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM siip.audit_event WHERE action_code='INITIAL_ADMIN_CREATED'",Integer.class)).isEqualTo(1);
        assertThatThrownBy(() -> bootstrap.createFirstAdmin("other@example.invalid","Other","other-long-password".toCharArray()))
            .isInstanceOf(IllegalStateException.class);
    }

    @Test void rejectsWeakPasswordsAndInvalidEmailBeforeWriting() {
        assertThatThrownBy(() -> bootstrap.createFirstAdmin("person@example.invalid","Fixture","short".toCharArray()))
            .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> bootstrap.createFirstAdmin("invalid","Fixture","fixture-long-password".toCharArray()))
            .isInstanceOf(IllegalArgumentException.class);
        assertThat(jdbc.queryForObject("SELECT count(*) FROM siip.app_user",Integer.class)).isZero();
    }

    @Test void addsTheFirstAdminAlongsideExistingUsersWithoutPromotingOrChangingThem() {
        UUID existing=UUID.randomUUID();jdbc.update("insert into siip.app_user(id,normalized_email,display_name) values(?,'existing@example.invalid','Utilisateur existant')",existing);
        UUID created=bootstrap.createFirstAdmin("first@example.invalid","Premier administrateur","fixture-long-password".toCharArray());
        assertThat(created).isNotEqualTo(existing);assertThat(jdbc.queryForObject("select count(*) from siip.user_role where user_id=?",Integer.class,existing)).isZero();
        assertThat(jdbc.queryForObject("select display_name from siip.app_user where id=?",String.class,existing)).isEqualTo("Utilisateur existant");
        jdbc.update("update siip.user_role set revoked_at=now() where user_id=?",created);
        assertThatThrownBy(()->bootstrap.createFirstAdmin("second@example.invalid","Deuxième","fixture-long-password".toCharArray())).isInstanceOf(IllegalStateException.class);
    }
}
