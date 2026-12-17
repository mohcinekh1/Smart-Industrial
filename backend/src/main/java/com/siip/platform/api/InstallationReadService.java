package com.siip.platform.api;

import com.siip.platform.catalog.CatalogService;
import com.siip.platform.measurements.MeasurementService;
import com.siip.platform.security.InstallationAccessPolicy;
import java.time.Instant;
import java.util.List;
import java.util.Objects;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** First business read flow; all entry points enforce the installation grant. */
@Service
@Transactional(readOnly=true)
public class InstallationReadService {
    private final InstallationAccessPolicy access;
    private final CatalogService catalog;
    private final MeasurementService measurements;
    private final JdbcTemplate jdbc;

    public InstallationReadService(InstallationAccessPolicy access,CatalogService catalog,MeasurementService measurements,JdbcTemplate jdbc) {
        this.access=access; this.catalog=catalog; this.measurements=measurements; this.jdbc=jdbc;
    }

    public record InstallationDto(UUID id,UUID domainId,String code,String name,String timeZone) {}
    public record EquipmentDto(UUID id,UUID typeId,String code,String name,boolean active) {}
    public record ComponentDto(UUID id,String code,String name,String typeCode,boolean active) {}
    public record SensorDto(UUID id,UUID componentId,String code,String name,String valueKind,String dimension,
                            String canonicalUnit,String aggregation,Integer expectedIntervalSeconds,boolean active) {}
    public record SourceDto(UUID id,String code,int version,String sourceKind,String generationMethod,String timestampTimeZone,boolean active) {}
    public record PageDto<T>(List<T> items,int page,int size) {}
    public record ObservationDto(Instant observedAt,Instant intervalEnd,String valueKind,Double valueNumeric,String valueEnum,
                                 Boolean valueBoolean,String qualityStatus,String qualityReason,String sourceUnit,String canonicalUnit,
                                 String aggregation,String sourceKind,String generationMethod,int sourceVersion) {}
    public record ObservationPageDto(UUID installationId,UUID sourceId,UUID sensorId,Instant from,Instant to,
                                     List<ObservationDto> items,Instant nextAfter) {}
    public record MonitorObservationDto(Instant observedAt,Instant intervalEnd,Instant receivedAt,Double valueNumeric,
                                        String valueEnum,Boolean valueBoolean,String qualityStatus,String qualityReason) {}
    public record MonitorSnapshotDto(UUID installationId,UUID equipmentId,UUID sensorId,UUID sourceId,Instant snapshotAt,
                                     String sourceKind,String generationMethod,String canonicalUnit,Integer expectedIntervalSeconds,
                                     boolean sourceActive,boolean sensorActive,MonitorObservationDto observation) {}

    public PageDto<InstallationDto> installations(UUID userId,int page,int size) {
        Objects.requireNonNull(userId,"userId");
        checkPage(page,size);
        var rows=jdbc.query("""
            SELECT i.id,i.domain_id,i.code,i.name,i.time_zone FROM siip.installation i
            JOIN siip.industrial_domain d ON d.id=i.domain_id
            WHERE i.active AND d.active AND d.code='SOLAR_PV' AND EXISTS (
              SELECT 1 FROM siip.installation_access a JOIN siip.app_role r ON r.id=a.role_id
              JOIN siip.app_user u ON u.id=a.user_id
              WHERE a.installation_id=i.id AND u.id=? AND u.status='ACTIVE'
                AND r.scope='INSTALLATION' AND r.code IN ('OPERATOR','MAINTENANCE_MANAGER')
                AND a.granted_at<=now() AND a.revoked_at IS NULL)
            ORDER BY i.code,i.id LIMIT ? OFFSET ?
            """,(rs,n)->new InstallationDto(rs.getObject("id",UUID.class),rs.getObject("domain_id",UUID.class),
                rs.getString("code"),rs.getString("name"),rs.getString("time_zone")),userId,size,(long)page*size);
        return new PageDto<>(List.copyOf(rows),page,size);
    }

    public InstallationDto installation(UUID userId,UUID site) {
        requireAccess(userId,site);
        var item=catalog.installation(site);
        return new InstallationDto(item.id(),item.domainId(),item.code(),item.name(),item.timeZone());
    }

    public PageDto<EquipmentDto> equipment(UUID userId,UUID site,int page,int size) {
        requireAccess(userId,site);
        var rows=catalog.equipment(site,page,size).stream()
            .map(item->new EquipmentDto(item.id(),item.typeId(),item.code(),item.name(),item.active())).toList();
        return new PageDto<>(rows,page,size);
    }

    public PageDto<ComponentDto> components(UUID userId,UUID site,UUID equipmentId,int page,int size) {
        requireAccess(userId,site);
        var rows=catalog.components(site,equipmentId,page,size).stream()
            .map(item->new ComponentDto(item.id(),item.code(),item.name(),item.typeCode(),item.active())).toList();
        return new PageDto<>(rows,page,size);
    }

    public PageDto<SensorDto> sensors(UUID userId,UUID site,UUID equipmentId,int page,int size) {
        requireAccess(userId,site);
        var rows=catalog.sensors(site,equipmentId,page,size).stream()
            .map(item->new SensorDto(item.id(),item.componentId(),item.code(),item.name(),item.valueKind(),item.dimension(),
                item.canonicalUnit(),item.aggregation(),item.expectedIntervalSeconds(),item.active())).toList();
        return new PageDto<>(rows,page,size);
    }

