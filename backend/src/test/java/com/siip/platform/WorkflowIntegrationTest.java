package com.siip.platform;

import static org.assertj.core.api.Assertions.*;
import java.net.*;
import java.net.http.*;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.*;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.server.LocalServerPort;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.crypto.password.PasswordEncoder;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** DEMO software fixtures only. No model accuracy or physical repair is tested here. */
@SpringBootTest(webEnvironment=SpringBootTest.WebEnvironment.RANDOM_PORT,properties={
    "spring.main.web-application-type=servlet","spring.datasource.url=${SIIP_API_JDBC_URL}",
    "server.servlet.session.cookie.secure=false","siip.security.login-limit=1000","spring.datasource.hikari.maximum-pool-size=3"})
@EnabledIfEnvironmentVariable(named="SIIP_INTEGRATION_DB",matches="true")
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
class WorkflowIntegrationTest {
    @LocalServerPort int port;
    @Autowired JdbcTemplate jdbc;
    @Autowired JsonMapper mapper;
    @Autowired PasswordEncoder encoder;
    UUID manager,operator,unassigned,admin,outsider,site,other,source,otherSource;
    final String suffix=UUID.randomUUID().toString(),password="fixture-workflow-only-2026",hash="b".repeat(64),comment="Commentaire de recette logicielle sans constat de panne réelle.";
    HttpClient client;
    String email(UUID user){return "workflow-"+user+"-"+suffix+"@example.invalid";}
    @BeforeAll void accounts(){
        assertThat(jdbc.queryForObject("select current_database()",String.class)).startsWith("siip_test_api_");
        manager=UUID.randomUUID();operator=UUID.randomUUID();unassigned=UUID.randomUUID();admin=UUID.randomUUID();outsider=UUID.randomUUID();
        String encoded=encoder.encode(password);
        for(UUID user:List.of(manager,operator,unassigned,admin,outsider)){
            jdbc.update("insert into siip.app_user(id,normalized_email,display_name) values(?,?,?)",user,email(user),user.equals(manager)?"Responsable de recette":"Opérateur de recette");
            jdbc.update("insert into siip.user_credential(user_id,password_hash) values(?,?)",user,encoded);
        }
        jdbc.update("insert into siip.user_role(user_id,role_id) select ?,id from siip.app_role where code='PLATFORM_ADMIN'",admin);
    }
    @BeforeEach void fixture()throws Exception{
        site=UUID.randomUUID();other=UUID.randomUUID();source=UUID.randomUUID();otherSource=UUID.randomUUID();
        UUID domain=jdbc.queryForObject("select id from siip.industrial_domain where code='SOLAR_PV'",UUID.class);
        for(UUID s:List.of(site,other))jdbc.update("insert into siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) values(?,?,?,'DEMO workflow fixture','UTC','TEST',1)",s,domain,"workflow-"+s);
        for(var entry:Map.of(site,source,other,otherSource).entrySet())jdbc.update("insert into siip.data_source(id,installation_id,code,configuration_version,source_kind,generation_method,timestamp_time_zone) values(?,?,?,1,'DEMO','DEMO_FIXTURE','UTC')",entry.getValue(),entry.getKey(),"fixture-"+entry.getValue());
        grant(manager,site,"MAINTENANCE_MANAGER");grant(operator,site,"OPERATOR");grant(unassigned,site,"OPERATOR");grant(outsider,other,"OPERATOR");
        login(manager);
    }
    void grant(UUID user,UUID s,String role){jdbc.update("insert into siip.installation_access(user_id,installation_id,role_id) select ?,?,id from siip.app_role where code=?",user,s,role);}
    URI uri(String path){return URI.create("http://127.0.0.1:"+port+path);}
    String base(){return "/api/v1/installations/"+site;}
    HttpResponse<String> get(String path)throws Exception{return client.send(HttpRequest.newBuilder(uri(path)).GET().build(),HttpResponse.BodyHandlers.ofString());}
    String token()throws Exception{return mapper.readTree(get("/api/security/csrf").body()).path("token").asString();}
    void login(UUID user)throws Exception{
        client=HttpClient.newBuilder().cookieHandler(new CookieManager(null,CookiePolicy.ACCEPT_ALL)).build();
        String body="username="+URLEncoder.encode(email(user),StandardCharsets.UTF_8)+"&password="+URLEncoder.encode(password,StandardCharsets.UTF_8);
        assertThat(client.send(HttpRequest.newBuilder(uri("/api/security/login")).header("Content-Type","application/x-www-form-urlencoded").header("X-CSRF-TOKEN",token()).POST(HttpRequest.BodyPublishers.ofString(body)).build(),HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(204);
    }
    String json(Object value){return mapper.writeValueAsString(value);}
    JsonNode tree(HttpResponse<String> response,int expected){assertThat(response.statusCode()).as(response.body()).isEqualTo(expected);return mapper.readTree(response.body());}
    HttpRequest request(String path,Object body,UUID key,String csrf){var b=HttpRequest.newBuilder(uri(path)).header("Content-Type","application/json").header("X-CSRF-TOKEN",csrf);if(key!=null)b.header("Idempotency-Key",key.toString());return b.POST(HttpRequest.BodyPublishers.ofString(json(body))).build();}
    HttpResponse<String> post(String path,Object body,UUID key)throws Exception{return client.send(request(path,body,key,token()),HttpResponse.BodyHandlers.ofString());}
    UUID analysis(UUID s,UUID src,String task,String status,boolean flag,int hour){
        UUID id=UUID.randomUUID();boolean classification=task.equals("CLASSIFICATION");String model=classification?"model2_pv_reunion_v1":task.equals("FORECAST")?"pvdaq2107-forecast-v1":"pvdaq2107-model1-v2";
        var result=mapper.createObjectNode().put("modelId",model).put("modelSha256",hash).put("isAnomaly",flag).put("observedPowerKw",100).put("expectedPowerKw",150).put("meanRelativePowerDeficit",0.3);
        var start=Instant.parse("2024-09-01T08:00:00Z").plusSeconds(hour*3600L);
        jdbc.update("""
            insert into siip.diagnostic_analysis(id,installation_id,requested_by,request_key,request_sha256,task,status,input_scope,data_source_id,
              dataset_reference,model_id,model_sha256,scientific_status,reason,started_at,data_start,data_end,request_payload,input_snapshot,result_snapshot)
            values(?,?,?,?,?,?,?,?,?, 'DEMO_SOFTWARE_FIXTURE',?,?,'EXPERIMENTAL_NOT_OPERATIONALLY_VALIDATED',?,clock_timestamp(),?,?, '{}'::jsonb,'{}'::jsonb,?::jsonb)
            """,id,s,manager,UUID.randomUUID(),hash,task,status,classification?"PV_REUNION_EXPERIMENT":"PVDAQ_SITE",classification?null:src,model,hash,status.equals("SUCCEEDED")?null:"FIXTURE_NO_CONCLUSION",java.sql.Timestamp.from(start),java.sql.Timestamp.from(start.plusSeconds(3600)),result.toString());
        return id;
    }
    UUID eligible(){return analysis(site,source,"ANOMALY","SUCCEEDED",true,0);}
    JsonNode alert(UUID analysis)throws Exception{return tree(post(base()+"/alerts",Map.of("analysisId",analysis,"comment",comment),null),200).path("item");}
    Object action(String name,int version){return Map.of("action",name,"expectedVersion",version,"comment",comment);}
    Map<String,Object> plan(String alert){return Map.of("alertId",alert,"title","Vérification DEMO du compteur","description",comment,"assigneeId",operator,"scheduledAt","2026-12-14T10:00:00Z");}
    JsonNode planAlert(String alert)throws Exception{return tree(post(base()+"/maintenance",plan(alert),UUID.randomUUID()),200).path("item");}
    @Test void onlySuccessfulFlaggedSiteAnomaliesCanOpenAnAlert()throws Exception{
        for(var a:List.of(analysis(site,source,"ANOMALY","SUCCEEDED",false,1),analysis(site,source,"ANOMALY","ABSTAINED",true,2),analysis(site,source,"ANOMALY","FAILED",true,3),analysis(site,source,"CLASSIFICATION","SUCCEEDED",true,4),analysis(site,source,"FORECAST","SUCCEEDED",true,5)))
            tree(post(base()+"/alerts",Map.of("analysisId",a,"comment",comment),null),422);
        assertThat(tree(get(base()+"/alerts"),200).path("total").asInt()).isZero();
        UUID elsewhere=analysis(other,otherSource,"ANOMALY","SUCCEEDED",true,0);tree(post(base()+"/alerts",Map.of("analysisId",elsewhere,"comment",comment),null),404);
    }
    @Test void repeatedAndConcurrentAnalysesOfTheSameExactWindowKeepOneAlert()throws Exception{
        UUID a=eligible(),b=eligible();String csrf=token();
        var x=client.sendAsync(request(base()+"/alerts",Map.of("analysisId",a,"comment",comment),null,csrf),HttpResponse.BodyHandlers.ofString());
        var y=client.sendAsync(request(base()+"/alerts",Map.of("analysisId",b,"comment",comment),null,csrf),HttpResponse.BodyHandlers.ofString());
        var first=tree(x.get(15,TimeUnit.SECONDS),200).path("item");assertThat(tree(y.get(15,TimeUnit.SECONDS),200).path("item").path("id")).isEqualTo(first.path("id"));
        var repeated=tree(post(base()+"/alerts",Map.of("analysisId",b,"comment",comment),null),200);
        assertThat(repeated.path("alreadyExists").asBoolean()).isTrue();assertThat(repeated.path("item").path("id")).isEqualTo(first.path("id"));
        assertThat(tree(get(base()+"/alerts"),200).path("total").asInt()).isEqualTo(1);
        assertThat(tree(get(base()+"/alerts/"+first.path("id").asString()),200).path("history").path("items").size()).isEqualTo(1);
    }
    @Test void alertTransitionsRequireTheRightRoleVersionAndComment()throws Exception{
        String id=alert(eligible()).path("id").asString();login(operator);
        tree(post(base()+"/alerts/"+id+"/actions",action("CLOSE",0),null),403);
        assertThat(tree(post(base()+"/alerts/"+id+"/actions",action("ACKNOWLEDGE",0),null),200).path("status").asString()).isEqualTo("ACKNOWLEDGED");
        tree(post(base()+"/alerts/"+id+"/actions",action("ACKNOWLEDGE",0),null),409);login(manager);
        tree(post(base()+"/alerts/"+id+"/actions",Map.of("action","CLOSE","comment",comment),null),400);
        tree(post(base()+"/alerts/"+id+"/actions",Map.of("action","CLOSE","expectedVersion",1,"comment","court"),null),400);
        tree(post(base()+"/alerts/"+id+"/actions",action("CLOSE",1),null),200);tree(post(base()+"/alerts/"+id+"/actions",action("REOPEN",2),null),200);
        var detail=tree(get(base()+"/alerts/"+id),200);assertThat(detail.path("alert").path("status").asString()).isEqualTo("OPEN");assertThat(detail.path("history").path("items").size()).isEqualTo(4);
    }
    @Test void managerPlansAssignedTechnicianReportsAndManagerValidatesWithoutClosingAlert()throws Exception{
        String technicianReport="[DEMO] Compte rendu distinct du technicien, sans constat de réparation physique.";
        String validationComment="[DEMO] Le responsable valide le suivi logiciel et conserve le compte rendu du technicien.";
        String alert=alert(eligible()).path("id").asString();login(operator);tree(post(base()+"/maintenance",plan(alert),UUID.randomUUID()),403);login(manager);
        var i=planAlert(alert);String id=i.path("id").asString();assertThat(i.path("status").asString()).isEqualTo("PLANNED");
        tree(post(base()+"/alerts/"+alert+"/actions",action("CLOSE",0),null),409);
        login(unassigned);tree(post(base()+"/maintenance/"+id+"/actions",action("START",0),null),403);login(operator);
        tree(post(base()+"/maintenance/"+id+"/actions",action("START",0),null),200);
        tree(post(base()+"/maintenance/"+id+"/actions",Map.of("action","REPORT","expectedVersion",1,"comment",technicianReport),null),200);
        tree(post(base()+"/maintenance/"+id+"/actions",action("COMPLETE",2),null),403);login(manager);
        tree(post(base()+"/maintenance/"+id+"/actions",Map.of("action","COMPLETE","expectedVersion",2,"comment",validationComment),null),200);
        var detail=tree(get(base()+"/maintenance/"+id),200);assertThat(detail.path("intervention").path("report").asString()).isEqualTo(technicianReport);assertThat(detail.path("history").path("items").size()).isEqualTo(4);
        assertThat(detail.path("intervention").path("status").asString()).isEqualTo("COMPLETED");
        assertThat(detail.path("history").path("items").get(0).path("comment").asString()).isEqualTo(validationComment);
        assertThat(detail.path("history").path("items").get(0).path("actorId").asString()).isEqualTo(manager.toString());
        assertThat(tree(get(base()+"/alerts/"+alert),200).path("alert").path("status").asString()).isEqualTo("OPEN");
        tree(post(base()+"/alerts/"+alert+"/actions",action("CLOSE",0),null),200);
        tree(post(base()+"/maintenance/"+id+"/actions",action("REPORT",3),null),409);
    }
    @Test void planningRetriesAndParallelRequestsNeverCreateTwoActiveInterventions()throws Exception{
        String alert=alert(eligible()).path("id").asString();UUID key=UUID.randomUUID();var req=request(base()+"/maintenance",plan(alert),key,token());
        var x=client.sendAsync(req,HttpResponse.BodyHandlers.ofString());var y=client.sendAsync(req,HttpResponse.BodyHandlers.ofString());
        var a=tree(x.get(15,TimeUnit.SECONDS),200);var b=tree(y.get(15,TimeUnit.SECONDS),200);assertThat(a.path("item").path("id")).isEqualTo(b.path("item").path("id"));
        tree(post(base()+"/maintenance",plan(alert),UUID.randomUUID()),409);
        var changed=new HashMap<>(plan(alert));changed.put("title","Une demande différente avec la même clé");tree(post(base()+"/maintenance",changed,key),409);
        assertThat(tree(get(base()+"/maintenance"),200).path("total").asInt()).isEqualTo(1);
    }
    @Test void staleConcurrentActionsDoNotOverwriteAReport()throws Exception{
        String alert=alert(eligible()).path("id").asString(),id=planAlert(alert).path("id").asString();tree(post(base()+"/maintenance/"+id+"/actions",action("START",0),null),200);
        var req=request(base()+"/maintenance/"+id+"/actions",action("REPORT",1),null,token());var a=client.sendAsync(req,HttpResponse.BodyHandlers.ofString());var b=client.sendAsync(req,HttpResponse.BodyHandlers.ofString());
        assertThat(List.of(a.get(15,TimeUnit.SECONDS).statusCode(),b.get(15,TimeUnit.SECONDS).statusCode())).containsExactlyInAnyOrder(200,409);
        var detail=tree(get(base()+"/maintenance/"+id),200);assertThat(detail.path("intervention").path("version").asInt()).isEqualTo(2);assertThat(detail.path("history").path("items").size()).isEqualTo(3);
    }
    @Test void idempotencyFingerprintDistinguishesNewlinesInsideDifferentFields()throws Exception{
        String alert=alert(eligible()).path("id").asString();UUID key=UUID.randomUUID();var original=new HashMap<>(plan(alert));
        original.put("title","Titre de recette\nLigne");original.put("description","Description complète de recette logicielle.");
        tree(post(base()+"/maintenance",original,key),200);
        var different=new HashMap<>(plan(alert));different.put("title","Titre de recette");different.put("description","Ligne\nDescription complète de recette logicielle.");
        tree(post(base()+"/maintenance",different,key),409);
    }
    @Test void cancellationAllowsANewInterventionButClosedAlertsDoNot()throws Exception{
        String alert=alert(eligible()).path("id").asString(),id=planAlert(alert).path("id").asString();tree(post(base()+"/maintenance/"+id+"/actions",action("CANCEL",0),null),200);
        String next=planAlert(alert).path("id").asString();assertThat(next).isNotEqualTo(id);tree(post(base()+"/maintenance/"+next+"/actions",action("CANCEL",0),null),200);
        tree(post(base()+"/alerts/"+alert+"/actions",action("CLOSE",0),null),200);tree(post(base()+"/maintenance",plan(alert),UUID.randomUUID()),409);
    }
    @Test void revokedOrExternalAssigneesAreRejected()throws Exception{
        String alert=alert(eligible()).path("id").asString();var invalid=new HashMap<>(plan(alert));invalid.put("assigneeId",outsider);tree(post(base()+"/maintenance",invalid,UUID.randomUUID()),400);
        jdbc.update("update siip.installation_access set revoked_at=clock_timestamp() where user_id=? and installation_id=?",operator,site);tree(post(base()+"/maintenance",plan(alert),UUID.randomUUID()),400);
        assertThat(tree(get(base()+"/maintenance/assignees"),200).path("items").toString()).doesNotContain(operator.toString(),outsider.toString());
    }
    @Test void accessScopeCsrfGlobalAdminAndRevocationAreEnforced()throws Exception{
        String alert=alert(eligible()).path("id").asString();String otherPath="/api/v1/installations/"+other;
        assertThat(get(otherPath+"/alerts").statusCode()).isEqualTo(403);grant(manager,other,"MAINTENANCE_MANAGER");assertThat(get(otherPath+"/alerts/"+alert).statusCode()).isEqualTo(404);
        var noCsrf=HttpRequest.newBuilder(uri(base()+"/alerts/"+alert+"/actions")).header("Content-Type","application/json").POST(HttpRequest.BodyPublishers.ofString(json(action("ACKNOWLEDGE",0)))).build();assertThat(client.send(noCsrf,HttpResponse.BodyHandlers.ofString()).statusCode()).isEqualTo(403);
        login(admin);assertThat(get(base()+"/alerts").statusCode()).isEqualTo(403);assertThat(get(base()+"/maintenance").statusCode()).isEqualTo(403);
        login(manager);jdbc.update("update siip.installation_access set revoked_at=clock_timestamp() where user_id=? and installation_id=?",manager,site);assertThat(get(base()+"/alerts/"+alert).statusCode()).isEqualTo(403);assertThat(post(base()+"/alerts/"+alert+"/actions",action("ACKNOWLEDGE",0),null).statusCode()).isEqualTo(403);
        client=HttpClient.newHttpClient();assertThat(get(base()+"/alerts").statusCode()).isEqualTo(401);
    }
    @Test void paginationFiltersMalformedRequestsAndProvenanceAreProtected()throws Exception{
        for(int h=0;h<3;h++)alert(analysis(site,source,"ANOMALY","SUCCEEDED",true,h));
        var a=tree(get(base()+"/alerts?page=0&size=1"),200);var b=tree(get(base()+"/alerts?page=1&size=1"),200);assertThat(a.path("items").get(0).path("id")).isNotEqualTo(b.path("items").get(0).path("id"));
        for(String q:List.of("size=51","page=-1","status=INVENTED"))assertThat(get(base()+"/alerts?"+q).statusCode()).isEqualTo(400);
        assertThat(tree(get(base()+"/alerts?status=CLOSED"),200).path("total").asInt()).isZero();
        UUID id=UUID.fromString(a.path("items").get(0).path("id").asString());
        assertThatThrownBy(()->jdbc.update("update siip.diagnostic_alert set creation_comment='tampering' where id=?",id)).isInstanceOf(org.springframework.dao.DataAccessException.class);
        assertThatThrownBy(()->jdbc.update("delete from siip.diagnostic_alert where id=?",id)).isInstanceOf(org.springframework.dao.DataAccessException.class);
        assertThat(get(base()+"/alerts").headers().firstValue("Cache-Control").orElse("")).contains("no-store");
    }
    @Test void auditFailureRollsBackTheBusinessMutation()throws Exception{
        String alert=alert(eligible()).path("id").asString(),id=planAlert(alert).path("id").asString();String guard="workflow_test_"+UUID.randomUUID().toString().replace("-","");
        jdbc.execute("CREATE FUNCTION siip."+guard+"() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF NEW.target_reference->>'id'='"+id+"' THEN RAISE EXCEPTION 'DEMO audit failure' USING ERRCODE='58000'; END IF; RETURN NEW; END $$");
        try{
            jdbc.execute("CREATE TRIGGER "+guard+" BEFORE INSERT ON siip.audit_event FOR EACH ROW EXECUTE FUNCTION siip."+guard+"()");
            tree(post(base()+"/maintenance/"+id+"/actions",action("START",0),null),503);
            var detail=tree(get(base()+"/maintenance/"+id),200);assertThat(detail.path("intervention").path("status").asString()).isEqualTo("PLANNED");assertThat(detail.path("intervention").path("version").asInt()).isZero();assertThat(detail.path("history").path("items").size()).isEqualTo(1);
        }finally{jdbc.execute("DROP TRIGGER IF EXISTS "+guard+" ON siip.audit_event");jdbc.execute("DROP FUNCTION siip."+guard+"()");}
    }
}
