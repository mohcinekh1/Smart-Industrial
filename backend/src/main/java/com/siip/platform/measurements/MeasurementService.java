package com.siip.platform.measurements;

import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Objects;
import java.util.UUID;

import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Internal bounded consultation. Authorization is a prerequisite for any API. */
@Service
@Transactional(readOnly = true)
public class MeasurementService {
    private static final Duration MAX_WINDOW = Duration.ofDays(31);
    private final MeasurementRepository repository;

    MeasurementService(MeasurementRepository repository) { this.repository = repository; }

    public record MeasurementView(Instant observedAt, Instant intervalEnd, String valueKind, Double valueNumeric,
        String valueEnum, Boolean valueBoolean, String qualityStatus, String qualityReason, String sourceUnit,
        String canonicalUnit, String aggregation, String sourceKind, String generationMethod, int sourceVersion) {}

    public record MeasurementPage(List<MeasurementView> items, Instant nextAfter) {}

    public MeasurementPage read(UUID installation, UUID source, UUID sensor, Instant from, Instant to,
                                Instant after, int size) {
        Objects.requireNonNull(installation, "installationId");
        Objects.requireNonNull(source, "sourceId");
        Objects.requireNonNull(sensor, "sensorId");
        Objects.requireNonNull(from, "from");
        Objects.requireNonNull(to, "to");
        if (!from.isBefore(to) || Duration.between(from,to).compareTo(MAX_WINDOW) > 0)
            throw new IllegalArgumentException("La période doit être positive et limitée à 31 jours");
        if (size < 1 || size > 500) throw new IllegalArgumentException("Taille de page entre 1 et 500");
        if (after != null && (after.isBefore(from) || !after.isBefore(to)))
            throw new IllegalArgumentException("Curseur hors période");
        if (!repository.contextExists(installation, source, sensor))
            throw new IllegalArgumentException("Source et capteur inconnus dans cette installation");
        var rows = repository.find(installation,source,sensor,from,to,after,size+1);
        boolean hasMore = rows.size() > size;
        var items = List.copyOf(hasMore ? rows.subList(0,size) : rows);
        return new MeasurementPage(items,hasMore ? items.get(items.size()-1).observedAt() : null);
    }
}
