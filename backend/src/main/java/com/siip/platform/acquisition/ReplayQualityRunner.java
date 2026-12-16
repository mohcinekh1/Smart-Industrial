package com.siip.platform.acquisition;

import java.time.Instant;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;
import tools.jackson.databind.json.JsonMapper;

/** Explicit one-shot command; no scheduler and no HTTP endpoint. */
@Component
@Profile("mqtt-quality-local")
public class ReplayQualityRunner implements ApplicationRunner {
    private final ReplayQualityService quality;
    private final Instant start, cutoff;
    public ReplayQualityRunner(ReplayQualityService quality, @Value("${siip.quality.start}") Instant start,
                               @Value("${siip.quality.cutoff}") Instant cutoff) {
        this.quality=quality; this.start=start; this.cutoff=cutoff;
    }
    @Override public void run(ApplicationArguments args) {
        System.out.println("REPLAY_QUALITY_RESULT="+JsonMapper.builder().build().writeValueAsString(quality.evaluate(start,cutoff)));
    }
}
