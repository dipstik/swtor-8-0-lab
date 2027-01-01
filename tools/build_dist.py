"""Build a sanitized, self-contained source staging folder + zip for sharing.

Usage (from the project root, with the lab venv):
    .venv\\Scripts\\python.exe tools\\build_dist.py

Output:
    dist/SWTOR-8.0-Lab-Source/      sanitized runnable source tree (Python 3 required)
    dist/SWTOR-8.0-Lab-Source.zip   shareable archive

The staged tree is whitelist-based: it contains only runtime code/data, anonymized
boss-parse survey rows, public item-tooltip text, and attribution.  It never copies
docs/parses raw HTML, player handles, work/, research/, .git/, or .venv/.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
STAGE = DIST / "SWTOR-8.0-Lab-Source"
ZIP_PATH = DIST / "SWTOR-8.0-Lab-Source.zip"

# Directories copied as-is (with __pycache__/.pyc skipped)
COPY_DIRS = [
    "lab",
    "builds",
    "SwtorSim/src",
    "SwtorSim/data/builds",
    "SwtorSim/data/run_config",
    "SwtorSim/data/rotations",
    "SwtorSim/data/rotations_aoe",
    "SwtorSim/data/extractor/live",
    "docs/spec_data_8_0_0c",
    "docs/build_catalog",
    "docs/build_catalog_dps_heal",
    "docs/rotations",
]
# Individual files copied as-is
COPY_FILES = [
    "run.pyw",
    "gear_pool.json",
    "SwtorSim/data/mirrors_live.json",
    "SwtorSim/data/mirror_overrides.json",
    "SwtorSim/LICENSE",
    "SwtorSim/CREDITS.md",
    "SwtorSim/README.md",
    "docs/jedipedia_tacticals.json",
    "docs/parse_8_0_mm_boss_timers.md",
    "docs/forum_post_8_0_simple.md",
    "docs/forum_post_8_0_stats.md",
    "docs/parses/8_0_mm_boss_timers.json",
    "docs/parses/8_0_mm_boss_timers.csv",
]
# Boss-table source: whitelist only fields boss_table needs; no player/handle fields.
SURVEY_IN = ROOT / "docs" / "parses" / "8_0_mm_tank_survey.jsonl"
SURVEY_OUT = STAGE / "docs" / "parses" / "8_0_mm_tank_survey.jsonl"
SURVEY_KEYS = ["boss", "sources_title", "duration_txt", "dr_total", "dr_rows",
               "cls", "discipline", "gear", "abilities"]

README = """SWTOR 8.0 Lab — portable source build (level 85)
==================================================

A tanking / healing / DPS theorycrafting workbench for Star Wars: The Old Republic 8.0
(level 85), built on the SwtorSim discrete-event engine and the lab's closed-form
level-85 sheet, DPS manifold, tank DTPS and healer HPS models.

QUICK START (source build)
--------------------------
Requires 64-bit Python 3.11+ with tkinter, plus numpy, matplotlib, Pillow and zstandard.

  Windows:
    1. Double-click START_LAB.bat
       (or run: pythonw run.pyw)
    2. First run only, if packages are missing:
         python -m pip install -r requirements.txt

The folder is self-contained: game blueprints, rotations, run configs, curves,
build catalogues and public item descriptions are included. No game install is needed.

WHAT IS INCLUDED
----------------
* Build & Sheet: level-85 character sheet, gear presets, tank / heal / DPS presets,
  tree and loadout choices with blue descriptions, target-debuff toggles.
* DPS Sim: 48 disciplines, single fights and Monte Carlo batches; 7 Operation Training
  Dummy target debuffs (all 7 default, Sundered only, or none).
* DPS Manifold: closed-form grid + optional simulation grid, build-profile fitting,
  long-CD mute toggle, click-to-pick.
* Tank: closed-form DTPS / EHP / TTL / squish / Dark Ward model, class presets,
  8.0 fixed-stat gear reference, build analysis.
* Heal: healer HPS model and heal rotations (Corruption, Medicine, Bodyguard).
* Gear Picker: DPS and heal gear-budget explorer.
* Parse Compare: open your own saved Parsely parse HTML file for tank fight
  comparison, HP timeline and boss timer table. The public source build disables
  the live Parsely link fetcher and does not bundle a player parse sample.

DATA NOTES
----------
* Models are closed-form approximations calibrated against SwtorSim Monte Carlo runs;
  see the project's methodology notes. They are not official game formulas.
* Boss timer rows are anonymous aggregates (21 tank POV parses across 7 8.0 Master
  Mode bosses); player names, log links and raw parse exports are omitted.
* The training-dummy target debuffs are a modelling assumption: all seven by default,
  matching Operation Training Dummy standards; real 8.0 bosses generally maintain
  only Sundered (plus class-maintained debuffs).
* Gear descriptions and tactical tooltips come from public game data / Jedipedia
  item pages; where a tooltip is not available the UI says so instead of guessing.

