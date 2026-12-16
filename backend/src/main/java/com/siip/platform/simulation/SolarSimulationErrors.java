package com.siip.platform.simulation;

import java.util.Map;
import java.util.UUID;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.http.*;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.web.bind.MethodArgumentNotValidException;
import org.springframework.http.converter.HttpMessageNotReadableException;
import org.springframework.web.bind.annotation.*;

@RestControllerAdvice(assignableTypes=SolarSimulationController.class)
@Order(Ordered.HIGHEST_PRECEDENCE)
public class SolarSimulationErrors {
    private ResponseEntity<?> reply(int status,String code,String message){return ResponseEntity.status(status).cacheControl(CacheControl.noStore()).body(Map.of("code",code,"message",message,"correlationId",UUID.randomUUID().toString()));}
    @ExceptionHandler(AccessDeniedException.class) ResponseEntity<?> forbidden(){return reply(403,"SIMULATION_ACCESS_DENIED","Acces refuse a cette installation.");}
    @ExceptionHandler({MethodArgumentNotValidException.class,HttpMessageNotReadableException.class,IllegalArgumentException.class,SolarSimulationClient.InvalidInput.class})
    ResponseEntity<?> invalid(){return reply(400,"INVALID_SIMULATION_INPUT","Verifier les conditions, le profil et l’acceptation du mode experimental.");}
    @ExceptionHandler(SolarSimulationClient.ProfileChanged.class) ResponseEntity<?> changed(){return reply(409,"SIMULATION_PROFILE_CHANGED","Le profil a change. Rechargez les parametres avant un nouveau calcul.");}
    @ExceptionHandler({SolarSimulationClient.Unavailable.class,SolarSimulationClient.InvalidResponse.class})
    ResponseEntity<?> unavailable(){return reply(503,"SIMULATION_UNAVAILABLE","Le calcul est indisponible ou occupe. Aucun resultat estime ne remplace la reponse du moteur.");}
}
