"""Blind Sector 32 BLS search with locally referenced, event-by-event vetting."""

import base64
import hashlib
import io
import json
import sys

import numpy as np
from astropy.io import fits
from astropy.timeseries import BoxLeastSquares
from scipy.signal import savgol_filter


def mad(values):
    return 1.4826 * np.median(np.abs(values - np.median(values)))


def flatten(time, flux):
    """Remove slow trends on a regular cadence grid separately across gaps."""
    flat = np.empty_like(flux)
    for idx in np.split(np.arange(len(time)), np.flatnonzero(np.diff(time) > 0.3) + 1):
        t, y = time[idx], flux[idx]
        if len(idx) < 5:
            flat[idx] = y / np.median(y)
            continue
        cadence = np.median(np.diff(t))
        count = 1 + round((t[-1] - t[0]) / cadence)
        grid = np.linspace(t[0], t[-1], count)
        uniform = np.interp(grid, t, y)
        # A 0.8-day quadratic filter, with a second pass to limit flare leverage.
        half_window = min(int(0.4 / cadence), (count - 1) // 2)
        window = 2 * half_window + 1
        pilot = savgol_filter(uniform, window, 2)
        residual = uniform - pilot
        limit = 3 * mad(residual)
        clipped = pilot + np.clip(residual, -limit, limit)
        trend = savgol_filter(clipped, window, 2)
        flat[idx] = y / np.interp(t, grid, trend)
    return flat / np.median(flat)


def local_offset(t, values, center, duration):
    """In-box mean minus a linear interpolation of two local flank means."""
    offset = t - center
    finite = np.isfinite(values)
    inside = finite & (np.abs(offset) < duration / 2)
    before = finite & (offset >= -2 * duration) & (offset <= -duration)
    after = finite & (offset >= duration) & (offset <= 2 * duration)
    if min(inside.sum(), before.sum(), after.sum()) < 3:
        return None
    baseline = np.interp(offset[inside].mean(),
                         [offset[before].mean(), offset[after].mean()],
                         [values[before].mean(), values[after].mean()])
    return float(values[inside].mean() - baseline)


def event_diagnostics(t, y, x, row, period, t0, duration):
    events, secondaries = [], []
    first = int(np.ceil((t[0] - t0 - duration / 2) / period))
    last = int(np.floor((t[-1] - t0 + duration / 2) / period))
    for epoch in range(first - 1, last + 1):
        center = t0 + epoch * period
        secondary = local_offset(t, y, center + period / 2, duration)
        if secondary is not None:
            secondaries.append(-secondary * 1e6)
        inside = np.abs(t - center) < duration / 2
        if not inside.any():
            continue
        primary = local_offset(t, y, center, duration)
        events.append(dict(epoch=epoch, center_btjd=center, in_box=int(inside.sum()),
                           depth_ppm=None if primary is None else -primary * 1e6,
                           dx_px=local_offset(t, x, center, duration),
                           dy_px=local_offset(t, row, center, duration)))

    def mean_se(values):
        if len(values) < 2:
            return None, None
        return float(np.mean(values)), float(np.std(values, ddof=1) / np.sqrt(len(values)))

    def parity(k):
        return mean_se([e["depth_ppm"] for e in events
                        if e["epoch"] % 2 == k and e["depth_ppm"] is not None])

    even, se_even = parity(0)
    odd, se_odd = parity(1)
    odd_even = None
    if even is not None and odd is not None and np.hypot(se_even, se_odd) > 0:
        odd_even = abs(odd - even) / np.hypot(se_even, se_odd)
    secondary, se_secondary = mean_se(secondaries)
    valid_xy = [e for e in events if e["dx_px"] is not None and e["dy_px"] is not None]
    dx, se_x = mean_se([e["dx_px"] for e in valid_xy])
    dy, se_y = mean_se([e["dy_px"] for e in valid_xy])
    return dict(events=events, odd_depth_ppm=odd, even_depth_ppm=even,
                odd_even_sigma=odd_even, secondary_depth_ppm=secondary,
                secondary_se_ppm=se_secondary, secondary_epochs=len(secondaries),
                centroid_epochs=len(valid_xy), centroid_dx_px=dx, centroid_dy_px=dy,
                centroid_dx_se_px=se_x, centroid_dy_se_px=se_y,
                centroid_shift_px=None if dx is None else np.hypot(dx, dy))


def analyze(item):
    raw = base64.b64decode(item["bytesBase64"], validate=True)
    if hashlib.sha256(raw).hexdigest() != item["lock"]["sha256"]:
        raise ValueError("FITS digest differs from input pin")
    with fits.open(io.BytesIO(raw), memmap=False) as hdus:
        header = hdus[0].header
        if header["TICID"] != 4206066 or header["SECTOR"] != 32:
            raise ValueError("Unexpected star or sector")
        data = hdus["LIGHTCURVE"].data
        time, flux, x, row = (np.asarray(data[name], dtype=float) for name in
                              ("TIME", "PDCSAP_FLUX", "MOM_CENTR1", "MOM_CENTR2"))
        good = (data["QUALITY"] == 0) & np.isfinite(time) & np.isfinite(flux) & (flux > 0)
        idx = np.flatnonzero(good)
        idx = idx[np.argsort(time[idx], kind="stable")]
        t, flux, x, row = (col[idx] for col in (time, flux, x, row))
        ra, dec = header["RA_OBJ"], header["DEC_OBJ"]

    y = flatten(t, flux)
    keep = y <= 1 + 5 * mad(y)
    t, y, x, row = (col[keep] for col in (t, y, x, row))
    bls = BoxLeastSquares(t, y, dy=mad(y))
    fit = bls.autopower(np.arange(0.75, 5.26, 0.25) / 24, minimum_period=0.5,
                        maximum_period=min(10, np.ptp(t) / 2.2), frequency_factor=3,
                        objective="likelihood")
    best = np.argmax(fit.power)
    period, t0, duration = fit.period[best], fit.transit_time[best], fit.duration[best]
    return dict(period_days=period, t0_btjd=t0, duration_hours=duration * 24,
                depth_ppm=fit.depth[best] * 1e6, snr=fit.depth_snr[best],
                ra_deg=ra, dec_deg=dec, searched_cadences=len(t),
                **event_diagnostics(t, y, x, row, period, t0, duration))


if __name__ == "__main__":
    job = json.load(sys.stdin)
    print(json.dumps(analyze(job["inputs"][0]), allow_nan=False))
