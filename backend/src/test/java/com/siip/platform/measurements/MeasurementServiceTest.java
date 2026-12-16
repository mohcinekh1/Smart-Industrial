package com.siip.platform.measurements;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;

class MeasurementServiceTest {
    @Test void rejectsBadBoundsBeforeCallingRepository() {
        var repository=mock(MeasurementRepository.class);
        var service=new MeasurementService(repository);
        var id=UUID.randomUUID();
        var at=Instant.parse("2024-01-01T00:00:00Z");
        assertThatThrownBy(() -> service.read(id,id,id,at,at,null,10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> service.read(id,id,id,at,at.plusSeconds(1),null,0)).isInstanceOf(IllegalArgumentException.class);
        verifyNoInteractions(repository);
    }
    @Test void rejectsUnknownContextInsteadOfReturningAnotherSitesData() {
        var repository=mock(MeasurementRepository.class);
        var service=new MeasurementService(repository);
        var id=UUID.randomUUID();
        var at=Instant.parse("2024-01-01T00:00:00Z");
        when(repository.contextExists(id,id,id)).thenReturn(false);
        assertThatThrownBy(() -> service.read(id,id,id,at,at.plusSeconds(60),null,10)).isInstanceOf(IllegalArgumentException.class);
        verify(repository,never()).find(any(),any(),any(),any(),any(),any(),anyInt());
    }
}
