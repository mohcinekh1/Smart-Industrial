package com.siip.platform.acquisition;

import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.Mockito.*;

import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.SimpleTransactionStatus;
import org.springframework.transaction.support.TransactionTemplate;

class ReplayQualityServiceTest {
    private final JdbcTemplate jdbc=mock(JdbcTemplate.class);
    private final PlatformTransactionManager manager=mock(PlatformTransactionManager.class);
    private final ReplayQualityService service=new ReplayQualityService(jdbc,new TransactionTemplate(manager),
        UUID.randomUUID(),UUID.randomUUID(),UUID.randomUUID());
    private final Instant start=Instant.parse("2024-01-01T00:00:00Z");

    @Test void rejectsInvalidAndUnboundedWindowsBeforeDatabaseAccess() {
        assertThatThrownBy(() -> service.evaluate(start,start)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> service.evaluate(start,start.plusSeconds(8*86400L))).isInstanceOf(IllegalArgumentException.class);
        verifyNoInteractions(jdbc,manager);
    }
    @Test void refusesMainDatabaseBeforeWritingEvents() {
        when(manager.getTransaction(any())).thenReturn(new SimpleTransactionStatus());
        when(jdbc.queryForObject("SELECT current_database()",String.class)).thenReturn("siip");
        assertThatThrownBy(() -> service.evaluate(start,start.plusSeconds(900))).isInstanceOf(IllegalStateException.class);
        verify(manager).rollback(any());
        verify(jdbc,never()).update(anyString(),any(Object[].class));
    }
}
