CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE SCHEMA siip;
SET LOCAL search_path = siip, public;

CREATE TABLE industrial_domain (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 code text NOT NULL UNIQUE CHECK (btrim(code) <> ''),
 name text NOT NULL CHECK (btrim(name) <> ''),
 active boolean NOT NULL DEFAULT false,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE installation (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 domain_id uuid NOT NULL REFERENCES industrial_domain(id),
 code text NOT NULL CHECK (btrim(code) <> ''),
 name text NOT NULL CHECK (btrim(name) <> ''),
 time_zone text NOT NULL,
 profile_code text NOT NULL CHECK (btrim(profile_code) <> ''),
 profile_version integer NOT NULL CHECK (profile_version > 0),
 active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (domain_id, code), UNIQUE (id, domain_id)
);
CREATE TABLE equipment_type (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 domain_id uuid NOT NULL REFERENCES industrial_domain(id),
 code text NOT NULL CHECK (btrim(code) <> ''),
 name text NOT NULL CHECK (btrim(name) <> ''),
 configuration_schema jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(configuration_schema) = 'object'),
 active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (domain_id, code), UNIQUE (id, domain_id)
);
CREATE TABLE equipment (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 installation_id uuid NOT NULL, domain_id uuid NOT NULL, equipment_type_id uuid NOT NULL,
 code text NOT NULL CHECK (btrim(code) <> ''),
 name text NOT NULL CHECK (btrim(name) <> ''),
 external_id text,
 parameters jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(parameters) = 'object'),
 active boolean NOT NULL DEFAULT true,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (installation_id, code), UNIQUE (id, installation_id, domain_id), UNIQUE (id, installation_id),
 FOREIGN KEY (installation_id, domain_id) REFERENCES installation(id, domain_id),
 FOREIGN KEY (equipment_type_id, domain_id) REFERENCES equipment_type(id, domain_id)
);
CREATE TABLE component (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 equipment_id uuid NOT NULL REFERENCES equipment(id),
 code text NOT NULL CHECK (btrim(code) <> ''),
 name text NOT NULL CHECK (btrim(name) <> ''),
 component_type_code text NOT NULL CHECK (btrim(component_type_code) <> ''),
 active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (equipment_id, code), UNIQUE (id, equipment_id)
);

