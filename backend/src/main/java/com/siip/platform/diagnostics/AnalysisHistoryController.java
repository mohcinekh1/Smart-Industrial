package com.siip.platform.diagnostics;

import com.siip.platform.security.SessionUser;
import java.time.Instant;
import java.util.UUID;
import org.springframework.boot.autoconfigure.condition.ConditionalOnWebApplication;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/v1/installations/{site}/diagnostics/history")
@ConditionalOnWebApplication(type=ConditionalOnWebApplication.Type.SERVLET)
public class AnalysisHistoryController {
    private final AnalysisHistoryService service;
    public AnalysisHistoryController(AnalysisHistoryService service){this.service=service;}
    @GetMapping
    public ResponseEntity<AnalysisHistoryService.Page> list(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,
        @RequestParam(required=false) String task,@RequestParam(required=false) String status,
        @RequestParam(required=false) Instant from,@RequestParam(required=false) Instant to,
        @RequestParam(required=false) String cursor,@RequestParam(defaultValue="20") int size){
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.list(user.userId(),site,task,status,from,to,cursor,size));
    }
    @GetMapping("/{id}")
    public ResponseEntity<AnalysisHistoryService.Detail> detail(@AuthenticationPrincipal SessionUser user,@PathVariable UUID site,@PathVariable UUID id){
        return ResponseEntity.ok().cacheControl(CacheControl.noStore()).body(service.detail(user.userId(),site,id));
    }
}
