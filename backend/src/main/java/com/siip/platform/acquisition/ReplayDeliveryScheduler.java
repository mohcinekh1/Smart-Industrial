package com.siip.platform.acquisition;

import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.context.annotation.Configuration;
import org.springframework.context.annotation.Profile;
import org.springframework.scheduling.annotation.EnableScheduling;
import org.springframework.scheduling.annotation.Scheduled;

@Configuration
@EnableScheduling
@Profile("mqtt-watch-local")
public class ReplayDeliveryScheduler {
    private static final Logger LOG=LoggerFactory.getLogger(ReplayDeliveryScheduler.class);
    private final ReplayDeliveryWatch watch;
    public ReplayDeliveryScheduler(ReplayDeliveryWatch watch) { this.watch=watch; }
    @Scheduled(fixedDelayString="${siip.watch.poll-ms:10000}")
    public void check() {
        try {
            var result=watch.check();
            if (result.opened()>0 || result.closed()>0)
                LOG.info("Replay delivery state={} opened={} closed={}",result.state(),result.opened(),result.closed());
        } catch (RuntimeException ex) { LOG.error("Replay delivery check failed",ex); }
    }
}
