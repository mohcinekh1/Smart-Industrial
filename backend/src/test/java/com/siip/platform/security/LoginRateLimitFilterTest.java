package com.siip.platform.security;

import static org.assertj.core.api.Assertions.*;
import java.time.Duration;
import java.util.concurrent.atomic.AtomicLong;
import java.util.stream.IntStream;
import org.junit.jupiter.api.Test;

class LoginRateLimitFilterTest {
    @Test void limitsByAddressAndStartsANewWindowAfterExpiry() {
        var clock=new AtomicLong(1);
        var filter=new LoginRateLimitFilter(2,60,clock::get);
        assertThat(filter.allow("one")).isTrue();
        assertThat(filter.allow("one")).isTrue();
        assertThat(filter.allow("one")).isFalse();
        assertThat(filter.allow("two")).isTrue();
        clock.addAndGet(Duration.ofSeconds(60).toNanos());
        assertThat(filter.allow("one")).isTrue();
    }

    @Test void simultaneousAttemptsCannotExceedTheLimit() {
        var filter=new LoginRateLimitFilter(25,60,() -> 1L);
        long allowed=IntStream.range(0,200).parallel().filter(i -> filter.allow("one")).count();
        assertThat(allowed).isEqualTo(25);
    }

    @Test void memoryCapFailsClosedAndRecoversAfterWindowExpiry() {
        var clock=new AtomicLong(1);
        var filter=new LoginRateLimitFilter(1,60,clock::get);
        for (int i=0;i<8192;i++) assertThat(filter.allow("ip-"+i)).isTrue();
        assertThat(filter.allow("additional")).isFalse();
        clock.addAndGet(Duration.ofSeconds(60).toNanos());
        assertThat(filter.allow("additional")).isTrue();
    }
}
