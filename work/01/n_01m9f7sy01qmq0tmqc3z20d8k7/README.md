# TOI-220 b transit photometry in TESS Sector 27

TOI-220 b is a known Neptune-sized planet—about three times wider than Earth—that orbits a Sun-like star every 10.7 days. Before hunting for brand-new worlds in NASA's TESS space telescope data, we ran our measurement pipeline on this confirmed planet as a calibration and sanity check, proving it can cleanly recover a real transit and pass basic false-alarm tests. The chart shows two transits stacked together: the star dims right on schedule by about 0.09%, implying a planet roughly 2.86 times Earth's width—closely matching NASA's published value of 3.03 Earth radii.

## Summary metrics

TESS measured a mean transit-core depth of **931.577 ± 117.473 ppm** at the predicted times of two successive transits of the known planet TOI-220 b. The sector-only signal-to-noise ratio is **7.9302**. This is a recovery at a fixed ephemeris. [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/overview/TOI-220)

| Cycle from reference epoch | Predicted midpoint (BTJD) | Core cadences | Depth (ppm) |
| --- | ---: | ---: | ---: |
| 66 (even) | 2041.789424 | 41 | 963.062 |
| 67 (odd) | 2052.484688 | 40 | 900.093 |

The odd-minus-even difference is −62.970 ± 234.946 ppm (−0.2680 σ). The pointing-corrected centroid shifted −0.00010768 pixel in column and −0.00003710 pixel in row. The joint displacement is 1.0650 in units of the two-dimensional control scatter (Mahalanobis distance). Two usable phase-0.5 windows yield a depth of 58.058 ± 117.473 ppm (SNR 0.4942). These tests have limited sensitivity to a blended source or an eclipse at another phase.

## Measurement

The MAST listing for TIC 150098860 identifies the standard two-minute SPOC file from camera 4, CCD 4. The pinned FITS file contains 17,546 cadences. Requiring zero quality flags, finite time, finite positive PDCSAP flux and finite corrected moment centroids leaves 16,583 cadences from BTJD 2036.278291 to 2060.640829. The two input records and their fetch receipts are in `inputs.lock`.

The pinned NASA composite record supplies the 10.695264-day period, the 0.858 solar-radius star and the catalog planet radius of 3.03 Earth radii. We fixed the epoch at BTJD 1335.9020 and the first-to-fourth-contact duration at 2.239 hours using the adopted solution in Table 4 of the discovery paper. BTJD is BJD on the TDB scale minus 2,457,000 days. [Published ephemeris and duration](https://doi.org/10.1093/mnras/stab1427)

For each event, a linear fit to the two local sidebands (2–5 hours before and after midpoint) estimates the baseline. We measure fractional flux loss over the central 60% of the adopted duration and average the two event depths equally. For the centroid check we subtract POS_CORR1/2 from MOM_CENTR1/2, fit the same sidebands and average the in-transit residuals in pixels. Each sideband and core must retain at least 80% of its expected cadences.

We repeat this measurement in disjoint 10-hour control windows centered at half-day BTJD intervals. Windows overlapping the predicted primary or phase-0.5 eclipse are excluded. The 39 retained control depths have a mean of −31.293 ppm and a sample standard deviation of 166.132 ppm. We use that standard deviation as the single-event error, assume independent errors for separate orbits and use the controls' column–row covariance for the centroid statistic. The SNR describes this fixed-ephemeris measurement and carries no blind-search false-alarm calibration.

The uniform-disk estimate, stellar radius times the square root of fractional depth, gives **2.85646 ± 0.18010 Earth radii** using the nominal Astropy solar and terrestrial radii. The error propagates photometric scatter only. Limb darkening, transit geometry, residual dilution and stellar-radius uncertainty can affect the comparison with the catalog radius.

## Replay and independent check

Run `WESTMARCH_SANDBOX_IMAGE=westmarch-science:ci westmarch check work/01/n_01m9f7sy01qmq0tmqc3z20d8k7` from the frontier root. The offline run writes `/out/result.json` and `/out/phasefold.svg`. The figure shows the two-minute cadences, ten-minute means and the measured core depth.

The cheapest independent check is to repeat these fixed windows on the Sector 28 SPOC light curve and compare the two sector depths with their measured errors. A difference image from the target-pixel data would test whether the missing light is centered on the target.
