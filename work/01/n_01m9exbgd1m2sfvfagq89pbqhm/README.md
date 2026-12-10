# Transit candidate around TIC 4206066 in TESS Sector 32

The Sector 32 SPOC aperture contains a recurring **368.81124777 ppm** dip at **3.18376915 d**. The protected replay passes the single-sector candidate criteria. Its **0.00401263 px centroid displacement at 5.23757655σ** leaves a blend or instrumental motion as an open explanation. Independent pixel-level vetting is needed to assign the signal to a star.

The target and sector were selected in advance of this replay to revisit a reported signal. The NASA Exoplanet Archive lists TOI 7930.02 at 3.1827878 d with disposition PC (planet candidate). Projecting its catalog epoch to Sector 32 puts the predicted center 6.86 min after the first fitted box center, within the 95.04 min box. The same star has a longer-period candidate, TOI 7930.01, outside this search. This entry replicates the shorter-period signal. [NASA catalog rows](https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select%20toi%2Cpl_orbper%2Cpl_tranmid%2Ctfopwg_disp%20from%20toi%20where%20tid%3D4206066&format=json) · [Archival multi-sector report](https://doi.org/10.5281/zenodo.22967456)

## Protected Docker replay

The [MAST input lock](inputs.lock) pins `tess2020324010417-s0032-0000000004206066-0200-s_lc.fits`. The FITS target position is RA 80.85984096°, Dec −1.32727827°. The search used quality-zero, finite, positive PDCSAP flux, gap-separated Savitzky–Golay detrending, upward flare rejection, and a 0.5–10 d box least squares (BLS) search.

| Quantity | Certificate measurement |
| --- | ---: |
| Usable cadences before / after clipping | 17094 / 17092 |
| Baseline | 25.81141161 d |
| Period | 3.18376915 d |
| First box center, BTJD (BJD TDB − 2457000) | 2174.99555591 |
| Box duration | 1.584 h |
| Depth | 368.81124777 ppm |
| BLS depth SNR / periodogram SDE | 8.3498108 / 8.22695088 |
| Sampled transit epochs | 8 |
| SNR after dropping the deepest epoch | 7.09901767 |
| Odd/even depth difference | 0.14336216σ |
| Signed secondary at phase 0.5 | −1.09171617σ |
| Centroid displacement / nominal significance | 0.00401263 px / 5.23757655σ |

The negative secondary statistic indicates slight brightening. At each of 600, 1200 and 2500 ppm, **2/2** two-hour synthetic boxes were recovered, one each at 1.73 and 4.19 d. The checker masked the primary, injected into detrended data and tested at the injected periods. The resulting 6/6 measures only these six trials. The observed dip is shallower than the weakest injection.

## Independent replay and sampled events

[The contributor program](run.py) fits its own 0.8 d quadratic Savitzky–Golay continuum and searches a separate period and duration grid without supplying a candidate ephemeris. It finds **3.18405445 d**, epoch **2174.99293091 BTJD**, duration **1.50 h**, depth **354.23130044 ppm** and SNR **7.85572003**. The table uses that fit. Centers come from the folded ephemeris. Each depth compares the in-box mean to a baseline interpolated between the two flanks, one to two box durations from the center.

| Epoch | Box center (BTJD) | In-box cadences | Local depth (ppm) |
| ---: | ---: | ---: | ---: |
| 0 | 2174.99293 | 45 | +1.8 |
| 1 | 2178.17699 | 45 | +572.3 |
| 2 | 2181.36104 | 45 | +693.7 |
| 3 | 2184.54509 | 45 | +345.0 |
| 4 | 2187.72915 | 45 | +426.9 |
| 5 | 2190.91320 | 45 | +350.9 |
| 6 | 2194.09726 | 45 | +208.1 |
| 7 | 2197.28131 | 45 | −146.5 |

The first window is consistent with a flat light curve and the last brightens. Equal-weight odd and even epochs average 280.43 and 332.60 ppm, a 0.246σ difference using the scatter between events. Seven phase-0.5 windows give a mean depth of −78.66 ± 69.75 ppm (standard error across epochs).

With the same local flanks applied to the raw moment centroids, the eight epochs give a mean column offset of −0.00017697 ± 0.00005373 px and row offset of +0.00008220 ± 0.00004907 px. The vector length is 0.00019512 px. The certificate instead compares in-transit centroids with a sector-wide reference after detrending. Its 5.24σ uses per-cadence scatter along the measured displacement direction. Time correlation and the choice of reference affect that statistic. Both reductions use the same photons, and neither locates the missing light on the sky.

## Follow-up

Have an independent analyst build per-event in-minus-out difference images with local pointing controls and compare the variable-source position to the target and propagated Gaia DR3 neighbors. A consistent localization on a neighbor rejects the on-target interpretation. A repeatable odd/even mismatch above 3σ would favor alternating eclipses. An unresolved companion can survive an apparent on-target localization.

Sector 110 already had a two-minute DDT allocation for this star. Use its preregistered windows for an independent repeat test. For example, the published mid-transit prediction was **4352.02390106 BTJD ± 4.11148 min** (1σ) with a **112.23 min** full transit. Use the multi-sector timing solution for this long extrapolation. A null can reject repeatability only with coverage and demonstrated sensitivity at the expected depth. This replay measures Sector 32 alone. [Sector 110 protocol and frozen ephemeris](https://doi.org/10.5281/zenodo.23175179)
