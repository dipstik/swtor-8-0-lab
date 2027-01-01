# Resource maintenance, long-CD toggle, and calibrated manifolds (2026-12-24)

## Why some long CDs must stay in rotations

Rotations are not only damage sequences: they maintain class resources (Powertech/Sniper/Gunslinger/
Scoundrel/Operative energy or heat; Commando/Mercenary energy; Force; Sentinel/Marauder focus/rage;
Vanguard/Juggernaut focus/rage). Some long cooldowns are part of that resource loop, or are
structural gates for it; removing them starves the rotation and it deadlocks (permanent stall):

- Vent Heat / Thermal Yield / Energy Yield (Powertech heat), Cool Head (Gunslinger/Sniper energy),
  Adrenaline Probe (energy), Recharge Cells / Unthrottled Recharge / Explosive Ventilation (Trooper/
  Commando cells), Combat Focus / Enrage / Force Choke / Force Stasis (focus / rage),
  Rebuke / Cloak of Pain (focus/rage), Truculence (energy regen buff), Target Acquired / Illegal Mods
  (energy + charges), Mental Alacrity / Polarity Shift (force regen), Burst Volley / Sniper Volley
  (energy regen), Electro Net / Experimental Stim (regen modifiers) - classified from blueprint
  `energy_recovery` / `restore_action_points` actions and resource regen stat modifiers.
- Rotation-critical even without a resource action (learned empirically by the per-ability removal
  audit, `docs/rotations/long_cd_protected.json`): e.g. Power Yield (AP), Enlightenment
  (Sentinel), Rabid (Marauder), Combat Focus (Guardian), Trick Move / Holotraverse (fixed utility
  steps in Ruffian/Lethality), Advanced Targeting System + Adrenaline Probe (Engineering),
  Exploit Vulnerability + Cool Head (Saboteur), Balmorran Advanced Weaponry + Recharge Cells
  (Tactics). Disabling one of these stalls the rotation or drops DPS by more than half.

## The toggle (`lab/rotation_logic.py`)

