package com.siip.platform.simulation;

import com.fasterxml.jackson.annotation.JsonAnySetter;
import com.fasterxml.jackson.annotation.JsonProperty;
import com.siip.platform.security.SessionUser;
import jakarta.validation.Valid;
import jakarta.validation.constraints.*;
import java.util.*;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.*;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/installations/{site}/simulation/solar")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class SolarSimulationController {
    private final SolarSimulationService service;
    public SolarSimulationController(SolarSimulationService service){this.service=service;}
    public record Conditions(
        @JsonProperty("poa_w_m2") @NotNull @DecimalMin("0") @DecimalMax("1400") Double poa,
        @JsonProperty("ambient_temperature_c") @NotNull @DecimalMin("-25") @DecimalMax("45") Double temperature,
        @JsonProperty("wind_speed_m_s") @NotNull @DecimalMin("0") @DecimalMax("50") Double wind){
        @JsonAnySetter public void rejectUnknown(String name,Object value){throw new IllegalArgumentException("Condition non prise en charge");}
        public Map<String,Double> values(){return Map.of("poa_w_m2",poa,"ambient_temperature_c",temperature,"wind_speed_m_s",wind);}
    }
    public record Comparison(@NotNull @Valid Conditions reference,@NotNull @Valid Conditions scenario,
        @AssertTrue boolean acceptExperimental,@NotNull @Pattern(regexp="[a-f0-9]{64}") String profileSha256){
        @JsonAnySetter public void rejectUnknown(String name,Object value){throw new IllegalArgumentException("Champ non pris en charge");}
    }
    public record PanelComparison(@NotNull @Valid Conditions weather,
        @Pattern(regexp="P[1-9]") String shadedPanelId, @NotNull @DecimalMin("0") @DecimalMax("100") Double shadingPercent,
        @Pattern(regexp="P[1-9]") String disconnectedPanelId,
        @AssertTrue boolean acceptExperimental,@NotNull @Pattern(regexp="[a-f0-9]{64}") String profileSha256){
        @JsonAnySetter public void rejectUnknown(String name,Object value){throw new IllegalArgumentException("Champ non pris en charge");}
    }
    @GetMapping("/panels/profile") public ResponseEntity<?> panelProfile(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site){
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.panelProfile(user.userId(),site));
    }
    @PostMapping("/panels") public ResponseEntity<?> panels(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@Valid @RequestBody PanelComparison body){
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.panels(user.userId(),site,body));
    }
    @GetMapping("/profile") public ResponseEntity<?> profile(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site){
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.profile(user.userId(),site));
    }
    @PostMapping public ResponseEntity<?> compare(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@Valid @RequestBody Comparison body){
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.compare(user.userId(),site,body.profileSha256(),body.reference().values(),body.scenario().values()));
    }
}
