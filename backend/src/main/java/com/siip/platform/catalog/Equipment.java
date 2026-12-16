package com.siip.platform.catalog;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.util.UUID;

@Entity
@Table(name = "equipment", schema = "siip")
public class Equipment {
    @Id private UUID id;
    @Column(name = "installation_id", nullable = false) private UUID installationId;
    @Column(name = "domain_id", nullable = false) private UUID domainId;
    @Column(name = "equipment_type_id", nullable = false) private UUID equipmentTypeId;
    @Column(nullable = false) private String code;
    @Column(nullable = false) private String name;
    @Column(nullable = false) private boolean active;

    protected Equipment() {}
    public UUID getId() { return id; }
    public UUID getInstallationId() { return installationId; }
    public UUID getDomainId() { return domainId; }
    public UUID getEquipmentTypeId() { return equipmentTypeId; }
    public String getCode() { return code; }
    public String getName() { return name; }
    public boolean isActive() { return active; }
}
