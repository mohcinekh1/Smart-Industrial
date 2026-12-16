"""Generate the bounded local workflow API contract; no software fixtures or measurements."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
schemas = {}
def ref(name): return {'$ref': '#/components/schemas/'+name}
def string(fmt=None, nullable=False): return {'type': 'string', **({'format':fmt} if fmt else {}), **({'nullable':True} if nullable else {})}
def obj(properties, required=None): return {'type':'object','properties':properties,'required':list(properties) if required is None else required}
def array(item, maximum=None): return {'type':'array','items':item, **({'maxItems':maximum} if maximum is not None else {})}
def model(name, fields, ids='', dates='', nullable=''):
    props={k:string() for k in fields.split()}
    props.update({k:string('uuid') for k in ids.split()})
    props.update({k:string('date-time') for k in dates.split()})
    props.update({k:string(nullable=True) for k in nullable.split()})
    schemas[name]=obj(props); return props

a=model('Alert','status ruleVersion authorName creationComment modelId','id installationId analysisId createdBy','createdAt updatedAt observedStart observedEnd')
a['status']={'type':'string','enum':['OPEN','ACKNOWLEDGED','CLOSED']};a['version']={'type':'integer','minimum':0};schemas['Alert']['required'].append('version')
i=model('Intervention','title description assigneeName status','id installationId alertId assigneeId createdBy','scheduledAt createdAt updatedAt','report')
i['status']={'type':'string','enum':['PLANNED','IN_PROGRESS','COMPLETED','CANCELLED']};i['version']={'type':'integer','minimum':0};schemas['Intervention']['required'].append('version')
schemas['Permissions']=obj({'userId':string('uuid'),'canReview':{'type':'boolean'},'canManage':{'type':'boolean'}})
e=model('Event','action actorName toStatus comment','id actorId','occurredAt','fromStatus');e['version']={'type':'integer','minimum':0};schemas['Event']['required'].append('version')
schemas['History']=obj({'items':array(ref('Event'),100),'hasMore':{'type':'boolean'}})
schemas['Assignees']=obj({'items':array(obj({'id':string('uuid'),'name':string()}),200),'hasMore':{'type':'boolean'}})
model('Analysis','authorName task status inputScope datasetReference modelId scientificStatus','id contextInstallationId requestedBy sourceId','startedAt recordedAt dataStart dataEnd','modelSha256 reason')
schemas['Analysis']['properties']['preview']={'type':'object'};schemas['Analysis']['required'].append('preview')
schemas['AlertDetail']=obj({'alert':ref('Alert'),'analysis':ref('Analysis'),'result':{'type':'object'},'history':ref('History'),'interventions':array(ref('Intervention'),20),'moreInterventions':{'type':'boolean'},'permissions':ref('Permissions')})
schemas['InterventionDetail']=obj({'intervention':ref('Intervention'),'alert':ref('Alert'),'history':ref('History'),'permissions':ref('Permissions')})
for name in ['Alert','Intervention']:
    schemas[name+'Creation']=obj({'item':ref(name),'alreadyExists':{'type':'boolean'}})
    schemas[name+'Page']=obj({'items':array(ref(name),50),'page':{'type':'integer','minimum':0},'size':{'type':'integer','minimum':1,'maximum':50},'total':{'type':'integer','minimum':0},'counts':{'type':'object','additionalProperties':{'type':'integer','minimum':0},'description':'Compteurs de toute l’installation, indépendants du filtre de liste.'}})
schemas['NewAlert']=obj({'analysisId':string('uuid'),'comment':{'type':'string','minLength':10,'maxLength':2000}})
schemas['NewIntervention']=obj({'alertId':string('uuid'),'title':{'type':'string','minLength':5,'maxLength':160},'description':{'type':'string','minLength':10,'maxLength':3000},'assigneeId':string('uuid'),'scheduledAt':string('date-time')})
for name,values in [('Alert',['ACKNOWLEDGE','CLOSE','REOPEN']),('Intervention',['START','REPORT','COMPLETE','CANCEL'])]:
    schemas[name+'Action']=obj({'action':{'type':'string','enum':values},'expectedVersion':{'type':'integer','minimum':0},'comment':{'type':'string','minLength':10,'maxLength':3000}})
schemas['Error']=obj({'code':string(),'message':string(),'correlationId':string('uuid')})
paths={}
def endpoint(path,method,summary,result,body=None,listing=False,maintenance=False):
    params=[{'name':'site','in':'path','required':True,'schema':string('uuid')}]
    if '{id}' in path: params.append({'name':'id','in':'path','required':True,'schema':string('uuid')})
    if listing:
        params += [{'name':'page','in':'query','schema':{'type':'integer','minimum':0,'maximum':10000,'default':0}}, {'name':'size','in':'query','schema':{'type':'integer','minimum':1,'maximum':50,'default':20}}, {'name':'status','in':'query','schema':schemas['Intervention' if maintenance else 'Alert']['properties']['status']}]
        if maintenance:params.append({'name':'alertId','in':'query','schema':string('uuid')})
    responses={'200':{'description':'Réponse autorisée ; Cache-Control: no-store','content':{'application/json':{'schema':ref(result)}}}}
    for status in ['400','401','403','404','409','422','503']:
        responses[status]={'description':{'400':'Demande invalide','401':'Session absente','403':'Rôle ou installation refusé','404':'Ressource non disponible dans ce contexte','409':'État, version ou demande en conflit','422':'Analyse non éligible à une alerte de site','503':'Stockage indisponible'}[status]}
        if status not in ['401','403']: responses[status]['content']={'application/json':{'schema':ref('Error')}}
    item={'summary':summary,'parameters':params,'responses':responses}
    if body:
        item['requestBody']={'required':True,'content':{'application/json':{'schema':ref(body)}}}
        params.append({'name':'X-CSRF-TOKEN','in':'header','required':True,'schema':string(),'description':'Obtenu par GET /api/security/csrf avec la même session.'})
    if path=='/maintenance' and method=='post':params.append({'name':'Idempotency-Key','in':'header','required':True,'schema':string('uuid')})
    paths.setdefault('/api/v1/installations/{site}'+path,{})[method]=item

endpoint('/workflow/access','get','Droits locaux de la personne connectée','Permissions')
endpoint('/alerts','get','Lister les alertes d’examen','AlertPage',listing=True)
endpoint('/alerts','post','Créer ou retrouver une alerte depuis une anomalie M1','AlertCreation','NewAlert')
endpoint('/alerts/{id}','get','Consulter preuve et historique de l’alerte','AlertDetail')
endpoint('/alerts/{id}/actions','post','Acquitter, clôturer ou rouvrir selon rôle et version','Alert','AlertAction')
endpoint('/maintenance','get','Lister les interventions','InterventionPage',listing=True,maintenance=True)
endpoint('/maintenance','post','Planifier une intervention, rôle responsable requis','InterventionCreation','NewIntervention')
endpoint('/maintenance/assignees','get','Personnes autorisées à être affectées, rôle responsable requis','Assignees')
endpoint('/maintenance/{id}','get','Consulter intervention et historique','InterventionDetail')
endpoint('/maintenance/{id}/actions','post','Démarrer, renseigner, valider ou annuler selon rôle et version','Intervention','InterventionAction')
document={'openapi':'3.0.3','info':{'title':'SIIP — Alertes et maintenance solaires','version':'1.0.0','description':'Revue humaine de signaux historiques expérimentaux. Aucun diagnostic de panne physique confirmé automatiquement.'},'servers':[{'url':'http://127.0.0.1:8080'}],'security':[{'session':[]}],'paths':paths,'components':{'securitySchemes':{'session':{'type':'apiKey','in':'cookie','name':'JSESSIONID'}},'schemas':schemas}}
target=ROOT/'backend/openapi-workflow.json'
target.write_text(json.dumps(document,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'{len(paths)} chemins, {sum(len(x) for x in paths.values())} opérations ; {len(schemas)} schémas')
