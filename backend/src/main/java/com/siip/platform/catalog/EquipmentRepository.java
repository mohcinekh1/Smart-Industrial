package com.siip.platform.catalog;

import java.util.List;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Pageable;
import org.springframework.data.repository.ListCrudRepository;

interface EquipmentRepository extends ListCrudRepository<Equipment, UUID> {
    List<Equipment> findByInstallationIdOrderByCodeAscIdAsc(UUID installationId, Pageable pageable);
    Optional<Equipment> findByIdAndInstallationId(UUID id, UUID installationId);
}
