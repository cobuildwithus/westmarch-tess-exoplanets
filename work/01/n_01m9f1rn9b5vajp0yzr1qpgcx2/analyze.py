"""Open-tools multi-file analysis: phase-fold TESS Sector 27 TIC 150098860 at NASA TOI-220 b period."""
import json
import math
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import numpy as np
from astropy.io import fits
from plot_svg import render_phasefold_svg

INPUTS = pathlib.Path("/inputs")
OUT = pathlib.Path("/out")

FITS_SHA = "94d146a8b98b12e34ee4fac5688110c162c11571cbe9b0f48b3cd86bf279ff6f"
NASA_SHA = "a970e9c708db2d5d5f74e7781efbe4b8c3cc877449e4d00109c85b622c32cc76"
PRIOR_SHA = "0978ccbe80674db90d4e02c722859d094efba8e2d70b8f6b2c29832d92f79c0a"

R_SUN_IN_R_EARTH = 109.076


def main() -> None:
    nasa = json.loads((INPUTS / NASA_SHA).read_text())[0]
    prior = json.loads((INPUTS / PRIOR_SHA).read_text())
    period = float(nasa["pl_orbper"])
    nasa_r_earth = float(nasa["pl_rade"])
    st_rad = float(nasa["st_rad"])

    with fits.open(INPUTS / FITS_SHA) as hdul:
        data = hdul[1].data
        time = np.asarray(data["TIME"], dtype=float)
        flux = np.asarray(data["PDCSAP_FLUX"], dtype=float)
        qual = np.asarray(data["QUALITY"], dtype=int)

    good = np.isfinite(time) & np.isfinite(flux) & (qual == 0)
    time, flux = time[good], flux[good]
    med = float(np.median(flux))
    rel_ppm = (flux / med - 1.0) * 1e6

    # Search mid-transit epoch t0 modulo NASA's exact orbital period with a 3.0 h boxcar
    dur_days = 3.0 / 24.0
    t_min = float(time.min())
    phases = (time - t_min) % period
    grid = np.linspace(0.0, period, 1600, endpoint=False)
    best_snr, best_t0, best_depth, best_n = -1.0, 0.0, 0.0, 0

    for t0 in grid:
        dt = np.abs(((phases - t0 + 0.5 * period) % period) - 0.5 * period)
        in_tr = dt <= 0.5 * dur_days
        n_in = int(np.sum(in_tr))
        if n_in < 30:
            continue
        oot = ~in_tr
        in_med = float(np.median(rel_ppm[in_tr]))
        oot_med = float(np.median(rel_ppm[oot]))
        mad = float(np.median(np.abs(rel_ppm[oot] - oot_med))) * 1.4826
        depth = oot_med - in_med
        snr = depth / (mad / math.sqrt(n_in)) if mad > 0 else 0.0
        if snr > best_snr:
            best_snr, best_t0, best_depth, best_n = snr, float(t0), depth, n_in

    dt_hours = (((phases - best_t0 + 0.5 * period) % period) - 0.5 * period) * 24.0
    mask_window = np.abs(dt_hours) <= 6.0
    implied_r_earth = math.sqrt(max(best_depth, 0.0) / 1e6) * st_rad * R_SUN_IN_R_EARTH

    metrics = {
        "target": "TIC 150098860 (TOI-220 b)",
        "nasa_period_days": round(period, 6),
        "nasa_r_earth": round(nasa_r_earth, 3),
        "stellar_radius_rsun": round(st_rad, 4),
        "prior_v1_null_period_days": prior.get("period_days"),
        "prior_v1_max_period_days": 10.0,
        "recovered_t0_offset_days": round(best_t0, 5),
        "boxcar_duration_hours": 3.0,
        "depth_ppm": round(best_depth, 2),
        "snr": round(best_snr, 2),
        "in_transit_cadences": best_n,
        "implied_r_earth": round(implied_r_earth, 3),
        "radius_ratio_vs_nasa": round(implied_r_earth / nasa_r_earth, 3),
    }

    svg = render_phasefold_svg(
        title="TIC 150098860 (TOI-220 b) — TESS Sector 27 Phase-Folded Transit",
        subtitle="Open-tools multi-file Python replay · pinned MAST FITS + NASA Exoplanet Archive TAP + prior v1 null",
        phase_hours=[float(x) for x in dt_hours[mask_window]],
        flux_ppm=[float(y) for y in rel_ppm[mask_window]],
        depth_ppm=best_depth,
        duration_hours=3.0,
        metrics=metrics,
    )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "toi220b_phasefold.svg").write_text(svg, encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
