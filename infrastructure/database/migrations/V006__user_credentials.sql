SET LOCAL search_path = siip, public;
-- No default accounts or passwords. Credentials are separate from the public identity.
CREATE TABLE user_credential (
 user_id uuid PRIMARY KEY REFERENCES app_user(id),
 credential_id uuid NOT NULL DEFAULT gen_random_uuid() UNIQUE,
 password_hash text NOT NULL CHECK (password_hash ~ '^\{bcrypt\}\$2[aby]\$12\$[./A-Za-z0-9]{53}$'),
 password_version integer NOT NULL DEFAULT 1 CHECK (password_version > 0),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE FUNCTION check_credential_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF NEW.user_id <> OLD.user_id OR NEW.credential_id <> OLD.credential_id OR NEW.password_hash = OLD.password_hash OR NEW.password_version <> OLD.password_version + 1 THEN
   RAISE EXCEPTION 'Credential changes require a new hash and incremented version' USING ERRCODE='23514';
 END IF;
 NEW.updated_at := clock_timestamp();
 RETURN NEW;
END $$;
CREATE TRIGGER credential_update BEFORE UPDATE ON user_credential FOR EACH ROW EXECUTE FUNCTION check_credential_update();
