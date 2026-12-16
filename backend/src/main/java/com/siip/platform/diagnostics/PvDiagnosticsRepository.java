package com.siip.platform.diagnostics;

import java.time.Duration;
import java.time.Instant;
import java.time.ZoneId;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.json.JsonMapper;

/** Read the qualified source, preserving original prepared rows in immutable receipts. */
@Repository
@Transactional(readOnly=true)
public class PvDiagnosticsRepository {
    public static final String SOURCE_CODE="pvdaq-2107-model1-v2-development";
    public static final String DATASET_HASH="2c99af3353124d732dd1318b99b22cf9e6c3d1dc00154ae0f96b4856f1e89527";
    public static final Map<String,String> UNITS=Map.of("ac_power_kw","kW","poa_irradiance_w_m2","W/m2","ambient_temperature_c","degC");
    private static final List<String> ROW_FIELDS=List.of("dataset_id","system_id","interval_start_utc","interval_start_local",
        "ac_power_kw","poa_irradiance_w_m2","ambient_temperature_c","poa_samples","missing_fields","measurement_complete");
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper=JsonMapper.builder().build();
    public PvDiagnosticsRepository(JdbcTemplate jdbc) { this.jdbc=jdbc; }
    public record Source(UUID id,String datasetVersion) {}
    public record Interval(Instant lastIntervalUtc,String localDay,String localTime,boolean complete,Double irradiance) {}
    public record Window(List<Map<String,String>> observations,String abstentionReason) {}

    public Source source(UUID site) {
        var rows=jdbc.query("""
            SELECT d.id,d.dataset_version FROM siip.data_source d
            JOIN siip.installation i ON i.id=d.installation_id
            JOIN siip.industrial_domain domain ON domain.id=i.domain_id
            WHERE d.installation_id=? AND d.code=? AND d.configuration_version=1 AND d.active
              AND i.code='pvdaq-2107-2024-public' AND i.profile_code='PVDAQ_SITE_METER' AND i.active
              AND domain.code='SOLAR_PV' AND domain.active AND i.time_zone='America/Los_Angeles'
              AND d.source_kind='PUBLIC_DATASET' AND d.generation_method='DATASET_REPLAY'
              AND d.dataset_version='pvdaq-2107-meter-2024-v1'
              AND d.metadata->>'input_contract'='prepared_rows_v1' AND d.metadata->>'prepared_sha256'=?
            """,(rs,n)->new Source(rs.getObject("id",UUID.class),rs.getString("dataset_version")),site,SOURCE_CODE,DATASET_HASH);
        return rows.size()==1 ? rows.getFirst() : null;
    }

    public List<Interval> intervals(UUID site,UUID source) {
        return jdbc.query("""
            SELECT m.observed_at,count(*)=3 AND bool_and(m.quality_status='VALID') AS complete,
                   max(m.value_numeric) FILTER (WHERE c.external_signal='poa_irradiance_w_m2') AS poa
            FROM siip.sensor_measurement m JOIN siip.source_channel c ON c.id=m.source_channel_id
            WHERE m.installation_id=? AND m.data_source_id=?
              AND c.external_signal IN ('ac_power_kw','poa_irradiance_w_m2','ambient_temperature_c')
              AND m.observed_at>='2024-09-01T07:00:00Z' AND m.observed_at<'2024-09-03T07:00:00Z'
            GROUP BY m.observed_at ORDER BY m.observed_at LIMIT 192
            """,(rs,n)->{
                Instant at=rs.getTimestamp("observed_at").toInstant(); var local=at.atZone(ZoneId.of("America/Los_Angeles"));
                return new Interval(at,local.toLocalDate().toString(),local.toLocalTime().toString(),
                    rs.getBoolean("complete"),rs.getObject("poa",Double.class));
            },site,source);
    }

    record Point(Instant at,Instant end,String signal,Double value,String quality,String unit,String canonicalUnit,
                 boolean active,String prepared) {}

