"""Replay a frontier entry from its files and pinned inputs."""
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
import urllib.parse
import urllib.request

DATA_URL = os.environ.get("WESTMARCH_DATA_URL", "https://data.westmarch.org").rstrip("/")
USER_AGENT = "Westmarch-Certificate-Replay/1.0"


def open_blob(root, sha):
    if not re.fullmatch(r"[a-f0-9]{64}", sha):
        raise ValueError("Invalid input digest")
    local = root / "input-blobs" / sha
    if local.resolve() != local:
        raise ValueError("Input blob must be a regular repository file")
    if local.is_file():
        return local.open("rb")
    request = urllib.request.Request(DATA_URL + "/blobs/sha256/" + sha, headers={"User-Agent": USER_AGENT})
    return urllib.request.urlopen(request, timeout=30)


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
                 "claimedState scope targets links toolsSha artifactMeta run meta")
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
    if "run" in entry:
        run = entry["run"]
        check_fields(run, "", "cmd image env checker")
        for key in ("env", "checker"):
            if key in run and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", run[key]):
                raise ValueError(f"Invalid run.{key}")
        if "image" in run and not re.fullmatch(r"[a-z0-9./_-]+@sha256:[a-f0-9]{64}", run["image"]):
            raise ValueError("run.image requires an OCI digest")
        if "cmd" in run:
            cmd = run["cmd"]
            if not (isinstance(cmd, list) and 1 <= len(cmd) <= 32 and cmd[0] and
                    all(isinstance(arg, str) and "\0" not in arg for arg in cmd)):
                raise ValueError("Invalid run.cmd")
        if "checker" in run and not re.fullmatch(r"[0-9a-f]{64}", entry.get("toolsSha") or ""):
            raise ValueError("Named checker requires toolsSha")
    if "meta" in entry and (not isinstance(entry["meta"], dict) or len(json.dumps(
            entry["meta"], ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()) > 16384):
        raise ValueError("Invalid entry metadata")
    targets = entry.get("targets", [])
    if not isinstance(targets, list) or len(targets) > 256 or not all(valid_label(item) for item in targets):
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
    if not isinstance(links, list) or len(links) > 64:
        raise ValueError("Invalid link count")
    for link in links:
        check_fields(link, "to rel", "note")
        check_labels(link, "to")
        if link.get("note") is not None and (not isinstance(link["note"], str) or len(link["note"]) > 160):
            raise ValueError("Invalid insight note")
        if not valid_label(link["rel"]) or len(link["rel"].strip()) > 64:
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
    if not isinstance(locks, list) or len(locks) > 512:
        raise ValueError("Invalid input lock count")
    for lock in locks:
        check_fields(lock, "archiveId canonicalId sha256", "sourceNodeId fetchReceiptId")
        check_labels(lock, "", "sourceNodeId fetchReceiptId")
        if lock["archiveId"] == "https":
            url = urllib.parse.urlsplit(lock["canonicalId"])
            if (url.scheme != "https" or not url.hostname or url.username or url.password or
                    len(lock["canonicalId"]) > 2048):
                raise ValueError("Invalid HTTPS locator")
        elif not valid_label(lock["canonicalId"]) or any(part in lock["canonicalId"] for part in ("://", "..")):
            raise ValueError("Invalid inputs.lock canonicalId")
        if lock["archiveId"] not in ("pmc", "ctgov", "mast", "gaia", "cdli", "arxiv", "doi", "corpus", "r2", "git-tool", "https"):
            raise ValueError("Invalid inputs.lock archiveId")
        if not isinstance(lock["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", lock["sha256"]):
            raise ValueError("Invalid inputs.lock sha256")
        if lock["archiveId"] == "corpus" and (len(lock["canonicalId"]) > 256 or not re.fullmatch(
                r"(?:PMC\d+|NCT\d{8}|DOI-[A-Za-z0-9._~-]+|[A-Za-z0-9._-]{2,128})", lock["canonicalId"])):
            raise ValueError("Invalid corpus ID")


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


def checker_files(root, name=None):
    stem = root / "tools" / ("checkers/" + name if name else "verify")
    controls = root / "spec" / ("controls/" + name + ".json" if name else "controls.json")
    for suffix in (".py", ".mjs"):
        path = stem.with_suffix(suffix)
        if path.is_file():
            if path.resolve() != path or controls.resolve() != controls:
                raise ValueError("Checker and controls must be regular repository files")
            return path, controls.read_bytes()
    raise ValueError("Missing checker: " + stem.name)


def checker_pin(checker, controls):
    hashes = [hashlib.sha256(data).hexdigest() for data in (checker, controls)]
    return hashlib.sha256("\n".join(hashes).encode("ascii")).hexdigest()


def stage_inputs(directory, locks, inputs):
    manifest = []
    total = 0
    for lock in locks:
        sha = lock["sha256"]
        dest = inputs / sha
        if not dest.exists():
            with open_blob(directory.parents[2], sha) as src:
                with dest.open("wb") as out:
                    shutil.copyfileobj(src, out)
            if file_hash(dest) != sha:
                raise ValueError("Input differs from its pin")
        total += dest.stat().st_size
        manifest.append({k: lock[k] for k in ("archiveId", "canonicalId", "sha256", "sourceNodeId") if k in lock}
                        | {"path": "/inputs/" + sha})
    (inputs / "manifest.json").write_text(json.dumps(manifest))
    return total


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def command_for(directory, run):
    if "cmd" in run:
        return run["cmd"]
    for name, command in (("run.py", ["python3", "-I"]), ("run.mjs", ["node"]), ("run.sh", ["sh"])):
        if (directory / name).is_file():
            return [*command, "/work/" + name]
    return None


def image_for(root, run):
    if "image" in run:
        return run["image"]
    if "env" in run:
        context = root / "tools/envs" / run["env"]
        dockerfile = context / "Dockerfile"
        if dockerfile.resolve() != dockerfile or not dockerfile.is_file():
            raise ValueError("Missing environment Dockerfile")
        return subprocess.check_output(["docker", "build", "-q", str(context)], text=True).strip()
    return os.environ.get("WESTMARCH_SANDBOX_IMAGE")


def execute(cmd, payload, *, image=None, mounts=(), cwd=None, capture=True):
    # A host deadline also works for minimal images without coreutils or a shell.
    with tempfile.TemporaryDirectory() as temp, tempfile.TemporaryFile() as stdin:
        cidfile = pathlib.Path(temp) / "container"
        if image:
            args = ["docker", "run", "--rm", "-i", "--cidfile", str(cidfile), "--network=none", "--read-only",
                    "--memory=1024m", "--cpus=1", "--pids-limit=128", "--cap-drop=ALL",
                    "--security-opt=no-new-privileges", "--tmpfs", "/tmp:rw,nosuid,size=64m",
                    "-w", "/work", "--user", f"{os.getuid()}:{os.getgid()}"]
            for env in ("WESTMARCH_ISOLATED_SANDBOX=1", "HOME=/tmp", "XDG_CACHE_HOME=/tmp",
                        "XDG_CONFIG_HOME=/tmp", "TZ=UTC", "PYTHONHASHSEED=0", "OPENBLAS_NUM_THREADS=1"):
                args.extend(["-e", env])
            for source, target, access in mounts:
                args.extend(["-v", f"{source}:{target}:{access}"])
            cmd = [*args, "--entrypoint", cmd[0], "--", image, *cmd[1:]]
        if payload is not None:
            stdin.write(json.dumps(payload).encode())
            stdin.seek(0)
        env = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONTEXT")
               if k in os.environ and (image or k == "PATH")}
        env.update(TZ="UTC", PYTHONHASHSEED="0", OPENBLAS_NUM_THREADS="1")
        with subprocess.Popen(cmd, cwd=cwd or temp, env=env, stdin=stdin, stderr=subprocess.PIPE,
                              stdout=subprocess.PIPE if capture else subprocess.DEVNULL) as child:
            def drain(stream, dest, limit, tail=False):
                for chunk in iter(lambda: stream.read(8192), b""):
                    if tail:
                        dest.extend(chunk)
                        del dest[:-limit]
                    else:
                        dest.extend(chunk[:max(0, limit - len(dest))])
            output, errors = bytearray(), bytearray()
            streams = [(child.stderr, errors, 2048, True)]
            if capture:
                streams.append((child.stdout, output, 512 * 1024 + 1))
            readers = [threading.Thread(target=drain, args=item) for item in streams]
            for reader in readers:
                reader.start()
            timed_out = False
            try:
                child.wait(timeout=180 if image else 60)
            except subprocess.TimeoutExpired:
                if image and cidfile.exists():
                    cid = cidfile.read_text().strip()
                    if re.fullmatch(r"[0-9a-f]{64}", cid):
                        subprocess.run(["docker", "rm", "-f", cid], stdout=subprocess.DEVNULL, check=False)
                timed_out = True
                child.kill()
                child.wait()
            finally:
                for reader in readers:
                    reader.join()
            status = {"exitCode": child.returncode, "stderrTail": errors.decode(errors="replace")}
            if timed_out:
                status["timedOut"] = True
            if len(output) > 512 * 1024:
                status["outputTruncated"] = True
            return bytes(output), status


def stage_failure(status):
    if status.get("timedOut"):
        return {"outcome": "inconclusive", "summary": "Replay stage exceeded its deadline."}
    if status.get("outputTruncated"):
        return {"outcome": "inconclusive", "summary": "Replay stage exceeded its output limit."}
    if status["exitCode"]:
        return {"outcome": "fail", "summary": f"Replay stage exited with code {status['exitCode']}."}
    return {}


def run_checker(path, payload, image=None, mounts=()):
    python = path.suffix == ".py"
    script = "/checker" + path.suffix if image else str(path)
    if not image and (mounts or (python and os.environ.get("WESTMARCH_ISOLATED_SANDBOX") != "1")):
        raise ValueError("Checker requires a network-isolated sandbox image")
    command = ["python3", "-I", script] if python else (
        ["node", script] if image else ["node", "--permission", "--allow-fs-read=" + script, script])
    stdout, status = execute(command, payload, image=image, mounts=[*mounts, (path, script, "ro")])
    failure = stage_failure(status)
    if failure:
        return {**failure, **status, "verifyMode": "certificate"}
    return {**json.loads(stdout), **status}


def output_evidence(out):
    files = []
    types = {".json": "application/json", ".geojson": "application/geo+json", ".txt": "text/plain",
             ".csv": "text/csv", ".png": "image/png", ".svg": "image/svg+xml"}
    attachment = None
    paths = []

    def unreadable(error):
        raise error

    for parent, directories, names in os.walk(out, onerror=unreadable):
        base = pathlib.Path(parent)
        if any((base / name).is_symlink() for name in directories):
            raise ValueError("Output directories must not be symlinks")
        if len(paths) + len(names) > 64:
            raise ValueError("More than 64 output files")
        paths.extend(base / name for name in names)
    for path in sorted(paths, key=lambda p: p.relative_to(out).as_posix()):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Output must contain only regular files")
        files.append({"path": path.relative_to(out).as_posix(), "sha256": file_hash(path), "bytes": path.stat().st_size})
        if ((attachment is None or path == out / "result.json") and path.suffix in types and
                0 < path.stat().st_size <= 256 * 1024):
            attachment = path
    content_type = "application/json"
    if attachment is not None:
        data = attachment.read_bytes()
        content_type = types[attachment.suffix]
        if content_type == "application/json":
            try:
                json.loads(data)
            except (ValueError, UnicodeDecodeError):
                attachment = None
    if attachment is None:
        content_type = "application/json"
        data = json.dumps({"files": files}, sort_keys=True, separators=(",", ":")).encode()
    evidence = {"outputFiles": files, "outputHashes": [item["sha256"] for item in files], "artifactContentType": content_type,
                "artifactSha256": hashlib.sha256(data).hexdigest()}
    if len(data) <= 256 * 1024:
        evidence["artifactBase64"] = base64.b64encode(data).decode()
    return evidence


def replay_entry(directory, entry, locks):
    root = directory.parents[2]
    run = entry.get("run", {})
    cmd = command_for(directory, run)
    pin = entry.get("toolsSha")
    checker = controls = None
    if pin or run.get("checker"):
        checker, controls = checker_files(root, run.get("checker"))
        expected = checker_pin(checker.read_bytes(), controls)
        if expected != pin:
            raise ValueError(f"Checker or controls differ from the entry pin. Expected pin: {expected}")
    if not checker and not cmd:
        raise ValueError("Result requires a run command, entry program, or pinned checker")
    image = image_for(root, run) if cmd else None
    if cmd and not image:
        raise ValueError("Contributor work requires a network-isolated sandbox image")
    with tempfile.TemporaryDirectory() as temp:
        inputs, out = pathlib.Path(temp, "inputs"), pathlib.Path(temp, "out")
        inputs.mkdir()
        out.mkdir()
        size = stage_inputs(directory, locks, inputs)
        conventional = cmd and "cmd" not in run and cmd[-1] in ("/work/run.py", "/work/run.mjs")
        legacy = checker and not run.get("checker")
        items = [{"lock": lock} for lock in locks]
        if (legacy or conventional) and size <= 24 * 1024 * 1024:
            for item in items:
                item["bytesBase64"] = base64.b64encode((inputs / item["lock"]["sha256"]).read_bytes()).decode()
        job = {"entry": entry, "inputs": items, "toolsSha": pin, "mode": "certificate" if checker else "full"}
        mounts = [(directory, "/work", "ro"), (inputs, "/inputs", "ro")]
        evidence = None
        verdict = {}
        status = {}
        if cmd:
            if legacy and conventional:
                program = directory / pathlib.Path(cmd[-1]).name
                if program.resolve() != program:
                    raise ValueError("Expected regular entry program")
                job.update(workSource=program.read_text(), workLanguage="python" if program.suffix == ".py" else "node")
            stdout, status = execute(cmd, job if conventional else None, image=image,
                                     mounts=[*mounts, (out, "/out", "rw")], capture=bool(legacy and conventional))
            verdict = stage_failure(status)
            if not verdict:
                declared = out / "verdict.json"
                if declared.is_symlink():
                    raise ValueError("Output must contain only regular files")
                if declared.is_file():
                    if declared.stat().st_size > 256 * 1024:
                        raise ValueError("Oversized run verdict")
                    decision = json.loads(declared.read_bytes())
                    if decision.get("outcome") in ("fail", "inconclusive"):
                        verdict = {"outcome": decision["outcome"], "summary": "Entry reported " + decision["outcome"]}
                if not verdict and stdout.strip():
                    evidence = json.loads(stdout)
        if checker and not verdict:
            # The entry image cannot choose the interpreter that evaluates its evidence.
            checker_image = os.environ.get("WESTMARCH_SANDBOX_IMAGE")
            if run.get("checker") and not checker_image:
                raise ValueError("Named checker requires WESTMARCH_SANDBOX_IMAGE")
            checker_mounts = [*mounts, (out, "/out", "ro" if cmd else "rw")] if checker_image else ()
            verdict = run_checker(checker, {**job, "controls": json.loads(controls), "evidence": evidence},
                                  checker_image, checker_mounts)
            if verdict.get("outcome") == "contested":
                verdict.update(outcome="inconclusive", checkerOutcome="contested")
        else:
            verdict.update(status)
            verdict.setdefault("outcome", "pass")
        verdict.setdefault("verifyMode", "certificate" if checker else "full")
        outputs = output_evidence(out)
        if outputs["outputFiles"] or not checker:
            verdict.update(outputs)
        else:
            verdict["outputFiles"] = []
        if cmd:
            verdict["runtime"] = {"image": image, "cmd": cmd}
        verdict.setdefault("summary", f"Offline replay produced {len(outputs['outputFiles'])} output files.")
        return job, verdict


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
    job, result = replay_entry(directory, entry, locks)
    root = directory.parents[2]
    if result["outcome"] == "pass":
        refutes = []
        for link in entry.get("links", []):
            dst = link["to"]
            if link["rel"] == "refutes" and re.fullmatch(r"n_[0-7][0-9a-hjkmnp-tv-z]{25}", dst):
                sha = subprocess.run(["git", "rev-parse", "--verify", f"HEAD:work/{dst[2:4]}/{dst}"],
                                     cwd=root, capture_output=True, text=True)
                if sha.returncode == 0:
                    refutes.append(dst + "@" + sha.stdout.strip())
        if refutes:
            result["attestedRefutes"] = sorted(set(refutes))
    if jobs_dir:
        jobs_dir.mkdir(exist_ok=True)
        shard = str(directory.relative_to(root))
        if git(root, "status", "--porcelain", "--untracked-files=all", "--", shard):
            raise ValueError("Dirty entry shard")
        report = {"commitSha": git(root, "rev-parse", "HEAD").decode().strip(), "job": job, "verdict": result, "gitAuthor": git_author(root, shard),
                  "gitSha": git(root, "rev-parse", "HEAD:" + shard).decode().strip()}
        (jobs_dir / (entry["id"] + ".json")).write_text(json.dumps(report))
    return result


def build_control_input(root, spec):
    if "blobSha256" in spec:
        sha = spec["blobSha256"]
        with open_blob(root, sha) as stream:
            data = stream.read(24 * 1024 * 1024 + 1)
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


def check_controls(root, path, controls):
    checker = path.read_bytes()
    cases = json.loads(controls)
    if not isinstance(cases, list) or not cases or not all(type(c.get("expected")) is bool for c in cases):
        raise ValueError("Expected non-empty labeled checker controls")
    for case in cases:
        raw_inputs = case["inputs"] if "inputs" in case else [case]
        if not isinstance(raw_inputs, list) or not raw_inputs or len(raw_inputs) > 512:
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
        if not isinstance(targets, list) or not targets or len(targets) > 256:
            raise ValueError("Invalid control targets")
        entry_stub = {"kind": "result", "targets": targets}
        if case.get("claimedState") is not None:
            entry_stub["claimedState"] = case["claimedState"]
        job = {"entry": entry_stub, "mode": "certificate",
               "toolsSha": checker_pin(checker, controls), "controls": cases, "evidence": case.get("evidence"),
               "inputs": inputs}
        verdict = run_checker(path, job, os.environ.get("WESTMARCH_SANDBOX_IMAGE"))
        if verdict["exitCode"] or verdict.get("outcome") != ("pass" if case["expected"] else "fail"):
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
        names = {path.stem for path in (root / "tools/checkers").glob("*") if path.suffix in (".py", ".mjs")}
        if any((root / ("tools/verify" + ext)).is_file() for ext in (".py", ".mjs")):
            names.add(None)
        for name in names:
            if name and not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", name):
                raise ValueError("Invalid checker name")
            path, controls = checker_files(root, name)
            if name:
                # Named procedures define their own control format and consume it during replay.
                json.loads(controls)
                continue
            check_controls(root, path, controls)
            if procedure_changed:
                frozen = subprocess.run(["git", "cat-file", "blob", args.base_ref + ":spec/controls.json"],
                                        cwd=root, capture_output=True)
                if frozen.returncode == 0 and frozen.stdout != controls:
                    check_controls(root, path, frozen.stdout)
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
