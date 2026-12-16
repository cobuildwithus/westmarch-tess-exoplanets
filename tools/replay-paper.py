"""Reproduce public paper calculations inside an offline frontier container."""
import hashlib
import json
import pathlib
from runpy import run_path

manifest, = json.loads(pathlib.Path("/inputs/manifest.json").read_bytes())
review = json.loads(pathlib.Path(manifest["path"]).read_bytes())
entry = json.loads(pathlib.Path("entry.yaml").read_bytes())
if review["checkId"] != entry["meta"]["paperReview"] or not review["findings"]:
    raise SystemExit("Wrong review")
calculations, lookups = [], []
calculate = None
for i, step in enumerate(review["tools"], 1):
    call = step["call"]
    if call["tool"] == "lookup":
        lookups.append(step["outputSha384"])
        continue
    script = pathlib.Path(f"calculation-{i}.py").read_bytes()
    if call["tool"] != "calculate" or script != call["script"].encode("ascii"):
        raise SystemExit("Script differs from the signed review")
    if calculate is None:
        # Load the pinned interpreter once. The submitted scripts are only data.
        calculate = run_path("review_math.py")["calculate"]
    result = calculate(script)
    if hashlib.sha384(result).hexdigest() != step["outputSha384"]:
        raise SystemExit("Calculation differs from the signed result")
    calculations.append(json.loads(result))
report = dict(checkId=review["checkId"], textHash=review["textHash"], findings=len(review["findings"]),
              calculations=calculations, signedLookupDigests=lookups)
pathlib.Path("/out/result.json").write_text(json.dumps(report, sort_keys=True))
