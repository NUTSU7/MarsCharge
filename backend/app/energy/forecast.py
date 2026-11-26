"""Solar forecast over the dispatch horizon: sun geometry times extrapolated storm attenuation."""
from dataclasses import dataclass

import numpy as np

from app import config
from app.game import clock
from app.game.storms import StormSystem

SAMPLES_PER_STEP = 4


@dataclass
class Forecast:
    start_h: float
    step_h: list[float]               # step lengths; the first may be partial
    solar_kw: list[float]


def solar_now(lat: float, lon: float, t_h: float, peak_kw: float, weather: StormSystem) -> float:
    illum = clock.illumination(lat, lon, t_h * config.HOUR_SECONDS)
    return peak_kw * illum * (1.0 - weather.attenuation(lat, lon, t_h))


def make_forecast(lat: float, lon: float, t_h: float, first_step_h: float, peak_kw: float,
                  weather: StormSystem, noise: float = 0.0,
                  rng: np.random.Generator | None = None) -> Forecast:
    steps = [first_step_h] + [1.0] * (config.HORIZON_STEPS - 1)
    times, start = [], t_h
    for length in steps:
        times += [start + length * (i + 0.5) / SAMPLES_PER_STEP for i in range(SAMPLES_PER_STEP)]
        start += length
    attenuation = weather.forecast(lat, lon, times, noise, rng)
    power = [peak_kw * clock.illumination(lat, lon, t * config.HOUR_SECONDS) * (1.0 - a)
             for t, a in zip(times, attenuation)]
    solar = [sum(power[i:i + SAMPLES_PER_STEP]) / SAMPLES_PER_STEP
             for i in range(0, len(power), SAMPLES_PER_STEP)]
    return Forecast(t_h, steps, solar)
