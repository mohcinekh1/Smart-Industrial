package com.siip.platform.admin;

import java.util.*;
import org.springframework.dao.*;
import org.springframework.http.*;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;

@RestControllerAdvice(assignableTypes=AccountController.class)
public class AccountErrors {
    private ResponseEntity<?> error(int status,String code,String message){return ResponseEntity.status(status).cacheControl(CacheControl.noStore()).body(Map.of("code",code,"message",message,"correlationId",UUID.randomUUID().toString()));}
    @ExceptionHandler({IllegalArgumentException.class,MethodArgumentNotValidException.class,HttpMessageNotReadableException.class,MethodArgumentTypeMismatchException.class,MissingRequestHeaderException.class})
    ResponseEntity<?> invalid(Exception ignored){return error(400,"INVALID_ADMIN_REQUEST","Vérifiez les champs, les rôles, l’installation et la longueur du mot de passe.");}
    @ExceptionHandler(AccountService.NotFound.class) ResponseEntity<?> missing(){return error(404,"ADMIN_ACCOUNT_NOT_FOUND","Ce compte n’est pas disponible.");}
    @ExceptionHandler(AccountService.Conflict.class) ResponseEntity<?> conflict(AccountService.Conflict failure){return error(409,failure.code,"La demande ne peut pas être appliquée à cet état. Actualisez et vérifiez les droits ou la présence d’un administrateur.");}
    @ExceptionHandler(DataIntegrityViolationException.class) ResponseEntity<?> identity(){return error(409,"ADMIN_ACCOUNT_CONFLICT","L’identité ou la demande existe déjà. Aucun compte n’a été écrasé.");}
    @ExceptionHandler(DataAccessException.class) ResponseEntity<?> storage(){return error(503,"ADMIN_STORAGE_UNAVAILABLE","L’enregistrement ne peut pas être confirmé. Actualisez avant de réessayer.");}
}
