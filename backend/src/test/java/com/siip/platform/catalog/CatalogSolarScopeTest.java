package com.siip.platform.catalog;

import static org.assertj.core.api.Assertions.*;
import static org.mockito.Mockito.*;

import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.util.ReflectionTestUtils;

class CatalogSolarScopeTest {
    final DomainRepository domains = mock(DomainRepository.class);
    final InstallationRepository installations = mock(InstallationRepository.class);
    final CatalogService catalog = new CatalogService(domains, installations,
        mock(EquipmentRepository.class), mock(JdbcTemplate.class));

    IndustrialDomain domain(String code, boolean active) {
        var domain = new IndustrialDomain();
        ReflectionTestUtils.setField(domain, "id", UUID.randomUUID());
        ReflectionTestUtils.setField(domain, "code", code);
        ReflectionTestUtils.setField(domain, "name", code);
        ReflectionTestUtils.setField(domain, "active", active);
        return domain;
    }

    Installation installation(IndustrialDomain domain) {
        var installation = new Installation();
        UUID id = UUID.randomUUID();
        ReflectionTestUtils.setField(installation, "id", id);
        ReflectionTestUtils.setField(installation, "domainId", domain.getId());
        ReflectionTestUtils.setField(installation, "code", "test-site");
        ReflectionTestUtils.setField(installation, "name", "Test site");
        ReflectionTestUtils.setField(installation, "timeZone", "UTC");
        ReflectionTestUtils.setField(installation, "active", true);
        when(installations.findById(id)).thenReturn(Optional.of(installation));
        when(domains.findById(domain.getId())).thenReturn(Optional.of(domain));
        return installation;
    }

    @Test void catalogueExposesOnlyTheActiveSolarDomain() {
        var solar = domain("SOLAR_PV", true);
        when(domains.findAll()).thenReturn(List.of(domain("OTHER", true),
            domain("SOLAR_PV", false), solar, domain("LEGACY", false)));
        assertThat(catalog.domains()).containsExactly(
            new CatalogService.DomainView(solar.getId(), "SOLAR_PV", "SOLAR_PV", true));
    }

    @Test void solarInstallationRemainsReadable() {
        var site = installation(domain("SOLAR_PV", true));
        assertThat(catalog.installation(site.getId()).id()).isEqualTo(site.getId());
    }

    @Test void otherDomainsAndInactiveSolarCannotBeReadThroughTheCatalogue() {
        var other = installation(domain("OTHER", true));
        var inactive = installation(domain("SOLAR_PV", false));
        assertThatThrownBy(() -> catalog.installation(other.getId())).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> catalog.installation(inactive.getId())).isInstanceOf(IllegalArgumentException.class);
    }
}
