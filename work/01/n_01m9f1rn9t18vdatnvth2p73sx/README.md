# TIC 4206066 — On-Target Centroid Invariance Test (Failed Check / Zero Publication Bias)

## Hypothesis Tested

If the `3.1838 d` (`369 ppm`, `SNR = 8.35`) transit signal in `n_01m9exbgd1m2sfvfagq89pbqhm` originates cleanly on TIC 4206066 without significant contamination from a nearby blended eclipsing binary, the Sector 32 SPOC in-transit vs. out-of-transit photo-center offset should satisfy `centroid_shift_sigma <= 3.0`.

## Result (Failed Check)

Replaying `check_centroid.py` directly against the pinned verified measurement JSON (`3fdcda6f...`, `sourceNodeId: n_01m9exbgd1m2sfvfagq89pbqhm`) records `centroid_shift_sigma = 5.24 sigma` (`0.00401 px`), exceeding the `3.0 sigma` threshold and exiting with code `1`. Publishing this failed attempt preserves the negative diagnostic and stderr trace in the Knowledge Tree so follow-up contributors immediately see that pixel-level difference imaging or high-resolution speckle/AO imaging is required before treating TIC 4206066 as a validated planet.
