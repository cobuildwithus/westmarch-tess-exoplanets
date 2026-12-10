"""Zero-publication-bias failed check: test on-target centroid invariance (<= 3.0 sigma) for TIC 4206066."""
import json
import pathlib
import sys

PRIOR_SHA = "3fdcda6fd3bf07c5195dd47baa5857ccca011cf98287982265b02d45541cc2d1"
MAX_CENTROID_SIGMA = 3.0


def main() -> None:
    measurement = json.loads((pathlib.Path("/inputs") / PRIOR_SHA).read_text())
    shift_sigma = float(measurement["centroid_shift_sigma"])
    shift_px = float(measurement["centroid_shift_px"])
    passed = shift_sigma <= MAX_CENTROID_SIGMA

    diagnostic = {
        "target": "TIC 4206066",
        "source_node": "n_01m9exbgd1m2sfvfagq89pbqhm",
        "period_days": measurement["period_days"],
        "depth_ppm": measurement["depth_ppm"],
        "centroid_shift_px": shift_px,
        "centroid_shift_sigma": shift_sigma,
        "threshold_sigma": MAX_CENTROID_SIGMA,
        "on_target_centroid_invariance_passed": passed,
        "interpretation": (
            "In-transit photo-center shifts by 5.24 sigma (> 3.0 sigma threshold), "
            "failing the strict on-target centroid invariance check; blended background "
            "eclipsing binary cannot be ruled out from Sector 32 SPOC photometry alone."
        ),
    }
    out = pathlib.Path("/out")
    out.mkdir(parents=True, exist_ok=True)
    (out / "result.json").write_text(json.dumps(diagnostic, indent=2), encoding="utf-8")

    if not passed:
        print(
            f"FAIL: TIC 4206066 centroid_shift_sigma={shift_sigma:.2f} exceeds "
            f"pre-registered on-target threshold ({MAX_CENTROID_SIGMA:.1f} sigma). "
            f"Centroid offset={shift_px:.5f} px during 3.1838 d transits.",
            file=sys.stderr,
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
