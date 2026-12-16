-- Version 2 of the P0 admission contract. Original migrations are never edited.
SET LOCAL search_path = siip, public;
CREATE TABLE receipt_measurement (
 ingestion_receipt_id uuid NOT NULL, data_source_id uuid NOT NULL, installation_id uuid NOT NULL,
 source_channel_id uuid NOT NULL, sensor_id uuid NOT NULL, observed_at timestamptz NOT NULL,
 PRIMARY KEY (ingestion_receipt_id, source_channel_id, observed_at),
 FOREIGN KEY (ingestion_receipt_id, data_source_id, installation_id)
   REFERENCES ingestion_receipt(id, data_source_id, installation_id),
 FOREIGN KEY (source_channel_id, data_source_id, sensor_id, installation_id)
   REFERENCES source_channel(id, data_source_id, sensor_id, installation_id)
);
CREATE INDEX receipt_measurement_point ON receipt_measurement(source_channel_id, observed_at);
-- Backfill only independently proven associations from the original introducing receipt.
INSERT INTO receipt_measurement(ingestion_receipt_id,data_source_id,installation_id,source_channel_id,sensor_id,observed_at)
 SELECT ingestion_receipt_id,data_source_id,installation_id,source_channel_id,sensor_id,observed_at FROM sensor_measurement;
CREATE FUNCTION check_receipt_measurement() RETURNS trigger LANGUAGE plpgsql SET search_path = siip, public AS $$
BEGIN
 IF NOT EXISTS (SELECT FROM ingestion_receipt WHERE id=NEW.ingestion_receipt_id AND outcome='ACCEPTED') THEN
  RAISE EXCEPTION 'Only accepted receipts can reference a point' USING ERRCODE='23514';
 END IF;
 IF NOT EXISTS (SELECT FROM sensor_measurement WHERE source_channel_id=NEW.source_channel_id
                AND observed_at=NEW.observed_at AND data_source_id=NEW.data_source_id
                AND installation_id=NEW.installation_id AND sensor_id=NEW.sensor_id) THEN
  RAISE EXCEPTION 'Receipt link requires an existing point in the same context' USING ERRCODE='23503';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER receipt_measurement_admission BEFORE INSERT ON receipt_measurement FOR EACH ROW EXECUTE FUNCTION check_receipt_measurement();
CREATE TRIGGER receipt_measurement_history BEFORE UPDATE OR DELETE ON receipt_measurement FOR EACH ROW EXECUTE FUNCTION forbid_history_change();
CREATE TRIGGER receipt_measurement_truncate BEFORE TRUNCATE ON receipt_measurement FOR EACH STATEMENT EXECUTE FUNCTION forbid_history_change();

SET LOCAL search_path = siip, public;

-- Storage admission contract v1, not an HTTP/MQTT endpoint.
-- Bytes are the JSON message itself; no separately supplied canonical values.
-- One short source-scoped lock serializes retries and point replays.
CREATE OR REPLACE FUNCTION admit_message(p_source uuid, p_message_id text, p_payload bytea)
RETURNS TABLE(receipt_id uuid, status text, inserted_points integer, reused_points integer)
LANGUAGE plpgsql SET search_path = siip, public AS $$
DECLARE src data_source; existing ingestion_receipt; doc jsonb; point jsonb;
 c source_channel; s sensor; d measurement_definition; m sensor_measurement; old_point sensor_measurement;
 candidate uuid := gen_random_uuid(); n_new integer := 0; n_reused integer := 0;
 digest_text text; error_code text; error_state text;
