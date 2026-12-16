package com.siip.platform.diagnostics;

import java.util.Map;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestControllerAdvice(assignableTypes={PvDiagnosticsController.class,SolarModelsController.class,AnalysisHistoryController.class})
public class PvDiagnosticsErrors {
    private ResponseEntity<?> error(int status,String code,String message) {
        return ResponseEntity.status(status).cacheControl(org.springframework.http.CacheControl.noStore()).body(Map.of("code",code,"message",message,"correlationId",UUID.randomUUID().toString()));
    }
    @ExceptionHandler({IllegalArgumentException.class,MethodArgumentNotValidException.class,HttpMessageNotReadableException.class,MethodArgumentTypeMismatchException.class})
    ResponseEntity<?> invalid(Exception ignored) { return error(400,"INVALID_ANALYSIS_REQUEST","Installation, source ou fenêtre d’analyse invalide."); }
    @ExceptionHandler(PvInferenceClient.Unavailable.class)
    ResponseEntity<?> unavailable() { return error(503,"AI_UNAVAILABLE","Le service IA est indisponible ou occupé. Réessayez dans un instant."); }
    @ExceptionHandler(PvInferenceClient.InvalidResponse.class)
    ResponseEntity<?> incompatible() { return error(502,"AI_INVALID_RESPONSE","Le résultat IA ne correspond pas au contrat attendu."); }
    @ExceptionHandler(AnalysisHistoryService.NotFound.class)
    ResponseEntity<?> missing(){return error(404,"ANALYSIS_NOT_FOUND","Cette analyse n’est pas disponible dans cette installation.");}
    @ExceptionHandler(AnalysisHistoryService.Conflict.class)
    ResponseEntity<?> conflict(){return error(409,"ANALYSIS_REQUEST_CONFLICT","Cette clé d’exécution correspond à une autre demande.");}
    @ExceptionHandler(AnalysisHistoryService.ExecutionFailure.class)
    ResponseEntity<?> recordedFailure(AnalysisHistoryService.ExecutionFailure failure){
        return ResponseEntity.status(failure.http).cacheControl(org.springframework.http.CacheControl.noStore()).body(Map.of("code",failure.code,"message","L’analyse n’a pas abouti. L’échec est conservé dans l’historique.",
            "analysisId",failure.entry.id(),"recordedAt",failure.entry.recordedAt().toString(),"correlationId",failure.entry.id()));
    }
    @ExceptionHandler(org.springframework.dao.DataAccessException.class)
    ResponseEntity<?> storage(){return error(503,"ANALYSIS_STORAGE_UNAVAILABLE","L’historique est indisponible. L’enregistrement de l’analyse ne peut pas être confirmé.");}
}
