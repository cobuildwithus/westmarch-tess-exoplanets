"""Recompute every derived quantity in the parent TOI-220 b result.json from its own primitives.

Standard library only. Reads the parent's pinned output from /inputs and writes
/out/result.json and /out/audit-summary.svg.
A check fails when a reported number disagrees with its recomputation beyond output rounding,
or when a physical or statistical diagnostic crosses its stated threshold.
"""

import hashlib
import json
import math
import sys
from pathlib import Path

# Isolated Python omits the script directory. Load the companion from this shard.
sys.path.append(str(Path(__file__).resolve().parent))
from plot_audit import write_audit_summary

PARENT_NODE = "n_01m9f7sy01qmq0tmqc3z20d8k7"
PARENT_RESULT_SHA256 = "f0f2f275e0f01acac8d16caee7c8cdd4d5f2c9cdf0cb31d6c9907086bb10efd1"

# IAU 2015 nominal radii (the values behind astropy.constants R_sun and R_earth) and CODATA 2018 G.
R_SUN_M = 6.957e8
R_EARTH_M = 6.3781e6
G_SI = 6.67430e-11

CADENCE_MIN = 2.0          # SPOC two-minute cadence
CORE_FRACTION = 0.60       # parent measures the central 60% of T14
MIN_COVERAGE = 0.80        # parent's per-window coverage floor
SNR_THRESHOLD = 7.1        # conventional TESS/Kepler multi-event detection threshold
SIGMA_LIMIT = 3.0          # odd/even, centroid, secondary, control-mean and catalog limits
CENTROID_PIXEL_LIMIT = 0.01
MIN_DENSITY_G_CC = 0.5     # a transit too long for any dwarf host would push the upper bound below this


