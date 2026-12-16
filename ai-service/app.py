"""Service IA interne local : candidat PV v2, quatre intervalles par analyse."""
from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import secrets
import sys
from threading import BoundedSemaphore
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

sys.path.insert(0,str(Path(__file__).resolve().parent/'anomaly/src'))
from detector_v2 import ARTIFACT_DIR, load_model, predict_window
from laboratory import SolarLaboratory
from forecast.runtime import predict as predict_forecast

LOGGER=logging.getLogger('siip.ai')
SCIENTIFIC_STATUS='OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED'


class BodyLimit:
    def __init__(self,app,maximum=16384):
        self.app=app;self.maximum=maximum

    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        correlation_id=str(uuid4())
        scope.setdefault('state',{})['correlation_id']=correlation_id
        if scope['method']!='POST':return await self.app(scope,receive,send)
        body=bytearray()
        while True:
            message=await receive()
            if message['type']=='http.disconnect':return
            body.extend(message.get('body',b''))
            if len(body)>self.maximum:
                response=JSONResponse(status_code=413,content={'code':'REQUEST_TOO_LARGE','correlation_id':correlation_id})
                return await response(scope,receive,send)
            if not message.get('more_body',False):break
        delivered=False
        async def limited_receive():
            nonlocal delivered
            if delivered:return await receive()
            delivered=True
            return {'type':'http.request','body':bytes(body),'more_body':False}
        await self.app(scope,limited_receive,send)


class StrictModel(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)


class Units(StrictModel):
    ac_power_kw: Literal['kW']
    poa_irradiance_w_m2: Literal['W/m2']
    ambient_temperature_c: Literal['degC']


class Observation(StrictModel):
    dataset_id: Literal['pvdaq-2107-meter-2024-v1']
    system_id: Literal['2107']
    interval_start_utc: str=Field(max_length=40)
    interval_start_local: str=Field(max_length=40)
    ac_power_kw: str=Field(max_length=48)
    poa_irradiance_w_m2: str=Field(max_length=48)
    ambient_temperature_c: str=Field(max_length=48)
    poa_samples: Literal['0','1','2','3']
    missing_fields: str=Field(max_length=128)
    measurement_complete: Literal['0','1']


class AnalysisInput(StrictModel):
    system_id: Literal[2107]
    units: Units
    observations: list[Observation]=Field(min_length=4,max_length=4)


class ClassificationInput(StrictModel):
    minute: str=Field(min_length=25,max_length=25,pattern=r'^2022-\d{2}-\d{2}T\d{2}:\d{2}:00\+04:00$')


class ResultBase(BaseModel):
    correlation_id: str
    model_id: Literal['pvdaq2107-model1-v2']
    model_sha256: str
    scientific_status: Literal['OFFLINE_CANDIDATE_NOT_OPERATIONALLY_VALIDATED']


class AbstainedResult(ResultBase):
    status: Literal['ABSTAINED']
    reason: str
    is_anomaly: None


class ScoredResult(ResultBase):
    status: Literal['SCORED']
    source_kind: Literal['PUBLIC_DATASET']
    generation_method: Literal['DATASET_REPLAY']
    window_start_utc: str
    window_end_exclusive_utc: str
    observed_power_kw: FiniteFloat
    expected_power_kw: FiniteFloat
    relative_power_deficit: FiniteFloat
    mean_relative_power_deficit: FiniteFloat
    score: FiniteFloat
    score_method: Literal['negative_score_samples']
    score_threshold: FiniteFloat
    is_anomaly: bool
    signal: Literal['UNDERPERFORMANCE_TO_REVIEW','NO_SIGNAL']
    baseline_flag: bool


