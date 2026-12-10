"""Replay one pinned TESS sector, or an exploratory TIC catalog identity check."""
import base64
import hashlib
import io
import json
import platform
import re
import sys

import astropy
import numpy as np
from astropy.io import fits
from astropy.timeseries import BoxLeastSquares
from scipy.signal import savgol_filter


class Invalid(ValueError):
    """A concise, public reason the certificate cannot be issued."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def pinned_input(inputs):
    curves, catalogs = [], []
    require(isinstance(inputs, list) and inputs, "Missing pinned inputs.")
    for item in inputs:
        raw = base64.b64decode(item["bytesBase64"], validate=True)
        require(hashlib.sha256(raw).hexdigest() == item["lock"]["sha256"], "Input digest mismatch.")
        if raw.startswith(b"SIMPLE"):
            curves.append(raw)
        elif raw.startswith(b"{"):
            catalogs.append(raw)
    selected = curves or catalogs
    require(len(selected) == 1, "Expected one light curve or one catalog identity record.")
    return selected[0]


def read_curve(raw, target):
    with fits.open(io.BytesIO(raw), memmap=False) as hdus:
        require(f"uri:tic:{hdus[0].header['TICID']}" == target, "FITS TICID mismatch.")
        data = hdus["LIGHTCURVE"].data
        t, flux = (np.asarray(data[key], dtype=float) for key in ("TIME", "PDCSAP_FLUX"))
        good = (data["QUALITY"] == 0) & np.isfinite(t) & np.isfinite(flux) & (flux > 0)
        idx = np.flatnonzero(good)
        idx = idx[np.argsort(t[idx], kind="stable")]
        centroids = [np.asarray(data[k][idx], dtype=float) for k in ("MOM_CENTR1", "MOM_CENTR2") if k in data.names]
        return t[idx], flux[idx], centroids


def detrend(values, segments, photometry=False):
    result = np.full_like(values, np.nan)
    for seg in segments:
        idx = seg[np.isfinite(values[seg])]
        if not len(idx):
            continue
        y = values[idx]
        if photometry:
            y = y / np.median(y)
        # Interpolate missing centroid samples only for fitting the smooth trend.
        clipped = np.clip(y, *np.percentile(y, [15, 99]))
        window = min(501, (len(seg) - 1) // 2 * 2 + 1)
        trend = np.full(len(seg), np.median(clipped))
        if window >= 5:
            trend = savgol_filter(np.interp(seg, idx, clipped), window, 2, mode="interp")
        continuum = trend[idx - seg[0]]
        if photometry:
            require(np.all(continuum > 0), "Invalid fitted continuum.")
            ratio = y / continuum
            result[idx] = ratio / np.median(ratio)
        else:
            result[idx] = y - continuum
    return result


def contrast(a, b):
    """Difference of means and its unsigned significance for independent samples."""
    if min(len(a), len(b)) < 2:
        return None, None
    delta = a.mean() - b.mean()
    error = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return delta, abs(delta) / error if error > 0 else None


def vet(t, y, centers, period, t0, duration, noise):
    epoch = np.rint((t - t0) / period).astype(int)
    offset = np.abs(t - t0 - epoch * period)
    inside = offset < duration / 2
    secondary = period / 2 - offset < duration / 2
    outside = ~(inside | secondary)
    _, odd_even = contrast(y[inside & (epoch % 2 == 0)], y[inside & (epoch % 2 == 1)])
    delta, secondary_sig = contrast(y[outside], y[secondary])
    if secondary_sig is not None and delta < 0:
        secondary_sig = -secondary_sig

    shift = shift_sig = None
    if len(centers) == 2:
        xy = np.column_stack(centers)
        valid = np.all(np.isfinite(xy), axis=1)
        a, b = xy[inside & valid], xy[outside & valid]
        if min(len(a), len(b)) >= 2:
            vector = a.mean(axis=0) - b.mean(axis=0)
            shift = np.linalg.norm(vector)
            if shift > 0:
                direction = vector / shift
                _, shift_sig = contrast(a @ direction, b @ direction)
            else:
                shift_sig = 0.

    epochs, groups, counts = np.unique(epoch[inside], return_inverse=True, return_counts=True)
    num = int(np.count_nonzero(counts >= 3))
    remaining_snr = None
    if num >= 3:
        means = np.bincount(groups, weights=y[inside]) / counts
        keep = epoch != epochs[np.argmin(means)]
        a, b = y[keep & ~inside], y[keep & inside]
        remaining_snr = (a.mean() - b.mean()) / (noise * np.sqrt(1 / len(a) + 1 / len(b)))
    return inside, dict(num_transits=num, odd_even_sigma=odd_even, secondary_sigma=secondary_sig,
                        centroid_shift_px=shift, centroid_shift_sigma=shift_sig, leave_one_out_snr=remaining_snr)


def recovery(t, y, noise):
    rng = np.random.default_rng(42)
    curve = {}
    duration = 2 / 24
    for ppm in (600, 1200, 2500):
        recovered = 0
        for period in (1.73, 4.19):
            t0 = t[0] + rng.uniform(0, period)
            phase = (t - t0 + period / 2) % period - period / 2
            injected = np.abs(phase) < duration / 2
            epochs = np.rint((t[injected] - t0) / period)
            if np.count_nonzero(np.unique(epochs, return_counts=True)[1] >= 3) < 2:
                continue
            bls = BoxLeastSquares(t, y - injected * ppm * 1e-6, dy=noise)
            fit = bls.power([period], [duration])
            phase_error = abs((fit.transit_time[0] - t0 + period / 2) % period - period / 2)
            if (phase_error < duration / 2 and fit.depth_snr[0] >= 7
                    and abs(fit.depth[0] * 1e6 - ppm) <= 0.5 * ppm):
                recovered += 1
        curve[f"{ppm}ppm"] = recovered / 2
    return curve


def search(t, flux, centroids):
    segments = np.split(np.arange(len(t)), np.flatnonzero(np.diff(t) > 0.3) + 1)
    y = detrend(flux, segments, photometry=True)
    mad = 1.4826 * np.median(np.abs(y - 1))
    keep = y <= 1 + 5 * mad
    centers = [detrend(c, segments)[keep] for c in centroids]
    t, y = t[keep], y[keep]
    noise = max(1.4826 * np.median(np.abs(y - 1)), 1e-6)
    bls = BoxLeastSquares(t, y, dy=np.full_like(y, noise))
    fit = bls.autopower(np.linspace(0.03, 0.22, 12), minimum_period=0.5,
                        maximum_period=min(13., np.ptp(t) / 2.2), frequency_factor=5.)
    i = np.argmax(fit.power)
    period, t0, dur = fit.period[i], fit.transit_time[i], fit.duration[i]
    spread = np.std(fit.power)
    sde = (fit.power[i] - fit.power.mean()) / spread if spread > 0 else 0.
    snr = fit.depth_snr[i]
    inside, stats = vet(t, y, centers, period, t0, dur, noise)
    usable = ~inside if snr >= 7 else np.ones(len(t), dtype=bool)
    curve = recovery(t[usable], y[usable], noise)
    return dict(period_days=period, t0_btjd=t0, duration_hours=dur * 24, depth_ppm=fit.depth[i] * 1e6,
                snr=snr, sde=sde, searched_cadences=len(t), **stats,
                recovery_curve=curve, completeness_2500ppm=curve["2500ppm"])


def accepts(state, m, evidence):
    detected = m["snr"] >= 7 and m["sde"] >= 6 and m["num_transits"] >= 2
    if state == "supported":
        if "period_days" in evidence:
            ratio = evidence["period_days"] / m["period_days"]
            if not any(abs(ratio / harmonic - 1) <= 0.03 for harmonic in (0.5, 1, 2)):
                return False
        loo = m["leave_one_out_snr"]
        return detected and m["depth_ppm"] > 50 and (loo is None or loo >= 0.4 * m["snr"])
    if state == "ruled_out":
        agrees = ("max_snr" not in evidence or
                  abs(evidence["max_snr"] - m["snr"]) <= max(2, 0.35 * m["snr"]))
        return agrees and not detected and m["completeness_2500ppm"] >= 0.5
    return state is None


def verify(job, verdict):
    entry = job["entry"]
    targets = entry.get("targets")
    require(entry["kind"] == "result" and isinstance(targets, list) and len(targets) == 1,
            "Expected a result for one target.")
    target, state = targets[0], entry.get("claimedState")
    require(re.fullmatch(r"uri:tic:[1-9][0-9]*", target), "Expected a canonical TIC target.")
    raw = pinned_input(job["inputs"])
    cadence_scope = (entry.get("scope") or {}).get("unit") == "cadences"
    m = dict(target=target, input_sha256=hashlib.sha256(raw).hexdigest())
    if raw.startswith(b"{"):
        rows = json.loads(raw)["data"]
        passed = (state is None and len(rows) == 1 and f"uri:tic:{rows[0]['ID']}" == target)
        summary = "Catalog identity matched." if passed else "Catalog identity or exploratory scope mismatch."
    else:
        t, flux, centroids = read_curve(raw, target)
        baseline = float(np.ptp(t)) if len(t) else 0.
        m.update(finite_cadences=len(t), baseline_days=baseline)
        if cadence_scope:
            verdict["measuredChecked"] = len(t)
        if len(t) < 500 or baseline < 2:
            passed = state == "unobservable"
            summary = f"Insufficient coverage: {len(t)} finite cadences, baseline_days={baseline:.8f}."
        else:
            m.update(search(t, flux, centroids))
            passed = accepts(state, m, job.get("evidence") or {})
            # Publish and hash the same rounded measurements; decide on full precision above.
            m = {k: round(float(v), 8) if isinstance(v, (float, np.floating)) else v for k, v in m.items()}
            summary = " ".join(f"{k}={v}" for k, v in m.items() if k not in ("target", "input_sha256", "recovery_curve"))
            summary += " recovery_curve=" + json.dumps(m["recovery_curve"], separators=(",", ":"))
    require(len(summary) <= 600, "Measurement exceeds the certificate summary limit.")
    canonical = json.dumps(m, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    verdict.update(summary=summary, outcome="pass" if passed else "fail")
    if passed:
        verdict.update(
            target=target,
            artifactSha256=hashlib.sha256(canonical).hexdigest(),
            artifactBase64=base64.b64encode(canonical).decode(),
        )
        if not cadence_scope:
            verdict["measuredChecked"] = 1


if __name__ == "__main__":
    verdict = dict(verifyMode="certificate", outcome="fail", measuredChecked=0,
                   runtime=dict(python=platform.python_version(), astropy=astropy.__version__))
    try:
        verify(json.load(sys.stdin), verdict)
    except Invalid as exc:
        verdict["summary"] = str(exc)
    except Exception as exc:
        verdict["summary"] = f"Invalid replay data ({type(exc).__name__})."
    print(json.dumps(verdict, separators=(",", ":")))
