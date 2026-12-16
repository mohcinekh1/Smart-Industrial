"""Références AC comparables, ajustées uniquement aux lignes d'apprentissage."""
from dataclasses import dataclass
from datetime import timedelta, timezone

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor

KINDS=("irradiance_proportional","weather_median","weather_calendar_median")
STANDARD_TIME=timezone(timedelta(hours=-8))


def inputs(rows, kind):
    if kind not in KINDS:
        raise ValueError('Référence inconnue')
    values=[]
    for row in rows:
        if row.timestamp.tzinfo is None:
            raise ValueError('Horodatage sans fuseau')
        features=[row.irradiance,row.temperature]
        if kind=='weather_calendar_median':
            local=row.timestamp.astimezone(STANDARD_TIME)
            features += [local.hour+local.minute/60,local.timetuple().tm_yday]
        values.append(features)
    array=np.asarray(values,dtype=float).reshape(-1,4 if kind=='weather_calendar_median' else 2)
    if not np.isfinite(array).all():
        raise ValueError('Features non finies')
    return array


@dataclass
class PowerReference:
    kind: str
    estimator: object

    def predict(self, rows):
        x=inputs(rows,self.kind)
        if not len(x):return np.empty(0)
        prediction=(x[:,0]*self.estimator if self.kind=='irradiance_proportional' else self.estimator.predict(x))
        if not np.isfinite(prediction).all():raise ValueError('Puissance attendue non finie')
        return np.maximum(0,np.asarray(prediction,dtype=float))


def fit_power_reference(kind, rows, random_seed=2107):
    if not rows or any(row.power_kw<=0 or row.irradiance<=0 for row in rows):
        raise ValueError('La référence exige des observations positives d’apprentissage')
    x=inputs(rows,kind)
    y=np.asarray([row.power_kw for row in rows])
    if not np.isfinite(y).all():raise ValueError('Puissance non finie')
    if kind=='irradiance_proportional':
        estimator=float(np.median(y/x[:,0]))
    else:
        estimator=HistGradientBoostingRegressor(loss='quantile',quantile=.5,
            monotonic_cst=[1]+[0]*(x.shape[1]-1),max_iter=100,max_leaf_nodes=15,
            min_samples_leaf=40,early_stopping=False,random_state=random_seed)
        estimator.fit(x,y)
    return PowerReference(kind,estimator)
