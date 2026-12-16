package com.siip.platform.acquisition;

import static org.assertj.core.api.Assertions.*;
import java.time.Instant;
import java.util.Map;
import org.junit.jupiter.api.Test;

class ReplayQualityRulesTest {
    private static final Instant START=Instant.parse("2024-01-01T00:00:00Z");
    private static final int STEP=900;
    private static Instant at(int slot) { return START.plusSeconds((long)slot*STEP); }
    private static ReplayQualityRules.Point p(int end, String status) { return new ReplayQualityRules.Point(at(end),status); }

    @Test void distinguishesMissingValueInvalidValueAndAbsentMessage() {
        var result=ReplayQualityRules.assess(START,at(5),STEP,Map.of(
            at(0),p(1,"VALID"), at(1),p(2,"MISSING"), at(2),p(3,"INVALID"), at(3),p(5,"VALID")));
        assertThat(result.slots()).isEqualTo(5);
        assertThat(result.valid()).isEqualTo(1);
        assertThat(result.missing()).isEqualTo(1);
        assertThat(result.invalid()).isEqualTo(1);
        assertThat(result.intervalMismatch()).isEqualTo(1);
        assertThat(result.notReceived()).isEqualTo(1);
        assertThat(result.freshness()).isEqualTo("STALE");
        assertThat(result.events()).extracting(ReplayQualityRules.Event::code).containsExactly(
            "REPLAY_VALUE_MISSING","REPLAY_VALUE_INVALID","REPLAY_INTERVAL_MISMATCH",
            "REPLAY_SLOT_NOT_RECEIVED","REPLAY_STALE");
    }

    @Test void usesBoundaryOfOneFullCadenceAndRecoversWhenValidPointArrives() {
        var old=Map.of(at(0),p(1,"VALID"));
        assertThat(ReplayQualityRules.assess(START,at(2),STEP,old).freshness()).isEqualTo("FRESH");
        assertThat(ReplayQualityRules.assess(START,at(3),STEP,old).freshness()).isEqualTo("STALE");
        var after=ReplayQualityRules.assess(START,at(3),STEP,Map.of(at(0),p(1,"VALID"),at(2),p(3,"VALID")));
        assertThat(after.freshness()).isEqualTo("FRESH");
        assertThat(after.notReceived()).isEqualTo(1);
    }

    @Test void noValidValueIsUnknownRatherThanPhysicalFailure() {
        var result=ReplayQualityRules.assess(START,at(2),STEP,Map.of(at(0),p(1,"MISSING")));
        assertThat(result.freshness()).isEqualTo("NO_VALID_VALUE");
        assertThat(result.events()).extracting(ReplayQualityRules.Event::code)
            .contains("REPLAY_VALUE_MISSING","REPLAY_SLOT_NOT_RECEIVED","REPLAY_NO_VALID_VALUE");
    }

    @Test void rejectsUnalignedObservation() {
        assertThatThrownBy(() -> ReplayQualityRules.assess(START,at(2),STEP,Map.of(START.plusSeconds(1),p(1,"VALID"))))
            .isInstanceOf(IllegalStateException.class);
    }
}
