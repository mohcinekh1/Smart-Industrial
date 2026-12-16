package com.siip.platform.security;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;
import java.util.function.LongSupplier;
import org.springframework.web.filter.OncePerRequestFilter;

/** Local, bounded per-IP login throttle. Never trusts forwarded headers. */
public final class LoginRateLimitFilter extends OncePerRequestFilter {
    private static final int MAX_ADDRESSES=8192;
    private final int limit;
    private final long windowNanos;
    private final long windowSeconds;
    private final LongSupplier ticker;
    private final Map<String,Window> windows=new HashMap<>();

    public LoginRateLimitFilter(int limit,long windowSeconds) {
        this(limit,windowSeconds,System::nanoTime);
    }

    LoginRateLimitFilter(int limit,long windowSeconds,LongSupplier ticker) {
        if (limit<1 || limit>1000 || windowSeconds<1 || windowSeconds>3600) throw new IllegalArgumentException("Invalid login throttle configuration");
        this.limit=limit;
        this.windowSeconds=windowSeconds;
        this.windowNanos=Duration.ofSeconds(windowSeconds).toNanos();
        this.ticker=java.util.Objects.requireNonNull(ticker);
    }

    @Override protected void doFilterInternal(HttpServletRequest req,HttpServletResponse res,FilterChain chain)
        throws ServletException,IOException {
        if ("POST".equals(req.getMethod()) && "/api/security/login".equals(req.getServletPath()) && !allow(req.getRemoteAddr())) {
            res.setStatus(429);
            res.setHeader("Retry-After",Long.toString(windowSeconds));
            res.setHeader("Cache-Control","no-store");
            return;
        }
        chain.doFilter(req,res);
    }

    synchronized boolean allow(String address) {
        long now=ticker.getAsLong();
        Window window=windows.get(address);
        if (window==null || now-window.start()>=windowNanos) {
            if (windows.size()>=MAX_ADDRESSES) {
                windows.entrySet().removeIf(entry -> now-entry.getValue().start()>=windowNanos);
                if (windows.size()>=MAX_ADDRESSES && window==null) return false;
            }
            windows.put(address,new Window(now,1));
            return true;
        }
        if (window.count()>=limit) return false;
        windows.put(address,new Window(window.start(),window.count()+1));
        return true;
    }
    private record Window(long start,int count) {}
}
