"""Replay certificates with the protected checker and controls."""
import argparse
import base64
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.request

DATA_URL = os.environ.get("WESTMARCH_DATA_URL", "https://data.westmarch.org").rstrip("/")
USER_AGENT = "Westmarch-Certificate-Replay/1.0"


def fetch_blob(root, sha):
    if not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError("Invalid input digest")
    local = root / "input-blobs" / sha
    if local.is_file():
        with local.open("rb") as stream:
            return stream.read(24 * 1024 * 1024 + 1)
    request = urllib.request.Request(
        DATA_URL + "/blobs/sha256/" + sha, headers={"User-Agent": USER_AGENT}
    )
    with urllib.request.urlopen(request, timeout=30) as stream:
        return stream.read(24 * 1024 * 1024 + 1)


def parse_entry(text):
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        try:
            import yaml
        except ImportError as exc:
            raise ValueError("Install PyYAML to read non-JSON YAML entries") from exc
        return yaml.safe_load(text)


def check_fields(obj, required, optional=""):
    required = set(required.split())
    if not isinstance(obj, dict):
        raise ValueError("Expected a JSON object")
    missing = sorted(required - obj.keys())
    extra = sorted(obj.keys() - required - set(optional.split()))
    if missing or extra:
        raise ValueError(f"Missing fields {missing}, unexpected fields {extra}")


