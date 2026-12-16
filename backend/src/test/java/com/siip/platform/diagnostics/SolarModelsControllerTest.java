package com.siip.platform.diagnostics;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;
import com.siip.platform.security.SessionUser;
import java.time.Instant;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.security.access.AccessDeniedException;
import tools.jackson.databind.json.JsonMapper;

class SolarModelsControllerTest {
    final UUID site=UUID.randomUUID(),source=UUID.randomUUID(),user=UUID.randomUUID();
    final SessionUser session=new SessionUser(user,"fixture-hash",1,UUID.randomUUID());
    final PvDiagnosticsService access=mock(PvDiagnosticsService.class);
    final PvDiagnosticsRepository repository=mock(PvDiagnosticsRepository.class);
    final SolarModelClient client=mock(SolarModelClient.class);
    final AnalysisHistoryService history=mock(AnalysisHistoryService.class);
    final SolarModelsController controller=new SolarModelsController(access,repository,client,history);
    final JsonMapper mapper=JsonMapper.builder().build();
    @org.junit.jupiter.api.BeforeEach void historyPassThrough(){
        when(history.execute(any(),any(),any(),any(),any(),any())).thenAnswer(call->((java.util.function.Supplier<AnalysisHistoryService.Outcome>)call.getArgument(5)).get().result());
        when(history.request(anyString(),any())).thenReturn(mapper.createObjectNode());when(history.request(anyString())).thenReturn(mapper.createObjectNode());
        when(history.json(any())).thenAnswer(call->mapper.valueToTree(call.getArgument(0)));
    }
    @Test void unauthorizedRequestsNeverReachTheAiService(){
        doThrow(new AccessDeniedException("fixture")).when(access).requireAccess(user,site);
        assertThatThrownBy(()->controller.evidence(session,site)).isInstanceOf(AccessDeniedException.class);
        assertThatThrownBy(()->controller.classify(session,site,new SolarModelsController.MinuteRequest("2022-04-19T12:00:00+04:00"),null)).isInstanceOf(AccessDeniedException.class);
        verifyNoInteractions(client,repository);
    }
    @Test void forecastsRequireTheQualifiedDatabaseSource(){
        when(repository.source(site)).thenReturn(null);
        assertThatThrownBy(()->controller.forecast(session,site,new PvDiagnosticsController.AnalyzeRequest(source,Instant.parse("2024-09-01T15:45:00Z")),null)).isInstanceOf(IllegalArgumentException.class);
        verifyNoInteractions(client);
    }
    void window(){
        when(repository.source(site)).thenReturn(new PvDiagnosticsRepository.Source(source,"fixture"));
        when(repository.window(eq(site),eq(source),any())).thenReturn(new PvDiagnosticsRepository.Window(List.of(Map.of("ac_power_kw","263.68")),null));
    }
    String forecast(){return """
        {"model_id":"pvdaq2107-forecast-v1","status":"FORECASTED","target_start_utc":"2024-09-01T16:00:00Z",
        "target_end_utc":"2024-09-01T16:15:00Z","forecast_kw":300,"persistence_kw":263.68,
        "empirical_lower_kw":270,"empirical_upper_kw":330}
        """;}
    @Test void validForecastKeepsTheHorizonAndRevocationCheck(){
        window();var result=mapper.readTree(forecast());
        when(client.call(eq("/v1/pv/forecast/predict"),any())).thenReturn(result);when(client.verifiedHash(any(),any())).thenReturn(true);
        assertThat(controller.forecast(session,site,new PvDiagnosticsController.AnalyzeRequest(source,Instant.parse("2024-09-01T15:45:00Z")),null).getBody()).isEqualTo(result);
        verify(access,times(2)).requireAccess(user,site);
    }
    @Test void wrongHorizonOrContradictoryPersistenceIsRefused(){
        window();when(client.verifiedHash(any(),any())).thenReturn(true);
        for(String json:new String[]{forecast().replace("16:15:00","16:30:00"),forecast().replace("263.68","999"),forecast().replace("\"forecast_kw\":300","\"forecast_kw\":-1")}){
            when(client.call(any(),any())).thenReturn(mapper.readTree(json));
            assertThatThrownBy(()->controller.forecast(session,site,new PvDiagnosticsController.AnalyzeRequest(source,Instant.parse("2024-09-01T15:45:00Z")),null)).isInstanceOf(PvInferenceClient.InvalidResponse.class);
        }
    }
    @Test void missingMeasurementsReturnAbstentionWithoutCallingAnEstimator(){
        window();when(repository.window(eq(site),eq(source),any())).thenReturn(new PvDiagnosticsRepository.Window(List.of(),"MISSING_WINDOW"));
        var result=controller.forecast(session,site,new PvDiagnosticsController.AnalyzeRequest(source,Instant.parse("2024-09-01T15:45:00Z")),null).getBody();
        assertThat(result.path("status").asString()).isEqualTo("ABSTAINED");verifyNoInteractions(client);
    }
    @Test void classificationCannotBeReturnedForAnotherMinute(){
        when(client.verifiedHash(any(),any())).thenReturn(true);
        when(client.call(any(),any())).thenReturn(mapper.readTree("""
            {"model_id":"model2_pv_reunion_v1","minute":"2022-04-19T12:01:00+04:00","scope":"PV_REUNION_INVERTER_1_EXPERIMENT_ONLY"}
            """));
        assertThatThrownBy(()->controller.classify(session,site,new SolarModelsController.MinuteRequest("2022-04-19T12:00:00+04:00"),null)).isInstanceOf(PvInferenceClient.InvalidResponse.class);
    }
}
