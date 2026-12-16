package com.siip.platform.acquisition;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Single-source, local replay adapter; never enabled in the normal profiles. */
@Service
@Profile("mqtt-local")
public class MqttReplayAdmission {
    private final JdbcTemplate jdbc;
    private final TransactionTemplate transaction;
    private final JsonMapper mapper = JsonMapper.builder().build();
    private final UUID installation, sensor, source;
    private final String topic;

    public MqttReplayAdmission(JdbcTemplate jdbc, TransactionTemplate transaction,
        @Value("${siip.mqtt.installation-id}") UUID installation,
        @Value("${siip.mqtt.sensor-id}") UUID sensor,
        @Value("${siip.mqtt.source-id}") UUID source) {
        this.jdbc=jdbc; this.transaction=transaction; this.installation=installation; this.sensor=sensor; this.source=source;
        this.topic="siip/v1/installations/"+installation+"/sensors/"+sensor+"/measurements";
    }
    public String topic() { return topic; }

    public void verifyFixture() {
        String database=jdbc.queryForObject("SELECT current_database()",String.class);
        if (database==null || !database.matches("siip_test_mqtt_[a-f0-9]{12}"))
            throw new IllegalStateException("Le profil MQTT local exige une base de recette dédiée");
        Boolean exists=jdbc.queryForObject("""
            SELECT EXISTS(SELECT 1 FROM siip.source_channel c
            JOIN siip.data_source d ON d.id=c.data_source_id AND d.installation_id=c.installation_id
            JOIN siip.sensor s ON s.id=c.sensor_id AND s.installation_id=c.installation_id
            WHERE c.installation_id=? AND c.sensor_id=? AND c.data_source_id=? AND c.external_signal='ac_power_kw'
              AND c.source_unit='kW' AND d.source_kind='PUBLIC_DATASET' AND d.generation_method='DATASET_REPLAY'
              AND d.active AND s.active)
            """,Boolean.class,installation,sensor,source);
        if (!Boolean.TRUE.equals(exists)) throw new IllegalStateException("Contexte MQTT de recette non autorisé");
    }

    /** Returns only after transaction commit. Bad envelopes are audited without copying their contents. */
    public String accept(String receivedTopic, byte[] payload, int qos, boolean retained) {
        return transaction.execute(status -> {
            verifyFixture();
            String reason=null, messageId=null;
            if (!topic.equals(receivedTopic)) reason="TOPIC_MISMATCH";
            else if (qos!=1 || retained) reason="QOS_OR_RETAIN_INVALID";
            else if (payload.length>65536) reason="PAYLOAD_TOO_LARGE";
            else {
                try {
                    JsonNode root=mapper.readTree(payload);
                    JsonNode points=root.path("points");
                    JsonNode id=root.path("message_id");
                    if (!root.isObject() || !id.isTextual() || id.asString().isBlank() || id.asString().getBytes(StandardCharsets.UTF_8).length>256
                        || !root.path("contract_version").isIntegralNumber() || root.path("contract_version").asInt()!=1
                        || !installation.toString().equals(root.path("installation_id").asString(""))
                        || !sensor.toString().equals(root.path("sensor_id").asString(""))
                        || !source.toString().equals(root.path("source_id").asString(""))
                        || !points.isArray() || points.size()!=1 || !"ac_power_kw".equals(points.path(0).path("external_signal").asString(""))) reason="ENVELOPE_INVALID";
                    else messageId=id.asString();
                } catch (RuntimeException ex) { reason="ENVELOPE_INVALID"; }
            }
            if (reason!=null) {
                String hash;
                try { hash=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(payload)); }
                catch (java.security.NoSuchAlgorithmException ex) { throw new IllegalStateException(ex); }
                jdbc.update("""
                    INSERT INTO siip.audit_event(installation_id,actor_kind,action_code,target_type,target_reference,correlation_id,details)
                    VALUES(?,'SYSTEM','MQTT_ENVELOPE_REJECTED','data_source',jsonb_build_object('id',?::text),?,jsonb_build_object('reason',?::text,'sha256',?::text))
                    """,installation,source.toString(),UUID.randomUUID(),reason,hash);
                return "ENVELOPE_REJECTED";
            }
            String outcome=jdbc.queryForObject("SELECT status FROM siip.admit_message(?,?,?)",String.class,source,messageId,payload);
            jdbc.update("""
                INSERT INTO siip.audit_event(installation_id,actor_kind,action_code,target_type,target_reference,correlation_id,details)
                VALUES(?,'SYSTEM','MQTT_INGESTION_RESULT','data_source',jsonb_build_object('id',?::text),?,jsonb_build_object('status',?::text,'message_id',?::text))
                """,installation,source.toString(),UUID.randomUUID(),outcome,messageId);
            return outcome;
        });
    }
}