CREDITS / LICENCE
-----------------
* SwtorSim by Rasoubar and contributors: https://github.com/Rasoubar/SwtorSim
  GPL-3.0; its LICENSE and CREDITS files are included under SwtorSim/.
* SWTOR and related marks are trademarks of Lucasfilm Ltd. / Electronic Arts Inc.
  This is an unofficial fan-made theorycrafting tool.
"""

REQUIREMENTS = """numpy
matplotlib
Pillow
zstandard
"""

START_BAT = """@echo off
cd /d "%~dp0"
where pyw >nul 2>nul
if %errorlevel%==0 (
    start "" pyw -3 run.pyw
    exit /b
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw run.pyw
    exit /b
)
echo SWTOR 8.0 Lab requires 64-bit Python 3.11+ with tkinter.
echo Install Python from https://www.python.org/downloads/ (tick "Add python.exe to PATH"),
echo then run:  python -m pip install -r requirements.txt
pause
"""


def _ignore(_dir, names):
    return {n for n in names if n == "__pycache__" or n.endswith((".pyc", ".pyo")) or n == ".DS_Store"}


def _copy_dir(rel):
    src = ROOT / rel
    dst = STAGE / rel
    if not src.exists():
        raise FileNotFoundError(src)
    shutil.copytree(src, dst, ignore=_ignore)
    return src, dst


def _copy_file(rel):
    src = ROOT / rel
    if not src.exists():
        raise FileNotFoundError(src)
    dst = STAGE / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _sanitize_survey():
    SURVEY_OUT.parent.mkdir(parents=True, exist_ok=True)
    rows_out = []
    names = set()
    with open(SURVEY_IN, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            for k in ("player", "page_player"):
                if rec.get(k):
                    names.add(str(rec[k]))
            clean = {k: rec[k] for k in SURVEY_KEYS if k in rec}
            rows_out.append(clean)
    with open(SURVEY_OUT, "w", encoding="utf-8") as fh:
        for rec in rows_out:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return len(rows_out), names


def _scan_sanitized(player_names):
    """Return list of (path, reason) findings; raises if any forbidden content remains."""
    findings = []
    # names that are also boss/place words are skipped; use survey player names only
    boss_words = {"tyth", "nefra", "aivela", "esne", "pack leader", "mutant", "encounter"}
    skip = {n for n in player_names if n.lower().strip() in boss_words}
    check_names = sorted(n for n in player_names if n not in skip and len(n) >= 4)
    path_re = re.compile(r"(?:[A-Za-z]:[\\/](?:Users|hermes|Star Wars)|D:[\\/]hermes|parsely\.io/parser/view/\d|nefra_\d+_\w+)", re.I)
    text_ext = {".py", ".json", ".jsonl", ".md", ".txt", ".csv", ".bat", ".vbs", ".js", ".css", ".html"}
    for p in STAGE.rglob("*"):
        if not p.is_file() or p.suffix.lower() not in text_ext:
            continue
        try:
            txt = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for nm in check_names:
            if nm in txt:
                findings.append((str(p.relative_to(STAGE)), f"player name {nm!r}"))
        if path_re.search(txt):
            findings.append((str(p.relative_to(STAGE)), "local path / parse link pattern"))
    # forbidden file patterns
    for p in STAGE.rglob("*"):
        rel = p.relative_to(STAGE).as_posix()
        if any(x in rel for x in (".venv/", ".git/", "work/", "research/")) or p.name.endswith(".html"):
            findings.append((rel, "forbidden file"))
        if p.name in ("creds.json", "lab_error.log"):
            findings.append((rel, "credential/log file"))
    return findings


def build_source(clean=True):
    if clean and STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True, exist_ok=True)
    for rel in COPY_DIRS:
        _copy_dir(rel)
    for rel in COPY_FILES:
        _copy_file(rel)
    n_rows, names = _sanitize_survey()
    (STAGE / "README.txt").write_text(README, encoding="utf-8")
    (STAGE / "requirements.txt").write_text(REQUIREMENTS, encoding="utf-8")
    (STAGE / "START_LAB.bat").write_text(START_BAT, encoding="utf-8")
    (STAGE / "DIST_BUILD").write_text("public sanitized source build\n", encoding="utf-8")
    findings = _scan_sanitized(names)
    if findings:
        msg = "\n".join(f"  {p}: {r}" for p, r in findings[:40])
        raise RuntimeError(f"Sanitization scan failed ({len(findings)} findings):\n{msg}")
    print(f"staged {STAGE}  (survey rows {n_rows}; no sensitive findings)")
    return STAGE


def build_zip(stage=STAGE, zip_path=ZIP_PATH):
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                zf.write(p, Path(stage.name) / p.relative_to(stage))
    print(f"zip {zip_path}  ({zip_path.stat().st_size/1e6:.1f} MB)")
    return zip_path


def main():
    stage = build_source()
    # check no stale raw parse HTML made it in
    stage_mb = sum(p.stat().st_size for p in stage.rglob("*") if p.is_file()) / 1e6
    print(f"staging size {stage_mb:.1f} MB")
    build_zip()


if __name__ == "__main__":
    main()
