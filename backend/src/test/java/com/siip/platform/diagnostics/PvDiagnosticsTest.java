package com.siip.platform.diagnostics;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;
import com.siip.platform.security.InstallationAccessPolicy;
import java.time.Instant;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.AccessDeniedException;
import tools.jackson.databind.json.JsonMapper;

/** Synthetic storage fixtures verify software contracts, not incident detection. */
class PvDiagnosticsTest {
    final JsonMapper mapper=JsonMapper.builder().build();
    final Instant first=Instant.parse("2024-09-01T15:00:00Z"),last=first.plusSeconds(2700);
    List<PvDiagnosticsRepository.Point> points() {
        var result=new ArrayList<PvDiagnosticsRepository.Point>();
        for (int i=0;i<4;i++) {
            Instant at=first.plusSeconds(900L*i);
            var row=new LinkedHashMap<String,String>();
            row.put("dataset_id","pvdaq-2107-meter-2024-v1"); row.put("system_id","2107");
            row.put("interval_start_utc",at.toString());row.put("interval_start_local",at.atOffset(java.time.ZoneOffset.ofHours(-7)).toString());
            row.put("ac_power_kw","120");row.put("poa_irradiance_w_m2","600");row.put("ambient_temperature_c","20");
            row.put("poa_samples","3");row.put("missing_fields","");row.put("measurement_complete","1");
            for (var entry:PvDiagnosticsRepository.UNITS.entrySet())
                result.add(new PvDiagnosticsRepository.Point(at,at.plusSeconds(900),entry.getKey(),Double.parseDouble(row.get(entry.getKey())),
                    "VALID",entry.getValue(),entry.getValue(),true,mapper.writeValueAsString(row)));
        }
        return result;
    }
    @Test void originalPreparedRowsArePreservedRatherThanRecreated() {
        var repository=new PvDiagnosticsRepository(mock(JdbcTemplate.class));
        var result=repository.assemble(points(),last);
        assertThat(result.abstentionReason()).isNull();assertThat(result.observations()).hasSize(4);
        assertThat(result.observations().getFirst()).containsEntry("poa_samples","3").containsEntry("ac_power_kw","120");
    }
    @Test void absentPointCausesAbstention() {
        var rows=points();rows.removeFirst();
        assertThat(new PvDiagnosticsRepository(mock(JdbcTemplate.class)).assemble(rows,last).abstentionReason()).isEqualTo("MISSING_WINDOW");
    }
    @Test void contradictoryDatabaseValueIsNotSentToTheModel() {
        var rows=points();var p=rows.getFirst();
        rows.set(0,new PvDiagnosticsRepository.Point(p.at(),p.end(),p.signal(),9999.,p.quality(),p.unit(),p.canonicalUnit(),p.active(),p.prepared()));
        assertThat(new PvDiagnosticsRepository(mock(JdbcTemplate.class)).assemble(rows,last).abstentionReason()).isEqualTo("PROVENANCE_MISMATCH");
    }
    @Test void inactiveSensorsAndWrongUnitsAreRejected() {
        var repository=new PvDiagnosticsRepository(mock(JdbcTemplate.class));
        var rows=points();var p=rows.getFirst();
        rows.set(0,new PvDiagnosticsRepository.Point(p.at(),p.end(),p.signal(),p.value(),p.quality(),p.unit(),p.canonicalUnit(),false,p.prepared()));
        assertThat(repository.assemble(rows,last).abstentionReason()).isEqualTo("INACTIVE_SENSOR");
        rows=points();p=rows.getFirst();
        rows.set(0,new PvDiagnosticsRepository.Point(p.at(),p.end(),p.signal(),p.value(),p.quality(),"incorrect-unit",p.canonicalUnit(),true,p.prepared()));
        assertThat(repository.assemble(rows,last).abstentionReason()).isEqualTo("INCOMPATIBLE_MEASUREMENT_CONTEXT");
    }
    @Test void unauthorizedRequestsDoNotReadOrCallInference() {
        var access=mock(InstallationAccessPolicy.class);var repository=mock(PvDiagnosticsRepository.class);var client=mock(PvInferenceClient.class);
        var service=new PvDiagnosticsService(access,repository,client);var user=UUID.randomUUID();var site=UUID.randomUUID();
        assertThatThrownBy(()->service.analyze(user,site,UUID.randomUUID(),last)).isInstanceOf(AccessDeniedException.class);
        verifyNoInteractions(repository,client);
    }
    @Test void revocationDuringInferencePreventsReturningAResult() {
        var access=mock(InstallationAccessPolicy.class);var repository=mock(PvDiagnosticsRepository.class);var client=mock(PvInferenceClient.class);
        var user=UUID.randomUUID();var site=UUID.randomUUID();var source=UUID.randomUUID();
        when(access.canRead(user,site)).thenReturn(true,false);
        when(repository.source(site)).thenReturn(new PvDiagnosticsRepository.Source(source,"pvdaq-2107-meter-2024-v1"));
        var window=new PvDiagnosticsRepository.Window(List.of(),null);when(repository.window(site,source,last)).thenReturn(window);
        when(client.analyze(window)).thenReturn(mapper.readTree("{}"));
        assertThatThrownBy(()->new PvDiagnosticsService(access,repository,client).analyze(user,site,source,last)).isInstanceOf(AccessDeniedException.class);
        verify(client).analyze(window);
    }
    @Test void unsupportedDatesAndSourcesAreRefused() {
        var access=mock(InstallationAccessPolicy.class);var repository=mock(PvDiagnosticsRepository.class);var client=mock(PvInferenceClient.class);
        var user=UUID.randomUUID();var site=UUID.randomUUID();when(access.canRead(user,site)).thenReturn(true);
        var service=new PvDiagnosticsService(access,repository,client);
        assertThatThrownBy(()->service.analyze(user,site,UUID.randomUUID(),Instant.parse("2024-10-21T16:00:00Z"))).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(()->service.analyze(user,site,UUID.randomUUID(),last)).isInstanceOf(IllegalArgumentException.class);
        verifyNoInteractions(client);
    }
}
