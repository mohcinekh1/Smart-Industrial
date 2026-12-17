package com.siip.platform.security;

import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Shared server-side policy for the local installation read roles. */
@Service
@Transactional(readOnly = true)
public class InstallationAccessPolicy {
    private final JdbcTemplate jdbc;
    public InstallationAccessPolicy(JdbcTemplate jdbc) { this.jdbc=jdbc; }

    public boolean canRead(UUID userId,UUID installationId) {
        return allowed(userId,installationId,null);
    }
    public boolean canManage(UUID userId,UUID installationId) {
        return allowed(userId,installationId,"MAINTENANCE_MANAGER");
    }
    private boolean allowed(UUID userId,UUID installationId,String requiredRole) {
        if (userId==null || installationId==null) return false;
        Boolean allowed=jdbc.queryForObject("""
            SELECT EXISTS(SELECT 1 FROM siip.installation_access a
             JOIN siip.app_role r ON r.id=a.role_id JOIN siip.app_user u ON u.id=a.user_id
             JOIN siip.installation i ON i.id=a.installation_id JOIN siip.industrial_domain d ON d.id=i.domain_id
             WHERE u.id=? AND u.status='ACTIVE' AND i.id=? AND i.active AND d.active AND d.code='SOLAR_PV'
               AND r.scope='INSTALLATION' AND r.code IN ('OPERATOR','MAINTENANCE_MANAGER')
               AND (CAST(? AS text) IS NULL OR r.code=?)
               AND a.granted_at<=now() AND a.revoked_at IS NULL)
            """,Boolean.class,userId,installationId,requiredRole,requiredRole);
        return Boolean.TRUE.equals(allowed);
    }
}
