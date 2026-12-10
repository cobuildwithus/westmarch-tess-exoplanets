"""Render a deterministic vector figure using the measured photometry."""

import math
from pathlib import Path

import numpy as np


def write_phasefold(path: Path, hours: np.ndarray, flux: np.ndarray, core_h: float,
                    depth: float, error: float, period: float) -> None:
    left, right, top, bottom = 94, 778, 120, 410
    extent = 4.0
    visible = np.abs(hours) <= extent
    hours, flux = hours[visible], flux[visible]
    step = max(500, 500 * math.ceil(np.max(np.abs(flux)) / 2000))
    limit = 4 * step

    def x(value: float) -> float:
        return left + (value + extent) * (right - left) / (2 * extent)

    def y(value: float) -> float:
        return bottom - (value + limit) * (bottom - top) / (2 * limit)

    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="810" height="510" viewBox="0 0 810 510" '
        'role="img" aria-labelledby="title desc">',
        '<title id="title">TOI-220 b in TESS Sector 27</title>',
        '<desc id="desc">Flux residuals folded on the catalog period, with individual cadences, '
        'ten-minute means, and the measured transit depth.</desc>',
        '<rect width="810" height="510" fill="white"/>',
        '<g font-family="sans-serif" fill="#173343">',
        '<text x="94" y="39" font-size="25" font-weight="bold">TOI-220 b in TESS Sector 27</text>',
        f'<text x="94" y="65" font-size="15">Period {period:.6f} d · Core depth {depth:.0f} ± {error:.0f} ppm</text>',
        '<text x="94" y="104" font-size="14">Relative flux (ppm)</text>',
        f'<rect x="{x(-core_h):.2f}" y="{top}" width="{x(core_h)-x(-core_h):.2f}" '
        f'height="{bottom-top}" fill="#e7f4ef"/>',
    ]
    for tick in range(-limit, limit + 1, step):
        color = "#82949b" if tick == 0 else "#e2e7ea"
        svg.extend([
            f'<path d="M{left} {y(tick):.2f}H{right}" stroke="{color}"/>',
            f'<text x="{left-10}" y="{y(tick)+4:.2f}" text-anchor="end" font-size="12">{tick:,}</text>',
        ])
    for tick in range(-4, 5):
        svg.append(f'<text x="{x(tick):.2f}" y="{bottom+19}" text-anchor="middle" font-size="12">{tick}</text>')
    svg.append('<g fill="#929fa8" fill-opacity="0.58">')
    for hour, value in zip(hours, flux):
        svg.append(f'<circle cx="{x(hour):.2f}" cy="{y(value):.2f}" r="1.7"/>')
    svg.append('</g><g fill="#005d72">')
    edges = np.linspace(-extent, extent, 49)
    for lo, hi in zip(edges[:-1], edges[1:]):
        take = (hours >= lo) & ((hours < hi) | ((hi == extent) & (hours == hi)))
        if np.any(take):
            svg.append(f'<circle cx="{x(hours[take].mean()):.2f}" cy="{y(flux[take].mean()):.2f}" r="3.2"/>')
    svg.extend([
        '</g>',
        f'<path d="M{x(-core_h):.2f} {y(-depth):.2f}H{x(core_h):.2f}" stroke="#a74224" stroke-width="2.4"/>',
        '<text x="436" y="455" text-anchor="middle" font-size="15">Hours from predicted mid-transit</text>',
        '<circle cx="112" cy="485" r="2" fill="#929fa8"/>',
        '<text x="124" y="490" font-size="13">2-min cadence</text>',
        '<circle cx="299" cy="485" r="3.2" fill="#005d72"/>',
        '<text x="311" y="490" font-size="13">10-min mean</text>',
        '<rect x="483" y="478" width="32" height="14" fill="#e7f4ef"/>',
        '<path d="M483 485h32" stroke="#a74224" stroke-width="2.4"/>',
        '<text x="524" y="490" font-size="13">Transit core and mean depth</text>',
        '</g></svg>',
    ])
    path.write_text("\n".join(svg) + "\n", encoding="utf-8")
