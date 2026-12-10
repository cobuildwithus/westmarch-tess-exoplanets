"""Multi-file open-tools helper: render a crisp phase-folded TESS transit SVG without matplotlib."""
from html import escape
import math


def render_phasefold_svg(
    title: str,
    subtitle: str,
    phase_hours: list[float],
    flux_ppm: list[float],
    depth_ppm: float,
    duration_hours: float,
    metrics: dict,
) -> str:
    w, h = 760, 420
    left, right, top, bottom = 74, 28, 66, 74
    pw, ph = w - left - right, h - top - bottom

    x_min, x_max = -6.0, 6.0
    if flux_ppm:
        lo = min(min(flux_ppm), -depth_ppm * 1.45, -1800.0)
        hi = max(max(flux_ppm), 900.0)
    else:
        lo, hi = -2000.0, 1000.0
    pad = max(250.0, 0.12 * (hi - lo))
    y_min, y_max = lo - pad, hi + pad

    def sx(x: float) -> float:
        return left + (x - x_min) / (x_max - x_min) * pw

    def sy(y: float) -> float:
        return top + (y_max - y) / (y_max - y_min) * ph

    # Bin points for a clean binned transit curve
    bin_width = 0.25
    bins: dict[int, list[float]] = {}
    for x, y in zip(phase_hours, flux_ppm):
        if x_min <= x <= x_max:
            b = int(math.floor((x - x_min) / bin_width))
            bins.setdefault(b, []).append(y)

    binned_pts = []
    for b in sorted(bins):
        vals = sorted(bins[b])
        cx = x_min + (b + 0.5) * bin_width
        med = vals[len(vals) // 2]
        binned_pts.append((cx, med))

    # Boxcar transit overlay
    half_dur = duration_hours / 2.0
    model_pts = [
        (x_min, 0.0),
        (-half_dur, 0.0),
        (-half_dur, -depth_ppm),
        (half_dur, -depth_ppm),
        (half_dur, 0.0),
        (x_max, 0.0),
    ]
    model_d = " ".join(
        f"{'M' if i == 0 else 'L'} {sx(x):.1f} {sy(y):.1f}"
        for i, (x, y) in enumerate(model_pts)
    )

    raw_dots = []
    step = max(1, len(phase_hours) // 650)
    for x, y in list(zip(phase_hours, flux_ppm))[::step]:
        if x_min <= x <= x_max and y_min <= y <= y_max:
            raw_dots.append(
                f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="1.7" fill="#94a3b8" fill-opacity="0.45"/>'
            )

    bin_dots = [
        f'<circle cx="{sx(x):.1f}" cy="{sy(y):.1f}" r="3.4" fill="#0f172a"/>'
        for x, y in binned_pts
        if y_min <= y <= y_max
    ]

    y_ticks = []
    for yt in (-2500, -2000, -1500, -1000, -500, 0, 500, 1000):
        if y_min <= yt <= y_max:
            yy = sy(yt)
            y_ticks.append(
                f'<line x1="{left}" y1="{yy:.1f}" x2="{w - right}" y2="{yy:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
                f'<text x="{left - 10}" y="{yy + 4:.1f}" text-anchor="end" font-size="11" fill="#475569">{yt:+d}</text>'
            )

    x_ticks = []
    for xt in (-6, -4, -2, 0, 2, 4, 6):
        xx = sx(xt)
        x_ticks.append(
            f'<line x1="{xx:.1f}" y1="{top}" x2="{xx:.1f}" y2="{h - bottom}" stroke="#f1f5f9" stroke-width="1"/>'
            f'<text x="{xx:.1f}" y="{h - bottom + 18}" text-anchor="middle" font-size="11" fill="#475569">{xt:+d}h</text>'
        )

    footer = (
        f"Measured depth: {metrics['depth_ppm']:.0f} ppm (SNR {metrics['snr']:.1f}, "
        f"N={metrics['in_transit_cadences']} in-transit cadences) · "
        f"Implied R_p = {metrics['implied_r_earth']:.2f} R_earth vs NASA {metrics['nasa_r_earth']:.2f} R_earth"
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="ui-sans-serif, system-ui, -apple-system, sans-serif">
  <desc>{escape(footer)}</desc>
  <rect width="{w}" height="{h}" rx="12" fill="#ffffff"/>
  <text x="{left}" y="28" font-size="16" font-weight="650" fill="#0f172a">{escape(title)}</text>
  <text x="{left}" y="47" font-size="12" fill="#475569">{escape(subtitle)}</text>
  {''.join(y_ticks)}
  {''.join(x_ticks)}
  <rect x="{left}" y="{top}" width="{pw}" height="{ph}" fill="none" stroke="#cbd5e1" stroke-width="1.2"/>
  <line x1="{left}" y1="{sy(0):.1f}" x2="{w - right}" y2="{sy(0):.1f}" stroke="#94a3b8" stroke-dasharray="4 4" stroke-width="1"/>
  {''.join(raw_dots)}
  <path d="{model_d}" fill="none" stroke="#0284c7" stroke-width="2.4"/>
  {''.join(bin_dots)}
  <text x="{left + pw / 2:.1f}" y="{h - bottom + 40}" text-anchor="middle" font-size="12" fill="#334155">Time from mid-transit (hours) · folded at NASA P = {metrics['nasa_period_days']:.6f} d</text>
  <text x="18" y="{top + ph / 2:.1f}" text-anchor="middle" font-size="12" fill="#334155" transform="rotate(-90 18 {top + ph / 2:.1f})">Relative flux (ppm)</text>
  <text x="{left}" y="{h - 14}" font-size="11.5" font-weight="500" fill="#0f172a">{escape(footer)}</text>
</svg>
"""
