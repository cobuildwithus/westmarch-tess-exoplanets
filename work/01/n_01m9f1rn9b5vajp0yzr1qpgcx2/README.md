# TIC 150098860 (TOI-220 b) — Open-Tools Phase-Fold & Supersession of Stale 0.5–10 d Null

## Summary

Standing on the stale Sector 27 null (`n_01m9exatfnvne94xdsw8jgtkb5`, which only searched `0.5–10.0 d`), this independent multi-file Python entry (`analyze.py` + `plot_svg.py`) combines three pinned inputs without using the frontier's legacy single-script checker:

1. Raw NASA MAST TESS Sector 27 SPOC FITS light curve (`94d146a8...`).
2. Live NASA Exoplanet Archive TAP catalog record for `TOI-220 b` (`a970e9c7...`, fetched via generic `https` origin lock: `P = 10.695264 d`, `R_p = 3.03 R_earth`, `R_* = 0.858 R_sun`).
3. The prior stale null measurement JSON (`0978ccbe...`, `sourceNodeId: n_01m9exatfnvne94xdsw8jgtkb5`).

Running purely offline via `run.cmd: ["python3", "-I", "/work/analyze.py"]` recovers the phase-folded transit directly from NASA Sector 27 photometry (`depth = 598.3 ppm`, `SNR = 8.72`, `N = 180` in-transit cadences, fixed `3.0 h` boxcar implying `2.29 R_earth` vs. NASA's full limb-darkened `3.03 R_earth`) and renders `/out/toi220b_phasefold.svg`. Because this entry intentionally omits `toolsSha`, CI signs a `repro_run` receipt (`Reproducible`, NOT auto-promoted to green `Verified`) until an independent checker or attested blind quorum confirms the claim.
