SET LOCAL search_path = siip, public;

-- Business history of requested executions, separate from scientific evaluation files.
-- installation_id is the authorization context; it is NOT the physical PV Reunion site.
CREATE TABLE diagnostic_analysis (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 installation_id uuid NOT NULL REFERENCES installation(id),
 requested_by uuid NOT NULL REFERENCES app_user(id),
 request_key uuid NOT NULL,
 request_sha256 text NOT NULL CHECK (request_sha256 ~ '^[a-f0-9]{64}$'),
 task text NOT NULL CHECK (task IN ('ANOMALY','CLASSIFICATION','FORECAST')),
 status text NOT NULL CHECK (status IN ('SUCCEEDED','ABSTAINED','FAILED')),
 input_scope text NOT NULL CHECK (input_scope IN ('PVDAQ_SITE','PV_REUNION_EXPERIMENT')),
 data_source_id uuid,
 dataset_reference text NOT NULL CHECK (btrim(dataset_reference)<>''),
 model_id text NOT NULL CHECK (btrim(model_id)<>''),
 model_sha256 text CHECK (model_sha256 ~ '^[a-f0-9]{64}$'),
 scientific_status text NOT NULL CHECK (btrim(scientific_status)<>''),
 reason text,
 started_at timestamptz NOT NULL,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 data_start timestamptz NOT NULL,
 data_end timestamptz NOT NULL CHECK (data_end>data_start),
 request_payload jsonb NOT NULL CHECK (jsonb_typeof(request_payload)='object' AND octet_length(request_payload::text)<=4096),
 input_snapshot jsonb NOT NULL CHECK (jsonb_typeof(input_snapshot)='object' AND octet_length(input_snapshot::text)<=65536),
 result_snapshot jsonb NOT NULL CHECK (jsonb_typeof(result_snapshot)='object' AND octet_length(result_snapshot::text)<=65536),
 input_sha256 text GENERATED ALWAYS AS (encode(public.digest(input_snapshot::text,'sha256'),'hex')) STORED,
 result_sha256 text GENERATED ALWAYS AS (encode(public.digest(result_snapshot::text,'sha256'),'hex')) STORED,
 schema_version integer NOT NULL DEFAULT 1 CHECK (schema_version=1),
 UNIQUE (installation_id,requested_by,request_key),
 FOREIGN KEY (data_source_id,installation_id) REFERENCES data_source(id,installation_id),
 CHECK ((task='CLASSIFICATION' AND input_scope='PV_REUNION_EXPERIMENT' AND data_source_id IS NULL)
     OR (task IN ('ANOMALY','FORECAST') AND input_scope='PVDAQ_SITE' AND data_source_id IS NOT NULL)),
 CHECK (status<>'SUCCEEDED' OR model_sha256 IS NOT NULL),
 CHECK ((status='SUCCEEDED' AND reason IS NULL) OR (status IN ('ABSTAINED','FAILED') AND reason IS NOT NULL AND btrim(reason)<>''))
);
CREATE INDEX diagnostic_analysis_history ON diagnostic_analysis(installation_id,recorded_at DESC,id DESC);
CREATE INDEX diagnostic_analysis_task_history ON diagnostic_analysis(installation_id,task,recorded_at DESC,id DESC);
CREATE INDEX diagnostic_analysis_status_history ON diagnostic_analysis(installation_id,status,recorded_at DESC,id DESC);

CREATE FUNCTION preserve_diagnostic_analysis() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 RAISE EXCEPTION 'Diagnostic analyses are immutable; append a new execution instead' USING ERRCODE='55000';
END $$;
CREATE TRIGGER diagnostic_analysis_immutable BEFORE UPDATE OR DELETE ON diagnostic_analysis
 FOR EACH ROW EXECUTE FUNCTION preserve_diagnostic_analysis();
