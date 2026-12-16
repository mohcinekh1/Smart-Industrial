SET LOCAL search_path = siip, public;

ALTER TABLE diagnostic_analysis ADD CONSTRAINT diagnostic_analysis_context UNIQUE(id,installation_id);

CREATE TABLE diagnostic_alert (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 installation_id uuid NOT NULL REFERENCES installation(id),
 analysis_id uuid NOT NULL,
 evidence_key text NOT NULL CHECK(evidence_key ~ '^[a-f0-9]{64}$'),
 rule_version text NOT NULL DEFAULT 'human-review-pvdaq-anomaly-v1' CHECK(rule_version='human-review-pvdaq-anomaly-v1'),
 status text NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','ACKNOWLEDGED','CLOSED')),
 created_by uuid NOT NULL REFERENCES app_user(id),
 creation_comment text NOT NULL CHECK(length(btrim(creation_comment)) BETWEEN 10 AND 2000),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 version integer NOT NULL DEFAULT 0 CHECK(version>=0),
 UNIQUE(id,installation_id), UNIQUE(installation_id,evidence_key),
 FOREIGN KEY(analysis_id,installation_id) REFERENCES diagnostic_analysis(id,installation_id)
);
CREATE INDEX diagnostic_alert_history ON diagnostic_alert(installation_id,created_at DESC,id DESC);

CREATE TABLE maintenance_intervention (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 installation_id uuid NOT NULL REFERENCES installation(id),
 alert_id uuid NOT NULL,
 created_by uuid NOT NULL REFERENCES app_user(id),
 request_key uuid NOT NULL, request_sha256 text NOT NULL CHECK(request_sha256 ~ '^[a-f0-9]{64}$'),
 title text NOT NULL CHECK(length(btrim(title)) BETWEEN 5 AND 160),
 description text NOT NULL CHECK(length(btrim(description)) BETWEEN 10 AND 3000),
 assignee_id uuid NOT NULL REFERENCES app_user(id),
 scheduled_at timestamptz NOT NULL,
 status text NOT NULL DEFAULT 'PLANNED' CHECK(status IN ('PLANNED','IN_PROGRESS','COMPLETED','CANCELLED')),
 report text CHECK(report IS NULL OR length(btrim(report)) BETWEEN 10 AND 3000),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 version integer NOT NULL DEFAULT 0 CHECK(version>=0),
 UNIQUE(installation_id,created_by,request_key),
 FOREIGN KEY(alert_id,installation_id) REFERENCES diagnostic_alert(id,installation_id),
 CHECK(status<>'COMPLETED' OR report IS NOT NULL)
);
CREATE UNIQUE INDEX maintenance_one_active ON maintenance_intervention(alert_id) WHERE status IN ('PLANNED','IN_PROGRESS');
CREATE INDEX maintenance_history ON maintenance_intervention(installation_id,created_at DESC,id DESC);
CREATE INDEX audit_workflow_reference ON audit_event(installation_id,target_type,(target_reference->>'id'),occurred_at DESC,id DESC);

CREATE FUNCTION protect_workflow_provenance() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Workflow history cannot be deleted' USING ERRCODE='55000'; END IF;
 IF TG_TABLE_NAME='diagnostic_alert' THEN
  IF (to_jsonb(NEW)-ARRAY['status','updated_at','version']) IS DISTINCT FROM (to_jsonb(OLD)-ARRAY['status','updated_at','version']) THEN
   RAISE EXCEPTION 'Alert provenance is immutable' USING ERRCODE='55000';
  END IF;
 ELSE
  IF (to_jsonb(NEW)-ARRAY['status','report','updated_at','version']) IS DISTINCT FROM (to_jsonb(OLD)-ARRAY['status','report','updated_at','version']) THEN
   RAISE EXCEPTION 'Intervention provenance is immutable' USING ERRCODE='55000';
  END IF;
 END IF;
 IF NEW.version<>OLD.version+1 THEN RAISE EXCEPTION 'Workflow version must advance by one' USING ERRCODE='55000'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER diagnostic_alert_provenance BEFORE UPDATE OR DELETE ON diagnostic_alert FOR EACH ROW EXECUTE FUNCTION protect_workflow_provenance();
CREATE TRIGGER maintenance_provenance BEFORE UPDATE OR DELETE ON maintenance_intervention FOR EACH ROW EXECUTE FUNCTION protect_workflow_provenance();
