package com.siip.platform.api;

import com.siip.platform.security.SessionUser;
import jakarta.annotation.PreDestroy;
import jakarta.servlet.http.HttpSession;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Instant;
import java.util.HexFormat;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.core.context.SecurityContext;
import org.springframework.security.web.context.HttpSessionSecurityContextRepository;
import org.springframework.stereotype.Service;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;
import tools.jackson.databind.json.JsonMapper;

/** Bounded local single-instance invalidation stream. SQL snapshots contain committed data only. */
@Service
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class MonitorEventStream {
    private static final Logger LOG=LoggerFactory.getLogger(MonitorEventStream.class);
    private static final int MAX_STREAMS=8;
    private final AtomicInteger active=new AtomicInteger();
    private final ScheduledExecutorService executor=Executors.newScheduledThreadPool(4, task -> {
        var thread=new Thread(task,"siip-monitor-stream"); thread.setDaemon(true); return thread;
    });
    private final InstallationReadService reads;
    private final JdbcTemplate jdbc;
    private final JsonMapper mapper=JsonMapper.builder().build();
    public MonitorEventStream(InstallationReadService reads,JdbcTemplate jdbc) { this.reads=reads; this.jdbc=jdbc; }

    public record MonitorEvent(String eventId,String entityVersion,Instant occurredAt,String sourceKind,String qualityStatus,
                               UUID correlationId,UUID installationId,UUID equipmentId,UUID sensorId,UUID sourceId) { }
    public static final class CapacityException extends RuntimeException { }

    public SseEmitter open(SessionUser user,HttpSession session,UUID site,UUID equipment,UUID sensor,UUID source) {
        // Check access and context synchronously before allocating an async connection.
        reads.monitorSnapshot(user.userId(),site,equipment,sensor,source);
        if (session==null) throw new IllegalStateException("Session absente");
        if (active.incrementAndGet()>MAX_STREAMS) { active.decrementAndGet(); throw new CapacityException(); }
        var emitter=new SseEmitter(120_000L);
        var closed=new AtomicBoolean();
        var future=new AtomicReference<ScheduledFuture<?>>();
        Runnable cleanup=() -> {
            if (closed.compareAndSet(false,true)) {
                var scheduled=future.get(); if (scheduled!=null) scheduled.cancel(false);
                active.decrementAndGet();
            }
        };
        emitter.onCompletion(cleanup);
        emitter.onTimeout(() -> { cleanup.run(); emitter.complete(); });
        emitter.onError(error -> cleanup.run());
        var correlationId=UUID.randomUUID();
        var previous=new AtomicReference<String>();
        Runnable tick=() -> {
            if (closed.get()) return;
            try {
                if (!sessionStillValid(session,user)) {
                    emitter.send(SseEmitter.event().name("access_revoked").data("session_or_access_changed"));
                    cleanup.run(); emitter.complete(); return;
                }
                var snapshot=reads.monitorSnapshot(user.userId(),site,equipment,sensor,source);
                var event=event(snapshot,correlationId);
                if (!event.eventId().equals(previous.get())) {
                    emitter.send(SseEmitter.event().name("snapshot_changed").id(event.eventId()).reconnectTime(5000).data(event));
                    previous.set(event.eventId());
                } else emitter.send(SseEmitter.event().name("heartbeat").data(snapshot.snapshotAt().toString()));
            } catch (org.springframework.security.access.AccessDeniedException denied) {
                try { emitter.send(SseEmitter.event().name("access_revoked").data("session_or_access_changed")); }
                catch (Exception ignored) { /* already disconnected */ }
                cleanup.run(); emitter.complete();
            } catch (Exception ex) {
                LOG.warn("Monitor stream ended: {}",ex.getClass().getSimpleName());
                cleanup.run(); emitter.complete();
            }
        };
        try {
            var scheduled=executor.scheduleWithFixedDelay(tick,0,2,TimeUnit.SECONDS);
            future.set(scheduled);
            if (closed.get()) scheduled.cancel(false);
            return emitter;
        } catch (RuntimeException error) { cleanup.run(); throw error; }
    }

    private boolean sessionStillValid(HttpSession session,SessionUser user) {
        try {
            Object value=session.getAttribute(HttpSessionSecurityContextRepository.SPRING_SECURITY_CONTEXT_KEY);
            if (!(value instanceof SecurityContext context) || context.getAuthentication()==null
                    || !context.getAuthentication().isAuthenticated()
                    || !(context.getAuthentication().getPrincipal() instanceof SessionUser current)
                    || !current.userId().equals(user.userId()) || !current.credentialId().equals(user.credentialId())
                    || current.credentialVersion()!=user.credentialVersion()) return false;
            int idle=session.getMaxInactiveInterval();
            if (idle>0 && System.currentTimeMillis()-session.getLastAccessedTime()>=idle*1000L) return false;
            return Boolean.TRUE.equals(jdbc.queryForObject("""
                SELECT EXISTS(SELECT 1 FROM siip.app_user u JOIN siip.user_credential c ON c.user_id=u.id
                WHERE u.id=? AND u.status='ACTIVE' AND c.password_version=? AND c.credential_id=?)
                """,Boolean.class,user.userId(),user.credentialVersion(),user.credentialId()));
        } catch (IllegalStateException invalidated) { return false; }
    }

    MonitorEvent event(InstallationReadService.MonitorSnapshotDto s,UUID correlationId) throws Exception {
        // snapshotAt is deliberately excluded so heartbeats are not mistaken for changed data.
        var stable=new InstallationReadService.MonitorSnapshotDto(s.installationId(),s.equipmentId(),s.sensorId(),s.sourceId(),
            Instant.EPOCH,s.sourceKind(),s.generationMethod(),s.canonicalUnit(),s.expectedIntervalSeconds(),s.sourceActive(),s.sensorActive(),s.observation());
        String id=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(mapper.writeValueAsString(stable).getBytes(StandardCharsets.UTF_8)));
        String version=s.observation()==null ? null : s.observation().observedAt().toString();
        String quality=s.observation()==null ? null : s.observation().qualityStatus();
        return new MonitorEvent(id,version,s.snapshotAt(),s.sourceKind(),quality,correlationId,
            s.installationId(),s.equipmentId(),s.sensorId(),s.sourceId());
    }
    @PreDestroy void shutdown() { executor.shutdownNow(); }
}
