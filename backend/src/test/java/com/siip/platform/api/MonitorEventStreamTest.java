package com.siip.platform.api;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.Mockito.mock;

import java.time.Instant;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;

class MonitorEventStreamTest {
    @Test void heartbeatDoesNotChangeEventIdentityButAChangedValueDoes() throws Exception {
        var service=new MonitorEventStream(mock(InstallationReadService.class),mock(JdbcTemplate.class));
        try {
            UUID site=UUID.randomUUID(),equipment=UUID.randomUUID(),sensor=UUID.randomUUID(),source=UUID.randomUUID(),correlation=UUID.randomUUID();
            var point=new InstallationReadService.MonitorObservationDto(Instant.parse("2024-01-01T00:00:00Z"),null,
                Instant.parse("2026-01-01T00:00:00Z"),0.0,null,null,"VALID",null);
            var first=new InstallationReadService.MonitorSnapshotDto(site,equipment,sensor,source,Instant.parse("2026-01-01T00:00:01Z"),
                "PUBLIC_DATASET","DATASET_REPLAY","kW",900,true,true,point);
            var next=new InstallationReadService.MonitorSnapshotDto(site,equipment,sensor,source,Instant.parse("2026-01-01T00:00:03Z"),
                "PUBLIC_DATASET","DATASET_REPLAY","kW",900,true,true,point);
            var changed=new InstallationReadService.MonitorSnapshotDto(site,equipment,sensor,source,Instant.parse("2026-01-01T00:00:04Z"),
                "PUBLIC_DATASET","DATASET_REPLAY","kW",900,false,true,point);
            assertThat(service.event(first,correlation).eventId()).isEqualTo(service.event(next,correlation).eventId())
                .isNotEqualTo(service.event(changed,correlation).eventId());
            assertThat(service.event(first,correlation).entityVersion()).isEqualTo("2024-01-01T00:00:00Z");
            assertThat(service.event(first,correlation).qualityStatus()).isEqualTo("VALID");
        } finally { service.shutdown(); }
    }
}
