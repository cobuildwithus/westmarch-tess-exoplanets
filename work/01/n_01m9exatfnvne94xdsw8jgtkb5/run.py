"""Independent Savitzky-Golay + BLS search of one pinned TESS SPOC light curve.

Reads the Westmarch job JSON on stdin, decodes the pinned FITS bytes, and prints
one JSON object. `max_snr` is the BLS depth SNR at the highest-power peak, which
is the quantity the protected checker compares for a `ruled_out` claim.
"""
import base64
import hashlib
import io
import json
import sys

import numpy as np
from astropy.io import fits
from astropy.timeseries import BoxLeastSquares
from scipy.signal import savgol_filter

GAP_DAYS = 0.3            # split segments at data gaps longer than this
WINDOW_DAYS = 0.75        # Savitzky-Golay window (keeps <=0.22 d transits intact)
POLYORDER = 2
CLIP_SIGMA = 3.0          # iterative clipping when fitting the continuum
FLARE_SIGMA = 5.0         # drop upward outliers after detrending
PERIOD_MIN, PERIOD_MAX = 0.5, 10.0
DURATIONS = np.linspace(0.03, 0.22, 12)
INJ_DEPTHS_PPM = (300, 600, 1200)
INJ_PERIODS = (0.9, 2.3, 4.7, 8.6)
# Cross-match: this star is TOI-220, host of confirmed TOI-220 b. Ephemeris from the
# ExoFOP-TESS TOI table (TOI 220.01, updated 2026-02-17), converted from BJD to BTJD.
KNOWN_PERIOD = 10.695306511724073
KNOWN_T0_BTJD = 2460966.946848 - 2457000.0


def light_curve_bytes(job):
    for item in job["inputs"]:
        raw = base64.b64decode(item["bytesBase64"], validate=True)
        if hashlib.sha256(raw).hexdigest() != item["lock"]["sha256"]:
            raise ValueError("input digest mismatch")
        if raw.startswith(b"SIMPLE"):
            return raw
    raise ValueError("no FITS light curve among pinned inputs")


def read(raw):
    with fits.open(io.BytesIO(raw), memmap=False) as hdus:
        tic = int(hdus[0].header["TICID"])
        sector = int(hdus[0].header.get("SECTOR", -1))
        d = hdus["LIGHTCURVE"].data
        t = np.asarray(d["TIME"], dtype=float)
        f = np.asarray(d["PDCSAP_FLUX"], dtype=float)
        good = (d["QUALITY"] == 0) & np.isfinite(t) & np.isfinite(f) & (f > 0)
        order = np.argsort(t[good], kind="stable")
        return tic, sector, len(t), t[good][order], f[good][order]


def mad_sigma(x):
    return 1.4826 * np.median(np.abs(x - np.median(x)))


