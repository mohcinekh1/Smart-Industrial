package com.siip.platform.simulation;

import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.*;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** Bounded local worker; no executable, script or profile path comes from HTTP. */
@Component
public class SolarSimulationClient {
    public static final String MODEL="siip-pvwatts-noct-aggregate-v1", STATUS="UNVALIDATED_PHYSICS_CANDIDATE";
    public static final String PANEL_MODEL="siip-cec-panel-workshop-v1", PANEL_SCOPE="PEDAGOGICAL_NINE_PANEL_ARRAY_NOT_PVDAQ";
    public static class Unavailable extends RuntimeException {}
    public static class InvalidResponse extends RuntimeException {}
    public static class ProfileChanged extends RuntimeException {}
    public static class InvalidInput extends RuntimeException {}
    private final String python,bridge,profile,hash;
    private final String panelProfile,panelHash;
    private final int timeout;
    private final Semaphore slots=new Semaphore(2);
    private final JsonMapper mapper=JsonMapper.builder().build();
    public SolarSimulationClient(@Value("${siip.simulation.python:}") String python,
        @Value("${siip.simulation.bridge:}") String bridge,@Value("${siip.simulation.profile:}") String profile,
        @Value("${siip.simulation.profile-sha256:}") String hash,@Value("${siip.simulation.timeout-seconds:20}") int timeout,
        @Value("${siip.simulation.panel-profile:}") String panelProfile,@Value("${siip.simulation.panel-profile-sha256:}") String panelHash) {
        this.python=python;this.bridge=bridge;this.profile=profile;this.hash=hash;
        this.panelProfile=panelProfile;this.panelHash=panelHash;
        if(timeout<2||timeout>30)throw new IllegalArgumentException("Simulation timeout out of range");this.timeout=timeout;
    }
    private boolean configured(){return hash.matches("[a-f0-9]{64}")&&List.of(python,bridge,profile).stream().allMatch(p->!p.isBlank()&&Path.of(p).isAbsolute()&&Files.isRegularFile(Path.of(p)));}
    private JsonNode run(Map<String,Object> request){return run(request,false);}
    private JsonNode run(Map<String,Object> request,boolean panels){
        if(!configured()||!slots.tryAcquire())throw new Unavailable();
        Process process=null;CompletableFuture<byte[]> output=null;
        try{
            var arguments=new ArrayList<>(List.of(python,"-I",bridge,"--profile",profile));
            if(panels){
                if(!panelHash.matches("[a-f0-9]{64}")||panelProfile.isBlank()||!Path.of(panelProfile).isAbsolute()||!Files.isRegularFile(Path.of(panelProfile)))throw new Unavailable();
                arguments.addAll(List.of("--panel-profile",panelProfile));
            }
            var builder=new ProcessBuilder(arguments).redirectError(ProcessBuilder.Redirect.DISCARD);
            builder.environment().put("OMP_NUM_THREADS","1");builder.environment().put("OPENBLAS_NUM_THREADS","1");
            process=builder.start();final Process worker=process;
            output=CompletableFuture.supplyAsync(()->{try{return worker.getInputStream().readNBytes(65537);}catch(java.io.IOException e){throw new CompletionException(e);}});
            byte[] payload=mapper.writeValueAsString(request).getBytes(StandardCharsets.UTF_8);
            if(payload.length>4096)throw new InvalidInput();
            try(var input=process.getOutputStream()){input.write(payload);}
            if(!process.waitFor(timeout,TimeUnit.SECONDS)||process.exitValue()!=0)throw new Unavailable();
            byte[] bytes=output.get(2,TimeUnit.SECONDS);if(bytes.length==0||bytes.length>65536)throw new InvalidResponse();
            var value=mapper.readTree(new String(bytes,StandardCharsets.UTF_8));
            if(value.has("error")){
                switch(value.path("error").path("code").asString("")){
                    case "SIMULATION_PROFILE_CHANGED"->throw new ProfileChanged();
                    case "INVALID_SIMULATION_INPUT"->throw new InvalidInput();
                    default->throw new Unavailable();
                }
            }
            if(!(panels?PANEL_MODEL:MODEL).equals(value.path("model_id").asString(""))||!STATUS.equals(value.path("scientific_status").asString(""))
                ||!(panels?panelHash:hash).equals(value.path("profile_sha256").asString(""))
                ||(panels&&!PANEL_SCOPE.equals(value.path("physical_scope").asString(""))))throw new InvalidResponse();
            return value;
        }catch(Unavailable|InvalidResponse|ProfileChanged|InvalidInput e){throw e;}
        catch(InterruptedException e){Thread.currentThread().interrupt();throw new Unavailable();}
        catch(Exception e){throw new Unavailable();}
        finally{if(process!=null&&process.isAlive())process.destroyForcibly();if(output!=null)output.cancel(true);slots.release();}
    }
    public JsonNode panelProfile(){
        var value=run(Map.of("operation","panel_profile","expected_profile_sha256",panelHash),true);
        if(!value.path("field_validated").isBoolean()||value.path("field_validated").asBoolean()
            ||!value.path("topology").path("strings").isArray()||value.path("topology").path("strings").size()!=3)throw new InvalidResponse();
        return value;
    }
    public JsonNode panels(SolarSimulationController.PanelComparison body){
        if(!panelHash.equals(body.profileSha256()))throw new ProfileChanged();
        var payload=new HashMap<String,Object>();
        payload.put("operation","panel_compare");payload.put("expected_profile_sha256",panelHash);payload.put("accept_experimental",true);
        payload.put("weather",body.weather().values());payload.put("shaded_panel_id",body.shadedPanelId());
        payload.put("shading_percent",body.shadingPercent());payload.put("disconnected_panel_id",body.disconnectedPanelId());
        var value=run(payload,true);
        for(String key:List.of("reference","scenario")){
            var out=value.path(key);double dc=number(out,"dc_power_kw"),ac=number(out,"ac_power_kw"),net=number(out,"dc_after_losses_kw");
            for(var entry:body.weather().values().entrySet())if(Math.abs(number(out.path("inputs"),entry.getKey())-entry.getValue())>1e-9)throw new InvalidResponse();
            if(dc<0||net<0||net>dc+1e-6||ac<0||ac>net+1e-6||number(out,"ac_limit_kw")!=3||ac>3+1e-6
                ||!out.path("strings").isArray()||out.path("strings").size()!=3||!out.path("panels").isArray()||out.path("panels").size()!=9)throw new InvalidResponse();
            double total=0;
            for(var string:out.path("strings")){double power=number(string,"dc_power_kw");if(power<0)throw new InvalidResponse();total+=power;}
            if(Math.abs(total-dc)>1e-6)throw new InvalidResponse();
        }
        double a=number(value.path("reference"),"ac_power_kw"),b=number(value.path("scenario"),"ac_power_kw");
        if(Math.abs(number(value,"delta_ac_kw")-(b-a))>1e-6||!value.path("energy_kwh").isNull())throw new InvalidResponse();
        if(a==0){if(!value.path("delta_ac_percent").isNull())throw new InvalidResponse();}
        else if(Math.abs(number(value,"delta_ac_percent")-(b-a)/a*100)>1e-6)throw new InvalidResponse();
        return value;
    }
    public JsonNode profile(){
        var value=run(Map.of("operation","profile","expected_profile_sha256",hash));
        if(!value.path("review").path("field_validated").isBoolean()||value.path("review").path("field_validated").asBoolean()
            ||!value.path("parameters").isObject()||!value.path("parameter_provenance").isObject()
            ||!value.path("capabilities").path("aggregate_comparison").asBoolean())throw new InvalidResponse();
        return value;
    }
    private static double number(JsonNode value,String name){var n=value.path(name);if(!n.isNumber()||!Double.isFinite(n.asDouble()))throw new InvalidResponse();return n.asDouble();}
    private static void result(JsonNode value,Map<String,Double> input){
        if(!STATUS.equals(value.path("scientific_status").asString(""))||!MODEL.equals(value.path("model_id").asString("")))throw new InvalidResponse();
        for(var entry:input.entrySet())if(Math.abs(number(value.path("inputs"),entry.getKey())-entry.getValue())>1e-9)throw new InvalidResponse();
        double ac=number(value,"ac_power_kw"),dc=number(value,"dc_power_kw"),net=number(value,"dc_after_losses_kw"),limit=number(value,"ac_limit_kw");
        number(value,"estimated_cell_temperature_c");if(ac<0||dc<0||net<0||net>dc+1e-6||ac>net+1e-6||limit<=0||ac>limit+1e-6)throw new InvalidResponse();
    }
    public JsonNode compare(String expectedHash,Map<String,Double> reference,Map<String,Double> scenario){
        if(!hash.equals(expectedHash))throw new ProfileChanged();
        var value=run(Map.of("operation","compare","expected_profile_sha256",hash,"accept_experimental",true,"reference",reference,"scenario",scenario));
        result(value.path("reference"),reference);result(value.path("scenario"),scenario);
        double a=number(value.path("reference"),"ac_power_kw"),b=number(value.path("scenario"),"ac_power_kw");
        if(Math.abs(number(value,"delta_ac_kw")-(b-a))>1e-6||!value.path("energy_kwh").isNull())throw new InvalidResponse();
        if(a==0){if(!value.path("delta_ac_percent").isNull())throw new InvalidResponse();}
        else if(Math.abs(number(value,"delta_ac_percent")-(b-a)/a*100)>1e-6)throw new InvalidResponse();
        return value;
    }
}