-- Immutable helper used by a CHECK: no cross-table lookup.
CREATE FUNCTION is_enum_list(v jsonb) RETURNS boolean LANGUAGE sql IMMUTABLE STRICT AS $$
 SELECT CASE WHEN jsonb_typeof(v) <> 'array' THEN false ELSE
   jsonb_array_length(v) > 0
   AND NOT EXISTS (SELECT FROM jsonb_array_elements(v) e
                   WHERE jsonb_typeof(e) <> 'string' OR btrim(e #>> '{}') = '')
   AND (SELECT count(*) = count(DISTINCT e) FROM jsonb_array_elements(v) e)
 END
$$;
CREATE TABLE measurement_definition (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), domain_id uuid NOT NULL REFERENCES industrial_domain(id),
 code text NOT NULL CHECK (btrim(code) <> ''), version integer NOT NULL CHECK (version > 0),
 name text NOT NULL CHECK (btrim(name) <> ''),
 value_kind text NOT NULL CHECK (value_kind IN ('NUMERIC','ENUM','BOOLEAN')),
 dimension text NOT NULL CHECK (btrim(dimension) <> ''), canonical_unit text,
 aggregation text NOT NULL CHECK (aggregation IN ('INSTANT','MEAN','SUM','MIN','MAX','COUNTER','SOURCE_REPORTED')),
 allowed_values jsonb, created_at timestamptz NOT NULL DEFAULT now(),
 CONSTRAINT definition_unit CHECK (CASE WHEN value_kind = 'NUMERIC'
   THEN canonical_unit IS NOT NULL AND btrim(canonical_unit) <> '' ELSE canonical_unit IS NULL END),
 CONSTRAINT definition_enum CHECK (CASE WHEN value_kind = 'ENUM'
   THEN allowed_values IS NOT NULL AND is_enum_list(allowed_values) ELSE allowed_values IS NULL END),
 UNIQUE (domain_id, code, version), UNIQUE (id, domain_id, value_kind)
);
CREATE TABLE sensor (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), installation_id uuid NOT NULL, domain_id uuid NOT NULL,
 equipment_id uuid NOT NULL, component_id uuid, measurement_definition_id uuid NOT NULL,
 value_kind text NOT NULL,
 code text NOT NULL CHECK (btrim(code) <> ''), name text NOT NULL CHECK (btrim(name) <> ''),
 instrument_reference text, expected_interval_seconds integer CHECK (expected_interval_seconds > 0),
 active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (installation_id, code), UNIQUE (id, installation_id), UNIQUE (id, installation_id, value_kind),
 FOREIGN KEY (equipment_id, installation_id, domain_id) REFERENCES equipment(id, installation_id, domain_id),
 FOREIGN KEY (component_id, equipment_id) REFERENCES component(id, equipment_id),
 FOREIGN KEY (measurement_definition_id, domain_id, value_kind) REFERENCES measurement_definition(id, domain_id, value_kind)
);
CREATE TABLE data_source (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), installation_id uuid NOT NULL REFERENCES installation(id),
 code text NOT NULL CHECK (btrim(code) <> ''), configuration_version integer NOT NULL CHECK (configuration_version > 0),
 source_kind text NOT NULL, generation_method text NOT NULL, timestamp_time_zone text NOT NULL,
 source_reference text, dataset_version text, license text,
 metadata jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(metadata) = 'object'),
 active boolean NOT NULL DEFAULT true, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (installation_id, code, configuration_version), UNIQUE (id, installation_id),
 CONSTRAINT source_origin CHECK (
   (source_kind = 'PHYSICAL' AND generation_method = 'NOT_APPLICABLE') OR
   (source_kind = 'PUBLIC_DATASET' AND generation_method = 'DATASET_REPLAY') OR
   (source_kind = 'DEMO' AND generation_method = 'DEMO_FIXTURE') OR
   (source_kind = 'SIMULATED' AND generation_method IN ('PHYSICS_MODEL','ARTIFICIAL_SIGNAL'))),
 CONSTRAINT public_dataset_provenance CHECK (source_kind <> 'PUBLIC_DATASET' OR
   (source_reference IS NOT NULL AND btrim(source_reference) <> '' AND dataset_version IS NOT NULL
    AND btrim(dataset_version) <> '' AND license IS NOT NULL AND btrim(license) <> '')),
 CONSTRAINT simulated_provenance CHECK (source_kind <> 'SIMULATED' OR
   (source_reference IS NOT NULL AND btrim(source_reference) <> '' AND dataset_version IS NOT NULL AND btrim(dataset_version) <> ''))
);
CREATE TABLE source_channel (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), installation_id uuid NOT NULL,
 data_source_id uuid NOT NULL, sensor_id uuid NOT NULL,
 external_signal text NOT NULL CHECK (btrim(external_signal) <> ''),
 source_unit text, normalization_rule text, created_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE (data_source_id, external_signal), UNIQUE (data_source_id, sensor_id),
 UNIQUE (id, data_source_id, sensor_id, installation_id),
 FOREIGN KEY (data_source_id, installation_id) REFERENCES data_source(id, installation_id),
 FOREIGN KEY (sensor_id, installation_id) REFERENCES sensor(id, installation_id)
);
CREATE TABLE ingestion_receipt (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), installation_id uuid NOT NULL, data_source_id uuid NOT NULL,
 message_id text NOT NULL CHECK (btrim(message_id) <> '' AND octet_length(message_id) <= 256),
 payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
 payload_content bytea NOT NULL CHECK (octet_length(payload_content) <= 1048576),
 received_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 outcome text NOT NULL CHECK (outcome IN ('ACCEPTED','REJECTED')), rejection_code text,
 CONSTRAINT receipt_digest CHECK (payload_sha256 = encode(public.digest(payload_content, 'sha256'), 'hex')),
 CONSTRAINT receipt_rejection CHECK (CASE WHEN outcome = 'REJECTED'
   THEN rejection_code IS NOT NULL AND btrim(rejection_code) <> '' ELSE rejection_code IS NULL END),
 UNIQUE (data_source_id, message_id), UNIQUE (id, data_source_id, installation_id),
 FOREIGN KEY (data_source_id, installation_id) REFERENCES data_source(id, installation_id)
);
CREATE TABLE sensor_measurement (
 source_channel_id uuid NOT NULL, observed_at timestamptz NOT NULL, interval_end timestamptz,
 installation_id uuid NOT NULL, data_source_id uuid NOT NULL, sensor_id uuid NOT NULL,
 ingestion_receipt_id uuid NOT NULL, value_kind text NOT NULL,
 value_numeric double precision, value_enum text, value_boolean boolean,
 raw_value jsonb, source_unit text,
 quality_status text NOT NULL CHECK (quality_status IN ('VALID','MISSING','INVALID')), quality_reason text,
 PRIMARY KEY (source_channel_id, observed_at),
 CONSTRAINT measurement_interval CHECK (isfinite(observed_at) AND (interval_end IS NULL OR (isfinite(interval_end) AND interval_end > observed_at))),
 CONSTRAINT measurement_finite CHECK (value_numeric NOT IN ('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8)),
 CONSTRAINT measurement_quality CHECK (
  CASE WHEN quality_status = 'VALID' THEN
   quality_reason IS NULL AND num_nonnulls(value_numeric, value_enum, value_boolean) = 1 AND
   CASE value_kind WHEN 'NUMERIC' THEN value_numeric IS NOT NULL
     WHEN 'ENUM' THEN value_enum IS NOT NULL WHEN 'BOOLEAN' THEN value_boolean IS NOT NULL ELSE false END
  ELSE num_nonnulls(value_numeric, value_enum, value_boolean) = 0 AND quality_reason IS NOT NULL AND btrim(quality_reason) <> '' END),
 FOREIGN KEY (source_channel_id, data_source_id, sensor_id, installation_id) REFERENCES source_channel(id, data_source_id, sensor_id, installation_id),
 FOREIGN KEY (ingestion_receipt_id, data_source_id, installation_id) REFERENCES ingestion_receipt(id, data_source_id, installation_id),
 FOREIGN KEY (sensor_id, installation_id, value_kind) REFERENCES sensor(id, installation_id, value_kind)
);
SELECT public.create_hypertable('siip.sensor_measurement', public.by_range('observed_at', INTERVAL '7 days'));
CREATE INDEX measurement_sensor_time ON sensor_measurement(sensor_id, observed_at DESC);
CREATE INDEX measurement_installation_source_time ON sensor_measurement(installation_id, data_source_id, observed_at DESC);
CREATE INDEX measurement_receipt ON sensor_measurement(ingestion_receipt_id);

CREATE TABLE sensor_quality_event (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), installation_id uuid NOT NULL, sensor_id uuid NOT NULL, data_source_id uuid,
 code text NOT NULL CHECK (btrim(code) <> ''), started_at timestamptz NOT NULL, ended_at timestamptz,
 detected_at timestamptz NOT NULL DEFAULT clock_timestamp(), rule_version text NOT NULL CHECK (btrim(rule_version) <> ''),
 evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence) = 'object'),
 CHECK (ended_at >= started_at),
 FOREIGN KEY (sensor_id, installation_id) REFERENCES sensor(id, installation_id),
 FOREIGN KEY (data_source_id, installation_id) REFERENCES data_source(id, installation_id)
);
CREATE TABLE app_user (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 normalized_email text NOT NULL UNIQUE CHECK (normalized_email = lower(btrim(normalized_email)) AND normalized_email <> ''),
 display_name text NOT NULL CHECK (btrim(display_name) <> ''),
 status text NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','DISABLED')),
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE app_role (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), code text NOT NULL UNIQUE CHECK (btrim(code) <> ''),
 name text NOT NULL CHECK (btrim(name) <> ''), scope text NOT NULL CHECK (scope IN ('PLATFORM','INSTALLATION')),
 created_at timestamptz NOT NULL DEFAULT now(), UNIQUE (id, scope)
);
CREATE TABLE user_role (
 user_id uuid NOT NULL REFERENCES app_user(id), role_id uuid NOT NULL,
 role_scope text NOT NULL DEFAULT 'PLATFORM' CHECK (role_scope = 'PLATFORM'),
 granted_at timestamptz NOT NULL DEFAULT now(), revoked_at timestamptz, granted_by uuid REFERENCES app_user(id),
 PRIMARY KEY (user_id, role_id), CHECK (revoked_at >= granted_at),
 FOREIGN KEY (role_id, role_scope) REFERENCES app_role(id, scope)
);
CREATE TABLE installation_access (
 user_id uuid NOT NULL REFERENCES app_user(id), installation_id uuid NOT NULL REFERENCES installation(id), role_id uuid NOT NULL,
 role_scope text NOT NULL DEFAULT 'INSTALLATION' CHECK (role_scope = 'INSTALLATION'),
 granted_at timestamptz NOT NULL DEFAULT now(), revoked_at timestamptz, granted_by uuid REFERENCES app_user(id),
 PRIMARY KEY (user_id, installation_id, role_id), CHECK (revoked_at >= granted_at),
 FOREIGN KEY (role_id, role_scope) REFERENCES app_role(id, scope)
);
CREATE TABLE audit_event (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), installation_id uuid REFERENCES installation(id),
 actor_kind text NOT NULL CHECK (actor_kind IN ('USER','SYSTEM')), actor_user_id uuid REFERENCES app_user(id),
 action_code text NOT NULL CHECK (btrim(action_code) <> ''), target_type text NOT NULL CHECK (btrim(target_type) <> ''),
 target_reference jsonb NOT NULL CHECK (jsonb_typeof(target_reference) = 'object'),
 occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(), correlation_id uuid NOT NULL,
 details jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(details) = 'object'),
 CHECK ((actor_kind = 'USER' AND actor_user_id IS NOT NULL) OR (actor_kind = 'SYSTEM' AND actor_user_id IS NULL))
);
CREATE INDEX audit_context_time ON audit_event(installation_id, occurred_at DESC);
CREATE INDEX quality_sensor_time ON sensor_quality_event(sensor_id, started_at DESC);
-- Supplement indexes on referencing columns not covered by a leading PK/UNIQUE.
CREATE INDEX equipment_type_reference ON equipment(equipment_type_id, domain_id);
CREATE INDEX sensor_equipment_reference ON sensor(equipment_id, installation_id, domain_id);
CREATE INDEX sensor_component_reference ON sensor(component_id, equipment_id);
CREATE INDEX sensor_definition_reference ON sensor(measurement_definition_id, domain_id, value_kind);
CREATE INDEX source_channel_sensor_reference ON source_channel(sensor_id, installation_id);
CREATE INDEX quality_source_reference ON sensor_quality_event(data_source_id, installation_id);
CREATE INDEX user_role_role_reference ON user_role(role_id, role_scope);
CREATE INDEX user_role_author_reference ON user_role(granted_by);
CREATE INDEX access_installation_reference ON installation_access(installation_id);
CREATE INDEX access_role_reference ON installation_access(role_id, role_scope);
CREATE INDEX access_author_reference ON installation_access(granted_by);
CREATE INDEX audit_actor_reference ON audit_event(actor_user_id);
