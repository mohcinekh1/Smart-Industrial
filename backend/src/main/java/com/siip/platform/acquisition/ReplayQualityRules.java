package com.siip.platform.acquisition;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Pure rules for one bounded historical replay snapshot. */
final class ReplayQualityRules {
    record Point(Instant end, String quality) { }
    record Event(String code, Instant start, Instant end) { }
    record Assessment(int slots, int valid, int notReceived, int missing, int invalid,
                      int intervalMismatch, String freshness, List<Event> events) { }

    static Assessment assess(Instant start, Instant cutoff, int cadence, Map<Instant, Point> points) {
        for (Instant at : points.keySet()) {
            if (at.getNano()!=0 || Math.floorMod(at.getEpochSecond(),cadence)!=0)
                throw new IllegalStateException("Mesure non alignée : contrôle de qualité interrompu");
        }
        int slots=0, valid=0, absent=0, missing=0, invalid=0, mismatch=0;
        Instant lastValidEnd=null;
        List<Event> events=new ArrayList<>();
        for (Instant at=start; at.isBefore(cutoff); at=at.plusSeconds(cadence)) {
            slots++;
            Instant end=at.plusSeconds(cadence);
            Point point=points.get(at);
            String code=null;
            if (point==null) { absent++; code="REPLAY_SLOT_NOT_RECEIVED"; }
            else if (!end.equals(point.end())) { mismatch++; code="REPLAY_INTERVAL_MISMATCH"; }
            else if ("MISSING".equals(point.quality())) { missing++; code="REPLAY_VALUE_MISSING"; }
            else if (!"VALID".equals(point.quality())) { invalid++; code="REPLAY_VALUE_INVALID"; }
            else { valid++; lastValidEnd=end; }
            if (code!=null) events.add(new Event(code,at,end));
        }
        String freshness;
        if (lastValidEnd==null) {
            freshness="NO_VALID_VALUE";
            events.add(new Event("REPLAY_NO_VALID_VALUE",start,cutoff));
        } else if (cutoff.isAfter(lastValidEnd.plusSeconds(cadence))) {
            freshness="STALE";
            events.add(new Event("REPLAY_STALE",lastValidEnd.plusSeconds(cadence),cutoff));
        } else freshness="FRESH";
        return new Assessment(slots,valid,absent,missing,invalid,mismatch,freshness,List.copyOf(events));
    }
}