def detrend(t, f):
    """Normalise each gap-separated segment by an iteratively clipped SG continuum."""
    out = np.full_like(f, np.nan)
    cadence = np.median(np.diff(t))
    for seg in np.split(np.arange(len(t)), np.flatnonzero(np.diff(t) > GAP_DAYS) + 1):
        y = f[seg] / np.median(f[seg])
        win = int(round(WINDOW_DAYS / cadence)) // 2 * 2 + 1
        win = min(win, (len(seg) - 1) // 2 * 2 + 1)
        if win <= POLYORDER + 2:
            out[seg] = y / np.median(y)
            continue
        mask = np.ones(len(seg), dtype=bool)
        for _ in range(5):
            # Fill clipped points by interpolation so the filter sees an even grid.
            filled = np.interp(t[seg], t[seg][mask], y[mask])
            trend = savgol_filter(filled, win, POLYORDER, mode="interp")
            resid = y - trend
            s = mad_sigma(resid[mask])
            new = np.abs(resid) < CLIP_SIGMA * s
            if np.array_equal(new, mask):
                break
            mask = new
        out[seg] = y / trend
    return out


def search(t, f):
    """Detrend, drop upward flares, and run the blind BLS search."""
    y = detrend(t, f)
    noise = mad_sigma(y)
    keep = np.isfinite(y) & (y - np.median(y) < FLARE_SIGMA * noise)
    t, y = t[keep], y[keep] / np.median(y[keep])
    noise = mad_sigma(y)
    pmax = min(PERIOD_MAX, np.ptp(t) / 2.2)
    bls = BoxLeastSquares(t, y, dy=np.full_like(y, noise))
    res = bls.autopower(DURATIONS, minimum_period=PERIOD_MIN, maximum_period=pmax,
                        frequency_factor=5.0)
    i = int(np.argmax(res.power))
    return t, y, noise, pmax, res, i


def blind_injections(t, f):
    """Inject 2 h boxes into the raw PDCSAP flux and rerun the whole blind search.

    Recovered = top-power peak within 1% of the injected period, phase within half
    a duration, and depth SNR >= 7. Seeded, so the grid is reproducible.
    """
    rng = np.random.default_rng(20201862)
    dur = 2 / 24
    grid = {}
    for ppm in INJ_DEPTHS_PPM:
        hits = []
        for period in INJ_PERIODS:
            t0 = t[0] + rng.uniform(0, period)
            phase = (t - t0 + 0.5 * period) % period - 0.5 * period
            _, _, _, _, res, i = search(t, f * (1 - ppm * 1e-6 * (np.abs(phase) < dur / 2)))
            p = res.period[i]
            dphase = abs((res.transit_time[i] - t0 + 0.5 * period) % period - 0.5 * period)
            ok = abs(p / period - 1) < 0.01 and dphase < dur / 2 and res.depth_snr[i] >= 7
            hits.append({"P": period, "found_P": round(float(p), 4),
                         "snr": round(float(res.depth_snr[i]), 2), "recovered": bool(ok)})
        grid[f"{ppm}ppm"] = {"recovered": sum(h["recovered"] for h in hits),
                             "trials": len(hits), "detail": hits}
    return grid


def known_planet_check(t, y, noise):
    """Measure TOI-220 b at its published ephemeris, then rerun the blind search
    with the ceiling raised from 10 d to baseline / 2.2."""
    dur = 2 / 24
    first = np.ceil((t.min() - KNOWN_T0_BTJD) / KNOWN_PERIOD)
    last = np.floor((t.max() - KNOWN_T0_BTJD) / KNOWN_PERIOD)
    events = []
    for tc in KNOWN_T0_BTJD + np.arange(first, last + 1) * KNOWN_PERIOD:
        inn = np.abs(t - tc) < dur / 2
        ref = (np.abs(t - tc) > dur) & (np.abs(t - tc) < 0.5)
        if inn.sum() < 3 or ref.sum() < 3:
            events.append({"tc_btjd": round(float(tc), 4), "covered": False})
            continue
        delta = y[ref].mean() - y[inn].mean()
        events.append({"tc_btjd": round(float(tc), 4), "covered": True, "in_cadences": int(inn.sum()),
                       "depth_ppm": round(float(delta * 1e6), 1),
                       "snr": round(float(delta / (noise * np.sqrt(1 / inn.sum() + 1 / ref.sum()))), 2)})
    bls = BoxLeastSquares(t, y, dy=np.full_like(y, noise))
    fixed = bls.power([KNOWN_PERIOD], DURATIONS)
    pmax = np.ptp(t) / 2.2
    ext = bls.autopower(DURATIONS, minimum_period=PERIOD_MIN, maximum_period=pmax, frequency_factor=5.0)
    j = int(np.argmax(ext.power))
    return {
        "published_period_days": KNOWN_PERIOD,
        "events": events,
        "fixed_period_fold": {"depth_ppm": round(float(fixed.depth[0] * 1e6), 1),
                              "snr": round(float(fixed.depth_snr[0]), 2),
                              "t0_btjd": round(float(fixed.transit_time[0]), 4),
                              "duration_hours": round(float(fixed.duration[0] * 24), 2)},
        "extended_search": {"period_range_days": [PERIOD_MIN, round(float(pmax), 4)],
                            "best_period_days": round(float(ext.period[j]), 5),
                            "snr": round(float(ext.depth_snr[j]), 2),
                            "sde": round(float((ext.power[j] - ext.power.mean()) / ext.power.std()), 2),
                            "depth_ppm": round(float(ext.depth[j] * 1e6), 1),
                            "t0_btjd": round(float(ext.transit_time[j]), 4),
                            "duration_hours": round(float(ext.duration[j] * 24), 2)},
    }


def main():
    job = json.load(sys.stdin)
    tic, sector, n_rows, t_raw, f_raw = read(light_curve_bytes(job))
    t, y, noise, pmax, res, i = search(t_raw, f_raw)
    sde = (res.power[i] - res.power.mean()) / res.power.std()
    period, t0, dur = res.period[i], res.transit_time[i], res.duration[i]

    phase = (t - t0 + 0.5 * period) % period - 0.5 * period
    inside = np.abs(phase) < dur / 2
    epochs, counts = np.unique(np.rint((t[inside] - t0) / period), return_counts=True)

    out = {
        "tic": tic,
        "sector": sector,
        "fits_rows": n_rows,
        "finite_cadences": int(len(t_raw)),
        "searched_cadences": int(len(t)),
        "baseline_days": round(float(np.ptp(t)), 5),
        "mad_ppm": round(float(noise * 1e6), 2),
        "search_period_range_days": [PERIOD_MIN, round(float(pmax), 4)],
        "trial_periods": int(len(res.period)),
        "max_snr": round(float(res.depth_snr[i]), 3),
        "best_period_days": round(float(period), 5),
        "best_t0_btjd": round(float(t0), 5),
        "best_duration_hours": round(float(dur * 24), 3),
        "best_depth_ppm": round(float(res.depth[i] * 1e6), 2),
        "sde": round(float(sde), 3),
        "epochs_with_3_cadences": int(np.count_nonzero(counts >= 3)),
        "highest_depth_snr_any_period": round(float(np.max(res.depth_snr)), 3),
        "blind_injection_recovery": blind_injections(t_raw, f_raw),
        "toi_220b_check": known_planet_check(t, y, noise),
    }
    print(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    main()
