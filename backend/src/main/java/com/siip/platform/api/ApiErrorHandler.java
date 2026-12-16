package com.siip.platform.api;

import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.MissingServletRequestParameterException;
import org.springframework.web.bind.annotation.ExceptionHandler;
import org.springframework.web.bind.annotation.RestControllerAdvice;
import org.springframework.web.method.annotation.MethodArgumentTypeMismatchException;
import jakarta.servlet.http.HttpServletRequest;

@RestControllerAdvice(basePackages="com.siip.platform.api")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class ApiErrorHandler {
    public record ErrorDto(String code,String message) {}

    @ExceptionHandler({IllegalArgumentException.class,MissingServletRequestParameterException.class,MethodArgumentTypeMismatchException.class})
    ResponseEntity<?> badRequest(Exception error,HttpServletRequest request) {
        String accept=request.getHeader("Accept");
        if (accept!=null && accept.contains("text/event-stream")) return ResponseEntity.badRequest().build();
        return ResponseEntity.status(HttpStatus.BAD_REQUEST).body(new ErrorDto("INVALID_REQUEST","Paramètres ou contexte invalides."));
    }
    @ExceptionHandler(MonitorEventStream.CapacityException.class)
    ResponseEntity<Void> capacity() {
        return ResponseEntity.status(HttpStatus.TOO_MANY_REQUESTS).build();
    }
}
