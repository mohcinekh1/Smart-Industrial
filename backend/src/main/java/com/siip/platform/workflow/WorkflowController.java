package com.siip.platform.workflow;

import com.siip.platform.security.SessionUser;

import jakarta.validation.Valid;

import jakarta.validation.constraints.*;

import java.time.Instant;
import java.util.UUID;

import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/installations/{site}")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class WorkflowController {
    private final WorkflowService service;

    public WorkflowController(WorkflowService service){this.service=service;}

    public record NewAlert(@NotNull UUID analysisId,@NotBlank @Size(min=10,max=2000) String comment){}

    public record Action(@NotBlank String action,@NotNull @Min(0) Integer expectedVersion,@NotBlank @Size(min=10,max=3000) String comment){}

    public record NewIntervention(@NotNull UUID alertId,@NotBlank @Size(min=5,max=160) String title,@NotBlank @Size(min=10,max=3000) String description,@NotNull UUID assigneeId,@NotNull Instant scheduledAt){}

    private static <T> ResponseEntity<T> response(T value){return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(value);}

    @GetMapping("/workflow/access") public ResponseEntity<?> access(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site){return response(service.permissions(user.userId(),site));}

    @GetMapping("/alerts") public ResponseEntity<?> alerts(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@RequestParam(required=false) String status,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size){return response(service.alerts(user.userId(),site,status,page,size));}

    @GetMapping("/alerts/{id}") public ResponseEntity<?> alert(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID id){return response(service.alertDetail(user.userId(),site,id));}

    @PostMapping("/alerts") public ResponseEntity<?> createAlert(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@Valid @RequestBody NewAlert body){return response(service.createAlert(user.userId(),site,body.analysisId(),body.comment()));}

    @PostMapping("/alerts/{id}/actions") public ResponseEntity<?> alertAction(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID id,@Valid @RequestBody Action body){return response(service.alertAction(user.userId(),site,id,body.action(),body.expectedVersion(),body.comment()));}

    @GetMapping("/maintenance") public ResponseEntity<?> interventions(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@RequestParam(required=false) String status,@RequestParam(required=false) UUID alertId,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size){return response(service.interventions(user.userId(),site,status,alertId,page,size));}

    @GetMapping("/maintenance/assignees") public ResponseEntity<?> assignees(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site){return response(service.assignees(user.userId(),site));}

    @GetMapping("/maintenance/{id}") public ResponseEntity<?> intervention(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID id){return response(service.interventionDetail(user.userId(),site,id));}

    @PostMapping("/maintenance") public ResponseEntity<?> createIntervention(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@RequestHeader("Idempotency-Key") UUID key,@Valid @RequestBody NewIntervention body){return response(service.createIntervention(user.userId(),site,key,body.alertId(),body.title(),body.description(),body.assigneeId(),body.scheduledAt()));}

    @PostMapping("/maintenance/{id}/actions") public ResponseEntity<?> interventionAction(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID id,@Valid @RequestBody Action body){return response(service.interventionAction(user.userId(),site,id,body.action(),body.expectedVersion(),body.comment()));}
}