def load_parent():
    manifest = json.loads(Path("/inputs/manifest.json").read_text())
    item, = [m for m in manifest if m["sha256"] == PARENT_RESULT_SHA256]
    if item.get("sourceNodeId") != PARENT_NODE:
        raise ValueError("Pinned result.json is not bound to the parent node")
    raw = Path("/inputs", item["sha256"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != PARENT_RESULT_SHA256:
        raise ValueError("Pinned result.json differs from its digest")
    return json.loads(raw)


def numbers(value):
    if isinstance(value, bool):
        return
    if isinstance(value, (int, float)):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from numbers(v)
    elif isinstance(value, list):
        for v in value:
            yield from numbers(v)


def close(reported, recomputed, rel=2e-4, abs_tol=2e-3):
    return abs(reported - recomputed) <= max(abs_tol, rel * abs(recomputed))


def main():
    r = load_parent()
    checks = []

    def add(name, passed, **detail):
        checks.append({"name": name, "pass": bool(passed), **detail})

    # 1. Every numeric field is finite.
    values = list(numbers(r))
    add("all_values_finite", all(math.isfinite(v) for v in values), count=len(values))

    # 2. Ephemeris: each predicted midpoint is epoch + cycle * period, and every transit in range is present.
    period, epoch = r["period_days"], r["reference_epoch_btjd"]
    t0, t1 = r["time_range_btjd"]
    timing = [abs(e["predicted_btjd"] - (epoch + e["cycle"] * period)) * 86400 for e in r["events"]]
    add("ephemeris_midpoints", max(timing) < 1.0, max_error_seconds=round(max(timing), 4))
    expected = list(range(math.ceil((t0 - epoch) / period), math.floor((t1 - epoch) / period) + 1))
    add("all_in_range_transits_measured", sorted(e["cycle"] for e in r["events"]) == expected,
        expected_cycles=expected, reported_cycles=[e["cycle"] for e in r["events"]])

    # 3. Core cadence counts match the central 60% of T14 at two-minute sampling.
    core_expected = CORE_FRACTION * r["duration_hours"] * 60 / CADENCE_MIN
    counts = [e["core_cadences"] for e in r["events"]]
    add("core_cadence_counts", all(MIN_COVERAGE * core_expected <= c <= core_expected + 1 for c in counts),
        expected=round(core_expected, 2), reported=counts)
    add("usable_cadences_bounded", 0 < r["usable_cadences"] <= r["total_cadences"],
        usable_fraction=round(r["usable_cadences"] / r["total_cadences"], 4))

    # 4. Depth aggregation, error and SNR from the per-event depths and control scatter.
    depths = [e["depth_ppm"] for e in r["events"]]
    n, sigma1 = len(depths), r["single_event_noise_ppm"]
    depth = sum(depths) / n
    depth_err = sigma1 / math.sqrt(n)
    snr = depth / depth_err
    add("depth_is_event_mean", close(r["depth_ppm"], depth), reported=r["depth_ppm"], recomputed=round(depth, 4))
    add("depth_error_from_controls", close(r["depth_error_ppm"], depth_err),
        reported=r["depth_error_ppm"], recomputed=round(depth_err, 4))
    add("snr_recomputed", close(r["snr"], snr), reported=r["snr"], recomputed=round(snr, 4))
    add("snr_above_threshold", snr >= SNR_THRESHOLD, snr=round(snr, 4), threshold=SNR_THRESHOLD,
        note="fixed-ephemeris recovery; not a blind-search false-alarm statistic")

    # 5. Control windows: the mean control depth should be consistent with zero.
    nc = r["control_windows"]
    control_z = r["control_mean_depth_ppm"] / (sigma1 / math.sqrt(nc))
    add("control_mean_consistent_with_zero", abs(control_z) < SIGMA_LIMIT, z=round(control_z, 3))
    max_windows = math.floor((t1 - t0) / 0.5)
    add("control_window_count_plausible", 2 <= nc <= max_windows, reported=nc, max_half_day_windows=max_windows)

    # 6. Odd/even consistency.
    odd = [e["depth_ppm"] for e in r["events"] if e["cycle"] % 2]
    even = [e["depth_ppm"] for e in r["events"] if not e["cycle"] % 2]
    diff = sum(odd) / len(odd) - sum(even) / len(even)
    diff_err = sigma1 * math.sqrt(1 / len(odd) + 1 / len(even))
    add("odd_even_recomputed",
        close(r["odd_depth_ppm"], sum(odd) / len(odd)) and close(r["even_depth_ppm"], sum(even) / len(even))
        and close(r["odd_minus_even_ppm"], diff) and close(r["odd_minus_even_error_ppm"], diff_err)
        and close(r["odd_minus_even_sigma"], diff / diff_err, rel=2e-3),
        recomputed_sigma=round(diff / diff_err, 4))
    add("odd_even_consistent", abs(diff / diff_err) < SIGMA_LIMIT, sigma=round(diff / diff_err, 4))

    # 7. Secondary eclipse at phase 0.5.
    sec_err = sigma1 / math.sqrt(r["secondary_windows"])
    sec_snr = r["secondary_depth_ppm"] / sec_err
    add("secondary_recomputed", close(r["secondary_error_ppm"], sec_err) and close(r["secondary_snr"], sec_snr),
        recomputed_snr=round(sec_snr, 4))
    add("no_secondary_eclipse", abs(sec_snr) < SIGMA_LIMIT, snr=round(sec_snr, 4))

    # 8. Centroid. The control covariance is not in result.json, so the Mahalanobis value is checked as reported.
    dx, dy = r["centroid_shift_xy_pixels"]
    shift_px = math.hypot(dx, dy)
    add("centroid_shift_small", shift_px < CENTROID_PIXEL_LIMIT and r["centroid_shift_sigma_2d"] < SIGMA_LIMIT,
        shift_pixels=round(shift_px, 8), shift_arcsec=round(shift_px * 21.0, 6),
        sigma_2d_reported=r["centroid_shift_sigma_2d"], recomputable=False)

    # 9. Radius from depth and stellar radius (uniform disk), with photometric error.
    rs, rcat = r["star_radius_solar"], r["catalog_radius_earth"]
    radius = math.sqrt(depth / 1e6) * rs * R_SUN_M / R_EARTH_M
    radius_err = 0.5 * radius * depth_err / depth
    add("radius_recomputed", close(r["implied_radius_earth"], radius, abs_tol=5e-5)
        and close(r["radius_photometric_error_earth"], radius_err, abs_tol=5e-5),
        recomputed=round(radius, 5), recomputed_error=round(radius_err, 5))
    radius_z = (radius - rcat) / radius_err
    catalog_depth = (rcat * R_EARTH_M / (rs * R_SUN_M)) ** 2 * 1e6
    depth_z = (depth - catalog_depth) / depth_err
    add("radius_matches_catalog", abs(radius_z) < SIGMA_LIMIT, z=round(radius_z, 3),
        catalog_depth_ppm=round(catalog_depth, 2), depth_z=round(depth_z, 3))

    # 10. Duration-implied stellar density. b = 0 maximises a/R*, so this is an upper bound on rho_*.
    k = math.sqrt(depth / 1e6)
    a_rs_max = period * 24 / (math.pi * r["duration_hours"]) * (1 + k)
    rho_max = 3 * math.pi / (G_SI * (period * 86400) ** 2) * a_rs_max ** 3 / 1000
    add("duration_allows_dwarf_density", rho_max >= MIN_DENSITY_G_CC, rho_max_g_cc=round(rho_max, 3),
        a_over_rstar_max=round(a_rs_max, 3),
        note="an upper bound far above solar-type density suggests a non-central transit (b > 0)")

    passed = sum(c["pass"] for c in checks)
    result = {
        "parent_node": PARENT_NODE,
        "parent_result_sha256": PARENT_RESULT_SHA256,
        "planet": r["planet"],
        "sector": r["sector"],
        "verdict": "consistent" if passed == len(checks) else "inconsistent",
        "checks_passed": passed,
        "checks_total": len(checks),
        "failed": [c["name"] for c in checks if not c["pass"]],
        "not_recomputable": ["centroid_shift_sigma_2d (control covariance not published)",
                             "per-event depths (light curve not re-read)"],
        "checks": checks,
    }
    Path("/out/result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    write_audit_summary(
        Path("/out/audit-summary.svg"),
        r,
        {
            "depth": depth,
            "depth_err": depth_err,
            "snr": snr,
            "odd_even_sigma": diff / diff_err,
            "secondary_snr": sec_snr,
            "radius": radius,
            "radius_err": radius_err,
            "radius_z": radius_z,
            "catalog_depth": catalog_depth,
            "depth_z": depth_z,
            "rho_max": rho_max,
        },
        checks,
    )
    print(json.dumps({k: result[k] for k in ("verdict", "checks_passed", "checks_total", "failed")}))


if __name__ == "__main__":
    main()
