"""Reproduce the local account administration contract without credentials or fixtures."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def string(fmt=None,**options):return {'type':'string',**({'format':fmt} if fmt else {}),**options}
def obj(properties):return {'type':'object','required':list(properties),'properties':properties}
def ref(name):return {'$ref':'#/components/schemas/'+name}
def array(item,limit):return {'type':'array','items':item,'maxItems':limit}
boolean={'type':'boolean'}
integer={'type':'integer','minimum':0}
uid=string('uuid');instant=string('date-time')
role=string(enum=['PLATFORM_ADMIN','MAINTENANCE_MANAGER','OPERATOR'])
status=string(enum=['ACTIVE','DISABLED'])
schemas={
 'Context':obj({'userId':uid,'displayName':string(),'administrator':boolean,'bootstrapAvailable':boolean}),
 'Account':obj({'id':uid,'email':string('email'),'displayName':string(),'status':status,'version':integer,'createdAt':instant,'updatedAt':instant,'hasCredential':boolean,'credentialUpdatedAt':{**instant,'nullable':True},'platformAdmin':boolean,'localAccessCount':integer}),
 'Grant':obj({'roleCode':role,'roleName':string(),'scope':string(enum=['PLATFORM','INSTALLATION']),'installationId':{**uid,'nullable':True},'installationName':string(nullable=True),'grantedAt':instant,'revokedAt':{**instant,'nullable':True},'active':boolean,'installationActive':{**boolean,'nullable':True}}),
 'Event':obj({'id':uid,'action':string(),'actorId':uid,'actorName':string(),'occurredAt':instant,'comment':string(),'changes':{'type':'object','description':'Version, rôle ou ancien/nouveau nom/statut ; aucun secret.'}}),
 'Installation':obj({'id':uid,'name':string(),'code':string(),'active':boolean}),
 'History':obj({'items':array(ref('Event'),100),'hasMore':boolean}),
 'Detail':obj({'account':ref('Account'),'grants':array(ref('Grant'),1000),'moreGrants':boolean,'history':ref('History'),'self':boolean}),
 'Creation':obj({'account':ref('Account'),'alreadyExists':boolean}),
 'Mutation':obj({'detail':ref('Detail'),'alreadyApplied':boolean}),
 'Error':obj({'code':string(),'message':string(),'correlationId':uid}),
}
comment=string(minLength=10,maxLength=2000)
password=string(minLength=12,maxLength=72,writeOnly=True,description='Au plus 72 octets UTF-8 ; NUL interdit. Jamais renvoyé, journalisé ou inclus dans une empreinte de création.')
schemas['NewAccount']=obj({'email':string('email',maxLength=254),'displayName':string(minLength=1,maxLength=120),'password':password,'initialRole':string(enum=['NONE','PLATFORM_ADMIN','MAINTENANCE_MANAGER','OPERATOR']),'installationId':{**uid,'nullable':True},'comment':comment})
schemas['NewAccount']['required'].remove('installationId')
for name,fields in {'Profile':{'displayName':string(minLength=1,maxLength=120)},'Status':{'status':status},'Role':{'roleCode':role,'installationId':{**uid,'nullable':True},'granted':boolean},'Sessions':{},'Password':{'password':password}}.items():
    schemas[name]=obj({'expectedVersion':integer,**fields,'comment':comment})
schemas['Role']['required'].remove('installationId')
for name in ['Account','Installation']:
    schemas[name+'Page']=obj({'items':array(ref(name),100),'page':integer,'size':{'type':'integer','minimum':1,'maximum':100},'total':integer})
paths={}
def endpoint(path,method,summary,result,body=None,listing=False):
    parameters=[]
    if '{id}' in path:parameters.append({'name':'id','in':'path','required':True,'schema':uid})
    if listing:
        parameters.extend([{'name':'page','in':'query','schema':{'type':'integer','minimum':0,'maximum':10000,'default':0}},{'name':'size','in':'query','schema':{'type':'integer','minimum':1,'maximum':100,'default':100 if path=='/installations' else 20}}])
    if path=='/users' and method=='get':parameters.extend([{'name':'q','in':'query','schema':string(maxLength=120),'description':'Recherche littérale dans le nom et l’e-mail.'},{'name':'status','in':'query','schema':status}])
    responses={'200':{'description':'Réponse autorisée, Cache-Control: no-store','content':{'application/json':{'schema':ref(result)}}}}
    for code,description in {'400':'Demande invalide','401':'Session absente ou invalidée','403':'Administrateur requis ou action sensible sur soi-même refusée','404':'Compte inconnu','409':'Version, identité ou clé en conflit ; dernier administrateur protégé','503':'Stockage indisponible, enregistrement non confirmé'}.items():
        responses[code]={'description':description}
        if code not in ['401','403']:responses[code]['content']={'application/json':{'schema':ref('Error')}}
    operation={'summary':summary,'parameters':parameters,'responses':responses,'description':'Administrateur actif requis.' if path!='/context' else 'Accessible à la personne connectée, uniquement pour son propre contexte.'}
    if body:
        operation['requestBody']={'required':True,'content':{'application/json':{'schema':ref(body)}}}
        parameters.append({'name':'X-CSRF-TOKEN','in':'header','required':True,'schema':string(),'description':'Jeton de la même session obtenu via /api/security/csrf.'})
    if path=='/users' and method=='post':parameters.append({'name':'Idempotency-Key','in':'header','required':True,'schema':uid,'description':'Répétition sur les champs publics seulement. Ne réinitialise jamais le mot de passe existant.'})
    paths.setdefault('/api/admin'+path,{})[method]=operation
endpoint('/context','get','Contexte administratif de la personne connectée','Context')
endpoint('/users','get','Répertoire des comptes','AccountPage',listing=True)
endpoint('/users','post','Créer ou retrouver un compte sans inscription publique','Creation','NewAccount')
endpoint('/users/{id}','get','Identité, attributions et historique ciblé','Detail')
for action,body,summary in [('profile','Profile','Modifier le nom affiché'),('status','Status','Désactiver ou réactiver un autre compte'),('roles','Role','Attribuer ou révoquer un rôle explicite sur un autre compte'),('sessions','Sessions','Fermer les sessions d’un autre compte'),('password','Password','Réinitialiser le mot de passe d’un autre compte')]:endpoint('/users/{id}/'+action,'post',summary,'Mutation',body)
endpoint('/installations','get','Catalogue solaire administratif, sans mesures','InstallationPage',listing=True)
document={'openapi':'3.0.3','info':{'title':'SIIP — Comptes et rôles','version':'1.0.0','description':'Administration locale sur ordinateur. Aucun accès métier implicite, auto-attribution refusée, audit transactionnel. Bootstrap uniquement par console privée.'},'servers':[{'url':'http://127.0.0.1:8080'}],'security':[{'session':[]}],'paths':paths,'components':{'securitySchemes':{'session':{'type':'apiKey','in':'cookie','name':'JSESSIONID'}},'schemas':schemas}}
(ROOT/'backend/openapi-accounts.json').write_text(json.dumps(document,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(f'{sum(len(v) for v in paths.values())} opérations ; {len(schemas)} schémas')
