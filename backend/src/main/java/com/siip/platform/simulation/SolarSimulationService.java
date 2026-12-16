package com.siip.platform.simulation;

import java.util.Map;
import java.util.UUID;
import com.siip.platform.diagnostics.PvDiagnosticsRepository;
import com.siip.platform.security.InstallationAccessPolicy;
import org.springframework.security.access.AccessDeniedException;
import org.springframework.stereotype.Service;
import tools.jackson.databind.JsonNode;

/** Authorization is checked before and after a worker call, outside any SQL transaction. */
@Service
public class SolarSimulationService {
    private final InstallationAccessPolicy access;
    private final PvDiagnosticsRepository sources;
    private final SolarSimulationClient worker;
    public SolarSimulationService(InstallationAccessPolicy access,PvDiagnosticsRepository sources,SolarSimulationClient worker){this.access=access;this.sources=sources;this.worker=worker;}
    private void require(UUID user,UUID site){
        if(!access.canRead(user,site))throw new AccessDeniedException("Installation non autorisee");
        if(sources.source(site)==null)throw new SolarSimulationClient.Unavailable();
    }
    public JsonNode profile(UUID user,UUID site){require(user,site);var result=worker.profile();require(user,site);return result;}
    public JsonNode panelProfile(UUID user,UUID site){require(user,site);var result=worker.panelProfile();require(user,site);return result;}
    public JsonNode panels(UUID user,UUID site,SolarSimulationController.PanelComparison request){
        require(user,site);var result=worker.panels(request);require(user,site);return result;
    }
    public JsonNode compare(UUID user,UUID site,String hash,Map<String,Double> reference,Map<String,Double> scenario){
        require(user,site);var result=worker.compare(hash,reference,scenario);require(user,site);return result;
    }
}
