package com.siip.platform.catalog;

import java.util.List;
import java.util.Objects;
import java.util.UUID;
import org.springframework.data.domain.PageRequest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Internal read-only use cases. Caller authorization must be added before exposure. */
@Service
@Transactional(readOnly = true)
public class CatalogService {
    private final DomainRepository domains;
    private final InstallationRepository installations;
    private final EquipmentRepository equipment;
    private final JdbcTemplate jdbc;

    public CatalogService(DomainRepository domains, InstallationRepository installations, EquipmentRepository equipment, JdbcTemplate jdbc) {
        this.domains = domains;
        this.installations = installations;
        this.equipment = equipment;
        this.jdbc = jdbc;
    }

    public record DomainView(UUID id, String code, String name, boolean active) {}
    public record InstallationView(UUID id, UUID domainId, String code, String name, String timeZone, boolean active) {}
    public record EquipmentView(UUID id, UUID installationId, UUID typeId, String code, String name, boolean active) {}
    public record ComponentView(UUID id, String code, String name, String typeCode, boolean active) {}
    public record SensorView(UUID id, UUID componentId, String code, String name, String valueKind,
                             String dimension, String canonicalUnit, String aggregation, Integer expectedIntervalSeconds, boolean active) {}

    public List<DomainView> domains() {
        return domains.findAll().stream().filter(CatalogService::supportedDomain)
            .map(d -> new DomainView(d.getId(), d.getCode(), d.getName(), d.isActive())).toList();
    }

    public InstallationView installation(UUID id) {
        var item = installations.findById(Objects.requireNonNull(id, "installationId"))
            .filter(i -> domains.findById(i.getDomainId()).filter(CatalogService::supportedDomain).isPresent())
            .orElseThrow(() -> new IllegalArgumentException("Installation inconnue"));
        return new InstallationView(item.getId(), item.getDomainId(), item.getCode(), item.getName(), item.getTimeZone(), item.isActive());
    }

    public List<EquipmentView> equipment(UUID installationId, int page, int size) {
        Objects.requireNonNull(installationId, "installationId");
        checkPage(page,size);
        installation(installationId);
        return equipment.findByInstallationIdOrderByCodeAscIdAsc(installationId, PageRequest.of(page, size)).stream()
            .map(e -> new EquipmentView(e.getId(), e.getInstallationId(), e.getEquipmentTypeId(), e.getCode(), e.getName(), e.isActive())).toList();
    }

    public List<ComponentView> components(UUID installationId, UUID equipmentId, int page, int size) {
        checkPage(page,size);
        requireEquipment(installationId,equipmentId);
        return jdbc.query("""
            SELECT id,code,name,component_type_code,active FROM siip.component
            WHERE equipment_id=? ORDER BY code,id LIMIT ? OFFSET ?
            """, (rs,n) -> new ComponentView(rs.getObject("id",UUID.class),rs.getString("code"),
                rs.getString("name"),rs.getString("component_type_code"),rs.getBoolean("active")),
                equipmentId,size,(long)page*size);
    }

    public List<SensorView> sensors(UUID installationId, UUID equipmentId, int page, int size) {
        checkPage(page,size);
        requireEquipment(installationId,equipmentId);
        return jdbc.query("""
            SELECT s.id,s.component_id,s.code,s.name,s.value_kind,s.expected_interval_seconds,s.active,
                   d.dimension,d.canonical_unit,d.aggregation
            FROM siip.sensor s JOIN siip.measurement_definition d ON d.id=s.measurement_definition_id
            WHERE s.installation_id=? AND s.equipment_id=? ORDER BY s.code,s.id LIMIT ? OFFSET ?
            """, (rs,n) -> new SensorView(rs.getObject("id",UUID.class),rs.getObject("component_id",UUID.class),
                rs.getString("code"),rs.getString("name"),rs.getString("value_kind"),rs.getString("dimension"),
                rs.getString("canonical_unit"),rs.getString("aggregation"),rs.getObject("expected_interval_seconds",Integer.class),
                rs.getBoolean("active")),installationId,equipmentId,size,(long)page*size);
    }

    private void requireEquipment(UUID installationId, UUID equipmentId) {
        Objects.requireNonNull(installationId,"installationId");
        Objects.requireNonNull(equipmentId,"equipmentId");
        equipment.findByIdAndInstallationId(equipmentId,installationId)
            .orElseThrow(() -> new IllegalArgumentException("Équipement inconnu dans cette installation"));
    }

    private static void checkPage(int page, int size) {
        if (page < 0 || page > 10000 || size < 1 || size > 100) throw new IllegalArgumentException("Pagination invalide");
    }

    private static boolean supportedDomain(IndustrialDomain domain) {
        return domain.isActive() && "SOLAR_PV".equals(domain.getCode());
    }
}
