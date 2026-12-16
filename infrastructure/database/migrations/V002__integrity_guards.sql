SET LOCAL search_path = siip, public;

CREATE FUNCTION check_time_zone() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS (SELECT FROM pg_timezone_names WHERE name = to_jsonb(NEW)->>TG_ARGV[0]) THEN
   RAISE EXCEPTION 'Unrecognized IANA time zone' USING ERRCODE = '23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER installation_timezone BEFORE INSERT OR UPDATE ON installation
 FOR EACH ROW EXECUTE FUNCTION check_time_zone('time_zone');
CREATE TRIGGER source_timezone BEFORE INSERT OR UPDATE ON data_source
 FOR EACH ROW EXECUTE FUNCTION check_time_zone('timestamp_time_zone');

-- Semantic references are immutable from creation, including before first use.
-- This avoids a race between changing a reference and admitting its first point.
-- Display names, activation and documented update dates remain editable.
CREATE FUNCTION protect_reference() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (to_jsonb(NEW) - COALESCE(TG_ARGV, ARRAY[]::text[])) IS DISTINCT FROM (to_jsonb(OLD) - COALESCE(TG_ARGV, ARRAY[]::text[])) THEN
   RAISE EXCEPTION 'Immutable reference: create a new version (%)', TG_TABLE_NAME USING ERRCODE = '23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER domain_reference BEFORE UPDATE ON industrial_domain FOR EACH ROW EXECUTE FUNCTION protect_reference('name','active');
CREATE TRIGGER installation_reference BEFORE UPDATE ON installation FOR EACH ROW EXECUTE FUNCTION protect_reference('name','active','updated_at');
CREATE TRIGGER equipment_type_reference BEFORE UPDATE ON equipment_type FOR EACH ROW EXECUTE FUNCTION protect_reference('name','active');
CREATE TRIGGER equipment_reference BEFORE UPDATE ON equipment FOR EACH ROW EXECUTE FUNCTION protect_reference('name','active','updated_at');
CREATE TRIGGER component_reference BEFORE UPDATE ON component FOR EACH ROW EXECUTE FUNCTION protect_reference('name','active');
CREATE TRIGGER definition_reference BEFORE UPDATE ON measurement_definition FOR EACH ROW EXECUTE FUNCTION protect_reference('name');
CREATE TRIGGER sensor_reference BEFORE UPDATE ON sensor FOR EACH ROW EXECUTE FUNCTION protect_reference('name','active');
CREATE TRIGGER source_reference BEFORE UPDATE ON data_source FOR EACH ROW EXECUTE FUNCTION protect_reference('active');
CREATE TRIGGER channel_reference BEFORE UPDATE ON source_channel FOR EACH ROW EXECUTE FUNCTION protect_reference();
CREATE TRIGGER role_reference BEFORE UPDATE ON app_role FOR EACH ROW EXECUTE FUNCTION protect_reference('name');

CREATE FUNCTION forbid_history_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 RAISE EXCEPTION 'Append-only history (%)', TG_TABLE_NAME USING ERRCODE = '23514';
END $$;
CREATE TRIGGER receipt_history BEFORE UPDATE OR DELETE ON ingestion_receipt FOR EACH ROW EXECUTE FUNCTION forbid_history_change();
CREATE TRIGGER measurement_history BEFORE UPDATE OR DELETE ON sensor_measurement FOR EACH ROW EXECUTE FUNCTION forbid_history_change();
CREATE TRIGGER audit_history BEFORE UPDATE OR DELETE ON audit_event FOR EACH ROW EXECUTE FUNCTION forbid_history_change();
CREATE TRIGGER receipt_truncate BEFORE TRUNCATE ON ingestion_receipt FOR EACH STATEMENT EXECUTE FUNCTION forbid_history_change();
CREATE TRIGGER measurement_truncate BEFORE TRUNCATE ON sensor_measurement FOR EACH STATEMENT EXECUTE FUNCTION forbid_history_change();
CREATE TRIGGER audit_truncate BEFORE TRUNCATE ON audit_event FOR EACH STATEMENT EXECUTE FUNCTION forbid_history_change();

CREATE FUNCTION check_channel_unit() RETURNS trigger LANGUAGE plpgsql SET search_path = siip, public AS $$
DECLARE d measurement_definition;
BEGIN
 SELECT md.* INTO STRICT d FROM sensor s JOIN measurement_definition md ON md.id = s.measurement_definition_id WHERE s.id = NEW.sensor_id;
 IF d.value_kind = 'NUMERIC' THEN
   IF NEW.source_unit IS DISTINCT FROM d.canonical_unit OR
      (NEW.normalization_rule IS NOT NULL AND NEW.normalization_rule <> 'IDENTITY_V1') THEN
     RAISE EXCEPTION 'P0 accepts canonical units only: conversion requires a validated migration' USING ERRCODE = '23514';
   END IF;
 ELSIF NEW.source_unit IS NOT NULL OR NEW.normalization_rule IS NOT NULL THEN
   RAISE EXCEPTION 'Non-numeric channel has no unit/conversion' USING ERRCODE = '23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER channel_unit BEFORE INSERT ON source_channel FOR EACH ROW EXECUTE FUNCTION check_channel_unit();

CREATE FUNCTION check_measurement_context() RETURNS trigger LANGUAGE plpgsql SET search_path = siip, public AS $$
DECLARE d measurement_definition; c source_channel; receipt_outcome text;
BEGIN
 SELECT outcome INTO receipt_outcome FROM ingestion_receipt WHERE id = NEW.ingestion_receipt_id;
 IF receipt_outcome IS DISTINCT FROM 'ACCEPTED' THEN
   RAISE EXCEPTION 'Measurement requires an ACCEPTED receipt' USING ERRCODE = '23514';
 END IF;
 SELECT md.* INTO d FROM sensor s JOIN measurement_definition md ON md.id = s.measurement_definition_id WHERE s.id = NEW.sensor_id;
 SELECT * INTO c FROM source_channel WHERE id = NEW.source_channel_id;
 IF NEW.quality_status = 'VALID' THEN
   IF NEW.value_kind = 'ENUM' AND NOT (d.allowed_values ? NEW.value_enum) THEN
     RAISE EXCEPTION 'Unknown enum value' USING ERRCODE = '23514';
   END IF;
   IF NEW.value_kind = 'NUMERIC' AND NEW.source_unit IS DISTINCT FROM c.source_unit THEN
     RAISE EXCEPTION 'Unit mismatch: preserve raw value as INVALID' USING ERRCODE = '23514';
   END IF;
 END IF;
 IF NEW.value_kind <> 'NUMERIC' AND NEW.source_unit IS NOT NULL THEN
   RAISE EXCEPTION 'Non-numeric value has no source unit' USING ERRCODE = '23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER measurement_context BEFORE INSERT ON sensor_measurement FOR EACH ROW EXECUTE FUNCTION check_measurement_context();
