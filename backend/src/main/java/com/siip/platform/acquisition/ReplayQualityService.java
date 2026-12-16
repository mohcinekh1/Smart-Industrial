package com.siip.platform.acquisition;

import java.sql.Timestamp;
import java.time.Duration;
import java.time.Instant;
import java.util.HashMap;
import java.util.Map;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/** A bounded, explicitly invoked historical replay assessment; never live monitoring. */
@Service
@Profile("mqtt-quality-local")
public class ReplayQualityService {
    private static final String RULE = "replay-quality-v1";
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transaction;
    private final UUID installation, sensor, source;

    public ReplayQualityService(JdbcTemplate jdbc, TransactionTemplate transaction,
            @Value("${siip.mqtt.installation-id}") UUID installation,
            @Value("${siip.mqtt.sensor-id}") UUID sensor,
            @Value("${siip.mqtt.source-id}") UUID source) {
        this.jdbc = jdbc; this.transaction = transaction;
        this.installation = installation; this.sensor = sensor; this.source = source;
    }

    public record Result(int slots, int valid, int notReceived, int missing, int invalid,
                         int intervalMismatch, String freshness, int newEvents) { }

    public Result evaluate(Instant start, Instant cutoff) {
        if (start == null || cutoff == null || !cutoff.isAfter(start)
                || Duration.between(start, cutoff).compareTo(Duration.ofDays(7)) > 0)
            throw new IllegalArgumentException("Fenêtre historique invalide ou supérieure à sept jours");
        return transaction.execute(status -> evaluateInTransaction(start, cutoff));
    }

    private Result evaluateInTransaction(Instant start, Instant cutoff) {
        String database = jdbc.queryForObject("SELECT current_database()", String.class);
        if (database == null || !database.matches("siip_test_mqtt_[a-f0-9]{12}"))
            throw new IllegalStateException("Une base MQTT de recette isolée est exigée");
        var cadences = jdbc.query("""
            SELECT s.expected_interval_seconds FROM siip.source_channel c
              JOIN siip.data_source d ON d.id=c.data_source_id AND d.installation_id=c.installation_id
              JOIN siip.sensor s ON s.id=c.sensor_id AND s.installation_id=c.installation_id
             WHERE c.installation_id=? AND c.sensor_id=? AND c.data_source_id=?
               AND c.external_signal='ac_power_kw' AND c.source_unit='kW'
               AND d.source_kind='PUBLIC_DATASET' AND d.generation_method='DATASET_REPLAY'
               AND d.active AND s.active AND s.expected_interval_seconds IS NOT NULL
            """, (rs, n) -> rs.getInt(1), installation, sensor, source);
        if (cadences.size() != 1 || cadences.getFirst() <= 0)
            throw new IllegalArgumentException("Source, capteur ou cadence non autorisés");
        int cadence = cadences.getFirst();
        if (start.getNano() != 0 || cutoff.getNano() != 0
                || Math.floorMod(start.getEpochSecond(), cadence) != 0
                || Math.floorMod(cutoff.getEpochSecond(), cadence) != 0
                || Duration.between(start, cutoff).getSeconds() / cadence > 10000)
            throw new IllegalArgumentException("Bornes non alignées ou trop de créneaux");

        // Uses the same source lock as SQL admission: the inspected snapshot cannot race ingestion.
        jdbc.query("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0))", rs -> {}, source.toString());
        Map<Instant, ReplayQualityRules.Point> points = new HashMap<>();
        jdbc.query("""
            SELECT observed_at,interval_end,quality_status FROM siip.sensor_measurement
             WHERE installation_id=? AND data_source_id=? AND sensor_id=? AND observed_at>=? AND observed_at<?
            """, rs -> {
                var at=rs.getTimestamp("observed_at").toInstant();
                var end=rs.getTimestamp("interval_end");
                points.put(at,new ReplayQualityRules.Point(end == null ? null : end.toInstant(),rs.getString("quality_status")));
            }, installation, source, sensor, Timestamp.from(start), Timestamp.from(cutoff));
        var assessment=ReplayQualityRules.assess(start,cutoff,cadence,points);
        int created=0;
        for (var event : assessment.events())
            created+=record(event.code(),event.start(),event.end(),start,cutoff,cadence);
        return new Result(assessment.slots(),assessment.valid(),assessment.notReceived(),assessment.missing(),
            assessment.invalid(),assessment.intervalMismatch(),assessment.freshness(),created);
    }

    private int record(String code, Instant start, Instant end, Instant windowStart, Instant cutoff, int cadence) {
        return jdbc.update("""
            INSERT INTO siip.sensor_quality_event(installation_id,sensor_id,data_source_id,code,started_at,ended_at,rule_version,evidence)
            SELECT ?,?,?,?,?,?,?,jsonb_build_object('scope','historical_replay_snapshot',
                'window_start',?::text,'cutoff',?::text,'cadence_seconds',?::integer,
                'note','Observed in currently loaded replay, not a physical diagnosis')
            WHERE NOT EXISTS (SELECT 1 FROM siip.sensor_quality_event e
               WHERE e.installation_id=? AND e.sensor_id=? AND e.data_source_id=? AND e.code=?
                 AND e.started_at=? AND e.ended_at=? AND e.rule_version=?
                 AND e.evidence->>'window_start'=? AND e.evidence->>'cutoff'=?)
            """, installation,sensor,source,code,Timestamp.from(start),Timestamp.from(end),RULE,
            windowStart.toString(),cutoff.toString(),cadence,installation,sensor,source,code,
            Timestamp.from(start),Timestamp.from(end),RULE,windowStart.toString(),cutoff.toString());
    }
}
