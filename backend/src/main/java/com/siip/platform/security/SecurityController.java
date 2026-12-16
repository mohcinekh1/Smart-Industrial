package com.siip.platform.security;

import java.util.UUID;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.ResponseEntity;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.web.csrf.CsrfToken;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Narrow security checks only; business endpoints remain deferred to phase 03B. */
@RestController
@RequestMapping("/api/security")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class SecurityController {
    private final JdbcTemplate jdbc;
    private final InstallationAccessPolicy access;
    public SecurityController(JdbcTemplate jdbc,InstallationAccessPolicy access) { this.jdbc=jdbc; this.access=access; }
    public record CsrfView(String headerName,String token) {}
    public record SessionView(UUID userId) {}

    @GetMapping("/csrf") CsrfView csrf(CsrfToken token) { return new CsrfView(token.getHeaderName(),token.getToken()); }
    @GetMapping("/me") SessionView me(@AuthenticationPrincipal SessionUser user) { return new SessionView(user.userId()); }

    @GetMapping("/admin-check") ResponseEntity<Void> admin(@AuthenticationPrincipal SessionUser user) {
        Boolean allowed=jdbc.queryForObject("""
            SELECT EXISTS(SELECT 1 FROM siip.user_role g JOIN siip.app_role r ON r.id=g.role_id
            JOIN siip.app_user u ON u.id=g.user_id WHERE u.id=? AND u.status='ACTIVE'
            AND r.code='PLATFORM_ADMIN' AND r.scope='PLATFORM' AND g.granted_at<=now() AND g.revoked_at IS NULL)
            """,Boolean.class,user.userId());
        return Boolean.TRUE.equals(allowed) ? ResponseEntity.noContent().build() : ResponseEntity.status(403).build();
    }

    @GetMapping("/installations/{installationId}/access") ResponseEntity<Void> installation(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID installationId) {
        return access.canRead(user.userId(),installationId) ? ResponseEntity.noContent().build() : ResponseEntity.status(403).build();
    }
}
