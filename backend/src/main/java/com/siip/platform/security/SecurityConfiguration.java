package com.siip.platform.security;

import java.util.Map;

import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.security.config.Customizer;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.crypto.password.DelegatingPasswordEncoder;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.context.SecurityContextHolderFilter;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.http.HttpMethod;

@Configuration
public class SecurityConfiguration {

    @Bean PasswordEncoder passwordEncoder() {
        return new DelegatingPasswordEncoder("bcrypt",Map.of("bcrypt",new BCryptPasswordEncoder(12)));
    }

    @Bean
    @ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
    SecurityFilterChain securityFilterChain(HttpSecurity http,LocalAuthenticationProvider provider,JdbcTemplate jdbc,
        @Value("${siip.security.login-limit:20}") int loginLimit,
        @Value("${siip.security.login-window-seconds:60}") long loginWindowSeconds) throws Exception {
        http.authenticationProvider(provider)
            .addFilterAfter(new SessionFreshnessFilter(jdbc),SecurityContextHolderFilter.class)
            .addFilterBefore(new LoginRateLimitFilter(loginLimit,loginWindowSeconds),UsernamePasswordAuthenticationFilter.class)
            .authorizeHttpRequests(rules -> rules
                .requestMatchers("/api/security/csrf","/api/security/login").permitAll()
                .requestMatchers("/api/security/me","/api/security/admin-check","/api/security/installations/*/access").authenticated()
                .requestMatchers(HttpMethod.GET,"/api/admin/context","/api/admin/users","/api/admin/users/*","/api/admin/installations").authenticated()
                .requestMatchers(HttpMethod.POST,"/api/admin/users","/api/admin/users/*/profile","/api/admin/users/*/status","/api/admin/users/*/roles","/api/admin/users/*/sessions","/api/admin/users/*/password").authenticated()
                .requestMatchers(HttpMethod.GET,"/api/v1/installations/*/diagnostics/pv/context","/api/v1/installations/*/diagnostics/pv/laboratory").authenticated()
                .requestMatchers(HttpMethod.GET,"/api/v1/installations/*/diagnostics/history","/api/v1/installations/*/diagnostics/history/*").authenticated()
                .requestMatchers(HttpMethod.GET,"/api/v1/installations/*/workflow/access","/api/v1/installations/*/alerts","/api/v1/installations/*/alerts/*",
                    "/api/v1/installations/*/maintenance","/api/v1/installations/*/maintenance/*").authenticated()
                .requestMatchers(HttpMethod.POST,"/api/v1/installations/*/alerts","/api/v1/installations/*/alerts/*/actions",
                    "/api/v1/installations/*/maintenance","/api/v1/installations/*/maintenance/*/actions").authenticated()
                .requestMatchers(HttpMethod.POST,"/api/v1/installations/*/diagnostics/pv","/api/v1/installations/*/diagnostics/pv/classification","/api/v1/installations/*/diagnostics/pv/forecast").authenticated()
                .requestMatchers(HttpMethod.GET,"/api/v1/installations/*/simulation/solar/profile").authenticated()
                .requestMatchers(HttpMethod.POST,"/api/v1/installations/*/simulation/solar").authenticated()
                .requestMatchers(HttpMethod.GET,"/api/v1/installations/*/simulation/solar/panels/profile").authenticated()
                .requestMatchers(HttpMethod.POST,"/api/v1/installations/*/simulation/solar/panels").authenticated()
                .requestMatchers(HttpMethod.GET,"/api/v1/installations","/api/v1/installations/*",
                    "/api/v1/installations/*/equipment","/api/v1/installations/*/equipment/*/components",
                    "/api/v1/installations/*/equipment/*/sensors","/api/v1/installations/*/sources",
                    "/api/v1/installations/*/equipment/*/sensors/*/sources",
                    "/api/v1/installations/*/equipment/*/sensors/*/monitoring",
                    "/api/v1/installations/*/equipment/*/sensors/*/monitoring/events",
                    "/api/v1/installations/*/measurements").authenticated()
                .anyRequest().denyAll())
            .formLogin(form -> form.loginProcessingUrl("/api/security/login")
                .successHandler((req,res,auth) -> res.setStatus(204))
                .failureHandler((req,res,error) -> res.setStatus(401)))
            .logout(logout -> logout.logoutUrl("/api/security/logout")
                .logoutSuccessHandler((req,res,auth) -> res.setStatus(204)))
            .exceptionHandling(errors -> errors.authenticationEntryPoint((req,res,error) -> res.setStatus(401))
                .accessDeniedHandler((req,res,error) -> res.setStatus(403)))
            .requestCache(cache -> cache.disable())
            .csrf(Customizer.withDefaults());
        return http.build();
    }
}
