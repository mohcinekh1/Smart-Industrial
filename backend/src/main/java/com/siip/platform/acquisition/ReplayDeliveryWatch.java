package com.siip.platform.acquisition;

import java.sql.Timestamp;
import java.time.Instant;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;

/** Local replay receipt monitoring; does not imply live sensor health. */
@Service
@Profile("mqtt-watch-local")
public class ReplayDeliveryWatch {
    private static final String CODE="REPLAY_DELIVERY_GAP", RULE="replay-delivery-v1";
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transaction;
    private final UUID installation, sensor, source;
    private final Instant since;
    private final int timeoutSeconds;

    public ReplayDeliveryWatch(JdbcTemplate jdbc, TransactionTemplate transaction,
            @Value("${siip.mqtt.installation-id}") UUID installation,
            @Value("${siip.mqtt.sensor-id}") UUID sensor,
            @Value("${siip.mqtt.source-id}") UUID source,
            @Value("${siip.watch.since}") Instant since,
            @Value("${siip.watch.timeout-seconds}") int timeoutSeconds) {
        if (timeoutSeconds<1 || timeoutSeconds>604800) throw new IllegalArgumentException("Délai de recette invalide");
        this.jdbc=jdbc; this.transaction=transaction; this.installation=installation; this.sensor=sensor;
        this.source=source; this.since=since; this.timeoutSeconds=timeoutSeconds;
    }

    public record Result(String state, Instant checkedAt, Instant latestReceiptAt, int opened, int closed) { }
    private record OpenEvent(UUID id, Instant start, String since, int timeoutSeconds) { }

    public Result check() {
        return transaction.execute(status -> {
            String db=jdbc.queryForObject("SELECT current_database()",String.class);
            if (db==null || !db.matches("siip_test_mqtt_[a-f0-9]{12}"))
                throw new IllegalStateException("Base MQTT de recette exigée");
            Boolean allowed=jdbc.queryForObject("""
                SELECT EXISTS(SELECT 1 FROM siip.source_channel c
                JOIN siip.data_source d ON d.id=c.data_source_id AND d.installation_id=c.installation_id
                JOIN siip.sensor s ON s.id=c.sensor_id AND s.installation_id=c.installation_id
                WHERE c.installation_id=? AND c.sensor_id=? AND c.data_source_id=?
                  AND c.external_signal='ac_power_kw' AND c.source_unit='kW'
                  AND d.source_kind='PUBLIC_DATASET' AND d.generation_method='DATASET_REPLAY'
                  AND d.active AND s.active AND s.expected_interval_seconds>0)
                """,Boolean.class,installation,sensor,source);
            if (!Boolean.TRUE.equals(allowed)) throw new IllegalStateException("Contexte de rejeu non autorisé");
            jdbc.query("SELECT pg_advisory_xact_lock(hashtextextended(?::text,0))",rs -> {},source.toString());
            Instant at=jdbc.queryForObject("SELECT clock_timestamp()",Timestamp.class).toInstant();
            if (at.isBefore(since)) throw new IllegalStateException("Début de surveillance dans le futur");
            Timestamp latest=jdbc.queryForObject("""
                SELECT max(r.received_at) FROM siip.ingestion_receipt r
                WHERE r.data_source_id=? AND r.installation_id=? AND r.outcome='ACCEPTED'
                  AND r.received_at>=? AND r.received_at<=?
                  AND EXISTS (SELECT 1 FROM siip.sensor_measurement m WHERE m.ingestion_receipt_id=r.id
                      AND m.sensor_id=? AND m.data_source_id=r.data_source_id AND m.installation_id=r.installation_id)
                """,Timestamp.class,source,installation,Timestamp.from(since),Timestamp.from(at),sensor);
            Instant last=latest==null ? null : latest.toInstant();
            var open=jdbc.query("""
                SELECT id,started_at,evidence->>'monitor_since' AS monitor_since,
                       (evidence->>'timeout_seconds')::integer AS timeout_seconds
                FROM siip.sensor_quality_event WHERE installation_id=? AND sensor_id=? AND data_source_id=?
                  AND code=? AND rule_version=? AND ended_at IS NULL ORDER BY detected_at LIMIT 2
                """,(rs,n) -> new OpenEvent(rs.getObject("id",UUID.class),rs.getTimestamp("started_at").toInstant(),
                        rs.getString("monitor_since"),rs.getInt("timeout_seconds")),installation,sensor,source,CODE,RULE);
            if (open.size()>1) throw new IllegalStateException("Plusieurs événements de réception ouverts");
            OpenEvent current=open.isEmpty() ? null : open.getFirst();
            if (current!=null && (!since.toString().equals(current.since()) || timeoutSeconds!=current.timeoutSeconds()))
                throw new IllegalStateException("Configuration modifiée pendant un événement ouvert");
            int closed=0,opened=0;
            if (current!=null && last!=null && !last.isBefore(current.start())) {
                closed=jdbc.update("UPDATE siip.sensor_quality_event SET ended_at=? WHERE id=? AND ended_at IS NULL",
                        Timestamp.from(last),current.id());
                current=null;
            }
            Instant deadline=(last==null ? since : last).plusSeconds(timeoutSeconds);
            if (current==null && !at.isBefore(deadline)) {
                opened=jdbc.update("""
                    INSERT INTO siip.sensor_quality_event(installation_id,sensor_id,data_source_id,code,started_at,rule_version,evidence)
                    VALUES(?,?,?,?,?,?,jsonb_build_object('scope','local_historical_replay_delivery',
                      'monitor_since',?::text,'timeout_seconds',?::integer,'last_receipt_at',?::text,
                      'basis','new_measurement_receipt_time','note','No physical diagnosis'))
                    """,installation,sensor,source,CODE,Timestamp.from(deadline),RULE,since.toString(),timeoutSeconds,
                        last==null ? null : last.toString());
                current=new OpenEvent(null,deadline,since.toString(),timeoutSeconds);
            }
            return new Result(current==null ? "RECEIVING_OR_GRACE" : "NO_NEW_RECEIPT",at,last,opened,closed);
        });
    }
}
