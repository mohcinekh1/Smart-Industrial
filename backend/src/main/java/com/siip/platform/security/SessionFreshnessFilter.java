package com.siip.platform.security;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.authentication.AnonymousAuthenticationToken;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

/** Reject sessions whose account is disabled or whose credential has changed/deleted. */
public final class SessionFreshnessFilter extends OncePerRequestFilter {
    private final JdbcTemplate jdbc;
    public SessionFreshnessFilter(JdbcTemplate jdbc) { this.jdbc=jdbc; }

    @Override protected void doFilterInternal(HttpServletRequest request,HttpServletResponse response,FilterChain chain)
        throws ServletException,IOException {
        Authentication auth=SecurityContextHolder.getContext().getAuthentication();
        if (auth!=null && auth.isAuthenticated() && !(auth instanceof AnonymousAuthenticationToken)) {
            boolean valid=false;
            if (auth.getPrincipal() instanceof SessionUser user) {
                valid=Boolean.TRUE.equals(jdbc.queryForObject("""
                    SELECT EXISTS(SELECT 1 FROM siip.app_user u JOIN siip.user_credential c ON c.user_id=u.id
                    WHERE u.id=? AND u.status='ACTIVE' AND c.password_version=? AND c.credential_id=? AND u.session_version=?)
                    """,Boolean.class,user.userId(),user.credentialVersion(),user.credentialId(),user.sessionVersion()));
            }
            if (!valid) {
                var session=request.getSession(false);
                if (session!=null) session.invalidate();
                SecurityContextHolder.clearContext();
            }
        }
        chain.doFilter(request,response);
    }
}
