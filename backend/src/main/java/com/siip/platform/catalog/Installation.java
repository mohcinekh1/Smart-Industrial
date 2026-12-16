package com.siip.platform.catalog;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.util.UUID;

@Entity
@Table(name = "installation", schema = "siip")
public class Installation {
    @Id private UUID id;
    @Column(name = "domain_id", nullable = false) private UUID domainId;
    @Column(nullable = false) private String code;
    @Column(nullable = false) private String name;
    @Column(name = "time_zone", nullable = false) private String timeZone;
    @Column(nullable = false) private boolean active;

    protected Installation() {}
    public UUID getId() { return id; }
    public UUID getDomainId() { return domainId; }
    public String getCode() { return code; }
    public String getName() { return name; }
    public String getTimeZone() { return timeZone; }
    public boolean isActive() { return active; }
}
