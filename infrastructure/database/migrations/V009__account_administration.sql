SET LOCAL search_path = siip, public;
ALTER TABLE app_user
 ADD COLUMN version integer NOT NULL DEFAULT 0 CHECK(version>=0),
 ADD COLUMN session_version integer NOT NULL DEFAULT 1 CHECK(session_version>0),
 ADD COLUMN created_by uuid REFERENCES app_user(id),
 ADD COLUMN creation_key uuid,
 ADD COLUMN creation_fingerprint text CHECK(creation_fingerprint ~ '^[a-f0-9]{64}$'),
 ADD CONSTRAINT account_creation_key UNIQUE(created_by,creation_key),
 ADD CONSTRAINT account_creation_provenance CHECK(
   (created_by IS NULL AND creation_key IS NULL AND creation_fingerprint IS NULL)
   OR (created_by IS NOT NULL AND creation_key IS NOT NULL AND creation_fingerprint IS NOT NULL));
CREATE INDEX audit_account_history ON audit_event((target_reference->>'id'),occurred_at DESC,id DESC) WHERE target_type='USER_ACCOUNT';
