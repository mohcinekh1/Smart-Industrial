package com.siip.platform.audit;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Duration;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.Objects;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Internal audit reading, not an authorization boundary or HTTP interface. */
@Service
@Transactional(readOnly = true)
public class AuditService {
    private final JdbcTemplate jdbc;

    public AuditService(JdbcTemplate jdbc) { this.jdbc=jdbc; }

    public record Cursor(Instant occurredAt, UUID id) {}
    public record AuditView(UUID id, UUID installationId, String actorKind, UUID actorUserId, String actionCode,
                            String targetType, String targetReferenceJson, Instant occurredAt, UUID correlationId,
                            String detailsJson) {}
    public record AuditPage(List<AuditView> items, Cursor nextAfter) {}

    public AuditPage byInstallation(UUID installationId, Instant from, Instant to, Cursor after, int size) {
        Objects.requireNonNull(installationId,"installationId");
        Objects.requireNonNull(from,"from");
        Objects.requireNonNull(to,"to");
        if (!from.isBefore(to) || Duration.between(from,to).compareTo(Duration.ofDays(31)) > 0)
            throw new IllegalArgumentException("La période doit être positive et limitée à 31 jours");
        if (size < 1 || size > 100) throw new IllegalArgumentException("Taille de page entre 1 et 100");
        if (after != null && (after.occurredAt()==null || after.id()==null || after.occurredAt().isBefore(from) || !after.occurredAt().isBefore(to)))
            throw new IllegalArgumentException("Curseur invalide ou hors période");
        Boolean exists=jdbc.queryForObject("SELECT EXISTS(SELECT 1 FROM siip.installation WHERE id=?)",Boolean.class,installationId);
        if (!Boolean.TRUE.equals(exists)) throw new IllegalArgumentException("Installation inconnue");
        OffsetDateTime cursor=after == null ? null : utc(after.occurredAt());
        UUID cursorId=after == null ? null : after.id();
        var rows=jdbc.query("""
            SELECT id,installation_id,actor_kind,actor_user_id,action_code,target_type,
                   target_reference::text AS target_json,occurred_at,correlation_id,details::text AS details_json
            FROM siip.audit_event WHERE installation_id=? AND occurred_at>=? AND occurred_at<?
              AND (CAST(? AS timestamptz) IS NULL OR (occurred_at,id) > (CAST(? AS timestamptz),CAST(? AS uuid)))
            ORDER BY occurred_at,id LIMIT ?
            """,(rs,n) -> map(rs),installationId,utc(from),utc(to),cursor,cursor,cursorId,size+1);
        boolean more=rows.size()>size;
        List<AuditView> items=List.copyOf(more ? rows.subList(0,size) : rows);
        Cursor next=more ? new Cursor(items.getLast().occurredAt(),items.getLast().id()) : null;
        return new AuditPage(items,next);
    }

    private static OffsetDateTime utc(Instant value) { return value.atOffset(ZoneOffset.UTC); }
    private static AuditView map(ResultSet rs) throws SQLException {
        return new AuditView(rs.getObject("id",UUID.class),rs.getObject("installation_id",UUID.class),
            rs.getString("actor_kind"),rs.getObject("actor_user_id",UUID.class),rs.getString("action_code"),
            rs.getString("target_type"),rs.getString("target_json"),rs.getObject("occurred_at",OffsetDateTime.class).toInstant(),
            rs.getObject("correlation_id",UUID.class),rs.getString("details_json"));
    }
}
