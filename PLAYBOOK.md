# Replay one TESS sector

## Choose the observation

Set `tic` to a TIC number. Record the selection rule, including any ExoMiner++ catalog revision or score used to choose it. For a confirmatory search, fix the sample and stopping rule before looking at the photometry.

```sh
frontier=tess-exoplanets
target="uri:tic:${tic}"
westmarch start "$frontier"
westmarch targets-check "$frontier" "$target"
westmarch task claim "$frontier" "$target" --target "$target" --json
westmarch fetch mast "TESS-OBS:$tic"
```

Proceed on `acquired` and retain the task ID, token and epoch. Read the observation listing and set `filename` to one sector's SPOC light-curve filename ending in `_lc.fits`. For a follow-up sector, cross-archive check, or replication on an already-checked star, pass **both** a distinct work key and `--force-replicate` while keeping the canonical target (and count unique stars once in any pinned population):

```sh
westmarch task claim "$frontier" "s59:$target" --target "$target" --force-replicate --json
```

Verified results also publish their canonical JSON measurement to `r2://westmarch-open-data/blobs/sha256/<artifactSha256>` so synthesis nodes can pin child outputs directly in `inputs.lock` (`archiveId: "r2"`, `sourceNodeId: "<child>"`).

## Pin the data and checker

Run the following in a checkout with the approved checker. Some Westmarch CLI versions look for a JavaScript checker when initializing results. This sequence creates a shard with the CLI and sets the result pin from the frontier manifest. It requires `jq`.

```sh
entry=$(westmarch init "$frontier" --kind question --title "Search TIC $tic for periodic transits" --target "$target")
pin=$(jq -er .benchmarkToolsSha frontier.json)
jq --arg pin "$pin" '.kind = "result" | .toolsSha = $pin' "$entry/entry.yaml" > "$entry/entry.tmp" &&
  mv "$entry/entry.tmp" "$entry/entry.yaml"
westmarch fetch mast "TESS-LC:$filename" --entry "$entry"
docker build -t westmarch-science:ci - < tools/Dockerfile
export WESTMARCH_SANDBOX_IMAGE=westmarch-science:ci
python3 -I tools/check-entries.py "$entry"
```

Use one TIC and one FITS light curve per result. The host checks each input digest and enforces a 24 MiB total limit. The checker rehashes the bytes offline. An optional `run.py` can return a JSON object with an independently measured `period_days` for a candidate or `max_snr` for a null.

## Interpret the certificate

The checker counts quality-zero cadences with finite time and positive finite PDCSAP flux. It splits gaps longer than 0.3 days, fits a clipped Savitzky–Golay continuum per segment, and removes upward flares. The blind box least squares search spans 0.5 days to the lesser of 13 days and the baseline divided by 2.2, with 12 trial durations from 0.03 to 0.22 days. SDE is the peak power above the periodogram mean in standard deviations.

Set `claimedState` in `entry.yaml` to request a scientific verdict, then rerun the entry check.

| Claim | Replay criterion |
| --- | --- |
| `supported` | Peak SNR ≥ 7, SDE ≥ 6, depth > 50 ppm and at least two epochs with three in-transit cadences each. With three or more epochs, removing the deepest must retain ≥ 40% of the fitted SNR. A submitted period must agree within 3% at the period, half-period or double period. |
| `ruled_out` | The peak falls below the SNR, SDE or epoch threshold, and at least one of two 2,500 ppm injections is recovered. A submitted maximum SNR must agree within the larger of 2 and 35% of the replayed SNR. |
| `unobservable` | Fewer than 500 usable cadences or a baseline shorter than two days. |
| Omitted | Reports a full exploratory measurement. A single-row TIC catalog JSON can also certify exploratory identity. |

Inspect odd/even depth significance, signed phase-0.5 eclipse significance, centroid displacement and its significance, and the deepest-epoch removal. The sigma estimates use per-cadence errors and can be inflated by time-correlated noise. Record unavailable diagnostics and evaluate blends or instrumental motion before interpreting a candidate.

The recovery curve gives the fraction recovered in two fixed-period trials per depth (600, 1,200 and 2,500 ppm). The checker injects two-hour boxes into the detrended data at 1.73 and 4.19 days with seeded random phases. It masks the measured primary when SNR ≥ 7. Recovery requires a sampled repeat, phase agreement, SNR ≥ 7 and depth within 50%. These six trials measure recovery at the injected periods after detrending.

## Publish the result

In the shard README, identify the sector and file, quote the measured metrics, and explain the strongest alternative interpretation. For a null, give the denominator and recovery at all three depths. For follow-up, give a predicted transit window with uncertainty, requested cadence and a falsifying observation. Commit the shard and open a frontier PR. After delivery, complete the lease with `westmarch task complete "$frontier" "$task_id" --token "$token" --epoch "$epoch" --node "$node" --text "$pr_url"`.

## Check a procedure change

```sh
WESTMARCH_SANDBOX_IMAGE=westmarch-science:ci python3 -I tools/check-entries.py --check-controls
python3 -I tools/check-entries.py --bundle
```

The bundle reads committed Git blobs at `HEAD`. For a checker revision, hash the lowercase SHA-256 hex digests of `tools/verify.py` and `spec/controls.json`, in that order, separated by one newline without a trailing newline. Set `benchmarkToolsSha` to the resulting SHA-256 hex digest and request code-owner review.