`toggle_long_cds(doc, policy="mute_non_resource"|"mute_all"|"stock", threshold=30.0, protected=...)`
- `stock`       : unchanged rotation (all long CDs live).
- `mute_non_resource` (default): disables >30 s ability steps EXCEPT resource-maintenance CDs and
  rotation-critical protected CDs.  Optional/plain/pool steps are dropped; fixed steps become an
  optional filler cast (picked from the rotation's zero-CD damaging abilities) so the loop keeps its
  shape and never blocks.  Buff/proc gates on KEPT resource steps are relaxed when their gating buff
  came from a now-disabled long CD (e.g. Engineering Adrenaline Probe gated on Systems Upgrade from
  Advanced Targeting System).
- `mute_all`     : disables every >30 s ability (resource CDs too; expect stalls on resource-heavy
  rotations).

`toggled_rotation_file(doc_or_path, policy, spec_key=..., rotation_label=...)` writes the toggled
JSON (research/rotation_variants/) and returns `(path, info)` with `disabled`, `kept_resource`,
`kept_protected`, `disabled_classes`, `filler`, `notes`.
Wiring: `tools/calibrate_manifold.py --long-cd-policy mute_non_resource` (default),
UI Manifold tab checkbox "Mute long CDs (keep resource CDs)" (default on; applied when building the
profile), and the calibration report/json includes the per-spec disabled/kept lists.

Validation: all 31 rotations that contain long CDs were toggled and run: zero new stalls after the
protected map was added (audit baseline single-seed 60 s).  Protected map is data-driven; re-run the
audit in `docs/rotations/` if rotations change.

## Recalibration results (`docs/manifold_calibration.{md,json}`)

Engine post-sync (L85 dummy armor 19,054; 4-decimal cast rounding; frame-timing ordering), Monte Carlo
12 seeds per config, **true 300 s fights (dummy HP forced to 1e12)**, `DEFAULT_BUILD`, policy
`mute_non_resource`:

| metric | old pre-sync single seed | mid post-sync (10M dummy kill ~185 s) | new true-300 s, 12 seeds |
|---|---|---|---|
| cases | 56 | 57 | 57 |
| mean abs err | 1.60% | 1.29% | **1.04%** |
| median abs err | 1.21% | 0.48% | **0.40%** |
| max abs err | 8.47% | 7.39% | **12.65%*** |
| configs x seeds | 1 seed | 101 x 12 | 101 x 12 (1212 fights, 105.5 s) |

\* Marauder/Annihilation accuracy -1500: 2/12 seeds partially stall (mean 41,910 vs no-stall ~47,700);
accuracy 0: 7/12 stalls (STALL, excluded). Next worst AP accuracy cascade +5.8%, Lightning cascade
+5.2%.

Per-spec toggle in the panel: AP disabled [energy_shield, explosive_fuel] protected [power_yield,
vent_heat]; Arsenal kept [electro_net, explosive_ventilation], no muted; Lightning disabled
[recklessness] kept [polarity_shift]; Marksmanship disabled [double_tap_target] kept
[adrenaline_probe, sniper_volley]; Annihilation protected [rabid] (pre_combat + optional rabid; also
in `long_cd_protected.json` now), no muted; Rage protected [enrage], no muted; Corruption heal no long
CDs. Profiles: AP w=0.59 rms 0.92%, Arsenal w=0.0 rms 1.06%, Lightning w=0.31 rms 1.44%, Marksmanship
w=0.0 rms 0.43%, Annihilation w=1.0 rms 0.58%, Rage w=0.92 rms 1.15%, Corruption w=0.0 rms 1.07%.

## Duration sweep (`docs/duration_sweep.{md,json}`)

MC 12 seeds, 60/120/200/300/480 s (dummy HP 1e12), stock vs sustained toggle. Stock/sustained-1
= muted long-CD bonus:

| Spec | 60 s | 120 s | 200 s | 300 s | 480 s |
|---|---|---|---|---|---|
| Powertech / Advanced Prototype | +6.9% | +6.6% | +4.7% | +4.0% | +3.5% |
| Mercenary / Arsenal | 0 (no muted CDs) | | | | |
| Sorcerer / Lightning | +1.4% | +1.2% | +1.0% | +1.0% | +0.9% |
| Sniper / Marksmanship | +25.3% | +23.9% | +23.1% | +21.9% | +21.4% |
| Marauder / Annihilation | 0 (rabid protected) | | | | |
| Juggernaut / Rage | 0 (enrage protected) | | | | |
| Assassin / Hatred | +19.6% | +19.2% | +20.1% | +21.1% | +20.5% |
| Commando / Assault Specialist | 0 (no muted CDs) | | | | |
| Sniper / Engineering | +4.9% | +6.5% | +2.6% | +1.9% | +2.1% |
| Powertech / Pyrotech | +11.4% | +8.8% | +6.7% | +6.7% | +7.1% |
| Assassin / Deception | +1.2% | 0.0% | +0.4% | -0.1% | +0.2% |
| Juggernaut / Vengeance | 0.0% | -0.2% | -0.1% | -0.0% | -0.0% |

Findings:
- Muted-CD contribution is mostly **flat after ~120 s** (Marksmanship ~22-24%, Hatred ~20%,
  Pyrotech ~7-9%, AP decays 6.9->3.5%, Engineering 6.5->2%); specs with only resource/protected long
  CDs show 0. Timing alignment causes some non-monotonic values (AP 200 s, Engineering 120 s).
- Stats: crit +2000 beats alac +5000 at **every** T for all 6 panel specs (~10-12% crit gain vs
  ~0-7% alac; no rank flip, deltas stable within MC SE). So duration does not flip the gear choice
  in this panel; it affects absolute DPS (and therefore parse comparisons), not the optimum.
- Gate: no duration dimension in the manifold is warranted for stat optimisation; document/quote
  a per-spec long-CD bonus (flat after 120 s) or add an optional additive Δ_CD per spec to absolute
  DPS estimates. No re-fit needed.
