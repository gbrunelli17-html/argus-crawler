"""Private run history. Keep exact file hashes as well as a timestamp-free result for comparisons."""
import hashlib
import json
import shutil
import subprocess
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def digest(value):
    """A stable fingerprint of JSON data, independent of dictionary key order."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def name(path):
    return str(path.relative_to(DATA.parent)) if path.is_relative_to(DATA.parent) else path.name


def file_hash(path):
    try:
        with path.open("rb") as src:
            sha = hashlib.sha256()
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                sha.update(chunk)
            return sha.hexdigest()
    except OSError:
        return None


def read(path, inputs):
    """Hash the very bytes we use. The crawler may replace a cache during a long study."""
    raw = path.read_bytes()
    inputs[name(path)] = hashlib.sha256(raw).hexdigest()
    return raw.decode("utf-8")


def load(path, inputs, strict=False):
    """Like load_cache for optional caches. Never silently reset saved state on a bad read."""
    try:
        return json.loads(read(path, inputs)) if path.exists() else {}
    except (OSError, ValueError) as e:
        if strict:
            raise
        print(f"  couldn't read {path.name}: {e}")
        return {}


def git_info():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT, stderr=subprocess.DEVNULL,
                                       timeout=5, text=True).strip()
    try:
        return git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None, None


def _records():
    try:
        with (DATA / "runs.jsonl").open("rb") as src:
            for line in src:
                try:
                    row = json.loads(line)
                    # Both fields become archive path components. Ignore damaged records.
                    if not row["kind"].replace("-", "").isalnum():
                        continue
                    datetime.fromisoformat(row["time"])
                except (AttributeError, KeyError, TypeError, ValueError):
                    continue   # leave a damaged line alone
                if isinstance(row.get("outputs"), dict):
                    yield row
    except FileNotFoundError:
        pass
    except OSError as e:
        print(f"Couldn't read run history: {e}")


def previous(kind):
    last = None
    for row in _records():
        if row.get("kind") == kind:
            last = row
    return last


def preserve(kind, *paths):
    """Before replacing files, save the originals under the run that wrote them."""
    try:
        # Both study modes write the same file. Its last writer can be the other kind.
        writers = {}
        for row in _records():
            for key in row["outputs"]:
                writers[key] = row
        for path in paths:
            if not path.exists():
                continue
            key = name(path)
            last = writers.get(key)
            fingerprint = file_hash(path)
            if last and fingerprint and last["outputs"][key] == fingerprint:
                owner, stamp = last["kind"], last["time"]
            else:   # saved before run records existed, or changed outside a run
                owner, stamp = kind, datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
            folder = DATA / "runs" / owner
            folder.mkdir(parents=True, exist_ok=True)
            suffix = ".json" if path.suffix == ".json" else "." + path.name
            target = folder / (stamp + suffix)
            # An interrupted save can leave an archive behind. Never overwrite it.
            if target.exists() and fingerprint and file_hash(target) == fingerprint:
                continue
            with path.open("rb") as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        return True
    except (OSError, KeyError, TypeError, ValueError) as e:
        print(f"Couldn't archive {kind}, keeping the previous files: {e}")
        return False


def record(kind, inputs, rules, outputs, note=None, *, result=None, prior=None):
    """Append once. Inputs are paths or hashes captured at read time, outputs are paths.
    prior records files read back for bookkeeping, separate from the inputs to the calculation.
    result can include recomputed rows that the append-only paper logs can't replace.
    """
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        if not isinstance(inputs, dict):
            inputs = {name(p): file_hash(p) for p in inputs}
        outputs = {name(p): file_hash(p) for p in outputs}
        # Paper's JSON summary has a run time, but every byte of its two logs counts.
        logs = {key: sha for key, sha in outputs.items() if key.endswith(".jsonl")}
        compared = outputs if result is None else [result, logs]
        commit, dirty = git_info()
        row = {"kind": kind, "time": datetime.now(timezone.utc).isoformat(), "commit": commit, "dirty": dirty,
               "inputs": inputs, "rules": digest(rules), "conventions": note, "outputs": outputs,
               "result": digest(compared), "changed": False}
        if prior:
            row["prior_outputs"] = prior
        old = previous(kind)
        if (old and old.get("inputs") == inputs and old.get("rules") == row["rules"]
                and old.get("result") != row["result"]):
            row.update(changed=True, successor_of=old["time"])
        with (DATA / "runs.jsonl").open("a+b") as out:
            # After a crash, start on a fresh line without rewriting the broken one.
            prefix = b""
            if out.tell():
                out.seek(-1, 2)
                if out.read(1) != b"\n":
                    prefix = b"\n"
            out.write(prefix + json.dumps(row).encode() + b"\n")
        if row["changed"]:
            label = f"{kind} (simulated)" if kind.startswith("paper-") else kind
            print(f"{label} results changed since {old['time']} with the same inputs and rules.")
        return row
    except (OSError, TypeError, ValueError) as e:
        print(f"Couldn't record {kind}: {e}")
