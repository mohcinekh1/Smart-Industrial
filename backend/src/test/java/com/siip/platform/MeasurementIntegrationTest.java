package com.siip.platform;

import static org.assertj.core.api.Assertions.*;

import com.siip.platform.catalog.CatalogService;
import com.siip.platform.identity.IdentityService;
import com.siip.platform.audit.AuditService;
import com.siip.platform.measurements.MeasurementService;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.OffsetDateTime;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.TestInstance;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.TestPropertySource;
import org.springframework.transaction.annotation.Transactional;

@SpringBootTest
@Transactional
@TestInstance(TestInstance.Lifecycle.PER_CLASS)
@EnabledIfEnvironmentVariable(named = "SIIP_INTEGRATION_DB", matches = "true")
@TestPropertySource(properties = "spring.main.web-application-type=none")
class MeasurementIntegrationTest {
    @Autowired JdbcTemplate jdbc;
    @Autowired CatalogService catalog;
    @Autowired MeasurementService measurements;
    @Autowired IdentityService identity;
    @Autowired AuditService audit;
    UUID site, otherSite, sensor, source, secondSource, equipment;
    static final Instant FROM = Instant.parse("2024-01-01T00:00:00Z");
    static final Instant TO = Instant.parse("2024-01-02T00:00:00Z");

    @BeforeAll
    void requireDedicatedDatabase() {
        String database=jdbc.queryForObject("SELECT current_database()",String.class);
        assertThat(database).as("La recette refuse toute base autre qu'une base siip_test_backend_*")
            .startsWith("siip_test_backend_");
    }

    @BeforeEach
    void fixture() {
        UUID solar = jdbc.queryForObject("SELECT id FROM siip.industrial_domain WHERE code='SOLAR_PV'", UUID.class);
        site=UUID.randomUUID(); otherSite=UUID.randomUUID(); sensor=UUID.randomUUID(); source=UUID.randomUUID(); secondSource=UUID.randomUUID();
        UUID type=UUID.randomUUID(), definition=UUID.randomUUID(), component=UUID.randomUUID(); equipment=UUID.randomUUID();
        jdbc.update("INSERT INTO siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) VALUES(?,?,?,'Fixture DEMO','UTC','TEST',1)",site,solar,"site-"+site);
        jdbc.update("INSERT INTO siip.installation(id,domain_id,code,name,time_zone,profile_code,profile_version) VALUES(?,?,?,'Autre fixture DEMO','UTC','TEST',1)",otherSite,solar,"site-"+otherSite);
        jdbc.update("INSERT INTO siip.equipment_type(id,domain_id,code,name) VALUES(?,?,?,'Fixture DEMO')",type,solar,"type-"+type);
        jdbc.update("INSERT INTO siip.equipment(id,installation_id,domain_id,equipment_type_id,code,name) VALUES(?,?,?,?, 'meter','Fixture DEMO')",equipment,site,solar,type);
        jdbc.update("INSERT INTO siip.component(id,equipment_id,code,name,component_type_code) VALUES(?,?,'part','Fixture DEMO','TEST')",component,equipment);
        jdbc.update("INSERT INTO siip.measurement_definition(id,domain_id,code,version,name,value_kind,dimension,canonical_unit,aggregation) VALUES(?,?,?,1,'Fixture DEMO','NUMERIC','POWER','kW','INSTANT')",definition,solar,"power-"+definition);
        jdbc.update("INSERT INTO siip.sensor(id,installation_id,domain_id,equipment_id,measurement_definition_id,value_kind,code,name) VALUES(?,?,?,?,?,'NUMERIC','power','Fixture DEMO')",sensor,site,solar,equipment,definition);
        for (UUID id : new UUID[]{source,secondSource}) {
            jdbc.update("INSERT INTO siip.data_source(id,installation_id,code,configuration_version,source_kind,generation_method,timestamp_time_zone) VALUES(?,?,?,1,'DEMO','DEMO_FIXTURE','UTC')",id,site,"source-"+id);
            jdbc.update("INSERT INTO siip.source_channel(id,installation_id,data_source_id,sensor_id,external_signal,source_unit) VALUES(?,?,?,?, 'power','kW')",UUID.randomUUID(),site,id,sensor);
        }
        insert(source,"2024-01-01T00:00:00Z","0");
        insert(source,"2024-01-01T00:15:00Z","null");
        insert(source,"2024-01-01T00:30:00Z","3");
        insert(secondSource,"2024-01-01T00:00:00Z","99");
    }

