"""Génère le contrat OpenAPI du premier lot de lecture 03B (Python standard)."""
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
text = {"type": "string"}
uuid = {"type": "string", "format": "uuid"}
instant = {"type": "string", "format": "date-time"}
boolean = {"type": "boolean"}
integer = {"type": "integer"}
nullable = lambda obj: {"anyOf": [obj, {"type": "null"}]}
ref = lambda name: {"$ref": f"#/components/schemas/{name}"}
def obj(fields):
    return {"type": "object", "properties": fields, "required": list(fields)}
def page(item):
    return obj({"items": {"type": "array", "items": ref(item)}, "page": integer, "size": integer})
schemas = {
    "Installation": obj(dict(id=uuid, domainId=uuid, code=text, name=text, timeZone=text)),
    "Equipment": obj(dict(id=uuid, typeId=uuid, code=text, name=text, active=boolean)),
    "Component": obj(dict(id=uuid, code=text, name=text, typeCode=text, active=boolean)),
    "Sensor": obj(dict(id=uuid, componentId=nullable(uuid), code=text, name=text, valueKind=text, dimension=text,
        canonicalUnit=nullable(text), aggregation=text, expectedIntervalSeconds=nullable(integer), active=boolean)),
    "Source": obj(dict(id=uuid, code=text, version=integer, sourceKind=text, generationMethod=nullable(text),
        timestampTimeZone=text, active=boolean)),
    "Observation": obj(dict(observedAt=instant, intervalEnd=nullable(instant), valueKind=text,
        valueNumeric=nullable({"type":"number"}), valueEnum=nullable(text), valueBoolean=nullable(boolean),
        qualityStatus=text, qualityReason=nullable(text), sourceUnit=nullable(text), canonicalUnit=nullable(text),
        aggregation=text, sourceKind=text, generationMethod=nullable(text), sourceVersion=integer)),
    "MonitorObservation": obj(dict(observedAt=instant, intervalEnd=nullable(instant), receivedAt=nullable(instant),
        valueNumeric=nullable({"type":"number"}), valueEnum=nullable(text), valueBoolean=nullable(boolean),
        qualityStatus=text, qualityReason=nullable(text))),
    "MonitorSnapshot": obj(dict(installationId=uuid, equipmentId=uuid, sensorId=uuid, sourceId=uuid, snapshotAt=instant,
        sourceKind=text, generationMethod=nullable(text), canonicalUnit=nullable(text), expectedIntervalSeconds=nullable(integer),
        sourceActive=boolean, sensorActive=boolean, observation=nullable(ref("MonitorObservation")))),
    "ApiError": obj(dict(code=text, message=text)),
}
for name in ("Installation", "Equipment", "Component", "Sensor", "Source"):
    schemas[name + "Page"] = page(name)
schemas["ObservationPage"] = obj(dict(installationId=uuid, sourceId=uuid, sensorId=uuid, from_=instant, to=instant,
    items={"type":"array", "items":ref("Observation")}, nextAfter=nullable(instant)))
schemas["ObservationPage"]["properties"]["from"] = schemas["ObservationPage"]["properties"].pop("from_")
schemas["ObservationPage"]["required"] = ["from" if x == "from_" else x for x in schemas["ObservationPage"]["required"]]
def param(name, location, schema, required=False, description=""):
    p={"name":name, "in":location, "required":required, "schema":schema}
    if description: p["description"]=description
    return p
site=param("site", "path", uuid, True, "Identifiant de l’installation autorisée.")
equipment=param("equipmentId", "path", uuid, True)
sensor=param("sensorId", "path", uuid, True)
pagination=[param("page","query",{"type":"integer","minimum":0,"maximum":10000,"default":0}),
            param("size","query",{"type":"integer","minimum":1,"maximum":100,"default":50})]
measure_params=[param("sourceId","query",uuid,True),param("sensorId","query",uuid,True),
    param("from","query",instant,True,"Début inclus ; fenêtre maximale de 31 jours."),
    param("to","query",instant,True,"Fin exclue."),param("after","query",instant,False,"Curseur nextAfter de la page précédente."),
    param("size","query",{"type":"integer","minimum":1,"maximum":500,"default":100})]
def operation(summary, response, params):
    return {"summary":summary,"parameters":params,"responses":{
      "200":{"description":"Lecture autorisée","content":{"application/json":{"schema":ref(response)}}},
      "400":{"description":"Paramètres ou contexte invalides","content":{"application/json":{"schema":ref("ApiError")}}},
      "401":{"description":"Session absente ou invalide"},"403":{"description":"Accès à l’installation refusé"}}}
prefix="/api/v1/installations"
paths={
    prefix:{"get":operation("Lister les installations attribuées","InstallationPage",pagination)},
    prefix+"/{site}":{"get":operation("Consulter une installation","Installation",[site])},
    prefix+"/{site}/equipment":{"get":operation("Lister les équipements","EquipmentPage",[site]+pagination)},
    prefix+"/{site}/equipment/{equipmentId}/components":{"get":operation("Lister les composants","ComponentPage",[site,equipment]+pagination)},
    prefix+"/{site}/equipment/{equipmentId}/sensors":{"get":operation("Lister les capteurs","SensorPage",[site,equipment]+pagination)},
    prefix+"/{site}/equipment/{equipmentId}/sensors/{sensorId}/sources":{"get":operation("Lister les sources liées au capteur","SourcePage",[site,equipment,sensor]+pagination)},
    prefix+"/{site}/equipment/{equipmentId}/sensors/{sensorId}/monitoring":{"get":operation("Lire la dernière mesure enregistrée","MonitorSnapshot",[site,equipment,sensor,param("sourceId","query",uuid,True)])},
    prefix+"/{site}/sources":{"get":operation("Lister les sources versionnées","SourcePage",[site]+pagination)},
    prefix+"/{site}/measurements":{"get":operation("Consulter les mesures d’un canal","ObservationPage",[site]+measure_params)},
}
stream_path=prefix+"/{site}/equipment/{equipmentId}/sensors/{sensorId}/monitoring/events"
paths[stream_path]={"get":{"summary":"Surveiller les changements d’un instantané autorisé", "parameters":[site,equipment,sensor,param("sourceId","query",uuid,True)],
    "description":"Flux SSE de notifications après lecture des données enregistrées ; relire l'instantané REST après connexion et notification. Limité à huit connexions locales.",
    "responses":{"200":{"description":"Flux SSE","content":{"text/event-stream":{"schema":{"type":"string"}}}},
      "400":{"description":"Contexte invalide"},"401":{"description":"Session absente ou invalide"},
      "403":{"description":"Accès à l’installation refusé"},"429":{"description":"Capacité locale atteinte"}}}}
doc={"openapi":"3.1.0", "info":{"title":"SIIP — lecture métier", "version":"0.2.0",
    "description":"Contrat partiel de lecture, incluant le premier instantané de surveillance. Authentification de session documentée séparément ; développement local uniquement."},
    "servers":[{"url":"http://127.0.0.1:8080","description":"Profil security-local ; port configurable."}],
    "security":[{"sessionCookie":[]}], "paths":paths,
    "components":{"securitySchemes":{"sessionCookie":{"type":"apiKey","in":"cookie","name":"JSESSIONID"}},"schemas":schemas}}
output=root / "backend" / "openapi-03b.json"
output.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print(f"Contrat généré : {output}")