BEGIN
 IF p_payload IS NULL OR octet_length(p_payload) > 1048576 OR p_message_id IS NULL
    OR btrim(p_message_id) = '' OR octet_length(p_message_id) > 256 THEN
   RAISE EXCEPTION 'Admission limits: payload <= 1 MiB, message id 1..256 bytes' USING ERRCODE = '22001';
 END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended(p_source::text, 0));
 SELECT * INTO src FROM data_source WHERE id = p_source FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Unknown source' USING ERRCODE = '23503'; END IF;
 digest_text := encode(public.digest(p_payload, 'sha256'), 'hex');
 SELECT * INTO existing FROM ingestion_receipt WHERE data_source_id = p_source AND message_id = p_message_id;
 IF FOUND THEN
   IF existing.payload_sha256 = digest_text AND existing.payload_content = p_payload THEN
     RETURN QUERY SELECT existing.id, CASE WHEN existing.outcome = 'ACCEPTED' THEN 'REUSED' WHEN existing.rejection_code = 'POINT_CONFLICT' THEN 'CONFLICT' ELSE 'REJECTED' END, 0, 0;
   ELSE
     INSERT INTO audit_event(installation_id, actor_kind, action_code, target_type, target_reference, correlation_id, details)
       VALUES(src.installation_id,'SYSTEM','MESSAGE_ID_CONFLICT','ingestion_receipt',
              jsonb_build_object('id',existing.id),candidate,jsonb_build_object('incoming_sha256',digest_text));
     RETURN QUERY SELECT existing.id, 'CONFLICT'::text, 0, 0;
   END IF;
   RETURN;
 END IF;
 -- A PL/pgSQL exception block is a savepoint. All new points roll back on error.
 BEGIN
   IF NOT src.active THEN RAISE EXCEPTION 'SOURCE_INACTIVE' USING ERRCODE = '23514'; END IF;
   doc := convert_from(p_payload, 'UTF8')::jsonb;
   IF jsonb_typeof(doc) IS DISTINCT FROM 'object' OR doc->>'contract_version' IS DISTINCT FROM '1'
      OR jsonb_typeof(doc->'points') IS DISTINCT FROM 'array' THEN
     RAISE EXCEPTION 'INVALID_MESSAGE' USING ERRCODE = '23514';
   END IF;
   IF jsonb_array_length(doc->'points') NOT BETWEEN 1 AND 1000 THEN
     RAISE EXCEPTION 'POINT_LIMIT' USING ERRCODE = '23514';
   END IF;
   INSERT INTO ingestion_receipt(id,installation_id,data_source_id,message_id,payload_sha256,payload_content,outcome)
     VALUES(candidate,src.installation_id,p_source,p_message_id,digest_text,p_payload,'ACCEPTED');
   FOR point IN SELECT value FROM jsonb_array_elements(doc->'points') LOOP
     IF jsonb_typeof(point) IS DISTINCT FROM 'object' OR NOT (point ? 'value')
        OR jsonb_typeof(point->'external_signal') IS DISTINCT FROM 'string'
        OR jsonb_typeof(point->'observed_at') IS DISTINCT FROM 'string'
        OR (point->>'observed_at') !~ '(Z|[+-][0-9]{2}:[0-9]{2})$'
        OR (point->>'interval_end' IS NOT NULL AND (point->>'interval_end') !~ '(Z|[+-][0-9]{2}:[0-9]{2})$') THEN
       RAISE EXCEPTION 'INVALID_POINT' USING ERRCODE = '23514';
     END IF;
     SELECT * INTO c FROM source_channel WHERE data_source_id = p_source AND external_signal = point->>'external_signal';
     IF NOT FOUND THEN RAISE EXCEPTION 'UNKNOWN_CHANNEL' USING ERRCODE = '23503'; END IF;
     SELECT * INTO STRICT s FROM sensor WHERE id = c.sensor_id FOR SHARE;
     IF NOT s.active THEN RAISE EXCEPTION 'SENSOR_INACTIVE' USING ERRCODE = '23514'; END IF;
     SELECT * INTO STRICT d FROM measurement_definition WHERE id = s.measurement_definition_id;
     m := NULL;
     m.source_channel_id := c.id; m.observed_at := (point->>'observed_at')::timestamptz;
     m.interval_end := (point->>'interval_end')::timestamptz;
     m.installation_id := src.installation_id; m.data_source_id := p_source; m.sensor_id := s.id;
     m.ingestion_receipt_id := candidate; m.value_kind := s.value_kind;
     m.raw_value := point->'value'; m.source_unit := point->>'source_unit';
     m.quality_status := 'VALID';
     IF m.raw_value = 'null'::jsonb THEN
       m.quality_status := 'MISSING'; m.quality_reason := 'EXPLICIT_NULL';
     ELSIF s.value_kind = 'NUMERIC' THEN
       IF m.source_unit IS DISTINCT FROM c.source_unit THEN
         m.quality_status := 'INVALID'; m.quality_reason := 'UNIT_MISMATCH';
       ELSIF jsonb_typeof(m.raw_value) <> 'number' THEN
         m.quality_status := 'INVALID'; m.quality_reason := 'TYPE_MISMATCH';
       ELSE
         m.value_numeric := (point->>'value')::float8;
       END IF;
     ELSIF s.value_kind = 'BOOLEAN' THEN
       IF jsonb_typeof(m.raw_value) <> 'boolean' THEN
         m.quality_status := 'INVALID'; m.quality_reason := 'TYPE_MISMATCH';
       ELSE m.value_boolean := (point->>'value')::boolean; END IF;
     ELSIF s.value_kind = 'ENUM' THEN
       IF jsonb_typeof(m.raw_value) <> 'string' THEN
         m.quality_status := 'INVALID'; m.quality_reason := 'TYPE_MISMATCH';
       ELSE m.value_enum := point->>'value'; END IF;
     END IF;
     INSERT INTO sensor_measurement SELECT m.* ON CONFLICT DO NOTHING;
     IF FOUND THEN n_new := n_new + 1;
     ELSE
       SELECT * INTO STRICT old_point FROM sensor_measurement
         WHERE source_channel_id = c.id AND observed_at = m.observed_at;
       -- Only the introducing receipt differs on a new-message replay.
       IF (to_jsonb(old_point) - 'ingestion_receipt_id') IS DISTINCT FROM (to_jsonb(m) - 'ingestion_receipt_id') THEN
         RAISE EXCEPTION 'POINT_CONFLICT' USING ERRCODE = '23505';
       END IF;
       n_reused := n_reused + 1;
     END IF;
     INSERT INTO receipt_measurement(ingestion_receipt_id, data_source_id, installation_id,
                                     source_channel_id, sensor_id, observed_at)
       VALUES(candidate, p_source, src.installation_id, c.id, s.id, m.observed_at)
       ON CONFLICT DO NOTHING;
   END LOOP;
   RETURN QUERY SELECT candidate, 'ACCEPTED'::text, n_new, n_reused;
 EXCEPTION WHEN data_exception OR integrity_constraint_violation OR no_data_found THEN
   GET STACKED DIAGNOSTICS error_state = RETURNED_SQLSTATE, error_code = MESSAGE_TEXT;
   -- Stable public code, not a SQL stacktrace or payload contents.
   IF error_code NOT IN ('POINT_CONFLICT','SOURCE_INACTIVE','SENSOR_INACTIVE','INVALID_MESSAGE',
                        'INVALID_POINT','POINT_LIMIT','UNKNOWN_CHANNEL') THEN error_code := 'INVALID_MESSAGE'; END IF;
   INSERT INTO ingestion_receipt(id,installation_id,data_source_id,message_id,payload_sha256,payload_content,outcome,rejection_code)
     VALUES(candidate,src.installation_id,p_source,p_message_id,digest_text,p_payload,'REJECTED',error_code);
   INSERT INTO audit_event(installation_id,actor_kind,action_code,target_type,target_reference,correlation_id,details)
     VALUES(src.installation_id,'SYSTEM','INGESTION_REJECTED','ingestion_receipt',jsonb_build_object('id',candidate),candidate,
            jsonb_build_object('reason',error_code,'sqlstate',error_state));
   RETURN QUERY SELECT candidate, CASE WHEN error_code = 'POINT_CONFLICT' THEN 'CONFLICT' ELSE 'REJECTED' END, 0, 0;
 END;
END $$;