def valid_label(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 1024


def check_labels(obj, required, optional=""):
    for key in required.split() + [k for k in optional.split() if obj.get(k) is not None]:
        if not valid_label(obj.get(key)):
            raise ValueError(f"Invalid text in {key}")


def validate_entry(entry, locks, directory):
    check_fields(entry, "id parent kind title shortLabel",
                 "claimedState scope targets links toolsSha artifactMeta")
    node = entry["id"]
    if not isinstance(node, str) or not re.fullmatch(r"n_[0-7][0-9a-hjkmnp-tv-z]{25}", node):
        raise ValueError("Invalid entry.id")
    if len(directory.parents) < 3 or directory.parts[-3:] != ("work", node[2:4], node):
        raise ValueError("Invalid shard directory")
    if entry["kind"] not in ("result", "question"):
        raise ValueError("Invalid entry.kind")
    if entry["kind"] == "question" and entry.get("claimedState") is not None:
        raise ValueError("Only results can set claimedState")
    if entry.get("claimedState") not in (None, "supported", "ruled_out", "unobservable"):
        raise ValueError("Invalid claimedState")
    check_labels(entry, "title shortLabel parent", "toolsSha")
    if entry["parent"] in ("westmarch", node):
        raise ValueError("Invalid work parent")
    targets = entry.get("targets", [])
    if not isinstance(targets, list) or len(targets) > 64 or not all(valid_label(item) for item in targets):
        raise ValueError("Invalid targets")
    scope = entry.get("scope")
    if scope is not None:
        check_fields(scope, "unit checked", "total populationId disjoint sensitivity sensitivityArtifactUri shardUri")
        check_labels(scope, "unit", "populationId sensitivity sensitivityArtifactUri shardUri")
        if scope["unit"].strip() in {"constructor", "hasOwnProperty", "isPrototypeOf", "propertyIsEnumerable",
                                    "toLocaleString", "toString", "valueOf", "__proto__", "__defineGetter__",
                                    "__defineSetter__", "__lookupGetter__", "__lookupSetter__"}:
            raise ValueError("Invalid scope.unit")
        if "disjoint" in scope and not isinstance(scope["disjoint"], bool):
            raise ValueError("Invalid scope.disjoint")
        if type(scope["checked"]) is not int or scope["checked"] < 0 or (scope.get("total") is not None and
                (type(scope["total"]) is not int or scope["checked"] > scope["total"])):
            raise ValueError("Invalid scope.checked or scope.total")
    links = entry.get("links", [])
    if not isinstance(links, list) or len(links) > 5:
        raise ValueError("Invalid link count")
    for link in links:
        check_fields(link, "to rel", "note")
        check_labels(link, "to")
        if link.get("note") is not None and (not isinstance(link["note"], str) or len(link["note"]) > 160):
            raise ValueError("Invalid insight note")
        if link["rel"] not in ("depends_on", "inspired_by", "bridges", "supports", "refutes", "supersedes"):
            raise ValueError("Invalid link relation")
    if entry.get("artifactMeta") is not None:
        meta = entry["artifactMeta"]
        check_fields(meta, "", "primaryMediaType paperUniversalId codePath plotUri handoff")
        check_labels(meta, "", "primaryMediaType paperUniversalId codePath plotUri")
        if meta.get("handoff") is not None:
            check_fields(meta["handoff"], "target cheapestTest killCondition status")
            check_labels(meta["handoff"], "target cheapestTest killCondition")
            if meta["handoff"]["status"] not in ("ready", "submitted", "world_tested"):
                raise ValueError("Invalid handoff status")
    if not isinstance(locks, list) or len(locks) > 128:
        raise ValueError("Invalid input lock count")
    for lock in locks:
        check_fields(lock, "archiveId canonicalId sha256", "sourceNodeId fetchReceiptId")
        check_labels(lock, "canonicalId", "sourceNodeId fetchReceiptId")
        if lock["archiveId"] not in ("pmc", "ctgov", "mast", "gaia", "cdli", "arxiv", "doi", "corpus", "r2", "git-tool"):
            raise ValueError("Invalid inputs.lock archiveId")
        if not isinstance(lock["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", lock["sha256"]):
            raise ValueError("Invalid inputs.lock sha256")
        if lock["archiveId"] == "corpus" and (len(lock["canonicalId"]) > 256 or not re.fullmatch(
                r"(?:PMC\d+|NCT\d{8}|DOI-[A-Za-z0-9._~-]+|[A-Za-z0-9._-]{2,128})", lock["canonicalId"])):
            raise ValueError("Invalid corpus ID")
        if not lock["canonicalId"] or any(
                part in lock["canonicalId"] for part in ("://", "..")):
            raise ValueError("Invalid inputs.lock canonicalId")


def validate_playbook(root):
    playbook = (root / "PLAYBOOK.md").read_text(encoding="utf-8")
    if len(playbook.splitlines()) > 200 or len(playbook.split()) > 2000:
        raise ValueError("PLAYBOOK.md exceeds the limit of 200 lines or 2000 words")


def read_work_entry(directory):
    entry = parse_entry((directory / "entry.yaml").read_text(encoding="utf-8"))
    locks = json.loads((directory / "inputs.lock").read_text(encoding="utf-8"))
    validate_entry(entry, locks, directory)
    root = directory.parents[2]
    frontier = json.loads((root / "frontier.json").read_text(encoding="utf-8"))["nodeId"]
    parent = entry["parent"]
    visited = {entry["id"]}
    while parent != frontier:
        if not isinstance(parent, str) or not re.fullmatch(r"n_[0-7][0-9a-hjkmnp-tv-z]{25}", parent) or parent in visited:
            raise ValueError("Invalid work parent")
        visited.add(parent)
        path = root / "work" / parent[2:4] / parent / "entry.yaml"
        if not path.is_file() or path.resolve() != path:
            raise ValueError("Missing work parent")
        ancestor = parse_entry(path.read_text(encoding="utf-8"))
        if ancestor.get("id") != parent:
            raise ValueError("Invalid parent ID")
        parent = ancestor.get("parent")
    if not (directory / "README.md").is_file():
        raise ValueError("Missing entry README.md")
    return entry, locks


def resolve_checker(root):
    py = root / "tools/verify.py"
    if py.is_file():
        return py.read_bytes(), True
    return (root / "tools/verify.mjs").read_bytes(), False


def checker_pin(checker, controls):
    hashes = [hashlib.sha256(data).hexdigest() for data in (checker, controls)]
    return hashlib.sha256("\n".join(hashes).encode("ascii")).hexdigest()


def prepare_job(directory, entry, locks, checker, controls):
    root = directory.parents[2]
    pin = checker_pin(checker, controls)
    if entry.get("toolsSha") != pin:
        raise ValueError(f"Protected checker or controls differ from the entry pin. Expected toolsSha: {pin}")
    inputs = []
    size = 0
    for lock in locks:
        sha = lock["sha256"]
        data = fetch_blob(root, sha)
        size += len(data)
        if size > 24 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("Input exceeds the byte limit or differs from its pin")
        inputs.append({"lock": lock, "bytesBase64": base64.b64encode(data).decode()})
    return {"entry": entry, "inputs": inputs, "toolsSha": pin, "mode": "certificate"}


def run_stage(program, payload, python=False):
    image = os.environ.get("WESTMARCH_SANDBOX_IMAGE")
    isolated = os.environ.get("WESTMARCH_ISOLATED_SANDBOX") == "1"
    if python and not (image or isolated):
        raise ValueError("Python requires a network-isolated sandbox")
    with tempfile.TemporaryDirectory() as temp:
        stage = pathlib.Path(temp).resolve() / ("stage.py" if python else "stage.mjs")
        stage.write_bytes(program)
        stage.chmod(0o444)
        script = "/" + stage.name if image else str(stage)
        command = (["python3", "-I", script] if python else [
            shutil.which("node") if not image else "node", "--permission",
            "--allow-fs-read=" + script, "--max-old-space-size=256", script])
        if image:
            command = ["docker", "run", "--rm", "-i", "--network=none", "--read-only", "--memory=1024m",
                       "--cpus=1", "--pids-limit=64", "--cap-drop=ALL", "--security-opt=no-new-privileges",
                       "--tmpfs", "/tmp:rw,nosuid,size=64m", "-v", f"{stage}:{script}:ro",
                       "-e", "WESTMARCH_ISOLATED_SANDBOX=1",
                       "-e", "HOME=/tmp", "-e", "XDG_CACHE_HOME=/tmp", "-e", "XDG_CONFIG_HOME=/tmp",
                       image, "timeout", "-k", "1", "120", *command]
        env = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_HOST") if k in os.environ and (image or k == "PATH")}
        env.update(TZ="UTC", PYTHONHASHSEED="0", OPENBLAS_NUM_THREADS="1")
        # Feed stdin from a file so a noisy child cannot block input and output on each other.
        with tempfile.TemporaryFile() as stdin:
            stdin.write(json.dumps(payload).encode())
            stdin.seek(0)
            with subprocess.Popen(
                command,
                cwd=temp, env=env,
                stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            ) as child:
                tail = bytearray()
                def capture_stderr():
                    for chunk in iter(lambda: child.stderr.read(4096), b""):
                        tail.extend(chunk)
                        del tail[:-2048]
                drain = threading.Thread(target=capture_stderr)
                drain.start()
                timer = threading.Timer(180 if image else 60, child.kill)
                timer.start()
                try:
                    output = child.stdout.read(65537)
                    if len(output) > 65536:
                        child.kill()
                    code = child.wait()
                    drain.join()
                    if code or len(output) > 65536:
                        raise ValueError(f"Verifier stage failed ({code}): {tail.decode(errors='replace')}")
                finally:
                    timer.cancel()
                    timer.join()
    try:
        return json.loads(output), tail.decode(errors="replace")
    except ValueError as error:
        raise ValueError(f"Invalid verifier output: {tail.decode(errors='replace')}") from error


def replay_entry(directory, job, checker, controls, checker_python=False):
    programs = [path for path in (directory / "run.mjs", directory / "run.py") if path.is_file()]
    if len(programs) > 1:
        raise ValueError("Choose one entry program")
    if programs and not (os.environ.get("WESTMARCH_SANDBOX_IMAGE") or os.environ.get("WESTMARCH_ISOLATED_SANDBOX") == "1"):
        raise ValueError("Contributor work requires a network-isolated sandbox")
    evidence = None
    if programs:
        program = programs[0].read_bytes()
        python = programs[0].suffix == ".py"
        job.update(workSource=program.decode("utf-8"), workLanguage="python" if python else "node")
        evidence = run_stage(program, job, python)[0]
    verdict, diagnostics = run_stage(checker, {**job, "controls": json.loads(controls), "evidence": evidence}, checker_python)
    if verdict.get("outcome") != "pass":
        raise ValueError(f"Protected checker failed: {verdict.get('summary', 'no summary')} {diagnostics}")
    return verdict


def git(root, *args):
    return subprocess.check_output(["git", *args], cwd=root)


def git_author(root, shard):
    email = git(root, "log", "-1", "--format=%ae", "HEAD", "--", shard).decode().strip().lower()
    return hashlib.sha256(email.encode()).hexdigest()


def committed_bundle(root):
    revision = git(root, "rev-parse", "HEAD^{commit}").decode().strip()
    blobs = {}
    for item in git(root, "ls-tree", "-rz", revision).split(b"\0"):
        if not item:
            continue
        info, name = item.split(b"\t", 1)
        mode, kind, oid = info.split()
        path = os.fsdecode(name)
        if mode in (b"100644", b"100755") and kind == b"blob":
            blobs[path] = oid
        elif path == "work" or path.startswith("work/"):
            raise ValueError("Work entries must be regular Git blobs")

    def read(path):
        if path not in blobs:
            raise ValueError("Missing committed file: " + path)
        return git(root, "cat-file", "blob", blobs[path]).decode()

    frontier = json.loads(read("frontier.json"))
    entries = [{"id": frontier["nodeId"], "parent": "westmarch", "kind": "question",
                "frontierSlug": frontier["slug"], "gitSha": revision, "title": frontier["title"],
                "shortLabel": frontier.pop("shortLabel"), "readmeMd": read("GOAL.md")}]
    for path in blobs:
        if path.startswith("work/") and path.endswith("/entry.yaml"):
            directory = pathlib.Path(path).parent
            entry = parse_entry(read(path))
            locks = json.loads(read(str(directory / "inputs.lock")))
            validate_entry(entry, locks, root / directory)
            if directory != pathlib.Path("work", entry["id"][2:4], entry["id"]):
                raise ValueError("Incorrect work shard")
            entries.append({**entry, "inputLocks": locks, "frontierSlug": frontier["slug"],
                            "readmeMd": read(str(directory / "README.md")), "gitAuthor": git_author(root, str(directory)),
                            "gitSha": git(root, "rev-parse", revision + ":" + str(directory)).decode().strip()})
    return {"frontier": frontier, "entries": entries}


def check_entry(directory, jobs_dir=None):
    directory = pathlib.Path(directory).resolve()
    entry, locks = read_work_entry(directory)
    if entry["kind"] == "question":
        return {"check": "schema", "outcome": "pass"}
    trusted = pathlib.Path(__file__).resolve().parents[1]
    checker, checker_python = resolve_checker(trusted)
    controls = (trusted / "spec/controls.json").read_bytes()
    job = prepare_job(directory, entry, locks, checker, controls)
    result = replay_entry(directory, job, checker, controls, checker_python)
    if jobs_dir:
        jobs_dir.mkdir(exist_ok=True)
        root = directory.parents[2]
        shard = str(directory.relative_to(root))
        if git(root, "status", "--porcelain", "--untracked-files=all", "--", shard):
            raise ValueError("Dirty entry shard")
        report = {"job": job, "verdict": result, "gitAuthor": git_author(root, shard),
                  "gitSha": git(root, "rev-parse", "HEAD:" + shard).decode().strip()}
        (jobs_dir / (entry["id"] + ".json")).write_text(json.dumps(report))
    return result


def build_control_input(root, spec):
    if "blobSha256" in spec:
        sha = spec["blobSha256"]
        data = fetch_blob(root, sha)
        if len(data) > 24 * 1024 * 1024 or hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("Control blob exceeds limit or mismatches digest")
        digest = sha
    elif "bytesBase64" in spec:
        data = base64.b64decode(spec["bytesBase64"])
        digest = hashlib.sha256(data).hexdigest()
    else:
        data = json.dumps(spec["response"]).encode()
        digest = hashlib.sha256(data).hexdigest()
    lock = {
        "archiveId": spec.get("archiveId", "r2"),
        "canonicalId": spec.get("canonicalId", digest),
        "sha256": digest,
    }
    if spec.get("sourceNodeId") is not None:
        lock["sourceNodeId"] = spec["sourceNodeId"]
    return {"lock": lock, "bytesBase64": base64.b64encode(data).decode()}, len(data)


def check_controls(root, controls):
    checker, checker_python = resolve_checker(root)
    cases = json.loads(controls)
    if not isinstance(cases, list) or not cases or not all(type(c.get("expected")) is bool for c in cases):
        raise ValueError("Expected non-empty labeled checker controls")
    for case in cases:
        raw_inputs = case["inputs"] if "inputs" in case else [case]
        if not isinstance(raw_inputs, list) or not raw_inputs or len(raw_inputs) > 128:
            raise ValueError("Invalid control inputs")
        inputs = []
        total_bytes = 0
        for spec in raw_inputs:
            item, size = build_control_input(root, spec)
            total_bytes += size
            if total_bytes > 24 * 1024 * 1024:
                raise ValueError("Control inputs exceed 24 MiB limit")
            inputs.append(item)
        targets = case["targets"] if "targets" in case else [case["target"]]
        if not isinstance(targets, list) or not targets or len(targets) > 64:
            raise ValueError("Invalid control targets")
        entry_stub = {"kind": "result", "targets": targets}
        if case.get("claimedState") is not None:
            entry_stub["claimedState"] = case["claimedState"]
        job = {"entry": entry_stub, "mode": "certificate",
               "toolsSha": checker_pin(checker, controls), "controls": cases, "evidence": case.get("evidence"),
               "inputs": inputs}
        verdict, _ = run_stage(checker, job, checker_python)
        if verdict.get("outcome") != ("pass" if case["expected"] else "fail"):
            raise ValueError(f"Procedure failed a labeled control: {case.get('name', targets[0])} -> {verdict}")


def changed_entries(base_ref):
    paths = subprocess.check_output([
        "git", "diff", "--merge-base", "--name-only", "--no-renames", "-z", base_ref, "--", "work/",
    ])
    directories = set()
    for name in os.fsdecode(paths).split("\0"):
        parts = pathlib.Path(name).parts
        if len(parts) >= 4:
            directory = pathlib.Path(*parts[:3])
            if directory.is_dir():
                directories.add(directory)
    return sorted(directories)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("directory", nargs="?", type=pathlib.Path)
    mode.add_argument("--changed-only", action="store_true")
    mode.add_argument("--bundle", action="store_true")
    parser.add_argument("--check-controls", action="store_true")
    parser.add_argument("--jobs-dir", type=pathlib.Path)
    parser.add_argument("--base-ref", default="origin/HEAD")
    args = parser.parse_args()

    root = args.directory.resolve().parents[2] if args.directory else pathlib.Path.cwd()
    if args.bundle:
        print(json.dumps(committed_bundle(root)))
        return
    validate_playbook(root)
    procedure_changed = args.changed_only and subprocess.run([
        "git", "diff", "--quiet", "--merge-base", args.base_ref, "--", "tools/", "spec/"]).returncode
    if args.check_controls or procedure_changed:
        candidate = (root / "spec/controls.json").read_bytes()
        check_controls(root, candidate)
        frozen = (pathlib.Path(__file__).resolve().parents[1] / "spec/controls.json").read_bytes()
        if frozen != candidate:
            check_controls(root, frozen)
        if args.check_controls and not (args.directory or args.changed_only):
            return
    if args.directory:
        print(json.dumps(check_entry(args.directory, args.jobs_dir)))
        return
    if args.changed_only:
        directories = changed_entries(args.base_ref)
    else:
        directories = sorted(path.parent for path in pathlib.Path("work").glob("*/*/entry.yaml"))
        if not directories:
            print("No entries in work/ yet.")
            return
    for directory in directories:
        check_entry(directory, args.jobs_dir)
        print("Checked", directory.name)


if __name__ == "__main__":
    main()
