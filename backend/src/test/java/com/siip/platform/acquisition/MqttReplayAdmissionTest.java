package com.siip.platform.acquisition;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.*;
import static org.mockito.Mockito.*;

import java.nio.charset.StandardCharsets;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.SimpleTransactionStatus;
import org.springframework.transaction.support.TransactionTemplate;

class MqttReplayAdmissionTest {
    private final JdbcTemplate jdbc = mock(JdbcTemplate.class);
    private final PlatformTransactionManager manager = mock(PlatformTransactionManager.class);
    private final UUID installation = UUID.randomUUID(), sensor = UUID.randomUUID(), source = UUID.randomUUID();
    private final MqttReplayAdmission admission = new MqttReplayAdmission(jdbc, new TransactionTemplate(manager), installation, sensor, source);

    @Test void refusesNonFixtureDatabase() {
        when(jdbc.queryForObject("SELECT current_database()", String.class)).thenReturn("siip");
        assertThatThrownBy(admission::verifyFixture).isInstanceOf(IllegalStateException.class);
        verify(jdbc, never()).queryForObject(contains("SELECT EXISTS"), eq(Boolean.class), any(), any(), any());
    }

    @Test void refusesUnknownSourceMapping() {
        when(jdbc.queryForObject("SELECT current_database()", String.class)).thenReturn("siip_test_mqtt_123456789abc");
        when(jdbc.queryForObject(contains("SELECT EXISTS"), eq(Boolean.class), any(), any(), any())).thenReturn(false);
        assertThatThrownBy(admission::verifyFixture).isInstanceOf(IllegalStateException.class);
    }

    @Test void rejectsQosZeroAndCommitsAuditWithoutAdmittingMeasurement() {
        when(manager.getTransaction(any())).thenReturn(new SimpleTransactionStatus());
        when(jdbc.queryForObject("SELECT current_database()", String.class)).thenReturn("siip_test_mqtt_123456789abc");
        when(jdbc.queryForObject(contains("SELECT EXISTS"), eq(Boolean.class), any(), any(), any())).thenReturn(true);
        String result = admission.accept(admission.topic(), "{}".getBytes(StandardCharsets.UTF_8), 0, false);
        assertThat(result).isEqualTo("ENVELOPE_REJECTED");
        verify(jdbc).update(contains("MQTT_ENVELOPE_REJECTED"), any(), any(), any(), any(), any());
        verify(jdbc, never()).queryForObject(contains("siip.admit_message"), eq(String.class), any(), any(), any());
        verify(manager).commit(any());
    }
}
