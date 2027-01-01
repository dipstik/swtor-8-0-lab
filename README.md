# SWTOR 8.0 Lab (Level 85)

A sanitized, public theorycrafting workbench for **Star Wars: The Old Republic update 8.0 (level 85)**:
level-85 character sheet, tank DTPS/EHP/TTL model, healer HPS model, DPS simulation + closed-form
DPS manifold, gear-budget picker, and tank parse comparison.

Built on the [SwtorSim](https://github.com/Rasoubar/SwtorSim) discrete-event engine (vendored under
`SwtorSim/`, GPL-3.0). Unofficial fan-made tool; not affiliated with BioWare, Electronic Arts or Lucasfilm.

## Download

- Release page: **https://github.com/dipstik/swtor-8-0-lab/releases/tag/v1.0**
- Windows portable build: **[SWTOR-8.0-Lab-Windows.zip](https://github.com/dipstik/swtor-8-0-lab/releases/download/v1.0/SWTOR-8.0-Lab-Windows.zip)** (48.8 MB)
- Source archive: **[SWTOR-8.0-Lab-Source.zip](https://github.com/dipstik/swtor-8-0-lab/releases/download/v1.0/SWTOR-8.0-Lab-Source.zip)** (6.2 MB; or rebuild locally with `python tools/build_dist.py`)

The Windows portable build is a one-folder PyInstaller app: extract the whole folder and
double-click `SWTOR 8.0 Lab.exe`. No Python or install is required. The exe is unsigned, so
Windows SmartScreen may ask you to confirm.

## Run from source

```
py -3 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw run.pyw
```

or `START_LAB.bat`. First run uses Python 3.11+ with tkinter, numpy, matplotlib, Pillow, zstandard.

## Build the release artifacts

```
python tools/build_dist.py        # sanitized source tree + SWTOR-8.0-Lab-Source.zip
pip install pyinstaller
python tools/package_windows.py   # Windows portable folder + zip (dist/SWTOR-8.0-Lab-Windows.zip)
```

## What is in this repository

- `lab/` — app layer: character sheet, DPS/heal/tank models, manifold, parser, UI, descriptions.
- `builds/` — reference tank/heal gear presets.
- `SwtorSim/` — vendored SwtorSim engine source (`src/`), license/credits, and only the runtime
  game-data subset needed by the app (live blueprints, rotations, run configs, curves, builds).
  The upstream extractor cache (`hashes.bin`) and old patch data are intentionally omitted.
- `docs/` — spec data (`docs/spec_data_8_0_0c`), build catalogues, public tactical item tooltips
  (`docs/jedipedia_tacticals.json`), anonymized boss timer aggregates and forum write-ups
  (`docs/forum_post_8_0_simple.md`, `docs/forum_post_8_0_stats.md`).
- `tools/build_dist.py`, `tools/package_windows.py` — reproducible sanitized packaging scripts.

## Sanitization / privacy

This public tree contains **no** player names, raw parse pages, parse links, credentials, local
paths, git history or private research captures. The boss timer table is generated from an
anonymized survey (only boss/class/gear/ability rows retained). Parse Compare in a public build
opens your own saved Parsely HTML file; live-link fetching and a sample parse are disabled.
`DIST_BUILD` marks the public mode. Packaging scripts fail if sensitive content is found.

## IR-dependent defaults

The Build tab can generate default builds for item ratings **352–412** (step 2; live 8.0 caps at
380, 382–412 are PTS/future anchors) for `tank_1.5`, `tank_1.4`, `tank_1.4_zeal`,
`tank_1.5_balanced`, `dps_1.4`, `dps_1.3`, `dps_pvp_1.4`, `heal_1.4`, `heal_1.3` and 1.5 s variants.
Budgets use 8.0 item-page anchors (clean pool 11,238 at IR 380 and 14,608 at IR 412).

## Key assumptions

See [`docs/forum_post_8_0_simple.md`](docs/forum_post_8_0_simple.md) for the full
assumptions-and-how-to-use guide. Short version:

- Level 85 only; closed-form models are calibrated against SwtorSim 8.0 Monte Carlo runs, not
  official game formulas.
- Tank defaults: 20k pre-mitigation DPS, 75% bland melee/ranged kinetic/energy, perfect execution,
  no long defensive cooldowns; heavy IR-380 armor 12,728.
- DPS defaults to the 7-debuff Operation Training Dummy bundle; use Sundered only for a real 8.0
  raid estimate. Sustained manifold mutes long non-resource cooldowns by default.
- Healers use 0 Accuracy (`Heal_NoAccuracy`); heal tree passives are not applied by the engine.
- Pre-mitigation boss values are model estimates from anonymous tank parses, not logged tooltips.

## Licence

GPL-3.0 (see `LICENSE` and `SwtorSim/LICENSE`). SwtorSim is copyright its authors; see
`SwtorSim/CREDITS.md`. Our app layer is provided under the same GPL-3.0 terms.
