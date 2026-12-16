package com.siip.platform.identity;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Objects;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Read-only reference data; these methods do not authenticate or authorize a caller. */
@Service
@Transactional(readOnly = true)
public class IdentityService {
    private final JdbcTemplate jdbc;

    public IdentityService(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    public record UserView(UUID id, String normalizedEmail, String displayName, String status) {}
    public record RoleGrant(UUID roleId, String code, String name, String scope, UUID installationId,
                            Instant grantedAt, Instant revokedAt, UUID grantedBy) {}

    public UserView user(UUID userId) {
        Objects.requireNonNull(userId, "userId");
        var rows = jdbc.query("SELECT id,normalized_email,display_name,status FROM siip.app_user WHERE id=?",
            (rs,n) -> new UserView(rs.getObject("id",UUID.class),rs.getString("normalized_email"),
                                   rs.getString("display_name"),rs.getString("status")), userId);
        if (rows.isEmpty()) throw new IllegalArgumentException("Utilisateur inconnu");
        return rows.getFirst();
    }

    public List<RoleGrant> platformRoles(UUID userId, int page, int size) {
        checkPage(page,size);
        user(userId);
        return jdbc.query("""
            SELECT r.id,r.code,r.name,r.scope,g.granted_at,g.revoked_at,g.granted_by
            FROM siip.user_role g JOIN siip.app_role r ON r.id=g.role_id
            WHERE g.user_id=? ORDER BY r.code,r.id LIMIT ? OFFSET ?
            """, (rs,n) -> grant(rs,null), userId,size,(long)page*size);
    }

    public List<RoleGrant> installationRoles(UUID userId, UUID installationId, int page, int size) {
        Objects.requireNonNull(installationId,"installationId");
        checkPage(page,size);
        user(userId);
        Boolean exists=jdbc.queryForObject("SELECT EXISTS(SELECT 1 FROM siip.installation WHERE id=?)",Boolean.class,installationId);
        if (!Boolean.TRUE.equals(exists)) throw new IllegalArgumentException("Installation inconnue");
        return jdbc.query("""
            SELECT r.id,r.code,r.name,r.scope,g.granted_at,g.revoked_at,g.granted_by
            FROM siip.installation_access g JOIN siip.app_role r ON r.id=g.role_id
            WHERE g.user_id=? AND g.installation_id=? ORDER BY r.code,r.id LIMIT ? OFFSET ?
            """, (rs,n) -> grant(rs,installationId), userId,installationId,size,(long)page*size);
    }

    private static RoleGrant grant(ResultSet rs, UUID installationId) throws SQLException {
        var granted=rs.getObject("granted_at",OffsetDateTime.class);
        var revoked=rs.getObject("revoked_at",OffsetDateTime.class);
        return new RoleGrant(rs.getObject("id",UUID.class),rs.getString("code"),rs.getString("name"),
            rs.getString("scope"),installationId,granted.toInstant(),revoked == null ? null : revoked.toInstant(),
            rs.getObject("granted_by",UUID.class));
    }

    private static void checkPage(int page,int size) {
        if (page < 0 || page > 10000 || size < 1 || size > 100) throw new IllegalArgumentException("Pagination invalide");
    }
}