    public Window window(UUID site,UUID source,Instant last) {
        var points=jdbc.query("""
            SELECT m.observed_at,m.interval_end,c.external_signal,m.value_numeric,m.quality_status,
                   c.source_unit,def.canonical_unit,s.active AND e.active AS active,p.value::text AS prepared
            FROM siip.sensor_measurement m
            JOIN siip.source_channel c ON c.id=m.source_channel_id
            JOIN siip.sensor s ON s.id=c.sensor_id JOIN siip.equipment e ON e.id=s.equipment_id
            JOIN siip.measurement_definition def ON def.id=s.measurement_definition_id
            JOIN siip.ingestion_receipt r ON r.id=m.ingestion_receipt_id
            CROSS JOIN LATERAL jsonb_array_elements(convert_from(r.payload_content,'UTF8')::jsonb->'prepared_rows') p
            WHERE m.installation_id=? AND m.data_source_id=? AND r.outcome='ACCEPTED'
              AND m.observed_at>=? AND m.observed_at<=?
              AND (p.value->>'interval_start_utc')::timestamptz=m.observed_at
            ORDER BY m.observed_at,c.external_signal LIMIT 13
            """,(rs,n)->new Point(rs.getTimestamp("observed_at").toInstant(),
                rs.getTimestamp("interval_end")==null?null:rs.getTimestamp("interval_end").toInstant(),
                rs.getString("external_signal"),rs.getObject("value_numeric",Double.class),rs.getString("quality_status"),
                rs.getString("source_unit"),rs.getString("canonical_unit"),rs.getBoolean("active"),rs.getString("prepared")),
            site,source,java.sql.Timestamp.from(last.minusSeconds(2700)),java.sql.Timestamp.from(last));
        return assemble(points,last);
    }

    Window assemble(List<Point> points,Instant last) {
        if (points.size()!=12) return new Window(List.of(),"MISSING_WINDOW");
        var byTime=new LinkedHashMap<Instant,Map<String,String>>();
        var keys=new java.util.HashSet<String>();
        for (var point:points) {
            if (!point.active()) return new Window(List.of(),"INACTIVE_SENSOR");
            if (!UNITS.containsKey(point.signal()) || !UNITS.get(point.signal()).equals(point.unit())
                || !point.unit().equals(point.canonicalUnit()) || !keys.add(point.at()+"/"+point.signal()))
                return new Window(List.of(),"INCOMPATIBLE_MEASUREMENT_CONTEXT");
            if (point.end()==null || !Duration.between(point.at(),point.end()).equals(Duration.ofMinutes(15)))
                return new Window(List.of(),"INVALID_INTERVAL");
            var json=mapper.readTree(point.prepared()); var prepared=new LinkedHashMap<String,String>();
            for (String field:ROW_FIELDS) {
                if (!json.path(field).isTextual()) return new Window(List.of(),"INVALID_PREPARED_PROVENANCE");
                prepared.put(field,json.path(field).asString());
            }
            String raw=prepared.get(point.signal());
            if (!"2107".equals(prepared.get("system_id"))
                || !"pvdaq-2107-meter-2024-v1".equals(prepared.get("dataset_id"))
                || !Instant.parse(prepared.get("interval_start_utc")).equals(point.at()))
                return new Window(List.of(),"INVALID_PREPARED_PROVENANCE");
            if (raw.isEmpty()) {
                if (point.value()!=null || !"MISSING".equals(point.quality())) return new Window(List.of(),"PROVENANCE_MISMATCH");
            } else if (!"VALID".equals(point.quality()) || point.value()==null
                || !Double.isFinite(point.value()) || !Double.isFinite(Double.parseDouble(raw))
                || Math.abs(Double.parseDouble(raw)-point.value())>1e-8) return new Window(List.of(),"PROVENANCE_MISMATCH");
            var previous=byTime.putIfAbsent(point.at(),Map.copyOf(prepared));
            if (previous!=null && !previous.equals(prepared)) return new Window(List.of(),"PROVENANCE_MISMATCH");
        }
        var observations=new ArrayList<Map<String,String>>();
        for (int i=3;i>=0;i--) {
            var row=byTime.get(last.minusSeconds(i*900L));
            if (row==null) return new Window(List.of(),"MISSING_WINDOW");
            observations.add(row);
        }
        return new Window(List.copyOf(observations),null);
    }
}
