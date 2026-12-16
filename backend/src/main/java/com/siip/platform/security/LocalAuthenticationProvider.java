package com.siip.platform.security;

import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.authentication.AuthenticationProvider;
import org.springframework.security.authentication.BadCredentialsException;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Component;

@Component
public class LocalAuthenticationProvider implements AuthenticationProvider {
    private final JdbcTemplate jdbc;
    private final PasswordEncoder encoder;
    private final String dummyHash;

    public LocalAuthenticationProvider(JdbcTemplate jdbc, PasswordEncoder encoder) {
        this.jdbc=jdbc;
        this.encoder=encoder;
        this.dummyHash=encoder.encode(UUID.randomUUID().toString());
    }

    @Override public Authentication authenticate(Authentication request) {
        String email=request.getName().strip().toLowerCase(Locale.ROOT);
        String password=request.getCredentials() instanceof String s ? s : "";
        boolean validLength=!password.isEmpty() && password.getBytes(StandardCharsets.UTF_8).length<=72;
        if (email.length()>254) email="";
        var rows=jdbc.query("""
            SELECT u.id,u.status,u.session_version,c.password_hash,c.password_version,c.credential_id
            FROM siip.app_user u JOIN siip.user_credential c ON c.user_id=u.id WHERE u.normalized_email=?
            """,(rs,n) -> new Account(rs.getObject("id",UUID.class),rs.getString("status"),
                                      rs.getString("password_hash"),rs.getInt("password_version"),rs.getObject("credential_id",UUID.class),rs.getInt("session_version")),email);
        Account account=rows.isEmpty() ? null : rows.getFirst();
        // Check a BCrypt hash even for an unknown email, then return the same error.
        boolean matches=encoder.matches(validLength ? password : "invalid", account==null ? dummyHash : account.hash());
        if (account==null || !validLength || !matches || !"ACTIVE".equals(account.status()))
            throw new BadCredentialsException("Identifiants invalides");
        var principal=new SessionUser(account.id(),account.hash(),account.version(),account.credentialId(),account.sessionVersion());
        return UsernamePasswordAuthenticationToken.authenticated(principal,null,principal.getAuthorities());
    }

    @Override public boolean supports(Class<?> type) { return UsernamePasswordAuthenticationToken.class.isAssignableFrom(type); }
    private record Account(UUID id,String status,String hash,int version,UUID credentialId,int sessionVersion) {}
}
