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

class ReplayDeliveryWatchTest {
    private final JdbcTemplate jdbc=mock(JdbcTemplate.class);
    private final PlatformTransactionManager manager=mock(PlatformTransactionManager.class);
    private final TransactionTemplate tx=new TransactionTemplate(manager);
    private final UUID site=UUID.randomUUID(), sensor=UUID.randomUUID(), source=UUID.randomUUID();
    private final Instant since=Instant.parse("2024-01-01T00:00:00Z");

    @Test void refusesAZeroOrExcessiveDelay() {
        assertThatThrownBy(() -> new ReplayDeliveryWatch(jdbc,tx,site,sensor,source,since,0))
            .isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> new ReplayDeliveryWatch(jdbc,tx,site,sensor,source,since,604801))
            .isInstanceOf(IllegalArgumentException.class);
        verifyNoInteractions(jdbc,manager);
    }
    @Test void refusesMainDatabase() {
        when(manager.getTransaction(any())).thenReturn(new SimpleTransactionStatus());
        when(jdbc.queryForObject("SELECT current_database()",String.class)).thenReturn("siip");
        var watch=new ReplayDeliveryWatch(jdbc,tx,site,sensor,source,since,900);
        assertThatThrownBy(watch::check).isInstanceOf(IllegalStateException.class);
        verify(manager).rollback(any());
        verify(jdbc,never()).update(anyString(),any(Object[].class));
    }
}
