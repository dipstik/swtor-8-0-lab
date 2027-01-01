SWTOR 8.0 Lab — portable source build (level 85)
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