def create_app(*,api_key=None,artifact_dir=ARTIFACT_DIR):
    @asynccontextmanager
    async def lifespan(app):
        key=api_key if api_key is not None else os.environ.get('SIIP_AI_API_KEY','')
        if len(key)<32:raise RuntimeError('Configurer une clé interne SIIP_AI_API_KEY d’au moins 32 caractères')
        app.state.bundle,app.state.manifest=load_model(artifact_dir)
        app.state.laboratory=SolarLaboratory()
        app.state.api_key=key
        app.state.inference_slot=BoundedSemaphore(1)
        yield
        app.state.bundle=None
        app.state.api_key=None

    app=FastAPI(title='SIIP — inférence photovoltaïque interne',version='0.2.0',
        lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
    app.add_middleware(BodyLimit)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request,exc):
        return JSONResponse(status_code=422,content={'code':'INVALID_ANALYSIS_INPUT',
            'correlation_id':request.state.correlation_id})

    @app.exception_handler(HTTPException)
    async def http_error(request,exc):
        return JSONResponse(status_code=exc.status_code,content={'code':exc.detail,
            'correlation_id':request.state.correlation_id})

    def service_access(request:Request,key:Annotated[str|None,Header(alias='X-SIIP-AI-Key')]=None):
        expected=request.app.state.api_key
        if key is None or not secrets.compare_digest(key.encode('utf-8'),expected.encode('utf-8')):
            raise HTTPException(401,'INVALID_SERVICE_CREDENTIALS')

    @app.get('/health')
    def health(request:Request):
        return {'status':'READY','model_id':'pvdaq2107-model1-v2','scientific_status':SCIENTIFIC_STATUS,
            'solar_models':['pvdaq2107-model1-v2','model2_pv_reunion_v1','pvdaq2107-forecast-v1']}

    @app.get('/v1/pv/laboratory',dependencies=[Depends(service_access)])
    def evidence(request:Request):
        return request.app.state.laboratory.evidence()

    @app.post('/v1/pv/classification/predict',dependencies=[Depends(service_access)])
    def classify(payload:ClassificationInput,request:Request):
        slot=request.app.state.inference_slot
        if not slot.acquire(blocking=False):raise HTTPException(503,'INFERENCE_BUSY')
        try:
            result=request.app.state.laboratory.classify(payload.minute)
            return {**result,'correlation_id':request.state.correlation_id}
        except ValueError:raise HTTPException(422,'UNKNOWN_AUDITED_MINUTE') from None
        finally:slot.release()

    @app.post('/v1/pv/forecast/predict',dependencies=[Depends(service_access)])
    def forecast(payload:AnalysisInput,request:Request):
        slot=request.app.state.inference_slot
        if not slot.acquire(blocking=False):raise HTTPException(503,'INFERENCE_BUSY')
        try:
            lab=request.app.state.laboratory
            result=predict_forecast(payload.model_dump(),lab.forecast)
            return {**result,'model_id':'pvdaq2107-forecast-v1','model_sha256':lab.forecast_manifest['sha256'],
                'scientific_status':'EXPERIMENTAL_TEMPORAL_HOLDOUT_SAME_SITE',
                'source_kind':'PUBLIC_DATASET','generation_method':'DATASET_REPLAY','correlation_id':request.state.correlation_id}
        finally:slot.release()

    @app.post('/v1/pv/anomaly/predict',response_model=ScoredResult|AbstainedResult,
              dependencies=[Depends(service_access)])
    def predict(payload:AnalysisInput,request:Request):
        slot=request.app.state.inference_slot
        if not slot.acquire(blocking=False):raise HTTPException(503,'INFERENCE_BUSY')
        try:
            result=predict_window(payload.model_dump(),request.app.state.bundle)
            return {**result,'model_id':'pvdaq2107-model1-v2',
                'model_sha256':request.app.state.manifest['bundle_sha256'],
                'correlation_id':request.state.correlation_id}
        except Exception:
            LOGGER.exception('Échec analyse %s',request.state.correlation_id)
            raise HTTPException(500,'ANALYSIS_FAILED') from None
        finally:
            slot.release()
    return app


app=create_app()
