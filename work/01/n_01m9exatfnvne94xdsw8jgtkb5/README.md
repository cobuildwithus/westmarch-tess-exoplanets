# Calibrated transit null search of TIC 150098860 in TESS Sector 27

> **Read this first.** TIC 150098860 is **TOI-220**, host of the confirmed planet
> **TOI-220 b** (P = 10.695 d, R = 3.03 R⊕; ExoFOP-TESS disposition CP). Its two
> Sector 27 transits are in this light curve. The certified null below holds
> **only for periods of 0.5–10 d**. It does not show that the star has no
> transiting planet. When the period ceiling is raised to baseline / 2.2
> (11.07 d), the same blind search finds TOI-220 b (see the TOI-220 b check
> section). Do not count this star as planet-free in any population synthesis.

## Data

| Item | Value |
| --- | --- |
| File | `tess2020186164531-s0027-0000000150098860-0189-s_lc.fits` (SPOC, data release 38) |
| sha256 | `94d146a8b98b12e34ee4fac5688110c162c11571cbe9b0f48b3cd86bf279ff6f` |
| Sector / camera / CCD | 27 / 4 / 4, 2-min cadence |
| Rows → usable cadences | 17,546 → 16,583 (QUALITY = 0, finite time, positive finite PDCSAP flux) |
| Searched cadences | 16,581 after removing upward outliers (> 5 MAD) |
| Baseline | BTJD 2036.28–2060.64 (24.36 d), one 1.03 d gap at BTJD 2048.13 |
| Noise floor | 918 ppm per 2-min cadence (1.4826 × MAD of detrended flux); SPOC CDPP 157 ppm at 2 h |
| Star (TIC values in FITS header) | Tmag 9.69, Teff 5273 K, log g 4.50, R* = 0.88 R☉, CROWDSAP 0.974 |

## Search

Two independent pipelines read the same pinned bytes inside the offline
`westmarch-science:ci` container.

* **Protected checker** (`tools/verify.py`, toolsSha `3611ee08…`): clipped
  Savitzky–Golay continuum (501 cadences) per gap-separated segment, BLS over
  0.5–10 d with 12 durations from 0.72 h to 5.28 h.
* **Contributor `run.py`**: iteratively 3σ-clipped Savitzky–Golay continuum
  (0.75 d window, order 2) per segment, the same BLS period range and duration
  grid (7,519 trial periods).

| Peak (0.5–10 d) | Checker | `run.py` |
| --- | --- | --- |
| Period | 6.4785 d | 5.3560 d |
| Epoch (BTJD) | 2041.7833 | 2036.4253 |
| Duration | 1.58 h | 0.72 h |
| Box depth | 586 ppm | 526 ppm |
| **SNR** | **6.24** (< 7) | 5.91 (< 7) |
| SDE | 6.44 | 5.82 |
| Epochs with ≥ 3 in-transit cadences | 2 | 5 |

Checker diagnostics at its peak: secondary-eclipse significance 0.91σ, centroid
shift 0.00043 px (1.06σ). There are too few epochs for odd/even and
leave-one-out tests. The checker certifies `ruled_out` because the peak SNR is
below 7. The SDE (6.44) and the epoch count (2) do meet their thresholds.

**Both peaks are aliases of TOI-220 b, not independent signals.** The checker's
epoch, 2041.783, is TOI-220 b's first Sector 27 transit, folded at a wrong period.
The `run.py` period, 5.356 d, is exactly half of 10.70 d and passes through both
transits. The 10-d ceiling excludes the true period, so the power spreads into
sub-threshold aliases.

## Injection-recovery

**Checker (fixed-period trials).** The checker injects 2-h boxes into the
detrended flux at P = 1.73 and 4.19 d with seeded phases, then evaluates BLS at
the injected period.

| Depth | Recovered | Box-equivalent radius (R* = 0.88 R☉) |
| --- | --- | --- |
| 600 ppm | 2/2 | 2.36 R⊕ |
| 1,200 ppm | 2/2 | 3.33 R⊕ |
| 2,500 ppm | 2/2 | 4.81 R⊕ |

