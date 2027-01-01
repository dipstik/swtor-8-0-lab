"""Build the Windows one-folder portable app from the sanitized staging tree.

Prerequisite:
    .venv\\Scripts\\python.exe tools\\build_dist.py

Outputs:
    dist/SWTOR-8.0-Lab-Windows/      double-clickable portable folder
    dist/SWTOR-8.0-Lab-Windows.zip   shareable archive (no Python or install required)

Requires PyInstaller in the build venv (pip install pyinstaller).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = ROOT / "dist" / "SWTOR-8.0-Lab-Source"
OUT_DIR = ROOT / "dist" / "SWTOR-8.0-Lab-Windows"
OUT_ZIP = ROOT / "dist" / "SWTOR-8.0-Lab-Windows.zip"
WORK = ROOT / "build" / "pyinstaller"
PYI_OUT = ROOT / "build" / "dist_pyi"
APP_NAME = "SWTOR 8.0 Lab"

EXCLUDES = [
    "scrapling", "playwright", "patchright", "curl_cffi", "browserforge",
    "pytest", "matplotlib.tests", "numpy.tests",
]

README_FIRST = """SWTOR 8.0 Lab — Windows portable build (level 85)
==================================================

1. Extract this whole folder anywhere you like (e.g. Desktop or Documents).
2. Double-click "SWTOR 8.0 Lab.exe".
   No Python install, no setup, no game install needed.
3. First launch can take a few seconds while the app and engine unpack.

Tabs: Build & Sheet, DPS Sim, DPS Manifold, Tank, Parse Compare, DPS Gear Picker, Heal.
DPS Sim and DPS Manifold can run long Monte Carlo batches; keep the window open.
The "Tank default" and "Heal default (0 accuracy)" buttons load the lab reference builds.
Blue description lines under the preset build and tree/loadout choices explain the
selected gear preset, skill-tree option, tactical, legendary or relic.

Notes
-----
* Public build: Parse Compare works with your own saved Parsely HTML file
  ("Open HTML file..."); live Parsely link fetch and the bundled sample parse are not included.
* Tank boss timer rows are anonymous aggregates; no player names or raw parses are bundled.
* Closed-form models are calibrated approximations, not official game formulas.
* Keep the "_internal" folder next to the exe; both are required.
* Full data/model notes and attribution are in _internal/README.txt.
"""


def _size_mb(path):
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def _sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            b = fh.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _sanitize_scan(folder):
    """Scan the packaged tree for player handles, raw parse pages, creds and local paths."""
    names = set()
    survey = ROOT / "docs" / "parses" / "8_0_mm_tank_survey.jsonl"
    if survey.exists():
        for line in survey.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                for k in ("player", "page_player"):
                    if rec.get(k):
                        names.add(str(rec[k]))
    boss_words = {"tyth", "nefra", "aivela", "esne", "pack leader", "mutant", "encounter"}
    check_names = sorted(n for n in names if len(n) >= 4 and n.lower().strip() not in boss_words)
    pat = re.compile(r"(?:[A-Za-z]:[\\/](?:Users|hermes|Star Wars)|D:[\\/]hermes|parsely\.io/parser/view/\d|nefra_\d+_\w+)", re.I)
    findings = []
    text_ext = {".py", ".pyc", ".json", ".jsonl", ".md", ".txt", ".csv", ".bat", ".vbs"}
    for p in folder.rglob("*"):
        rel = p.relative_to(folder).as_posix()
        if p.suffix.lower() == ".html" or p.name in ("creds.json", "lab_error.log"):
            findings.append((rel, "forbidden file"))
        if p.is_file() and p.suffix.lower() in text_ext:
            txt = p.read_bytes().decode("utf-8", errors="ignore")
            for nm in check_names:
                if nm in txt:
                    findings.append((rel, f"player name {nm!r}"))
            if pat.search(txt):
                findings.append((rel, "local path / parse link pattern"))
    return findings


def run_pyinstaller():
    if not STAGE.exists():
        raise SystemExit("Run tools/build_dist.py first (missing sanitized staging tree).")
    if WORK.parent.exists():
        shutil.rmtree(WORK.parent, ignore_errors=False)
    WORK.mkdir(parents=True, exist_ok=True)
    args = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
        "--name", APP_NAME, "--distpath", str(PYI_OUT), "--workpath", str(WORK), "--specpath", str(WORK),
    ]
    for m in EXCLUDES:
        args += ["--exclude-module", m]
    for src_rel, dst_rel in [
        ("SwtorSim", "SwtorSim"), ("docs", "docs"), ("builds", "builds"),
        ("gear_pool.json", "."), ("README.txt", "."), ("DIST_BUILD", "."),
    ]:
        args += ["--add-data", f"{STAGE / src_rel}{os.pathsep}{dst_rel}"]
    args.append(str(STAGE / "run.pyw"))
    print("PyInstaller:", " ".join(args[:9]), "...")
    subprocess.run(args, check=True, cwd=str(ROOT))
    return PYI_OUT / APP_NAME


def _portable_running():
    """True if the portable exe is running (would lock OUT_DIR during replace)."""
    if os.name == "nt":
        try:
            r = subprocess.run(["tasklist", "/FI", "IMAGENAME eq SWTOR 8.0 Lab.exe", "/NH"],
                               capture_output=True, text=True, timeout=10)
            return "SWTOR 8.0 Lab.exe" in (r.stdout or "")
        except Exception:
            return False
    return False


def package():
    built = PYI_OUT / APP_NAME
    if not built.is_dir():
        raise SystemExit(f"Missing PyInstaller output: {built}")
    if _portable_running():
        raise SystemExit("SWTOR 8.0 Lab.exe is running; close the portable app before rebuilding "
                         f"{OUT_DIR.name} (staged build is ready at {built}).")
    if OUT_DIR.exists():
        shutil.rmtree(OUT_DIR)
    shutil.copytree(built, OUT_DIR)
    (OUT_DIR / "README_FIRST.txt").write_text(README_FIRST, encoding="utf-8")
    findings = _sanitize_scan(OUT_DIR)
    if findings:
        msg = "\n".join(f"  {p}: {r}" for p, r in findings[:40])
        raise RuntimeError(f"Package sanitization scan failed ({len(findings)} findings):\n{msg}")
    if OUT_ZIP.exists():
        OUT_ZIP.unlink()
    with zipfile.ZipFile(OUT_ZIP, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(OUT_DIR.rglob("*")):
            if p.is_file():
                zf.write(p, Path(OUT_DIR.name) / p.relative_to(OUT_DIR))
    manifest = {
        "app": APP_NAME,
        "source_zip": "SWTOR-8.0-Lab-Source.zip",
        "windows_zip": OUT_ZIP.name,
        "windows_zip_bytes": OUT_ZIP.stat().st_size,
        "windows_zip_sha256": _sha256(OUT_ZIP),
        "windows_folder_mb": round(_size_mb(OUT_DIR), 1),
        "files": sum(1 for p in OUT_DIR.rglob("*") if p.is_file()),
        "sanitize_findings": 0,
    }
    (ROOT / "dist" / "MANIFEST.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Windows portable: {OUT_DIR}  ({manifest['windows_folder_mb']} MB)")
    print(f"Windows zip: {OUT_ZIP}  ({manifest['windows_zip_bytes']/1e6:.1f} MB)  sha256 {manifest['windows_zip_sha256'][:16]}...")
    return manifest


def main():
    run_pyinstaller()
    package()


if __name__ == "__main__":
    main()
