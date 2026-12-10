"""Forced transit photometry at a published ephemeris, using Sector 27 only."""

import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from astropy import constants
from astropy.io import fits

# Isolated Python omits the script directory. Load the companion from this shard.
sys.path.append(str(Path(__file__).resolve().parent))
from plot import write_phasefold


# Adopted solution, Table 4 of https://doi.org/10.1093/mnras/stab1427
EPOCH_BTJD = 1335.9020
DURATION_H = 2.239
CORE_H = 0.30 * DURATION_H
BASE_IN_H, BASE_OUT_H = 2.0, 5.0


@dataclass
class Window:
    hours: np.ndarray
    flux_ppm: np.ndarray
    contrast: np.ndarray  # Flux loss (ppm), column shift (pixel), row shift (pixel).
    core_count: int


def measure(time: np.ndarray, values: np.ndarray, center: float, cadence_h: float) -> Window | None:
    """Fit a local line through both sidebands, then average the central residual."""
    hours = 24 * (time - center)
    nearby = np.abs(hours) <= BASE_OUT_H
    hours, data = hours[nearby], values[nearby]
    left, right, core = hours <= -BASE_IN_H, hours >= BASE_IN_H, np.abs(hours) <= CORE_H
    widths = (BASE_OUT_H - BASE_IN_H, BASE_OUT_H - BASE_IN_H, 2 * CORE_H)
    if any(mask.sum() < 0.80 * width / cadence_h for mask, width in zip((left, right, core), widths)):
        return None
    design = np.column_stack((np.ones_like(hours), hours))
    side = left | right
    coefficients = np.linalg.lstsq(design[side], data[side], rcond=None)[0]
    baseline = design @ coefficients
    residual = data - baseline
    flux_ppm = 1e6 * residual[:, 0] / baseline[:, 0]
    contrast = np.r_[-flux_ppm[core].mean(), residual[core, 1:].mean(axis=0)]
    return Window(hours, flux_ppm, contrast, int(core.sum()))


def orbital_windows(time: np.ndarray, values: np.ndarray, period: float, phase: float,
                    cadence_h: float) -> dict[int, Window]:
    epoch = EPOCH_BTJD + phase * period
    events = {}
    for cycle in range(math.ceil((time[0] - epoch) / period), math.floor((time[-1] - epoch) / period) + 1):
        window = measure(time, values, epoch + cycle * period, cadence_h)
        if window is not None:
            events[cycle] = window
    return events


