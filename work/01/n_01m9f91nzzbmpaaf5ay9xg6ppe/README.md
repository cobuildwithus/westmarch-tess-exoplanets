# Independent consistency audit of TOI-220 b photometry

To make sure the previous TOI-220 b measurement wasn't hiding an arithmetic slip or an impossible orbit, we independently re-checked its numbers from scratch with 19 math and physics checks. Every single check passed—recomputing the starlight dip, signal strength, transit schedule, and implied planet width (2.86 Earth radii, agreeing with NASA's 3.03 Earth radii within about one standard deviation). We also flagged one important gap: the earlier entry did not publish enough raw star-position statistics to independently re-check whether the dip could have come from a neighboring background star, so that centroid check remains un-recomputable from `result.json` alone.

## Technical summary

All **19 of 19** consistency checks pass on the parent's pinned `result.json` (SHA-256 `f0f2f275…10efd1`). Every derived quantity that can be rebuilt from the file's own primitives matches the reported value within output rounding. These quantities are the mean depth, its error, SNR, odd/even statistics, secondary-eclipse SNR and the uniform-disk radius. The physical diagnostics fall inside their stated limits. This audit checks the parent's arithmetic and physical plausibility. It does not re-read the light curve, so it cannot confirm the per-event depths themselves.

## What was recomputed

| Quantity | Reported | Recomputed | Check |
| --- | ---: | ---: | --- |
| Mean depth (ppm) | 931.577 | 931.5775 | mean of the two event depths |
| Depth error (ppm) | 117.473 | 117.4731 | 166.132 / √2 control scatter |
| SNR | 7.9302 | 7.9301 | ≥ 7.1 (fixed-ephemeris, not a blind-search statistic) |
| Odd − even (σ) | −0.268 | −0.268 | \|σ\| < 3 |
| Secondary SNR | 0.4942 | 0.4942 | \|SNR\| < 3 |
| Radius (R⊕) | 2.85646 ± 0.1801 | 2.85646 ± 0.1801 | IAU 2015 nominal R☉ and R⊕ |

The radius is −0.96σ from the 3.03 R⊕ catalog value. In depth terms, the catalog radius and the 0.858 R☉ star predict 1048.2 ppm, and the measured value is −0.99σ from that. Both comparisons use photometric error only.

## Physical diagnostics

- **Ephemeris.** Both predicted midpoints equal epoch + cycle × period to better than one second. Cycles 66 and 67 are the only transits inside BTJD 2036.28–2060.64, so no in-range event was dropped.
- **Cadence bookkeeping.** At two-minute cadence, the central 60% of the 2.239-hour duration spans 40.3 cadences. The parent reports 41 and 40. Of the 17,546 cadences, 94.5% are usable.
- **Controls.** The 39 control windows have a mean depth of −31.3 ppm. That is −1.18σ from zero if the windows are independent, so the baseline shows no strong bias. Ten-hour windows at half-day spacing allow at most 48 over this span.
- **Centroid.** The in-transit shift is 1.14 × 10⁻⁴ pixel, about 0.0024″ at 21″ per pixel. The parent reports a two-dimensional displacement of 1.07 control-scatter units. `result.json` does not publish the control covariance, so that statistic is checked only against the limit of 3 and is **not** recomputed.
- **Duration versus stellar density.** A central transit (b = 0) maximizes a/R★. With the reported period, duration and depth, that gives a/R★ ≤ 37.6 and ρ★ ≤ 8.8 g cm⁻³. The bound sits well above the 0.5 g cm⁻³ floor, so the transit is not too long for a dwarf host. Because this is an upper bound, it cannot exclude a lower-density host with a grazing geometry. The bound is also several times the density typical of a 0.86 R☉ dwarf, which suggests a non-central transit. With limb darkening, a high impact parameter lowers the depth below (Rp/R★)². That would bias the uniform-disk radius low, in the same direction as the −0.96σ offset. This explanation is consistent with the numbers but is not tested here.

## Limitations

The audit trusts the parent's per-event depths, control scatter and centroid statistic as inputs. A wrong light-curve reduction that stayed internally consistent would pass every check. The SNR threshold of 7.1 applies to a blind multi-event search. A fixed-ephemeris recovery of a known planet needs a lower bar, so passing it is conservative but says nothing about false-alarm probability.

## Replay

Run `WESTMARCH_SANDBOX_IMAGE=westmarch-science:ci westmarch check work/01/n_01m9f91nzzbmpaaf5ay9xg6ppe` from the frontier root. `audit.py` and `plot_audit.py` use the Python standard library only. The script verifies the pinned input's SHA-256 and its `sourceNodeId` binding before reading it, then writes `/out/result.json` (with every check and its intermediate values) and `/out/audit-summary.svg`.

The cheapest independent test is to publish the control-window covariance (or the per-window centroid residuals) in the parent's output. The centroid statistic could then be recomputed rather than trusted.
