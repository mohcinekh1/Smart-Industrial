package com.siip.platform.measurements;

import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
class MeasurementRepository {
    private final JdbcTemplate jdbc;

    MeasurementRepository(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    boolean contextExists(UUID installation, UUID source, UUID sensor) {
        Boolean exists = jdbc.queryForObject("""
            SELECT EXISTS (SELECT 1 FROM siip.source_channel c
            WHERE c.installation_id = ? AND c.data_source_id = ? AND c.sensor_id = ?)
            """, Boolean.class, installation, source, sensor);
        return Boolean.TRUE.equals(exists);
    }

    List<MeasurementService.MeasurementView> find(UUID installation, UUID source, UUID sensor,
                                                    Instant from, Instant to, Instant after, int limit) {
        return jdbc.query("""
            SELECT m.observed_at, m.interval_end, m.value_kind, m.value_numeric, m.value_enum, m.value_boolean,
                   m.quality_status, m.quality_reason, m.source_unit,
                   d.canonical_unit, d.aggregation, ds.source_kind, ds.generation_method, ds.configuration_version
            FROM siip.sensor_measurement m
            JOIN siip.sensor s ON s.id = m.sensor_id
            JOIN siip.measurement_definition d ON d.id = s.measurement_definition_id
            JOIN siip.data_source ds ON ds.id = m.data_source_id
            WHERE m.installation_id = ? AND m.data_source_id = ? AND m.sensor_id = ?
              AND m.observed_at >= ? AND m.observed_at < ? AND (CAST(? AS timestamptz) IS NULL OR m.observed_at > ?)
            ORDER BY m.observed_at ASC LIMIT ?
            """, (rs, row) -> map(rs), installation, source, sensor, utc(from), utc(to),
                after == null ? null : utc(after), after == null ? null : utc(after), limit);
    }

    private static OffsetDateTime utc(Instant value) { return value.atOffset(ZoneOffset.UTC); }
    private static Instant instant(ResultSet rs, String column) throws SQLException {
        OffsetDateTime value = rs.getObject(column, OffsetDateTime.class);
        return value == null ? null : value.toInstant();
    }
    private static MeasurementService.MeasurementView map(ResultSet rs) throws SQLException {
        return new MeasurementService.MeasurementView(instant(rs,"observed_at"),instant(rs,"interval_end"),
            rs.getString("value_kind"),rs.getObject("value_numeric",Double.class),rs.getString("value_enum"),
            rs.getObject("value_boolean",Boolean.class),rs.getString("quality_status"),rs.getString("quality_reason"),
            rs.getString("source_unit"),rs.getString("canonical_unit"),rs.getString("aggregation"),
            rs.getString("source_kind"),rs.getString("generation_method"),rs.getInt("configuration_version"));
    }
}