def analyze() -> None:
    manifest = json.loads(Path("/inputs/manifest.json").read_text())
    inputs = {item["archiveId"]: Path("/inputs", item["sha256"]) for item in manifest}
    planet, = json.loads(inputs["https"].read_text())
    if planet["pl_name"] != "TOI-220 b":
        raise ValueError("Unexpected catalog target")
    period = float(planet["pl_orbper"])
    with fits.open(inputs["mast"]) as hdus:
        primary, table = hdus[0].header, hdus[1]
        if (primary["TICID"], primary["SECTOR"]) != (150098860, 27):
            raise ValueError("Unexpected TESS light curve")
        header = table.header
        if header["TIMESYS"] != "TDB" or header["BJDREFI"] + header["BJDREFF"] != 2457000:
            raise ValueError("Expected time in BTJD (BJD_TDB minus 2457000)")
        cadence_h = float(header["TIMEDEL"]) * 24
        data = table.data
        time = data["TIME"].astype(float)
        # Subtract the common spacecraft pointing correction from each moment centroid.
        values = np.column_stack((data["PDCSAP_FLUX"].astype(float),
                                  data["MOM_CENTR1"].astype(float) - data["POS_CORR1"],
                                  data["MOM_CENTR2"].astype(float) - data["POS_CORR2"]))
        total = len(time)
        keep = (data["QUALITY"] == 0) & np.isfinite(time) & np.isfinite(values).all(axis=1) & (values[:, 0] > 0)
        time, values = time[keep], values[keep]

    primary_events = orbital_windows(time, values, period, 0, cadence_h)
    secondary_events = orbital_windows(time, values, period, 0.5, cadence_h)
    # Disjoint 10-hour control windows on a 12-hour grid. Exclude every window
    # that could overlap a primary transit or a phase-0.5 secondary eclipse.
    controls = []
    for center in np.arange(math.ceil(time[0] * 2) / 2, time[-1], 0.5):
        half_period = period / 2
        offset = (center - EPOCH_BTJD + half_period / 2) % half_period - half_period / 2
        if abs(offset) * 24 <= BASE_OUT_H + DURATION_H / 2:
            continue
        window = measure(time, values, center, cadence_h)
        if window is not None:
            controls.append(window.contrast)
    if len(controls) < 10:
        raise ValueError("Insufficient control windows to estimate sector noise")
    covariance = np.cov(controls, rowvar=False)
    event_err = math.sqrt(covariance[0, 0])
    events = list(primary_events.values())
    odd = [w.contrast[0] for n, w in primary_events.items() if n % 2]
    even = [w.contrast[0] for n, w in primary_events.items() if n % 2 == 0]
    if not odd or not even:
        raise ValueError("Insufficient coverage for odd/even photometry")
    depth, dx, dy = np.mean([w.contrast for w in events], axis=0)
    depth_err = event_err / math.sqrt(len(events))
    diff = np.mean(odd) - np.mean(even)
    diff_err = event_err * math.sqrt(1 / len(odd) + 1 / len(even))
    shift = np.array([dx, dy])
    centroid_sigma = math.sqrt(shift @ np.linalg.solve(covariance[1:, 1:] / len(events), shift))
    radius = math.sqrt(depth / 1e6) * planet["st_rad"] * constants.R_sun.value / constants.R_earth.value

    result = {
        "tic": 150098860, "sector": 27, "planet": planet["pl_name"],
        "period_days": period, "reference_epoch_btjd": EPOCH_BTJD, "duration_hours": DURATION_H,
        "catalog_radius_earth": planet["pl_rade"], "star_radius_solar": planet["st_rad"],
        "total_cadences": total, "usable_cadences": len(time),
        "time_range_btjd": [round(t, 6) for t in (time[0], time[-1])],
        "events": [{"cycle": n, "predicted_btjd": round(EPOCH_BTJD + n * period, 6),
                    "core_cadences": w.core_count, "depth_ppm": round(w.contrast[0], 3)}
                   for n, w in primary_events.items()],
        "control_windows": len(controls), "single_event_noise_ppm": round(event_err, 3),
        "control_mean_depth_ppm": round(np.mean(controls, axis=0)[0], 3),
        "depth_ppm": round(depth, 3), "depth_error_ppm": round(depth_err, 3),
        "snr": round(depth / depth_err, 4),
        "odd_depth_ppm": round(np.mean(odd), 3), "even_depth_ppm": round(np.mean(even), 3),
        "odd_minus_even_ppm": round(diff, 3), "odd_minus_even_error_ppm": round(diff_err, 3),
        "odd_minus_even_sigma": round(diff / diff_err, 4),
        "centroid_shift_xy_pixels": [round(x, 8) for x in shift],
        "centroid_shift_sigma_2d": round(centroid_sigma, 4),
        "implied_radius_earth": round(radius, 5),
        "radius_photometric_error_earth": round(0.5 * radius * depth_err / depth, 5),
        "secondary_windows": len(secondary_events),
    }
    if secondary_events:
        secondary_depth = np.mean([w.contrast[0] for w in secondary_events.values()])
        secondary_error = event_err / math.sqrt(len(secondary_events))
        result.update(secondary_depth_ppm=round(secondary_depth, 3),
                      secondary_error_ppm=round(secondary_error, 3),
                      secondary_snr=round(secondary_depth / secondary_error, 4))
    out = Path("/out")
    write_phasefold(out / "phasefold.svg", np.concatenate([w.hours for w in events]),
                    np.concatenate([w.flux_ppm for w in events]), CORE_H, depth, depth_err, period)
    (out / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    analyze()
