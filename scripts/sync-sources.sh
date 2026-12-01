#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

python3 -B -S - "$@" <<'PY'
import argparse
import concurrent.futures
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path.cwd()
sys.path.insert(0, str(root / "scripts"))
from build_index import atomic_write_text, private_file_lock

parser = argparse.ArgumentParser()
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--new-only", action="store_true")
mode.add_argument("--update-lock", action="store_true")
parser.add_argument("--jobs", type=int, default=12)
parser.add_argument("--rebuild", action="store_true")
parser.add_argument("--only", action="append", default=[], metavar="REPO_ID", help="Sync just these repository ids")
args = parser.parse_args()

manifest_path = root / "sources-manifest.json"


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(result.stderr.strip().splitlines()[0] if result.stderr.strip() else "git failed")
    return result.stdout.strip()


def select_revision(dest: Path, revision: str) -> None:
    try:
        git(dest, "cat-file", "-e", f"{revision}^{{commit}}")
    except RuntimeError:
        git(dest, "fetch", "-q", "--depth", "1", "origin", revision)
    git(dest, "checkout", "-q", "--detach", revision)
    if git(dest, "rev-parse", "HEAD") != revision:
        raise RuntimeError("checkout does not match locked revision")


def sync_one(repo: dict):
    repo_id = repo["id"]
    relative = Path(repo["local_path"])
    dest = root / relative
    revision = repo.get("revision")
    try:
        if relative.is_absolute() or ".." in relative.parts or not dest.resolve().is_relative_to(root / "sources"):
            raise ValueError("checkout path must be under sources/")
        if revision is not None and not re.fullmatch(r"[a-f0-9]{40}", revision):
            raise ValueError("invalid locked revision")

        if (dest / ".git").exists():
            current = git(dest, "rev-parse", "HEAD")
            if git(dest, "status", "--porcelain", "--untracked-files=normal"):
                raise RuntimeError("checkout has local changes")
            if args.new_only:
                if revision and revision != current:
                    raise RuntimeError("checkout differs from the lock, run playbook-relay sync")
                return repo_id, "skip", current
            if revision == current and not args.update_lock:
                return repo_id, "verified", current
            if args.update_lock:
                git(dest, "fetch", "-q", "--depth", "1", "origin", "HEAD")
                target = git(dest, "rev-parse", "FETCH_HEAD")
                select_revision(dest, target)
            elif revision:
                select_revision(dest, revision)
            else:
                git(dest, "pull", "--ff-only", "-q")
            return repo_id, "updated", git(dest, "rev-parse", "HEAD")

        if dest.exists() or dest.is_symlink():
            raise RuntimeError("checkout path already exists and is not a Git repository")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".hub-clone-", dir=dest.parent) as stage:
            staged = Path(stage) / "repo"
            sparse = repo.get("sparse")
            clone_options = ["--filter=blob:none", "--sparse"] if sparse else ["--single-branch"]
            git(Path(stage), "clone", "-q", "--depth", "1", *clone_options, "--", repo["url"], "repo")
            if sparse:
                git(staged, "sparse-checkout", "set", "--no-cone", *sparse)
            if revision and not args.update_lock:
                select_revision(staged, revision)
            selected = git(staged, "rev-parse", "HEAD")
            staged.rename(dest)
        return repo_id, "cloned", selected
    except (ValueError, OSError, RuntimeError) as exc:
        return repo_id, "failed", str(exc)


with private_file_lock(root / ".hub-sync.lock"):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    repos = manifest["repositories"]
    if args.only:
        unknown = sorted(set(args.only) - {r["id"] for r in repos})
        if unknown:
            sys.exit(f"Unknown repository id(s): {', '.join(unknown)}")
        repos = [r for r in repos if r["id"] in args.only]
    jobs = max(1, args.jobs)
    print(f"Checking {len(repos)} repositories with {jobs} workers...", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        results = list(pool.map(sync_one, repos))
    for repo_id, status, detail in results:
        if status == "failed":
            print(f"  failed {repo_id}: {detail}", file=sys.stderr)
        elif status not in {"verified", "skip"}:
            print(f"  {status} {repo_id} at {detail[:12]}")
    failures = sum(status == "failed" for _, status, _ in results)
    if failures:
        sys.exit(f"Sync failed for {failures}/{len(repos)} repositories. Catalog and revision lock were not rebuilt.")
    if args.update_lock:
        for repo, (_, _, commit) in zip(repos, results):
            repo["revision"] = commit
        atomic_write_text(manifest_path, json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    if args.rebuild:
        subprocess.run(
            [sys.executable, "-B", "-S", str(root / "scripts/build_catalog.py")],
            stdout=subprocess.DEVNULL, check=True,
        )
    print(f"Sync complete. {len(repos)} repositories checked.")
PY
