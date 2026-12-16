package com.siip.platform.security;

import java.nio.CharBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** One-time local bootstrap, never exposed over HTTP. */
@Service
public class BootstrapAdminService {
    private final JdbcTemplate jdbc;
    private final PasswordEncoder encoder;
    public BootstrapAdminService(JdbcTemplate jdbc, PasswordEncoder encoder) { this.jdbc=jdbc; this.encoder=encoder; }

    @Transactional
    public UUID createFirstAdmin(String suppliedEmail,String displayName,char[] password) {
        if (suppliedEmail==null || displayName==null || password==null) throw new IllegalArgumentException("Champs requis");
        String email=suppliedEmail.strip().toLowerCase(Locale.ROOT);
        String name=displayName.strip();
        int bytes=StandardCharsets.UTF_8.encode(CharBuffer.wrap(password)).remaining();
        if (email.length()>254 || !email.matches("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$") || name.isEmpty()
            || password.length<12 || bytes>72) throw new IllegalArgumentException("Adresse, nom ou longueur du mot de passe invalide");
        jdbc.execute("SELECT pg_advisory_xact_lock(20261203, 4)");
        Long count=jdbc.queryForObject("SELECT count(*) FROM siip.user_role g JOIN siip.app_role r ON r.id=g.role_id WHERE r.code='PLATFORM_ADMIN'",Long.class);
        if (count==null || count!=0) throw new IllegalStateException("Un administrateur a déjà été initialisé ; le bootstrap ne peut pas être réutilisé");
        UUID role=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='PLATFORM_ADMIN' AND scope='PLATFORM'",UUID.class);
        UUID id=UUID.randomUUID(), correlation=UUID.randomUUID();
        jdbc.update("INSERT INTO siip.app_user(id,normalized_email,display_name,status) VALUES(?,?,?,'ACTIVE')",id,email,name);
        jdbc.update("INSERT INTO siip.user_credential(user_id,password_hash) VALUES(?,?)",id,encoder.encode(CharBuffer.wrap(password)));
        jdbc.update("INSERT INTO siip.user_role(user_id,role_id) VALUES(?,?)",id,role);
        jdbc.update("""
            INSERT INTO siip.audit_event(actor_kind,action_code,target_type,target_reference,correlation_id,details)
            VALUES('SYSTEM','INITIAL_ADMIN_CREATED','app_user',jsonb_build_object('id',?::text),?,jsonb_build_object('source','local_bootstrap'))
            """,id.toString(),correlation);
        return id;
    }
}