    public PageDto<SourceDto> sources(UUID userId,UUID site,int page,int size) {
        requireAccess(userId,site);
        checkPage(page,size);
        var rows=jdbc.query("""
            SELECT id,code,configuration_version,source_kind,generation_method,timestamp_time_zone,active
            FROM siip.data_source WHERE installation_id=? ORDER BY code,configuration_version,id LIMIT ? OFFSET ?
            """,(rs,n)->new SourceDto(rs.getObject("id",UUID.class),rs.getString("code"),rs.getInt("configuration_version"),
                rs.getString("source_kind"),rs.getString("generation_method"),rs.getString("timestamp_time_zone"),rs.getBoolean("active")),
            site,size,(long)page*size);
        return new PageDto<>(List.copyOf(rows),page,size);
    }

    public PageDto<SourceDto> sensorSources(UUID userId,UUID site,UUID equipmentId,UUID sensorId,int page,int size) {
        requireAccess(userId,site);
        checkPage(page,size);
        var rows=jdbc.query("""
            SELECT d.id,d.code,d.configuration_version,d.source_kind,d.generation_method,d.timestamp_time_zone,d.active
            FROM siip.source_channel c JOIN siip.data_source d ON d.id=c.data_source_id AND d.installation_id=c.installation_id
            JOIN siip.sensor s ON s.id=c.sensor_id AND s.installation_id=c.installation_id
            WHERE c.installation_id=? AND s.equipment_id=? AND s.id=?
            ORDER BY d.code,d.configuration_version,d.id LIMIT ? OFFSET ?
            """,(rs,n)->new SourceDto(rs.getObject("id",UUID.class),rs.getString("code"),rs.getInt("configuration_version"),
                rs.getString("source_kind"),rs.getString("generation_method"),rs.getString("timestamp_time_zone"),rs.getBoolean("active")),
            site,equipmentId,sensorId,size,(long)page*size);
        return new PageDto<>(List.copyOf(rows),page,size);
    }

    public ObservationPageDto observations(UUID userId,UUID site,UUID source,UUID sensor,Instant from,Instant to,Instant after,int size) {
        requireAccess(userId,site);
        var result=measurements.read(site,source,sensor,from,to,after,size);
        var rows=result.items().stream().map(item->new ObservationDto(item.observedAt(),item.intervalEnd(),item.valueKind(),
            item.valueNumeric(),item.valueEnum(),item.valueBoolean(),item.qualityStatus(),item.qualityReason(),item.sourceUnit(),
            item.canonicalUnit(),item.aggregation(),item.sourceKind(),item.generationMethod(),item.sourceVersion())).toList();
        return new ObservationPageDto(site,source,sensor,from,to,rows,result.nextAfter());
    }

    /** Read-only snapshot by observation time, never by the arrival of an older point. */
    public MonitorSnapshotDto monitorSnapshot(UUID userId,UUID site,UUID equipmentId,UUID sensorId,UUID sourceId) {
        requireAccess(userId,site);
        var rows=jdbc.query("""
            SELECT clock_timestamp() AS snapshot_at,d.source_kind,d.generation_method,d.active AS source_active,
                   s.active AS sensor_active,s.expected_interval_seconds,def.canonical_unit,
                   m.observed_at,m.interval_end,m.received_at,m.value_numeric,m.value_enum,m.value_boolean,
                   m.quality_status,m.quality_reason
            FROM siip.source_channel c
            JOIN siip.data_source d ON d.id=c.data_source_id AND d.installation_id=c.installation_id
            JOIN siip.sensor s ON s.id=c.sensor_id AND s.installation_id=c.installation_id
            JOIN siip.measurement_definition def ON def.id=s.measurement_definition_id
            LEFT JOIN LATERAL (
              SELECT p.observed_at,p.interval_end,p.value_numeric,p.value_enum,p.value_boolean,
                     p.quality_status,p.quality_reason,r.received_at
              FROM siip.sensor_measurement p JOIN siip.ingestion_receipt r ON r.id=p.ingestion_receipt_id
              WHERE p.source_channel_id=c.id ORDER BY p.observed_at DESC LIMIT 1
            ) m ON true
            WHERE c.installation_id=? AND s.equipment_id=? AND s.id=? AND d.id=?
            """,(rs,n) -> {
                var observed=rs.getTimestamp("observed_at");
                var end=rs.getTimestamp("interval_end");
                var received=rs.getTimestamp("received_at");
                MonitorObservationDto observation=observed==null ? null : new MonitorObservationDto(observed.toInstant(),
                    end==null ? null : end.toInstant(),received==null ? null : received.toInstant(),
                    rs.getObject("value_numeric",Double.class),rs.getString("value_enum"),rs.getObject("value_boolean",Boolean.class),
                    rs.getString("quality_status"),rs.getString("quality_reason"));
                return new MonitorSnapshotDto(site,equipmentId,sensorId,sourceId,rs.getTimestamp("snapshot_at").toInstant(),
                    rs.getString("source_kind"),rs.getString("generation_method"),rs.getString("canonical_unit"),
                    rs.getObject("expected_interval_seconds",Integer.class),rs.getBoolean("source_active"),rs.getBoolean("sensor_active"),observation);
            },site,equipmentId,sensorId,sourceId);
        if (rows.size()!=1) throw new IllegalArgumentException("Contexte de surveillance inconnu");
        return rows.getFirst();
    }

    private void requireAccess(UUID userId,UUID site) {
        if (!access.canRead(userId,site)) throw new AccessDeniedException("Accès refusé");
    }
    private static void checkPage(int page,int size) {
        if (page<0 || page>10000 || size<1 || size>100) throw new IllegalArgumentException("Pagination invalide");
    }
}
