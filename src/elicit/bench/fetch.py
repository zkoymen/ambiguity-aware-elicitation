"""Download the ReqClarifyBench release from Zenodo and unpack it under third_party/.

The archive is pinned by record id and MD5 so every run uses the same tasks,
persona prompts and evaluation scripts as the published benchmark.
"""

from __future__ import annotations

import hashlib
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

from ..config import REPO_ROOT

RECORD = "23031774"
ARCHIVE = "ReqClarifyBench-main.zip"
MD5 = "421b963803d9d9913d02468af9f0cf57"
URL = f"https://zenodo.org/api/records/{RECORD}/files/{ARCHIVE}/content"

THIRD_PARTY = REPO_ROOT / "third_party"
BENCH_ROOT = THIRD_PARTY / "ReqClarifyBench-main"


def _md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def bench_root() -> Path:
    if not (BENCH_ROOT / "conversation" / "run_dialogue_chat.py").is_file():
        raise RuntimeError("ReqClarifyBench is not installed. Run `python -m elicit fetch` first.")
    return BENCH_ROOT


def fetch(force: bool = False) -> Path:
    if BENCH_ROOT.is_dir() and not force:
        return bench_root()

    THIRD_PARTY.mkdir(exist_ok=True)
    archive = THIRD_PARTY / ARCHIVE
    if force or not archive.is_file() or _md5(archive) != MD5:
        print(f"Downloading {URL}", file=sys.stderr)
        with urllib.request.urlopen(URL, timeout=120) as response, archive.open("wb") as out:
            shutil.copyfileobj(response, out)

    checksum = _md5(archive)
    if checksum != MD5:
        archive.unlink(missing_ok=True)
        raise RuntimeError(f"Checksum mismatch for {ARCHIVE}: expected {MD5}, got {checksum}")

    if BENCH_ROOT.exists():
        shutil.rmtree(BENCH_ROOT)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(THIRD_PARTY)
    return bench_root()
