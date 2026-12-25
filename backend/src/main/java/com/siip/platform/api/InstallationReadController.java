package com.siip.platform.api;

import com.siip.platform.security.SessionUser;

import java.time.Instant;
import java.util.UUID;

import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.http.MediaType;
import jakarta.servlet.http.HttpServletRequest;
import org.springframework.web.servlet.mvc.method.annotation.SseEmitter;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/installations")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class InstallationReadController {
    private final InstallationReadService service;
    private final MonitorEventStream streams;

    public InstallationReadController(InstallationReadService service,MonitorEventStream streams) { this.service=service; this.streams=streams; }

    @GetMapping public InstallationReadService.PageDto<InstallationReadService.InstallationDto> list(
        @AuthenticationPrincipal SessionUser user,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="50") int size) {
        return service.installations(user.userId(),page,size);
    }

    @GetMapping("/{site}") public InstallationReadService.InstallationDto get(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site) {
        return service.installation(user.userId(),site);
    }

    @GetMapping("/{site}/equipment") public InstallationReadService.PageDto<InstallationReadService.EquipmentDto> equipment(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="50") int size) {
        return service.equipment(user.userId(),site,page,size);
    }

    @GetMapping("/{site}/equipment/{equipmentId}/components") public InstallationReadService.PageDto<InstallationReadService.ComponentDto> components(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID equipmentId,
        @RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="50") int size) {
        return service.components(user.userId(),site,equipmentId,page,size);
    }

    @GetMapping("/{site}/equipment/{equipmentId}/sensors") public InstallationReadService.PageDto<InstallationReadService.SensorDto> sensors(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID equipmentId,
        @RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="50") int size) {
        return service.sensors(user.userId(),site,equipmentId,page,size);
    }

    @GetMapping("/{site}/sources") public InstallationReadService.PageDto<InstallationReadService.SourceDto> sources(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="50") int size) {
        return service.sources(user.userId(),site,page,size);
    }

    @GetMapping("/{site}/equipment/{equipmentId}/sensors/{sensorId}/sources") public InstallationReadService.PageDto<InstallationReadService.SourceDto> sensorSources(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID equipmentId,@PathVariable UUID sensorId,
        @RequestParam(defaultValue="0") int page,@RequestParam(defaultValue="50") int size) {
        return service.sensorSources(user.userId(),site,equipmentId,sensorId,page,size);
    }

    @GetMapping("/{site}/measurements") public InstallationReadService.ObservationPageDto observations(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@RequestParam UUID sourceId,@RequestParam UUID sensorId,
        @RequestParam Instant from,@RequestParam Instant to,@RequestParam(required=false) Instant after,@RequestParam(defaultValue="100") int size) {
        return service.observations(user.userId(),site,sourceId,sensorId,from,to,after,size);
    }

    @GetMapping("/{site}/equipment/{equipmentId}/sensors/{sensorId}/monitoring")
    public ResponseEntity<InstallationReadService.MonitorSnapshotDto> monitoring(
        @AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID equipmentId,
        @PathVariable UUID sensorId,@RequestParam UUID sourceId) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore())
            .body(service.monitorSnapshot(user.userId(),site,equipmentId,sensorId,sourceId));
    }

    @GetMapping("/{site}/equipment/{equipmentId}/sensors/{sensorId}/monitoring/events")
    public ResponseEntity<SseEmitter> monitorEvents(@AuthenticationPrincipal SessionUser user,HttpServletRequest request,
        @PathVariable UUID site,@PathVariable UUID equipmentId,@PathVariable UUID sensorId,@RequestParam UUID sourceId) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).header("X-Accel-Buffering","no")
            .contentType(MediaType.TEXT_EVENT_STREAM)
            .body(streams.open(user,request.getSession(false),site,equipmentId,sensorId,sourceId));
    }
}
