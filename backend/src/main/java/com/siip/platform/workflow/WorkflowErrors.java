package com.siip.platform.workflow;

import java.util.*;
import org.springframework.dao.*;
import org.springframework.http.*;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.web.bind.MissingRequestHeaderException;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestControllerAdvice(assignableTypes=WorkflowController.class)
public class WorkflowErrors {
    private ResponseEntity<?> error(int status,String code,String message){return ResponseEntity.status(status).cacheControl(CacheControl.noStore()).body(Map.of("code",code,"message",message,"correlationId",UUID.randomUUID().toString()));}
    @ExceptionHandler({IllegalArgumentException.class,MethodArgumentNotValidException.class,HttpMessageNotReadableException.class,MethodArgumentTypeMismatchException.class,MissingRequestHeaderException.class})
    ResponseEntity<?> invalid(Exception ignored){return error(400,"INVALID_WORKFLOW_REQUEST","Vérifiez les champs, les dates et les limites de la demande.");}
    @ExceptionHandler(WorkflowService.NotFound.class) ResponseEntity<?> missing(){return error(404,"WORKFLOW_NOT_FOUND","Cet élément n’est pas disponible dans cette installation.");}
    @ExceptionHandler({WorkflowService.Conflict.class,DataIntegrityViolationException.class}) ResponseEntity<?> conflict(){return error(409,"WORKFLOW_CONFLICT","L’état a changé ou une intervention active existe déjà. Actualisez la fiche avant de poursuivre.");}
    @ExceptionHandler(WorkflowService.NotAlertable.class) ResponseEntity<?> notAlertable(){return error(422,"ANALYSIS_NOT_ALERTABLE","Seule une sous-performance PVDAQ signalée par le modèle 1 peut ouvrir une alerte de site.");}
    @ExceptionHandler(DataAccessException.class) ResponseEntity<?> storage(){return error(503,"WORKFLOW_STORAGE_UNAVAILABLE","Le stockage est indisponible. L’enregistrement ne peut pas être confirmé ; relisez la fiche avant de réessayer.");}
}
