"""Fit the weather-based reference for the PVDAQ 2107 AC meter."""

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor


WEATHER_FIELDS = ("poa_irradiance_w_m2", "ambient_temperature_c")


def fit_reference(
    weather: np.ndarray,
    observed_kw: np.ndarray,
    *,
    quantile: float,
    random_seed: int,
) -> HistGradientBoostingRegressor:
    model = HistGradientBoostingRegressor(
        loss="quantile",
        quantile=quantile,
        monotonic_cst=[1, 0],
        max_iter=100,
        max_leaf_nodes=15,
        min_samples_leaf=40,
        early_stopping=False,
        random_state=random_seed,
    )
    model.fit(weather, observed_kw)
    return model
