package com.siip.platform.diagnostics;

import com.siip.platform.security.SessionUser;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import java.time.Instant;
import java.util.UUID;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;
import tools.jackson.databind.JsonNode;

@RestController
@RequestMapping("/api/v1/installations/{site}/diagnostics/pv")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class PvDiagnosticsController {
    private final PvDiagnosticsService service;
    private final AnalysisHistoryService history;
    public PvDiagnosticsController(PvDiagnosticsService service,AnalysisHistoryService history) { this.service=service;this.history=history; }
    public record AnalyzeRequest(@NotNull UUID sourceId,@NotNull Instant windowLastInterval) {}
    @GetMapping("/context")
    public ResponseEntity<PvDiagnosticsService.Context> context(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site) {
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.context(user.userId(),site));
    }
    @PostMapping
    public ResponseEntity<JsonNode> analyze(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,
        @Valid @RequestBody AnalyzeRequest body,@RequestHeader(value="Idempotency-Key",required=false) UUID requestKey) {
        var result=history.execute(user.userId(),site,AnalysisHistoryService.Task.ANOMALY,requestKey,
            history.request(body.sourceId().toString(),body.windowLastInterval()),()->{
                var evaluation=service.evaluate(user.userId(),site,body.sourceId(),body.windowLastInterval());
                return new AnalysisHistoryService.Outcome(history.json(evaluation.result()),history.json(evaluation.inputs()));
            });
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(result);
    }
}