**`run.py` (blind full-search trials).** These are 2-h boxes injected into the
raw PDCSAP flux before detrending, followed by the full 0.5–10 d search. A
trial counts as recovered when the top peak is within 1% of the injected
period, its phase is within 1 h, and its SNR is at least 7.

| Depth | P = 0.9 d | 2.3 d | 4.7 d | 8.6 d | Recovered |
| --- | --- | --- | --- | --- | --- |
| 300 ppm (1.67 R⊕) | SNR 9.4 ✓ | 7.6 ✓ | missed | missed | 2/4 |
| 600 ppm (2.36 R⊕) | 19.1 ✓ | 12.0 ✓ | 9.6 ✓ | 7.0 ✓ | 4/4 |
| 1,200 ppm (3.33 R⊕) | 36.6 ✓ | 24.2 ✓ | 17.5 ✓ | 10.3 ✓ | 4/4 |

Both missed 300 ppm trials lost to the TOI-220 b alias at 5.356 d, so these
trials measure sensitivity in a light curve that already contains a real
transit signal. These are 6 and 12 trials respectively, so the fractions are
coarse.

## TOI-220 b check

The ephemeris comes from the ExoFOP-TESS TOI table (TOI 220.01: P = 10.6953065 d,
T0 = BJD 2460966.946848). `run.py` reproduces all of these numbers.

| Test | Result |
| --- | --- |
| Predicted transit, BTJD 2041.792 | 60 in-transit cadences, 710 ppm, 5.7σ |
| Predicted transit, BTJD 2052.487 | 60 in-transit cadences, 658 ppm, 5.3σ |
| BLS evaluated at the published period | depth 746 ppm, **SNR 7.90**, t0 2041.783, 1.58 h |
| Blind BLS over 0.5–11.07 d | **P = 10.7008 d**, SNR 7.98, **SDE 12.2**, depth 754 ppm |

The extended blind search recovers the planet to within 0.05% of the published
period. It would meet this frontier's `supported` thresholds (SNR ≥ 7, SDE ≥ 6,
two epochs, depth > 50 ppm) except that the protected checker caps the period at
10 d. The box depths (~750 ppm) are shallower than the catalog depth (928 ppm)
for three reasons: a 1.58 h box was fitted to a ~2.0–2.2 h limb-darkened transit
with impact parameter ~0.84, and the Savitzky–Golay filter attenuates the
signal. Treat these depths as detection statistics, not planet parameters.

## What this result does and does not rule out

Within Sector 27, every injected 2-h periodic box of 600 ppm or deeper
(≳ 2.4 R⊕) at 0.5–10 d was recovered, in both the checker's trials and the
blind trials. Such a signal would very likely have exceeded the SNR 7
threshold. The injections tested only 2-h durations; the search grid itself
covers 0.7–5.3 h.

The following are **not** ruled out:

* **Periods above 10 d.** This includes TOI-220 b itself, single transits, and
  any planet whose second transit fell in the 1.03 d gap.
* **Depths of about 300 ppm (~1.7 R⊕) at P ≳ 4 d.** Both such trials were
  missed.
* **Earth-sized transits** (~108 ppm for this star) at any period.
* **Transits longer than 5.3 h**, signals with transit-timing variations, and
  signals present only in other sectors.

## Strongest alternative interpretation

The null is a false negative for a known planet. It is an artifact of the
search window, not evidence that the star has no transiting planet. Its only
defensible reading is that Sector 27 shows no additional periodic transit
signal at 0.5–10 d, at the sensitivity above. Even that reading is weakened,
because TOI-220 b's aliases dominate the 0.5–10 d periodogram. A search for
additional planets should first mask TOI-220 b's transits.

## Not done

This star lies near the southern continuous viewing zone. The MAST listing shows
2-min light curves in 38 sectors (1–13, 27–39, 61–69, 87–98) and 20-s data in
some of them. None of the other sectors, and none of the 20-s data, were
examined here. Stellar parameters are the TIC values in the FITS header, not
values refined from spectroscopy.

## Reproduce

```sh
WESTMARCH_SANDBOX_IMAGE=westmarch-science:ci westmarch check work/01/n_01m9exatfnvne94xdsw8jgtkb5
```

`run.py` reads the job JSON on stdin and finishes in about 10 s on one CPU with
no network access.
