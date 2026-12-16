package com.siip.platform.admin;

import com.siip.platform.security.SessionUser;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.util.UUID;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/admin")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class AccountController {
    private final AccountService service;
    public AccountController(AccountService service){this.service=service;}
    public record NewAccount(@NotBlank @Size(max=254) String email,@NotBlank @Size(max=120) String displayName,@NotBlank @Size(min=12,max=72) String password,@NotBlank String initialRole,UUID installationId,@NotBlank @Size(min=10,max=2000) String comment){@Override public String toString(){return "NewAccount[redacted]";}}
    public record Profile(@NotNull @Min(0) Integer expectedVersion,@NotBlank @Size(max=120) String displayName,@NotBlank @Size(min=10,max=2000) String comment){}
    public record Status(@NotNull @Min(0) Integer expectedVersion,@NotBlank String status,@NotBlank @Size(min=10,max=2000) String comment){}
    public record Role(@NotNull @Min(0) Integer expectedVersion,@NotBlank String roleCode,UUID installationId,@NotNull Boolean granted,@NotBlank @Size(min=10,max=2000) String comment){}
    public record Sessions(@NotNull @Min(0) Integer expectedVersion,@NotBlank @Size(min=10,max=2000) String comment){}
    public record Password(@NotNull @Min(0) Integer expectedVersion,@NotBlank @Size(min=12,max=72) String password,@NotBlank @Size(min=10,max=2000) String comment){@Override public String toString(){return "Password[redacted]";}}
    private static <T> ResponseEntity<T> reply(T value){return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(value);}
    @GetMapping("/context") public ResponseEntity<?> context(@AuthenticationPrincipal SessionUser user){return reply(service.context(user.userId()));}
    @GetMapping("/users") public ResponseEntity<?> users(@AuthenticationPrincipal SessionUser user,@RequestParam(required=false) String q,@RequestParam(required=false) String status,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="20") int size){return reply(service.list(user.userId(),q,status,page,size));}
    @GetMapping("/users/{id}") public ResponseEntity<?> detail(@AuthenticationPrincipal SessionUser user,@PathVariable UUID id){return reply(service.detail(user.userId(),id));}
    @GetMapping("/installations") public ResponseEntity<?> installations(@AuthenticationPrincipal SessionUser user,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="100") int size){return reply(service.installations(user.userId(),page,size));}
    @PostMapping("/users") public ResponseEntity<?> create(@AuthenticationPrincipal SessionUser user,@RequestHeader("Idempotency-Key") UUID key,@Valid @RequestBody NewAccount body){return reply(service.create(user.userId(),key,body.email(),body.displayName(),body.password(),body.initialRole(),body.installationId(),body.comment()));}
    @PostMapping("/users/{id}/profile") public ResponseEntity<?> profile(@AuthenticationPrincipal SessionUser user,@PathVariable UUID id,@Valid @RequestBody Profile body){return reply(service.profile(user.userId(),id,body.expectedVersion(),body.displayName(),body.comment()));}
    @PostMapping("/users/{id}/status") public ResponseEntity<?> status(@AuthenticationPrincipal SessionUser user,@PathVariable UUID id,@Valid @RequestBody Status body){return reply(service.status(user.userId(),id,body.expectedVersion(),body.status(),body.comment()));}
    @PostMapping("/users/{id}/roles") public ResponseEntity<?> role(@AuthenticationPrincipal SessionUser user,@PathVariable UUID id,@Valid @RequestBody Role body){return reply(service.role(user.userId(),id,body.expectedVersion(),body.roleCode(),body.installationId(),body.granted(),body.comment()));}
    @PostMapping("/users/{id}/sessions") public ResponseEntity<?> sessions(@AuthenticationPrincipal SessionUser user,@PathVariable UUID id,@Valid @RequestBody Sessions body){return reply(service.sessions(user.userId(),id,body.expectedVersion(),body.comment()));}
    @PostMapping("/users/{id}/password") public ResponseEntity<?> password(@AuthenticationPrincipal SessionUser user,@PathVariable UUID id,@Valid @RequestBody Password body){return reply(service.resetPassword(user.userId(),id,body.expectedVersion(),body.password(),body.comment()));}
}
