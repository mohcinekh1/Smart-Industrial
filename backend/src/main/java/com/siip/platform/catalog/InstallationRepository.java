package com.siip.platform.catalog;

import java.util.UUID;
import org.springframework.data.repository.ListCrudRepository;

interface InstallationRepository extends ListCrudRepository<Installation, UUID> {}
