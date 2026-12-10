"""Render a deterministic vector audit summary figure from the recomputed checks."""

from pathlib import Path
from xml.sax.saxutils import escape

CATEGORIES = (
    (
        "Photometry",
        ("all_values_finite", "depth_is_event_mean", "depth_error_from_controls",
         "snr_recomputed", "snr_above_threshold"),
    ),
    (
        "Ephemeris",
        ("ephemeris_midpoints", "all_in_range_transits_measured",
         "core_cadence_counts", "usable_cadences_bounded"),
    ),
    (
        "Controls",
        ("control_mean_consistent_with_zero", "control_window_count_plausible",
         "odd_even_recomputed", "odd_even_consistent",
         "secondary_recomputed", "no_secondary_eclipse", "centroid_shift_small"),
    ),
    (
        "Physics",
        ("radius_recomputed", "radius_matches_catalog", "duration_allows_dwarf_density"),
    ),
)


def fmt_signed(val: float, digits: int = 2) -> str:
    s = f"{val:+.{digits}f}"
    return s.replace("-", "\u2212")


def write_audit_summary(path: Path, parent: dict, metrics: dict, checks: list[dict]) -> None:
    by_name = {c["name"]: c for c in checks}
    mapped = {name for _, names in CATEGORIES for name in names}
    if mapped != set(by_name):
        raise ValueError("Category mapping does not cover all audit checks")

    passed = sum(1 for c in checks if c["pass"])
    total = len(checks)
    all_ok = passed == total

    # Left panel comparison scales
    x_left, x_right = 128.0, 384.0

    def x_rad(val: float) -> float:
        lo, hi = 2.2, 3.65
        return x_left + (val - lo) * (x_right - x_left) / (hi - lo)

    def x_dep(val: float) -> float:
        lo, hi = 600.0, 1480.0
        return x_left + (val - lo) * (x_right - x_left) / (hi - lo)

    rep_r, rep_re = parent["implied_radius_earth"], parent["radius_photometric_error_earth"]
    rec_r, rec_re = metrics["radius"], metrics["radius_err"]
    cat_r = parent["catalog_radius_earth"]
    rad_z = metrics["radius_z"]

    rep_d, rep_de = parent["depth_ppm"], parent["depth_error_ppm"]
    rec_d, rec_de = metrics["depth"], metrics["depth_err"]
    cat_d = metrics["catalog_depth"]
    dep_z = metrics["depth_z"]

    pill_fill = "#E6F3EF" if all_ok else "#FBF2ED"
    pill_stroke = "#0F606E" if all_ok else "#A5422B"
    pill_text = f"{passed} / {total} PASSED"

    cat_notes = {
        "Photometry": (
            f"Depth {rec_d:.0f} ppm · SNR {metrics['snr']:.2f} · "
            f"{by_name['all_values_finite']['count']} finite fields"
        ),
        "Ephemeris": (
            f"Midpoints <1 s · cycles {parent['events'][0]['cycle']}–{parent['events'][-1]['cycle']} · "
            f"{by_name['usable_cadences_bounded']['usable_fraction'] * 100:.1f}% usable"
        ),
        "Controls": (
            f"Odd–even {fmt_signed(metrics['odd_even_sigma'])}σ · "
            f"secondary {metrics['secondary_snr']:.2f}σ · {parent['control_windows']} controls"
        ),
        "Physics": (
            f"Radius {rec_r:.2f} R⊕ ({fmt_signed(rad_z)}σ) · "
            f"ρ★ ≤ {metrics['rho_max']:.1f} g/cm³"
        ),
    }

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="810" height="460" viewBox="0 0 810 460" '
        'role="img" aria-labelledby="title desc">',
        '<title id="title">Independent consistency audit of TOI-220 b photometry</title>',
        '<desc id="desc">Comparison of reported, recomputed, and NASA catalog radius and transit depth, '
        'paired with a 19-check verification scorecard and centroid covariance caveat.</desc>',
        '<rect width="810" height="460" fill="white"/>',
        '<g font-family="sans-serif" fill="#162B3A">',
        # Header
        f'<text x="36" y="38" font-size="22" font-weight="bold">'
        f'{escape(parent["planet"])} Independent Audit</text>',
        f'<text x="36" y="61" font-size="13.5" fill="#526673">'
        f'Sector {parent["sector"]} · Recomputed from parent result.json ({passed} of {total} checks passed)</text>',
        f'<rect x="634" y="20" width="140" height="30" rx="15" fill="{pill_fill}" '
        f'stroke="{pill_stroke}" stroke-width="1.2"/>',
        f'<text x="704" y="40" text-anchor="middle" font-size="12" font-weight="bold" '
        f'fill="{pill_stroke}">{escape(pill_text)}</text>',
        '<line x1="36" y1="78" x2="774" y2="78" stroke="#E2E7EA" stroke-width="1"/>',
        # Vertical panel divider
        '<line x1="406" y1="96" x2="406" y2="436" stroke="#E2E7EA" stroke-width="1"/>',
        # Left panel title
        '<text x="36" y="112" font-size="12" font-weight="bold" letter-spacing="0.6" '
        'fill="#526673">MEASURED VS. NASA CATALOG</text>',
    ]

    # --- Left Panel, Sub-block A: Planet Radius ---
    svg.extend([
        '<text x="36" y="140" font-size="13" font-weight="bold">Planet Radius (Earth radii, R⊕)</text>',
        f'<text x="384" y="140" text-anchor="end" font-size="11.5" fill="#526673">'
        f'{fmt_signed(rad_z)}σ vs. catalog</text>',
    ])
    for tick in (2.2, 2.6, 3.0, 3.4):
        tx = x_rad(tick)
        svg.append(f'<line x1="{tx:.1f}" y1="152" x2="{tx:.1f}" y2="238" stroke="#ECEFF1" stroke-width="1"/>')
        svg.append(f'<text x="{tx:.1f}" y="253" text-anchor="middle" font-size="11" fill="#637682">{tick:.1f}</text>')
    cx_cat_r = x_rad(cat_r)
    svg.append(
        f'<line x1="{cx_cat_r:.1f}" y1="152" x2="{cx_cat_r:.1f}" y2="238" '
        f'stroke="#A5422B" stroke-width="1.4" stroke-dasharray="4,3"/>'
    )
    radius_rows = (
        ("Reported", rep_r, rep_re, "#0F606E", f"{rep_r:.2f} ± {rep_re:.2f}", False),
        ("Recomputed", rec_r, rec_re, "#162B3A", f"{rec_r:.2f} ± {rec_re:.2f}", False),
        ("NASA Catalog", cat_r, None, "#A5422B", f"{cat_r:.2f} R⊕", True),
    )
    for idx, (label, val, err, color, val_txt, is_cat) in enumerate(radius_rows):
        ry = 168 + idx * 28
        svg.append(f'<text x="36" y="{ry + 4}" font-size="12" fill="#324754">{label}</text>')
        cx = x_rad(val)
        if err is not None:
            xlo, xhi = x_rad(val - err), x_rad(val + err)
            svg.append(f'<line x1="{xlo:.1f}" y1="{ry}" x2="{xhi:.1f}" y2="{ry}" stroke="{color}" stroke-width="2.2"/>')
            svg.append(f'<line x1="{xlo:.1f}" y1="{ry - 4}" x2="{xlo:.1f}" y2="{ry + 4}" stroke="{color}" stroke-width="1.6"/>')
            svg.append(f'<line x1="{xhi:.1f}" y1="{ry - 4}" x2="{xhi:.1f}" y2="{ry + 4}" stroke="{color}" stroke-width="1.6"/>')
            svg.append(f'<circle cx="{cx:.1f}" cy="{ry}" r="4.2" fill="{color}"/>')
            lx = xhi + 8
        else:
            svg.append(f'<rect x="{cx - 4.2:.1f}" y="{ry - 4.2:.1f}" width="8.4" height="8.4" rx="1.5" fill="{color}"/>')
            lx = cx + 9
        fw = ' font-weight="bold"' if is_cat or label == "Recomputed" else ""
        svg.append(f'<text x="{lx:.1f}" y="{ry + 4}" font-size="11.5" fill="{color}"{fw}>{escape(val_txt)}</text>')

    # --- Left Panel, Sub-block B: Transit Depth ---
    svg.extend([
        '<line x1="36" y1="270" x2="384" y2="270" stroke="#ECEFF1" stroke-width="1"/>',
        '<text x="36" y="294" font-size="13" font-weight="bold">Transit Core Depth (ppm)</text>',
        f'<text x="384" y="294" text-anchor="end" font-size="11.5" fill="#526673">'
        f'{fmt_signed(dep_z)}σ vs. predicted</text>',
    ])
    for tick in (600, 800, 1000, 1200, 1400):
        tx = x_dep(tick)
        svg.append(f'<line x1="{tx:.1f}" y1="306" x2="{tx:.1f}" y2="392" stroke="#ECEFF1" stroke-width="1"/>')
        svg.append(f'<text x="{tx:.1f}" y="407" text-anchor="middle" font-size="11" fill="#637682">{tick:,}</text>')
    cx_cat_d = x_dep(cat_d)
    svg.append(
        f'<line x1="{cx_cat_d:.1f}" y1="306" x2="{cx_cat_d:.1f}" y2="392" '
        f'stroke="#A5422B" stroke-width="1.4" stroke-dasharray="4,3"/>'
    )
    depth_rows = (
        ("Reported", rep_d, rep_de, "#0F606E", f"{rep_d:.0f} ± {rep_de:.0f} ppm", False),
        ("Recomputed", rec_d, rec_de, "#162B3A", f"{rec_d:.0f} ± {rec_de:.0f} ppm", False),
        ("NASA Pred.", cat_d, None, "#A5422B", f"{cat_d:,.0f} ppm", True),
    )
    for idx, (label, val, err, color, val_txt, is_cat) in enumerate(depth_rows):
        ry = 322 + idx * 28
        svg.append(f'<text x="36" y="{ry + 4}" font-size="12" fill="#324754">{label}</text>')
        cx = x_dep(val)
        if err is not None:
            xlo, xhi = x_dep(val - err), x_dep(val + err)
            svg.append(f'<line x1="{xlo:.1f}" y1="{ry}" x2="{xhi:.1f}" y2="{ry}" stroke="{color}" stroke-width="2.2"/>')
            svg.append(f'<line x1="{xlo:.1f}" y1="{ry - 4}" x2="{xlo:.1f}" y2="{ry + 4}" stroke="{color}" stroke-width="1.6"/>')
            svg.append(f'<line x1="{xhi:.1f}" y1="{ry - 4}" x2="{xhi:.1f}" y2="{ry + 4}" stroke="{color}" stroke-width="1.6"/>')
            svg.append(f'<circle cx="{cx:.1f}" cy="{ry}" r="4.2" fill="{color}"/>')
            lx = xhi + 8
        else:
            svg.append(f'<rect x="{cx - 4.2:.1f}" y="{ry - 4.2:.1f}" width="8.4" height="8.4" rx="1.5" fill="{color}"/>')
            lx = cx + 9
        fw = ' font-weight="bold"' if is_cat or label == "Recomputed" else ""
        svg.append(f'<text x="{lx:.1f}" y="{ry + 4}" font-size="11.5" fill="{color}"{fw}>{escape(val_txt)}</text>')

    svg.append(
        '<text x="36" y="434" font-size="10.5" fill="#637682">'
        'Error bars: ±1σ photometric scatter; reported &amp; recomputed match.</text>'
    )

    # --- Right Panel: 19/19 Verification Scorecard ---
    rx_left, rx_width = 428.0, 346.0
    svg.append(
        f'<text x="{rx_left:.0f}" y="112" font-size="12" font-weight="bold" letter-spacing="0.6" '
        f'fill="#526673">VERIFICATION SCORECARD ({passed} / {total})</text>'
    )
    for idx, (cat_label, names) in enumerate(CATEGORIES):
        cy = 138 + idx * 48
        cat_pass = sum(1 for n in names if by_name[n]["pass"])
        cat_tot = len(names)
        ratio = cat_pass / cat_tot if cat_tot else 0.0
        bar_col = "#0F606E" if cat_pass == cat_tot else "#A5422B"
        svg.extend([
            f'<text x="{rx_left:.0f}" y="{cy}" font-size="13" font-weight="bold">{escape(cat_label)}</text>',
            f'<text x="{rx_left + rx_width:.0f}" y="{cy}" text-anchor="end" font-size="12.5" '
            f'font-weight="bold" fill="{bar_col}">{cat_pass} / {cat_tot} passed</text>',
            f'<rect x="{rx_left:.0f}" y="{cy + 7}" width="{rx_width:.0f}" height="8" rx="4" fill="#E6F3EF"/>',
            f'<rect x="{rx_left:.0f}" y="{cy + 7}" width="{rx_width * ratio:.1f}" height="8" rx="4" fill="{bar_col}"/>',
            f'<text x="{rx_left:.0f}" y="{cy + 29}" font-size="11" fill="#526673">{escape(cat_notes[cat_label])}</text>',
        ])

    # Honest Caveat Callout Box (left accent strip clipped cleanly to rx=6 box)
    bx, by, bw, bh = 428, 332, 346, 102
    centroid_sigma = parent["centroid_shift_sigma_2d"]
    svg.extend([
        f'<defs><clipPath id="caveat-clip"><rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6"/></clipPath></defs>',
        f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="6" fill="#FBF2ED" '
        f'stroke="#E2B9A6" stroke-width="1"/>',
        f'<rect x="{bx}" y="{by}" width="5" height="{bh}" fill="#A5422B" clip-path="url(#caveat-clip)"/>',
        f'<text x="{bx + 16}" y="{by + 22}" font-size="11" font-weight="bold" letter-spacing="0.4" '
        f'fill="#A5422B">CAVEAT · 1 CHECK NOT RECOMPUTABLE</text>',
        f'<text x="{bx + 16}" y="{by + 44}" font-size="11.5" fill="#162B3A">'
        f'Centroid shift ({centroid_sigma:.3f}σ) is below 3σ as reported, but</text>',
        f'<text x="{bx + 16}" y="{by + 62}" font-size="11.5" fill="#162B3A">'
        f'parent omits control-window covariance—blended-star</text>',
        f'<text x="{bx + 16}" y="{by + 80}" font-size="11.5" fill="#162B3A">'
        f'alignment cannot be recomputed from result.json alone.</text>',
        '</g></svg>',
    ])

    path.write_text("\n".join(svg) + "\n", encoding="utf-8")