    void insert(UUID sourceId,String at,String value) {
        String message="""
          {"contract_version":1,"points":[{"external_signal":"power","observed_at":"%s","value":%s,"source_unit":"kW"}]}
          """.formatted(at,value);
        var status=jdbc.queryForObject("SELECT status FROM siip.admit_message(?,?,?)",String.class,sourceId,UUID.randomUUID().toString(),message.getBytes(StandardCharsets.UTF_8));
        assertThat(status).isEqualTo("ACCEPTED");
    }

    @Test void catalogRespectsInstallationAndReturnsTheRealDomain() {
        assertThat(catalog.domains()).extracting(CatalogService.DomainView::code).contains("SOLAR_PV","WIND");
        assertThat(catalog.installation(site).code()).startsWith("site-");
        assertThat(catalog.equipment(site,0,10)).extracting(CatalogService.EquipmentView::code).containsExactly("meter");
        assertThat(catalog.equipment(otherSite,0,10)).isEmpty();
        assertThat(catalog.components(site,equipment,0,10)).extracting(CatalogService.ComponentView::code).containsExactly("part");
        assertThat(catalog.sensors(site,equipment,0,10)).extracting(CatalogService.SensorView::canonicalUnit).containsExactly("kW");
        assertThatThrownBy(() -> catalog.sensors(otherSite,equipment,0,10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> catalog.equipment(site,0,101)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> catalog.installation(UUID.randomUUID())).isInstanceOf(IllegalArgumentException.class);
    }

    @Test void sourceTimeAndCursorStayBoundedAndMissingIsNotZero() {
        var first=measurements.read(site,source,sensor,FROM,TO,null,2);
        assertThat(first.items()).hasSize(2);
        assertThat(first.items().get(0).valueNumeric()).isEqualTo(0.0);
        assertThat(first.items().get(0).sourceKind()).isEqualTo("DEMO");
        assertThat(first.items().get(0).canonicalUnit()).isEqualTo("kW");
        assertThat(first.items().get(1).qualityStatus()).isEqualTo("MISSING");
        assertThat(first.items().get(1).valueNumeric()).isNull();
        var next=measurements.read(site,source,sensor,FROM,TO,first.nextAfter(),2);
        assertThat(next.items()).extracting(MeasurementService.MeasurementView::valueNumeric).containsExactly(3.0);
        assertThat(next.nextAfter()).isNull();
        assertThat(measurements.read(site,secondSource,sensor,FROM,TO,null,10).items()).extracting(MeasurementService.MeasurementView::valueNumeric).containsExactly(99.0);
        assertThat(measurements.read(site,source,sensor,FROM,Instant.parse("2024-01-01T00:15:00Z"),null,10).items()).hasSize(1);
        assertThatThrownBy(() -> measurements.read(otherSite,source,sensor,FROM,TO,null,10)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test void invalidWindowsAndPagesAreRejected() {
        assertThatThrownBy(() -> measurements.read(site,source,sensor,TO,FROM,null,10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> measurements.read(site,source,sensor,FROM,FROM.plusSeconds(32L*86400),null,10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> measurements.read(site,source,sensor,FROM,TO,null,501)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> measurements.read(site,source,sensor,FROM,TO,TO,10)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test void identitiesAndRoleGrantsAreSeparatedByScopeAndInstallation() {
        UUID user=UUID.randomUUID();
        UUID admin=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='PLATFORM_ADMIN'",UUID.class);
        UUID operator=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='OPERATOR'",UUID.class);
        UUID manager=jdbc.queryForObject("SELECT id FROM siip.app_role WHERE code='MAINTENANCE_MANAGER'",UUID.class);
        jdbc.update("INSERT INTO siip.app_user(id,normalized_email,display_name,status) VALUES(?,?,'Fixture DEMO','DISABLED')",user,user+"@example.invalid");
        jdbc.update("INSERT INTO siip.user_role(user_id,role_id) VALUES(?,?)",user,admin);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id,granted_at,revoked_at) VALUES(?,?,?,'2024-01-01T00:00:00Z','2024-01-02T00:00:00Z')",user,site,operator);
        jdbc.update("INSERT INTO siip.installation_access(user_id,installation_id,role_id) VALUES(?,?,?)",user,otherSite,manager);
        assertThat(identity.user(user).status()).isEqualTo("DISABLED");
        assertThat(identity.platformRoles(user,0,10)).extracting(IdentityService.RoleGrant::code).containsExactly("PLATFORM_ADMIN");
        var revoked=identity.installationRoles(user,site,0,10);
        assertThat(revoked).extracting(IdentityService.RoleGrant::code).containsExactly("OPERATOR");
        assertThat(revoked.getFirst().revokedAt()).isEqualTo(Instant.parse("2024-01-02T00:00:00Z"));
        assertThat(identity.installationRoles(user,otherSite,0,10)).extracting(IdentityService.RoleGrant::code).containsExactly("MAINTENANCE_MANAGER");
        assertThat(identity.installationRoles(user,otherSite,1,1)).isEmpty();
        assertThatThrownBy(() -> identity.user(UUID.randomUUID())).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> identity.installationRoles(user,UUID.randomUUID(),0,10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> identity.platformRoles(user,-1,10)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test void auditFiltersInstallationAndPaginatesEventsWithEqualTimestamps() {
        UUID a=UUID.fromString("00000000-0000-0000-0000-000000000101");
        UUID b=UUID.fromString("00000000-0000-0000-0000-000000000102");
        UUID correlation=UUID.randomUUID();
        for (UUID id : new UUID[]{b,a}) {
            jdbc.update("""
              INSERT INTO siip.audit_event(id,installation_id,actor_kind,action_code,target_type,target_reference,occurred_at,correlation_id,details)
              VALUES(?,?,'SYSTEM','TEST_ACTION','fixture','{}'::jsonb,'2024-01-01T12:00:00Z',?,'{"fixture":true}'::jsonb)
              """,id,site,correlation);
        }
        jdbc.update("""
          INSERT INTO siip.audit_event(id,installation_id,actor_kind,action_code,target_type,target_reference,occurred_at,correlation_id,details)
          VALUES(?,?,'SYSTEM','OTHER_SITE','fixture','{}'::jsonb,'2024-01-01T12:00:00Z',?,'{}'::jsonb)
          """,UUID.randomUUID(),otherSite,UUID.randomUUID());
        jdbc.update("""
          INSERT INTO siip.audit_event(id,actor_kind,action_code,target_type,target_reference,occurred_at,correlation_id,details)
          VALUES(?,'SYSTEM','GLOBAL_EVENT','fixture','{}'::jsonb,'2024-01-01T12:00:00Z',?,'{}'::jsonb)
          """,UUID.randomUUID(),UUID.randomUUID());
        var first=audit.byInstallation(site,FROM,TO,null,1);
        assertThat(first.items()).extracting(AuditService.AuditView::id).containsExactly(a);
        assertThat(first.items().getFirst().detailsJson()).contains("fixture");
        assertThat(first.items().getFirst().correlationId()).isEqualTo(correlation);
        assertThat(first.nextAfter()).isNotNull();
        var next=audit.byInstallation(site,FROM,TO,first.nextAfter(),1);
        assertThat(next.items()).extracting(AuditService.AuditView::id).containsExactly(b);
        assertThat(next.nextAfter()).isNull();
        assertThat(audit.byInstallation(otherSite,FROM,TO,null,10).items()).extracting(AuditService.AuditView::actionCode).containsExactly("OTHER_SITE");
        assertThat(audit.byInstallation(site,FROM,Instant.parse("2024-01-01T12:00:00Z"),null,10).items()).isEmpty();
    }

    @Test void auditRejectsInvalidBoundsCursorAndUnknownInstallation() {
        assertThatThrownBy(() -> audit.byInstallation(site,TO,FROM,null,10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> audit.byInstallation(site,FROM,FROM.plusSeconds(32L*86400),null,10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> audit.byInstallation(site,FROM,TO,new AuditService.Cursor(TO,UUID.randomUUID()),10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> audit.byInstallation(site,FROM,TO,new AuditService.Cursor(FROM,null),10)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> audit.byInstallation(site,FROM,TO,null,101)).isInstanceOf(IllegalArgumentException.class);
        assertThatThrownBy(() -> audit.byInstallation(UUID.randomUUID(),FROM,TO,null,10)).isInstanceOf(IllegalArgumentException.class);
    }

    @Test void auditFindsRealIngestionRejectionInItsInstallation() {
        Instant now=jdbc.queryForObject("SELECT clock_timestamp()",OffsetDateTime.class).toInstant();
        UUID correlation=jdbc.queryForObject("SELECT receipt_id FROM siip.admit_message(?,?,?)",UUID.class,
            source,UUID.randomUUID().toString(),"invalid json".getBytes(StandardCharsets.UTF_8));
        var events=audit.byInstallation(site,now.minusSeconds(60),now.plusSeconds(60),null,100).items();
        assertThat(events).anySatisfy(event -> {
            assertThat(event.actionCode()).isEqualTo("INGESTION_REJECTED");
            assertThat(event.actorKind()).isEqualTo("SYSTEM");
            assertThat(event.correlationId()).isEqualTo(correlation);
            assertThat(event.detailsJson()).contains("INVALID_MESSAGE");
        });
        assertThat(audit.byInstallation(otherSite,now.minusSeconds(60),now.plusSeconds(60),null,100).items()).isEmpty();
    }
}
