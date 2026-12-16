SET LOCAL search_path = siip, public;
-- Reference catalogue only: no installation, user, equipment or fabricated telemetry.
INSERT INTO industrial_domain(id, code, name, active) VALUES
 ('00000000-0000-0000-0000-000000000001','SOLAR_PV','Solaire photovoltaïque',true),
 ('00000000-0000-0000-0000-000000000002','WIND','Éolien',false);
INSERT INTO app_role(id, code, name, scope) VALUES
 ('00000000-0000-0000-0000-000000000011','PLATFORM_ADMIN','Administrateur de plateforme','PLATFORM'),
 ('00000000-0000-0000-0000-000000000012','MAINTENANCE_MANAGER','Responsable de maintenance','INSTALLATION'),
 ('00000000-0000-0000-0000-000000000013','OPERATOR','Opérateur / technicien','INSTALLATION');
