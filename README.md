# SWTOR 8.0 Lab (Level 85)

A tanking / healing / DPS theorycrafting workbench for **Star Wars: The Old Republic update 8.0** (level 85),
built on the [SwtorSim](https://github.com/Rasoubar/SwtorSim) discrete-event engine (8.0 live game-data blueprints,
vendored under `SwtorSim/`) with a tkinter desktop GUI, a level-85 character-sheet calculator, a closed-form
DPS manifold builder, a closed-form tank/DTPS model, an HPS layer for healers, and a **Parse Compare** tab
that imports real Parsely combat parses and scores candidate tank builds against that fight.

Build history, chronology and the lessons/pitfalls from the session are in **`PROCESS.md`**.

## Launch

Double-click **`SWTOR 8.0 Lab.vbs`** (no console window), or:

```
.venv\Scripts\python.exe run.pyw
```

Project venv: `uv venv --python 3.14 .venv` + `numpy matplotlib Pillow zstandard` + `scrapling[fetchers]`
(optional, only for the Parse Compare *Load link* stealth fetch; already installed).

## Tabs

| Tab | What it does |
| --- | --- |
| **Build & Sheet** | Edit gear ratings (Mastery, Endurance, Power, Force-Tech Power, Critical, Alacrity, Accuracy, Defense, Shield, Absorb, Armor, Base HP). The level-85 sheet updates live: bonus damage/healing, crit chance/multiplier with the rating/mastery breakdown, alacrity + quantised GCD, accuracy and the 110% rating target, defense/shield/absorb/armor DR/health, and the GCD breakpoint table. Presets: SwtorSim `data/builds/*.json`, lab builds in `builds/`, or "Tank default" / "Heal default (0 accuracy)" (loads `Lab: Heal_NoAccuracy`: Critical 5,824 / Alacrity 6,079 / Accuracy 0, crit 38.11%, GCD 1.3 s, ~+5.9% predicted HPS vs the default build's wasted 2,910 Accuracy; Heal tab warns when the active build carries Accuracy Rating > 0). **Discipline, tree choices & loadout** panel: pick spec, each tree tier's column, tactical, two legendaries and two relics (options filtered by class); choices apply to DPS Sim and Manifold, and profile/grid signatures include them. Save/load build JSON. Sub-tabs below the loadout panel: **Character sheet** and **Build analysis** (tank build variants incl. `Tank_NoAlacrity`, `Tank_14GCD`, `Tank_14GCD_Zeal`, `Tank_NoAlac_CritAugs`, `Tank_Balanced_NoAlac`; defense→crit augment trade; alacrity/GCD gear limits; tank tree catalog; DPS/heal stat catalog + engine MC scan for the selected discipline). `lab/build_report.py` builds the text. **Descriptions:** blue description lines under the preset build and choice/loadout panel summarize the selected gear preset (lab notes for tank/heal builds + stat summary for engine presets) and the selected tree/tactical/legendary/relic option (`lab/descriptions.py`; curated notes for all 72 tank tree options, auto summaries from 8.0.0c effect data otherwise; relic on-use/on-hit notes; tacticals use scraped in-game item tooltip text in `docs/jedipedia_tacticals.json`). |
| **DPS Sim** | All 48 disciplines (classes x specs). A run-config preset is auto-loaded for each spec (direct from `SwtorSim/data/run_config/`, or mirrored on the fly for Republic classes via `mirror.py`). Rotation picker lists the spec's rotation files. **Run Single** = one verbose-equivalent fight with ability breakdown + bar chart. **Raid debuffs on target** panel: 7 checkboxes for the Operation Training Dummy bundle (Sundered −20% armor, Beat Down/Marked/Vulnerable/Susceptible +5% M/R/F/T taken, Assailable +7% I/E, Overwhelmed +10% AoE) with `All 7 (dummy standard)` default, `Sundered only (8.0 raid)`, `None`; active target mode shown in DPS/manifold/gear-picker output. **Run Monte Carlo** = multi-process batch over seeds; mean/median/std/min/max. Also reports HPS when the rotation heals. Fights run against an endless target (`dummy_hp = 10^12`, same as manifold/heal calibration), so the Duration (s) entry is the full sustained fight length instead of stopping when a 10M parse dummy dies. |
| **DPS Manifold (closed form)** | Sweeps two stats on an N x N grid (with optional "hold pool constant" on a third stat) using the closed-form DPS equation below - no simulation per cell. Heatmap + contours + best point. **Mode: Closed form / Simulation grid**: Simulation grid runs N x N x Sims-per-point fights on demand in one shared pool (average DPS per cell, endless dummy, progress in the status bar). **Build profile** runs 3 fast reference fights once (per spec/rotation/build) to fit the model; **Mute long CDs (keep resource CDs)** (default on) applies the sustained-rotation toggle before fitting (`lab/rotation_logic.py`: >30 s abilities muted except resource-maintenance and rotation-critical ones; see `docs/rotations/RESOURCE_COOLDOWNS_AND_TOGGLE.md`). **Click the plot to pick a point**: the nearest valid grid cell is written to the Build tab (X, Y, and the pool remainder when pool is held), ringed and labelled `picked` on the plot, with a `PICKED` line appended to the info box. The grid stays drawn with the profile it was fitted at; press *Compute manifold* to re-fit the profile at the picked build. **Pin pool stat at** fixes the pool stat (e.g. Accuracy 2,862 = the 110% target; the entry prefills from the Build tab when ticked) instead of using it as the remainder: every valid cell keeps that value and X + Y must stay within `pool total - pin` (cells beyond are blank; a pick that leaves slack reports `unspent pool N`; over-pinning shows 'No valid grid cells'). |
| **Tank** | Closed-form DTPS: incoming boss profile (DPS, M/R vs F/T share, K/E vs I/E share, accuracy, armor pen) through the mitigation pipeline (defense roll -> shield/absorb -> armor DR -> cooldown uptime), per-school breakdown, EHP, time-to-live. Manifold: Defense vs Shield with Absorb absorbing the pool remainder (min DTPS marked). |
| **Parse Compare** | Link or upload a Parsely parse (or load the bundled Nefra 8M MM sample) and compare tank builds for **that fight**: the tab extracts meta, the Damage Received table, Log-View hit cadence, builds a fight profile (weights by school, swing x hits for Dark Ward/Bulwark, boss DPS anchored to the parsed tank's DTPS) and ranks the parsed reference + the 3 tank class presets (with the 8.0 tank build or the Build tab build as stats base) and the best gear-pool split for the fight. Chart + table; *Apply fight profile to Tank tab* pushes the profile into the Tank tab. Sub-tab **Tank HP timeline**: reconstructs the tank's HP over the fight from the Replay damage-received / healing-received events (HP graph with death/revive markers, time-weighted min/max/mean/sd, largest HP drops with causes/abilities; Max HP auto from the death event or editable). |
| **Heal** | Runs the heal rotation files (`*_Heal_Rotation.json`) for Corruption (Sorcerer), Medicine (Operative) and Bodyguard (Mercenary) - the three healer mechanics (Republic mirrors are numerically identical). Reports HPS mean/median/std and healing breakdown per ability. |

## Build tab analysis & tank build presets (`builds/`, `lab/build_report.py`)

The Build tab's **Build analysis** sub-tab shows the build work generated by the build tools in one place:

- **Tank build variants** (`Tank_*.json` in `builds/`, loaded from the preset dropdown as `Lab: Tank_*`):
  - `Tank_NoAlacrity`: TANK_BUILD with Alacrity 0 (Crit 1,000 kept) → GCD 1.5 s.
  - `Tank_14GCD`: Alacrity 2,182 (minimum for GCD 1.4 s, 7.143%); DTPS/EHP/TTL identical to TANK_BUILD because
    crit/alacrity do not enter the tank formulas.
  - `Tank_14GCD_Zeal`: 5 Alacrity augments (735 rating, +9 Defense augments → Def 11,193), GCD 1.4 s only with
    guild Zeal (+5%; off in MM ops/PvP); without Zeal it is 1.5 s.
  - `Tank_NoAlac_CritAugs`: 14 Defense augments traded for Crit → Def **9,870** (floor), Crit **3,058**
    (+2,058 crit), Alac 0. Sheet crit 24.69% → 32.03%.
  - `Tank_Balanced_NoAlac`: Def 9,870 / Shield 5,079 / Absorb 5,079, Crit 0 / Alac 0 — better DTPS/TTL than
    TANK_BUILD (Darkness 3,099 vs 3,200; TTL 197.3 vs 191.1 s).
  - All variants are scored across the three tank presets at the default 60k boss / 75% bland M/R K/E; the DTPS numbers in this older report section were generated at a 20k normalized scale (multiply DTPS by 3 for the 60k default).
- **Defense → crit trade** (8.0 fixed-stat facts): 10 tank pieces always carry Defense 987 + Shield/Absorb 810
  (floor 9,870) and cannot roll crit; only the 14 augments (14 × 147 = 2,058) can hold a DPS tertiary. In
  TANK_BUILD all 14 are Defense, so the only Def→Crit trade is re-augmenting k of them to Crit. Full trade:
  Darkness DTPS +2.21% / TTL −2.16%, Immortal +2.29% / −2.24%, Shield Tech +2.10% / −2.06%. Crit does not enter
  tank DTPS/EHP/TTL at all (it is threat/damage/solo value, not modeled).
- **Alacrity/GCD limits**: 1.4 s needs 2,182 rating; 14 augments max = 2,058 → 6.79% → 1.5 s, so the
  10-tank-piece + 14-augment pool **cannot reach 1.4 s without Zeal** (735 alac + Zeal = 7.63% → 1.4 s).
  TANK_BUILD's 2,322 alac comes from the engine preset's DPS-side stats, not from the tank gear pool.
  Swapping a tank piece for a DPS piece (848 DPS tertiary + Power) loses 987 Def + 810 Shield/Absorb and drops
  below the floor (not modeled in the pool).
- **Tree catalogs / scans**: docs/build_catalog tank optimizer summary for all 3 tank specs (best state = column 1
  across all tiers; states Sin 1, Jugg 4, PT 6 of 6,561 combos); docs/build_catalog_dps_heal stat catalog and
  engine MC scan for the selected discipline (per-tier alternatives ± SE, combined optimized delta, significance,
  rotation-coupling and independent-seed caveats; heal specs show stat-catalog/heal-engine-gap notes).

`lab/build_report.py` is tkinter-free; `LabApp` refreshes it on build/spec/choice edits and via *Refresh analysis*.

## Live static site (`live/`)

`live/` is a self-contained, sanitized static dashboard suitable for Vercel or GitHub Pages:
Build Sheet (exact level-85 formulas), Specs & Trees (all 48 tree option sets with talent/effect
summaries), Loadout catalogue (tacticals/legendaries/relics, class filtered), **Tank model**
(closed-form DTPS/EHP/TTL, 8.0 class presets, Dark Ward cycle, stat sensitivity, school breakdown),
**Heal model & healer rotations** (Corruption closed-form HPS calculator + residuals, healer
rotation benchmarks, crit-healing mechanics), Crit & Cooldown Roles (mechanics + crit cast scan),
Rotation Benchmarks, Fight Length & Parse Benchmark, Closed-Form Manifold explorer, and
methodology notes. It contains no credentials, player names, log links or local paths.

Regenerate the sanitized data after lab scans: `.venv/Scripts/python.exe tools/build_live_site.py`.
Deploy by pointing Vercel at `live/` (static, no build step). A root `.gitignore` excludes local
artifacts, raw Parsely HTML pages, research captures and credential-like files.

## Level-85 stat formulas (used by the Build tab, manifolds and tank model)

From the 8.0 combat curves (`SwtorSim/data/extractor/live/combat_curves.json`), `pct = cap * (1 - (1 - 0.01/cap)^((rating/85)/k))`:

| Stat | cap | k | K = k*85 |
| --- | --- | --- | --- |
| Alacrity | 30% | 3.20 | 272 |
| Accuracy | 30% | 3.20 | 272 |
| Critical chance & multiplier | 30% | 2.41 | 204.85 |
| Mastery critical chance | 20% | 12.93 | 1099.05 |
| Defense | 30% | 5.00 | 425 |
| Shield | 50% | 2.079 | 176.7 |
| Absorb | 50% | 2.189 | 186.1 |

Derived sheet: bonus damage M/R = 1.05x(0.20xMastery_buffed + 0.23xPower); F/T adds 0.23xForce/Tech Power;
bonus healing = 0.14xMastery_buffed + 0.17xPower + 0.17xF/T Power; crit chance = 5% + crit-rating + mastery + 1% hidden;
crit multiplier = 50% + crit-rating + 1% hidden; accuracy = 100% + rating + 1% hidden; GCD = ceil to 0.1s of 1.5/(1+alacrity);
armor DR = effective_armor / (effective_armor + 389.99*85 + 800), where effective_armor = Armor Rating x armor_weight_mult x (1 + armor_mult); health = BaseHP + 14*Endurance; shield 5% + rating; absorb 20% + rating; defense 5% + rating.
Buffs modelled: class (+5% Mastery, +5% damage) and companion (+1% accuracy/crit/surge) - matches SwtorSim's hydrated player exactly
(verified: 23098/18498/11740/2945/6048/2910 -> 31.12% crit, 62.57% crit mult, 15.88% alacrity, 110.13% accuracy, bonus damage 9560.4/12395.6).
Ratings differ from level-80 numbers because the rating divisor scales with level (e.g. 1.3s GCD needs 5,770 rating at 85 vs 5,431 at 80).
Standard health at 85 = 21,810; standard healing = 140,160.

## Closed-form DPS manifold

```
DPS(stats) = [G(stats) / G(ref)] * (A * X(stats) + B)
X(stats)   = 0.20 * Mastery_buffed + 0.23 * Power
G(stats)   = (1 + crit_chance * crit_modifier) * hit(accuracy) / T(alacrity)
hit(acc)   = clamp(acc_total - 0.10, 0, 1)          # dummy has 10% defense
T(alac)    = w * GCD(alac) + (1 - w) * cast_clock(alac)
             GCD(alac) = ceil_0.1(1.5 / (1 + alac))            # instant GCD quanta (0.1 s)
             cast_clock(alac) = round(1.5 / (1 + alac), 2)     # cast/channel quanta (0.01 s)
```

Profile fit (`manifold.build_profile`, same seed, ~3 s):
1. reference fight -> `DPS_ref`, `sheet_ref`
2. reference + 1000 Power -> `A = dDPS/dX`, `B = DPS_ref - A*X_ref`
3. alacrity panel (ratings 3000 / 6000 / 9000 / 12000 / 14500, + ref when distant, spanning every GCD
   quantum; fights that hit a rotation deadlock are skipped) -> `w` by least-squares fit of the
   predicted/observed DPS ratios `T_ref(w)/T_k(w)` over the two-clock model (`manifold.fit_time_blend`).
   `prof["w_rms_pct"]` is the panel fit error and `prof["w_reliable"]` flags a panel with <2 valid points.

Calibration report: **`docs/manifold_calibration.md`** (+ `.json`), produced by
`tools/calibrate_manifold.py --duration 300` (default build, deterministic fights, 6 DPS specs + heal).
Summary over 56 non-reference cases: **mean |err| 1.60%, median 1.21%, max 8.47%** (worst cases are
accuracy drops, where missed hits cascade through proc-dependent rotations: Arsenal accuracy -1500
+8.47%, Lightning accuracy -> 0 +6.53%). Reference and profile-fit points are exact by construction.

Powertech Advanced Prototype (300 s, default build), from the report:

| Case | Predicted | Simulated | Error |
| --- | --- | --- | --- |
| Crit +2000 | 56,803 | 56,703 | +0.18% |
| Crit -2000 | 53,330 | 53,663 | -0.62% |
| Alacrity -1500 | 48,318 | 47,394 | +1.95% |
| Alacrity +1000 | 52,035 | 51,261 | +1.51% |
| Alacrity +5000 | 52,035 | 51,933 | +0.20% |
| Power -3000 / Mastery +3000 | 52,102 | 52,221 | -0.23% |
| Mastery -5000 / Power +5000 | 51,830 | 52,065 | -0.45% |
| Accuracy -1500 | 49,867 | 49,800 | +0.14% |

Fitted w values (300 s): PT AP 1.000 (panel rms 1.71%), Arsenal 0.000 (2.51%), Lightning 0.389 (0.98%),
Marauder Annihilation 0.739 (1.22%), Juggernaut Rage 1.000 (1.93%); Sniper Marksmanship has only 1 valid
panel point (its vendored rotation deadlocks at several alacrity ratings) so its w is unreliable; heal
Corruption w = 0.342.

Larger alacrity jumps are approximate because the real rotation changes breakpoints/proc alignment that a
single time factor cannot capture; the rank order across a gear grid is reliable. Re-run
`tools/validate_manifold.py` for a single-spec spot check.

### Casts, channels and alacrity quanta

- **Engine (SwtorSim, `src/swtorsim/entities.py`)**: instant GCD is rounded **up to 0.1 s** (`calculate_gcd` -> `ceil(round(gcd*10,6))/10`); cast bars (`calculate_cast_time`) and channel durations (`calculate_channel_duration`) are alacrity-scaled (stats 62/63, cast/channel speed bonuses 256/257, ignore-alacrity flags) and after the 2026-12-24 upstream sync round to **4 decimals** (the old 0.01 s quantisation was removed upstream). Channel ticks scale on the channel clock (`channel_tick_interval`), channel duration/tick count derived from it. With `enable_frame_timing` (default on) cast finishes and channel ticks/ends snap to 0.1 s server frames (combat-log evidence, deterministic from each start; latency jitter is not simulated).
- The bullets below describe the pre-2026-12-24 engine; see `docs/swtorsim_web_reverse_engineering.md` for the sync (dummy L85 armor 19,054, 4-decimal casts, frame-timing ordering, optional priority blocks/idle-pass).
- **Sim impact of the 0.01 s cast/channel quantisation** (IR-380 default build, 300 s, seed 42): Mercenary Arsenal 51,726 -> 51,146 DPS (-1.12%), Sorcerer Lightning 55,880 -> 55,205 (-1.21%), Powertech AP 52,034 -> 52,034 and Sniper Marksmanship 53,092 -> 53,092 (unchanged, instant-heavy rotations).
- **Closed-form manifold**: `T(alac) = w * GCD(ceil 0.1 s) + (1 - w) * _cast_clock(alac)` with `_cast_clock = round(1.5/(1+alac), 2)` (0.01 s cast/channel quanta); `w` is fitted by least squares over the 5-point alacrity panel (see the calibration report above) and can sit anywhere in [0,1] (e.g. PT AP 1.000, Annihilation 0.739, Lightning 0.389, Arsenal 0.000). Stalled fights are excluded from the panel; a panel with <2 valid points sets `w_reliable=False` (Marksmanship). Manifold info line states the two clocks.

### Alacrity GCD quanta on the manifold

`manifold.alacrity_quanta()` returns the integer Alacrity Rating where the 0.1 s-quantised GCD steps down: **1.4 s @ 2,182 (7.14%), 1.3 s @ 5,770 (15.39%), 1.2 s @ 14,376 (25.00%)**; 1.1 s (36.36%) and 1.0 s (50%) are above the 30% alacrity cap and unreachable. When Alacrity Rating is the manifold X or Y axis, `_draw_manifold` overlays cyan dashed lines at those ratings with top-edge labels `GCD 1.4s (from 2,182)` etc., adds `- cyan dashed = GCD quanta` to the title, and `_compute_manifold` writes `GCD quanta (alacrity): ...` into the info box. In the model T(alac) = w*GCD + (1-w)*cast_clock, so the jump at each quanta is scaled by w (w = 1.0 in the PT AP fit -> full step; a thin dark stripe at the discontinuity in the contour fill is the expected step artefact).

### Click-to-pick on the DPS manifold

- `man_canvas` connects `button_press_event` to `_on_man_click`: ignores clicks outside the plot
  axes (colorbar is a separate axes), picks the nearest **valid** grid node by normalised distance
  (`(dx/xrange)^2 + (dy/yrange)^2`, so pool-constrained invalid cells are skipped and the nearest
  valid cell is chosen, e.g. clicking outside the pool triangle clamps onto its edge).
- **Pool constraint (`manifold.grid_2d(..., pool_key, pool_total, fixed_value=None)`):** *Hold pool
  constant* makes the **pool stat** the third tertiary stat; `grid_2d` keeps the full pool
  `X + Y + pool_stat = pool_total`. Two modes:
  - *remainder* (`fixed_value=None`, the default): `pool_stat = pool_total - X - Y` per cell; cells
    with `X + Y > pool_total` are `None`/blank.
  - *pinned* (*Pin pool stat at*, `fixed_value` set): `pool_stat = fixed_value` in every cell and
    `X + Y <= pool_total - fixed_value` (cells beyond are `None`/blank, so the pinned stat is
    respected after it is assigned and only X vs Y trades on the remaining budget). The entry
    prefills with the Build tab's current pool-stat rating when ticked; e.g. pool total 11,903
    with Accuracy pinned 2,862 gives `X + Y <= 9,041` (the 110% accuracy target is 2,862 rating).
    `res["pool_fixed"]` carries the pin; the title shows `(pool Accuracy Rating pinned 2,862)` and
    the GRID line adds `pinned 2,862` / best line `| Accuracy Rating pinned = 2,862 (X+Y <= 9,041)`.
    An over-pin (fixed > pool) yields no valid cells and the info box says so instead of crashing.
- `_pick_manifold_point` writes the picked stats to the Build tab: X stat = picked x, Y stat =
  picked y, the other engine stats stay; with *Hold pool constant* on, the pool stat becomes
  `pool_total - x - y` (remainder) or stays at `fixed_value` (pinned). Because `_apply_build ->
  _on_build_edit` invalidates the grid and `_apply_build -> _fill_pool` would re-read `pool_total`
  from the smaller pinned build, the pick snapshots `manifold_result`, `man_pick`, `_man_info_base`
  and `pool_total_var` before applying and restores them after. It redraws with the white ring +
  `picked` label and appends `PICKED <rating_text...> [(unspent pool N)] -> predicted <dps> DPS`
  plus the re-fit hint (the unspent-pool note appears when a pinned pick leaves slack inside the
  pool: `x + y + pin < pool_total`). `profile_key` is cleared, so pressing *Compute manifold*
  re-fits the profile at the picked build (3-7 ref fights).
- `man_pick` / `_man_info_base` are reset on a new compute and on manual Build edits; the info box
  height is 9 lines so the 7-line model header plus the 2-line PICKED block fit without scrolling.

## Boss parse timer/type table (`lab/boss_table.py`, `tools/boss_parse_table.py`)

`tools/boss_parse_table.py` aggregates `docs/parses/8_0_mm_tank_survey.jsonl` (21 tank-POV parses, 7 bosses)
into `docs/parse_8_0_mm_boss_timers.md` + `docs/parses/8_0_mm_boss_timers.{json,csv}` and the app's
**Parse Compare > Boss timer table** sub-tab. For each boss / ability it reports:
- swing timers: activation interval median & regular mean (mean across parses of per-parse values), hits per
  activation (multi-hit bursts), activations, hits;
- damage types: raw Parsely Type (`Energy (Melee)`, `Internal (Force)`, ...) and school bucket (`kw` M/R K/E,
  `kf` F/T K/E, `ef` F/T I/E, `ew` M/R I/E, `god` untyped);
- amounts: total damage, damage share, hit share, average hit (damage / landed rolls), observed min–max,
  mean ability DTPS, avoided %, shielded %;
- boss fractions by hits and damage for school buckets and delivery (melee/ranged/force/tech/god/untyped),
  plus basic-attack share of kw (`Melee Attack`/`Ranged Attack` = bland share for the tank profile).

Pooled highlights: 7,798 rolls / 140.5M damage; overall by hits/damage: `kw` 83.6/60.5%, `kf` 1.5/6.3%,
`ef` 14.2/32.8%, `god` 0.7/0.4%, `ew` 0%; delivery melee 78.6/57.2%, ranged 5.0/3.3%, force 6.6/14.4%,
tech 8.7/24.6%, god/untyped 1.1/0.5%; basic kw share 16.1%. Parsely Type caveats are documented in the md
(e.g. Aivela & Esne `Ranged Attack`/`Polarized Ranged Attack` rows are typed `Energy (Melee)`; `Pulse Fire`
has both Melee and Ranged rows; `Multi-Phase Shield` is untyped Kinetic/Kinetisch).

**Estimated pre-mitigation columns** (also in the app's Boss timer table): each recorded damage row is
divided by the reference tank model's squish for its bucket (avoidance x shield/absorb x armor/passive DR)
using `builds.TANK_BUILD` (8.0 tank build, gear 380) with the parse's tank class preset, that parse's
bucket damage mix, basic-swing share and main swing geometry (Darkness uses its dynamic Dark Ward/Bulwark
cycle). This is a model estimate, not a logged tooltip; parsed tanks were gear 352–380 and may have used
different stat splits, so treat it as ± relative guidance. Pooled: recorded 18,883 DTPS vs est. 82,657 pre-
mitigation DPS (77.2% removed); est. pre-mitigation damage shares kw 83.0%, kf 5.8%, ef 10.6%, god 0.6%.
Per-boss est. pre DPS: Nefra 95,578, Tyth 103,958, Aivela & Esne 86,019, Pack Leader 78,080,
Encounter One 72,175, Encounter Two 58,305, Mutant squad 60,893. Pre-mitigation ability fields in JSON/CSV:
`pre_damage`, `pre_damage_share`, `pre_dps`, `pre_avg_hit` (pre damage / all hit rolls), `pre_gross_factor`;
per-parse class/gear/preset inputs are in `bosses[*].pre_mitigation.per_parse` (anonymous, no player names).

## Tank model (squish model + 8.0 class data, level-85 stat curves)

Profile weights (fractions, default **75% bland M/R K/E**): `kw_named`, `kw_bland`, `kf` (F/T K/E), `ef` (F/T I/E), `ew` (M/R I/E).

```
kw_squish(d)   = (1-d) * ((1-s) + s*(1-a)) * (1 - (dr_k + dr_w + dr))
ew_squish(d)   = (1-d) * ((1-s) + s*(1-a)) * (1 - (dr_e + dr_w + dr))
kf_squish(r)   = (1-r) * ((1-s) + s*(1-a)) * (1 - (dr_f + dr_k + dr))
ef_squish(r)   = (1-r) * (1 - (dr_e + dr_f + dr))
squish = kw*(fn*kw_squish(d) + fb*kw_squish(d+0.10)) + ew*ew_squish + kf*kf_squish + ef*ef_squish
DTPS   = boss_dps * squish       EHP = health / squish       TTL = health / DTPS
sigma  = sqrt(sum_ij P_ij * (squish_ij - squish)^2)   over defended/resisted/shielded/full-hit outcomes
```

### Class presets — rebuilt from 8.0 live game data (SwtorSim parsed abilities/talents, "Masters of the Force")

> **8.0 spec dossiers:** `docs/specs/INDEX.md` (48 specs, generated by `tools/spec_dossier.py` from the local 8.0.0c client extract via `tools/spec_harvest.py` + `tools/spec_audit.py`); `lab/spec_builds.py` resolves any build state (`resolve_build(spec, {tier: column})`) into flat stats + triggered buff descriptors.

> **8.0 data review:** `docs/planner_8_0_review.md` cross-checks these presets against the SoupPotato 8.0 Combat Style Planner (all 48 specs' tree rows + L78/L83 passives) and our client-extracted data — legacy passives still present in `SwtorSim/data/extractor/live` (Swelling Shadows, Shroud of Darkness, Power Armor, Ablative Upgrades), preset gaps (Harnessed Darkness 4% DR, Defensive Slashes 3 stacks, Shield Enhancers, Heat Blast/Payday +5% absorb, Energy Yield armor), the unified 8.0 class buffs (+5% Mastery/Endurance/crit/damage-heal, +10% I/E DR), and the proposed class-build/buff-toggle layer for build-variant simulations. Extracted planner data: `docs/planner/`.

Passives/stances/class buffs are `*_passive`; short-cooldown maintained buffs, debuffs and procs are `*_active` (always on per the "no cooldowns, perfect execution" convention). Long-cooldown DCDs (Saber Ward, Deflection, Energy Shield, Endure Pain, Overcharge Saber, Recklessness, Kolto Overload...) and sub-40% effects are not included.

| | Assassin / Darkness (Shadow / Kinetic Combat) | Juggernaut / Immortal (Guardian / Defense) | Powertech / Shield Tech (Vanguard / Shield Specialist) |
|---|---|---|---|
| Armor weight | 0.52967 (light) | 1.0 (heavy) | 1.0 (heavy) |
| Armor rating | +150% (Dark Charge +130%, Swelling Shadows +20%) | +76.5% (Soresu +61.5%, Rule of Two +15%) | +76.5% (Ion Gas Cylinder +61.5%, Power Armor +15%) |
| Defense passive / active | +6% (Lightning Reflexes 4, Premonition 2) / +5% (Discharge -5% target accuracy) | +3% (Lash Out) / +7% (Blade Barricade 5, Defensive Slashes 2) | +4% (Deflective Plating) / 0 |
| Resist passive / active | +2% (Premonition) / 0 | 0 / +7% (same two, all 4 rolls) | 0 / 0 |
| Shield passive / active | +15% (Dark Charge) / +18% (Dark Ward 15, Dark Bastion 3) | +19% (Soresu 15, Conquering Defense 4) / 0 | +17% (Ion Gas 15, Shield Vents 2) / 0 |
| Absorb passive / active | +4% (Premonition) / +12% (Dark Bulwark 10 stacks × 1% with Dark Bastion, Redirected Wrath 2%) | 0 / +3% (Aegis Assault) | +4% (Ablative Upgrades) / +6% (Heat Screen 6 stacks) |
| DR passive / active | +7% (Swelling Shadows 5, Shroud of Darkness 2) / +5% (Harnessed Darkness 3, Redirected Wrath 2) | +6% (Soresu) / +7.5% (Aegis Assault 3, Leviathan's Hide 2.5, Through Strength 2) | +9% (Ion Gas 5, Power Armor 2, Deflective Plating 2) / +3% (Firestorm) |
| I/E DR | +20% (Tainted Blood 10, Mark of Power 10) | +15% (Dark Blood 5, Unnatural Might 10) | +10% (Hunter's Boon) |
| Crit passive / active | +5% (class buff Mark of Power) / 0 | +5% (class buff Unnatural Might) / 0 | +5% (class buff Hunter's Boon) / 0 |
| Accuracy passive / active | +10% (Dark Charge) / 0 | +10% (Soresu Form) / 0 | +10% (Ion Gas Cylinder) / 0 |

The 8.0 class buffs (Mark of Power / Unnatural Might / Hunter's Boon / Coordination, all four on every player) carry **+5% crit chance** on top of +5% Mastery / +5% Endurance / +5% damage-healing / +10% I/E DR in the live blueprints; the tank presets carry that +5% crit as `crit_passive`, the tank stance +10% accuracy as `accuracy_passive` (both editable in the profile panel), and the +1% companion/legacy hidden crit & accuracy bonus stays inside `formulas.sheet_from_build(buffs=True)`.

- **Dark Ward / Dark Bulwark dynamic model (Darkness preset, `dw_dynamic=1`):** current proc rules, verified against the 8.0 parsed data (see the tables above): Dark Ward is an off-GCD instant, 20 s duration, 15 charges, 10 s cooldown with Dark Bastion; every glancing hit consumes a charge and adds a Dark Bulwark stack (+1% glance absorb each, cap 10 = 8 base + 2 Dark Bastion); Dark Bastion's 20% refund restores the charge **and adds +1 s to the ward**; stacks are reset by each Dark Ward apply. Defense/resist rolls happen first (a defended hit cannot be shielded), and `p_glance = s * [kw_named*(1-d) + kw_bland*(1-(d+0.1)) + ew*(1-d) + kf*(1-r)]` is the chance a boss swing procs the ward; `lambda = hits * p_glance / swing` is the per-hit glance event rate for reference.
  Average stacks come from an **exact swing-by-swing binomial ward cycle** (`tank.bulwark_cycle`: DP over (charges left, refunds) states on the swing grid - each swing procs with p, a proc is -1 charge / +1 stack, 20% of procs refund the charge and extend expiry by 1 s, the ward ends at 0 charges or expiry). It returns avg stacks (active-time average), expected duration, uptime vs the cooldown, the effective `n_eff = ceil(15/0.8) = 19` charges, `d_eff = 20 + 0.2 x 18.75 = 23.75 s` and floor(23.75 / swing) swings per ward (27 at the closed form's 0.85 s; 7 at the parse default 3.08 s x 3 hits). Validated against a direct Monte Carlo of the same proc rules (unit test `test_bulwark_cycle_matches_monte_carlo`); `lru_cache` keeps gear-pool sweeps fast.
  `tank.bulwark_stacks_closed_form(p, swing=0.85)` is the theorycraft E(n,p)/P(m,p)/A(T,p) closed form for the same 23.75 s / 19 charges / 10 stacks: it reproduces the published cubic `stacks = -16.85 p^3 + 5.1771 p^2 + 14.7145 p - 0.2669` (absorb% = stacks/100; unit test `test_bulwark_closed_form_matches_published_regression`, delta < 0.02 stacks over p 0.3-0.675). Because it assumes a fixed 23.75 s ward, it sits above the exact cycle at lower proc rates (p=0.30: 4.16 vs 3.68 stacks; p=0.50: 6.28 vs 5.88; p=0.675: 6.86 vs 6.88 - the real average duration there is 21.5-22.5 s). The model uses the exact cycle; the closed form stays as the documented reference.
  The flat 10% part of `absorb_active` (`dw_bulwark_flat = 0.10`) is replaced by the time-average; the Ward's +18% shield is scaled by uptime. Editable: `DW dynamic`, `Boss swing interval` (3.08 s), `Boss hits per swing` (3), `DW charges` (15), `DW duration` (20 s), `DW cooldown` (10 s), `DW refund` (0.20), `DW max stacks` (10), `Static bulwark absorb in active` (0.10).
  **Swing timer from an 8.0 parse** (Parsely 1334656, Dread Fortress 8M Master, Nefra vs Swaggy Fuel Powertech/Shield Tech, gear rating 359 — see `docs/parse_nefra_8m_master_1334656.md`): Twin Attack = 84 activations x **3 hits**, inter-activation **median 3.105 s** (regular intervals mean 3.081 s; 20 mechanic gaps 4.6-13.3 s) -> 0.974 hits/s while attacking (0.769/s overall). Per-hit outcomes: dodge 39.7%, miss 17.1%, shielded 28.6%, plain hit 14.7% (shield 66.1% of landed hits). Defaults are now `dw_swing` 3.08 s x `dw_hits` 3 (the old 0.85 s single-hit value was a placeholder); the ward-cycle DP takes `hits` hit rolls per swing. Nefra damage profile: kw 0.75 / ef 0.25 / kf 0 (damage share 59% / 41%).
  Lab default build, 20k boss DPS, 3.08 s x 3 hits: p_glance 0.319/hit, T 21.2 s, 2.87 avg stacks -> **+2.87% absorb** (vs 10% static): DTPS 3,997 vs 3,851. The same hit rate spaced evenly (1.027 s x 1) gives 3.19 stacks; the old 0.85 s x 1 placeholder gave 3.91. Shield Rating +2000 -> 3.22 stacks / 3,880 DTPS; Defense Rating +1500 -> 2.82 / 3,951; Shield Rating -2000 -> 2.44 / 4,141.

- Not counted (edit `*_active` if you want them): Recklessness -> Shroud of Darkness +30% absorb / 20 s, Overcharge Saber -> Premonition 25% DR / 15 s (Darkness); Shield Enhancers / Contracted Defense stacks and Heat Blast 25-30% absorb / 6 s (Shield Tech); Execution 3% DR below 40% (Darkness).
- Armor Rating is taken from the Build tab; the lab reference at IR 380 is **heavy 12,728** (exact heavy anchors: chest 1,867@306 -> 2,145@352 = +278/46 = 6.0435 armor per rating -> 2,314 at 380; wrists 1,167 -> 1,341 = +3.7826/rating -> 1,447; wrist/chest = exact 5/8; head/chest/legs = 1.0 (large slots), hands/feet/wrists/waist = 0.625 (all verified in game) -> 5.5 x chest; medium 9,547, light 6,742). Tank profiles carry `armor_weight_mult` (Assassin/Darkness light = 0.52967; Juggernaut/Powertech heavy = 1.0), so effective armor = build Armor x weight x (1 + class armor multiplier). Set the real class sheet's armor if you have it.
- Dark Bulwark: 1% glance absorb per stack (max 10 stacks with Dark Bastion); the stacks build dynamically during Dark Ward - see the Dark Ward / Dark Bulwark dynamic model below.

### Stat build-up table (passive before gear -> gear -> rotation buffs -> total)

**Discipline/selection hand-off:** the Build-tab discipline is shared with DPS Sim/Manifold; when it is a healer it also drives the Heal tab and Gear Picker Role=Heal, and changing the Heal tab healer pushes back to the Build-tab discipline. Heal Sim and both Gear Picker roles use the Build tab's tree choices/loadout (`_active_preset`). A tank discipline selected on the Build tab sets the Tank tab's class preset and recomputes it. The Gear Picker shows the exact spec + rotation + source it will use in a blue line above the plot; DPS gear planning uses the Build-tab discipline/DPS-Sim rotation, Heal gear planning uses the Heal-tab healer unless that healer is selected on the Build tab.

**Build-change refresh behavior:** loading a preset or editing gear renews the Character sheet, Build analysis and Tank tab (DTPS/EHP/TTL/text/plot) and clears stale Tank-tab attainable points, DPS/heal Gear Picker points and the DPS Manifold grid; changing discipline, tree choices, rotation or Mute-long-CDs clears the manifold grid and gear-picker points, and switching discipline refreshes the sheet (tank stance accuracy included). DPS/Heal sim result text stays until the next Run; Parse Compare has its own Recompute button.

**Character-sheet display note:** when the selected discipline is a tank (Assassin/Darkness, Shadow/Kinetic Combat, Juggernaut/Immortal, Guardian/Defense, Powertech/Shield Tech, Vanguard/Shield Specialist), the Build tab Character sheet adds the always-on +10% tank stance accuracy to `Accuracy total` (e.g. 0 Accuracy Rating shows 111.00% = 100 base + 1 companion/legacy + 10 stance, with "110% cap met"); other tank passives and rotational buffs remain in the Tank tab / Build analysis. DPS/heal specs keep the plain sheet (101% with 0 rating).

`tank.effective_stats()` returns `stat_breakdown` for **Defense / Shield / Absorb / Crit / Alacrity / Accuracy** with five pieces per stat, and `tank.stat_build_up_text(eff, preset_key)` prints them as a fixed-width table (Tank tab output, after the Defense/Shield/Absorb summary line; also appended to the Parse Compare profile text for the 8.0 tank build + selected preset):

```
STAT BUILD-UP (passive = before gear/rotation, no long CDs)
         passive     gear      rot    total
Defense   11.00%   +18.41%    +5.00%    34.41%
Shield    20.00%   +18.53%   +18.00%    56.53%
Absorb    24.00%   +17.79%    +4.87%    46.66%
Crit      11.00%   +18.69%    +0.00%    29.69%
Alacrity   0.00%    +7.54%    +0.00%     7.54%
Accuracy 111.00%    +0.00%    +0.00%   111.00%
  passive: Defense Lightning Reflexes 4 + Premonition 2; Shield Dark Charge 15; Absorb Premonition 4; Crit class buff 5 + legacy 1; Accuracy stance 10 + legacy 1
  rotation: Defense Discharge -5% target accuracy; Shield Dark Ward 15 + Dark Bastion 3; Absorb Dark Bulwark dynamic (avg stacks) + Redirected Wrath 2
```
(shown for the 8.0 tank build + Assassin/Darkness preset; `TANK_PRESET_NOTES` names the passive/rotation sources per class, Custom has none).

- `base` (+`passive` merged into the "passive" column) = before gear & before rotational buffs: character base (Def 5 / Shield 5 / Absorb 20 / Crit 5 / Alacrity 0 / Accuracy 100%) + class passives/stance (+6/+3/+4 Def, +15/+19/+17 Shield, +4/0/+4 Absorb) + always-on class buff (+5% crit) + legacy/companion (+1% crit & accuracy).
- `gear` = Build tab ratings: Def/Shield/Absorb rating %, Accuracy rating %, Alacrity rating %, Crit = Crit rating CC + Mastery crit (Mastery is gear + the class buff x1.05 already in the sheet).
- `rotation` = maintained / short-CD rotational buffs, no long CDs (profile `*_active`; Dark Ward/Bulwark dynamic averaged by uptime, absorbed into the remainder `total - base - passive - gear` so rows always add up exactly to the effective totals used by DTPS: `eff["defense"]`, `eff["shield"]`, `eff["absorb"]`, `eff["crit_chance"]`, `eff["alacrity"]`, `eff["accuracy"]`).
- New profile fields (all 0 in Custom; class presets set `crit_passive` 0.05 and `accuracy_passive` 0.10): `crit_passive`, `crit_active`, `alacrity_passive`, `alacrity_active`, `accuracy_passive`, `accuracy_active`. `effective_stats` now also returns `crit_chance`, `alacrity`, `accuracy` (informational for tanks: crit/alacrity/accuracy do not enter DTPS).
- **Note**: crit totals in the tank table include the live class-buff +5% crit; the Build-tab sheet / engine hydration model still models the class buff as +5% Mastery +5% damage only (plus the 1% legacy hidden bonuses), so its `Critical Chance` is 5 points lower than the tank table's Crit passive+total. `Accuracy` in the tank table adds the +10% tank stance on top of the sheet's 100% + rating + 1% legacy.

### 8.0 tank gear slot pool (fixed-stat, item rating 380)

8.0 removed armorings/mods/enhancements; gear is fixed-stat. 10 pieces carry a tertiary (2 weapons + 5 armor + earpiece + 2 implants), waist/wrists none; at 380 each piece's tertiary can be swapped Shield <-> Absorb.

| Group | Count | Values at IR 380 | Options |
|---|---|---|---|
| Tank pieces | 10 | Defense 1,064 + tertiary 876 | Shielder (Def+Shield) / Abs (Def+Absorb) |
| Augments | 14 | 147 points (Endurance 193) | Defense / Shield / Absorb / DPS tertiary (via `Aug DPS` count) / **Endurance** (old "B mod" style trade) |

- Full-tank pool = 10×1,064 Defense + 10×876 tertiary + 14×147 augments = **21,458**. Values come from the 8.0 item-page anchors (IR 352 tank piece Def 793 / tert 661; IR 412 Def 1,476 / tert 1,199; 380 interpolated 1,064 / 876); DPS/heal tertiary chunks use 918 per piece (10×918 + 14×147 = **11,238** at IR 380). `gear_pool.json` is editable; the old 6.0 pool is kept as `gear_pool_6.0.json`.
- **Endurance via augments + score mode:** each augment slot can instead be an Endurance augment (+193 End, 14 × 193 = up to 2,702 Endurance), trading Shield/Absorb (or Defense) for more health. `Score: DTPS (min)` picks the lowest damage taken (Endurance is irrelevant there because DTPS ignores health); `Score: TTL (max)` maximises time-to-live = health / DTPS, which is where the Endurance trade pays off. With the lab tank build + Darkness preset at 20k boss DPS: DTPS-optimal is 3,898 DTPS with Endurance +0; TTL-optimal takes all 14 Endurance augments (Defense 9,870 / Shield 4,050 / Absorb 4,050 / End +2,702) for 4,042 DTPS but **160.6 s TTL vs 156.9 s**. 7,480 attainable points (was 1,320 without Endurance). Picking applies the Endurance delta to the Build tab (tracked via `_gear_applied_endurance`, reset on preset load / Tank default); breakdown shows `Endurance +X`.
- Tank tab right panel: `Aug DPS` spinner + `DPS tert` combo, **Compute attainable points** enumerates every deduplicated (Defense, Shield, Absorb) point and scores each with the closed-form DTPS model; click the scatter to pick the nearest attainable point (Build tab Defense/Shield/Absorb updated, DPS stats from non-tank augments applied), breakdown lists the slot choices; **Run DPS sim with picked build** runs the engine single fight.

### Ratings annotated with percentages

`gear_pool.rating_text(stat, rating, digits=2, short=False)` prints `Defense 10,640 (17.4%)` (rating + the % that rating alone gives at L85; accuracy follows the sheet convention `100% base + rating bonus + 1% hidden`, e.g. Accuracy 3,800 -> 112.32%). Used in the picked-point slot breakdown (`Ratings: Defense ... Shield ... Absorb ...`), the DPS/heal tertiary breakdown, the GP picker note/status lines (1 decimal, short names), and the Build sheet Tank block now lists Defense/Shield/Absorb Rating with their from-rating %.

### Defense floor (8.0 tank pieces) and the melee sweep

- `tank.defense_floor()` = piece count x piece Defense from `gear_pool.json` = 10 x 1,064 = **10,640** at IR 380. Tank pieces always carry Defense (Power is replaced; 380 customization only swaps Shield <-> Absorb), so Defense cannot be traded to zero.
- `optimize_split`, `melee_sweep` and `tank_manifold` all keep Defense rating >= floor (`defense_floor_rating=0` disables it for comparison). Manifold x-axis starts at the floor; sweep header shows `Defense floor 10,640`; the DTPS output lists the floor.
- Melee sweep (m = 1.0 -> 0.1, best D/S/A from pool): with the lab tank build + Darkness preset every m row lands at ~Def 9,871 / Shield 5,007 / Absorb 5,150 — the fixed pieces already take Defense past its half-value rating, so the flexible pool goes to Shield/Absorb regardless of m; only the color/squish changes with m. (Before the floor it returned Defense ~0, which is not attainable in 8.0 gear.)

### Ternary (triangle) plots

- **Tank tab extras:** an **Endurance augments** slider (0–14) slices the attainable points to that exact number of Endurance augments (defaults to the best point's count on Compute), so you see the Defense/Shield/Absorb triangle for a fixed endurance spend; the slice's own best is starred and clicks pick from the slice. A **Zoom to points** checkbox (on by default) fits the triangle viewport to the displayed points (title shows `End augs k/14 (N pts) (zoomed)`); edge axis titles (`Defense %` / `Shield %` / `Absorb %`) are clamped to the visible edge segment and, if an edge is off-screen, an `Axes: Defense % (bottom-left) | Shield % (bottom-right) | Absorb % (top)` note is drawn in the corner. Both the gear-point and manifold views honour it.

- **Tank tab**: the plot is a ternary simplex for **Defense (bottom-left) / Shield (bottom-right) / Absorb (top)** at the current pool (additive 20% gridlines, edge tick labels, 100% corner labels). With attainable points computed it is a DTPS-colored scatter (click to pick nearest); otherwise the DTPS manifold grid is drawn on the triangle via triangulation (`matplotlib.tri.tripcolor`). Green square = current build, cyan star = best, white ring = picked.
- **DPS/Heal Gear Picker**: new `Plot` selector (`Ternary (3 stats)` default / `X-Y scatter`). The ternary triangle plots **Critical / Alacrity / Accuracy** for DPS and **Critical / Alacrity / Power** for Heal, colored by predicted DPS/HPS, with best star, current-build square, picked ring and click-to-pick in triangle space. X/Y stat combos still drive the X-Y scatter mode.
- Helpers in `lab/ui.py`: `tern_xy(fa, fb, fc)` (barycentric -> equilateral xy), `_ternary_point(vals)`, `_ternary_frame(ax, labels, zoom=...)` (outline, gridlines, ticks, edge axis titles, zoom note). The Heal triangle's Power axis is the augment Power share only (build Power minus `base_stats["Power"]`) so the current-build square coincides with the picked ring; tank/DPS use the raw ratings (they sum to the pool).

## Parse Compare (Parsely parse ingestion)

- **Source**: Parsely parse-view HTML (`/parser/view/<log>/<entry>/<pov>`), either saved from the browser
  (**Open HTML file...**) or fetched by link (**Load link**). `lab/parsely_fetch.py` uses Scrapling's
  `StealthySession` (headless Chromium + Cloudflare solving, because parsely.io is behind a managed
  challenge) and logs in with the account stored in `%LOCALAPPDATA%\hermes\swtor-lab\parsely\creds.json`
  (browser profile in `...\parsely\profile`, so clearance/cookies persist; never stored in the repo).
  A fetch takes ~35 s the first time. Members-only parse pages return the login page anonymously.
- **Parsing** (`lab/parse_ingest.py`, tkinter-free): overview meta (point of view, class/discipline, gear
  rating, duration, APM), the Damage Received total + per-ability table (hits, damage, DTPS, def%, shield%,
  absorbed), the 30-second window table (`windows`), and the Log View rows involving the viewed player:
  per-ability hit cadence (activations, hits/activation, interval median/regular, dodge/miss/resist/shield
  outcomes). The Damage Received table is authoritative for totals; log rows are used for roll-level
  cadence (Parsely's log `<raw>` value is not pre-mitigation damage for taken hits).
- **Fight profile**: weights by school (`kw_named/kw_bland/kf/ef/ew`) from the damage or hit share;
  `kw_bland` = fraction of M/R K/E from basic `Melee Attack`/`Ranged Attack` rows (auto-inferred, editable
  "M/R bland share"); `dw_swing`/`dw_hits` from the main M/R K/E ability's logged burst cadence (Nefra:
  3.10 s x 3 Twin Attack hits); class preset from the parsed class. Parsely's "God" untyped rows are folded
  into `kw_named`. `boss_dps` is calibrated so the 8.0 reference tank build (`builds.TANK_BUILD`, 380) takes
  exactly the parsed DTPS under the profile (`anchor_profile`); candidates are then ranked against a real
  fight instead of a generic 75/25 profile. This is a closed-form approximation - the anchored absolute
  DTPS depends on the reference build choice, relative ranking does not.
- **Comparison** (`lab/parse_compare.py`): `FightContext`, `class_compare_rows` (Build tab build or
  8.0 tank build x Darkness/Immortal/Shield Tech), `gear_pool_rows` (all attainable 8.0 tank points scored
  for the fight; adds best-DTPS and best-TTL rows). Note: the Tab's anchor is always the 8.0 tank build for
  the parsed class, so the parsed reference row equals the parsed DTPS. Sample parse for tests/demo:
  `docs/parses/nefra_1334656_swaggy_fuel.html` (Swaggy Fuel, PT Shield Tech 359, Nefra 8M MM, 22,304 DTPS,
  5m 27.8s).

### Tank HP timeline (Parse Compare -> "Tank HP timeline" sub-tab)

`lab/hp_track.py` (domain, tkinter-free) rebuilds the tank's HP curve for a parse:

```
HP(t) = max_hp + sum(effective heals up to t) - sum(damage received up to t), clamped to [0, max_hp]
start HP = max_hp (pulled at full); heals clamp at max_hp; damage floors at 0;
Event : Death forces HP to 0 until Event : Revived (heals while dead are ignored).
```

- **Data source**: the parse's Replay pane (`display-container` blocks, structured
  `<div class="item" data-time data-value [data-effective]>` items): `damage-received-container`
  (356 items on the Nefra sample = hits taken, `value` includes the absorbed part) and
  `healing-received-container` (532 items on the sample, `data-value` raw vs `data-effective`
  effective after overheal). Damage and healing totals match Parsely's own tables (heals 9,032,013
  raw -> 6,820,022 effective; damage replay 7,368,755 vs table 7,311,985 - the 56,770 gap is the
  killing blow's overkill, see below). **Static Barrier absorption is credited as a
  healing-received entry** (e.g. Twin Attack 19,551 at 326.114 s + Static Barrier 19,551 effective),
  so the raw damage value + all healing entries net out correctly.
- **Deaths / revive / overkill**: Log View `Event : Death` / `Event : Revived` rows for the viewed
  player. The killing blow is logged as `N ~M` (M = remaining HP); at the death timestamp the
  replay `value` is still the full hit, so the overkill `N - M` (56,770 on the sample: `184608 ~127838`)
  is subtracted when calibrating max HP.
- **Max HP** resolution: explicit `Max HP` entry -> `user`; else the first death:
  `cumulative (damage - heals) at the death - overkill` -> `death` (sample: drawdown 778,531 -
  56,770 = **721,761**; the timeline never rises above max HP before the death - cumulative heals
  stay <= cumulative damage, min margin 9 HP at 13.2 s where an overheal tick lands); else
  `ceil(max cumulative drawdown / 1000) * 1000` -> `estimate`. `Use Build tab health` fills the
  entry with the current Build tab sheet health and recomputes.
- **Statistics** (`res["stats"]`): time-weighted over [0, duration] (HP is a step function between
  events): min (+time), max (+time), mean, sd, each also as % of max HP. Sample: min 0 @ 314.1 s,
  max 721,761 @ 0.0 s, mean 582,196 (80.7%), sd 150,875 (20.9%).
- **Largest drops** (`res["drops"]`): per event timestamp, net HP fall = HP before - HP after the
  timestamp's events (damage processed before heals at the same timestamp, so a Static Barrier
  absorption logged as healing cancels the hit it absorbed). Each drop: `t`, `drop`, `hp_before`,
  `hp_after`, `pct_max`, `death`, `causes` (damage abilities: hits, total, per-hit amounts),
  `heals` (healing at the same timestamp), `damage_total`. Sample #1: 314.1 s -415,614 (57.6% max)
  415,614 -> 0 DEATH, Twin Attack x3 472,384 (184,608 + 103,168 + 184,608), overkill 56,770 trimmed;
  #4: 256.8 s -140,896 (19.5%), Twin Attack 184,608 offset by Static Barrier 43,712 at the same time.
- **UI**: Parse Compare now has sub-tabs `Build compare` (previous layout) and `Tank HP timeline`
  (`_build_tab_parse_hp`, `_recompute_hp_timeline`, `_use_build_health_for_hp`, `_draw_hp_chart`):
  Max HP entry + buttons + model note, HP step chart (`figures["hp"]`; max HP dashed, mean dotted,
  death red / revived green vlines, top-3 drop annotations, y axis in k), and a monospace text box
  with `hp_track.summary_text(res)` (header, fight totals, max HP + calibration, stats line,
  LARGEST HP DROPS table). The timeline is built automatically when a parse loads
  (`_on_parse_loaded` receives `(html, parsed)` from the load/fetch jobs).
- **Caveats**: heals after `Revived` restart from 0 HP (the game's revive HP grant is not in the log);
  absorbed parts of a hit that are not Static Barrier entries (shield absorb) stay in the damage
  value (~1.7% of damage on the sample); damage rows with value 0 (dodge/miss) are skipped.

## Healing (engine extension)

`SwtorSim/src/swtorsim/healing.py` (new) + hooks in `abilities.py`, `combat_curves.py`, `setup.py`, `entities.py`, `metrics.py`:

```
heal = healing_power_coefficient * bonus_healing
     + uniform(shp_min, shp_max) * standard_healing(level)
     + uniform(amount_min, amount_max) + amount_percent * target_max_hp
crit: chance = Critical Chance (with >100% overflow), multiplier = 1 + Critical Modifier
```
Verified exactly against the formula: Corruption/Innervate at L85 (bonus healing 8,535.9, shp 0.05) = 8,535.9 + 0.05*140,160 = 15,544,
crit 15,544 * 1.6257 = 25,270 - both appear verbatim in the engine log. 40 s Corruption heal rotation: ~8,560 HPS (single seed).
Limitations: overheal, absorb shields (Static Barrier), healing-taken buffs and heal-triggered procs are not modelled;
ground/AoE heals tick on the dummy and count as healing done. Heal rotations ship in
`SwtorSim/data/rotations/{sorcerer/corruption,operative/medic,mercenary/bodyguard}/*_Heal_Rotation.json` and are first-pass
priority lists to refine.

## Engine provenance and edits

- `SwtorSim/`: vendored from github.com/Rasoubar/SwtorSim (GPL-3.0) + the 8.0 live extracted dataset from `dist/swtorsim_assets.zip`
  (48 disciplines, ~1,700 abilities, gear/tacticals/legendaries/relics). The engine's own `CHANGELOG.md`/`TODO.md` stay at the repo root.
- Engine edits: healing support only (above). A `run.pyw` + `.vbs` launcher and the `lab/` package are this project's code.
- Running a spec whose run config has no direct entry mirrors the Imperial config and rotation into
  `SwtorSim/data/run_config/custom/` and `SwtorSim/data/rotations/custom/` on first use.
- Missing/empty shipped rotations (e.g. Shieldtech, Annihilation) fall back to the first rotation file found for the spec; the UI shows a WARN line.

## Tests

```
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```
Covers: level-85 sheet vs engine values, inverse DR roundtrip, GCD tiers, build mapping, 48-spec codex + preset lookup,
closed-form profile recovery (synthetic linear model with w=0.5, pool-constrained grid), tank monotonicity + manifold optimum,
Parsely parse ingestion (meta/rows/cadence/weights on the bundled Nefra 8M MM sample), Parse Compare
and the HP timeline (max HP from the death event, time-weighted stats, largest drops + causes)
(anchor calibration, class comparison rows, gear-pool rows), and the stat build-up (passive
before gear for all six stats, row sums, gear/rotation moves, table format). 55 tests total.
`tests/manual_e2e.py` drives the real Tk app end to end (single DPS, Monte Carlo, manifold profile+grid, tank, heal) in ~30 s.

## Known limitations / next steps

- Heal rotations are starters; per-spec rotations/tacticals/implants for every spec need content work.
- Tank tab does not consume the engine's discipline passives (base defense/shield bonuses are editable via Base Defense and the ratings; the Tank default build includes the 8.0 tank templates).
- Manifold accuracy (calibration report, 300 s, default build): mean |err| 1.60%, median 1.21%, max 8.47%.
  Residual sources: accuracy drops cascade through proc-dependent rotations (hit term is linear: Arsenal
  accuracy -1500 +8.47%, Lightning accuracy -> 0 +6.53%); alacrity extremes change cooldown/proc
  alignment (Panel ratios wiggle a few %); single 2-clock time factor cannot capture those.
- Sniper Marksmanship's vendored rotation (`Marksmanship_Rotation.json`, fixed sequence) deadlocks at several
  alacrity ratings (e.g. 4,548 and >=7,000 rating at 300 s) - the engine reports `permanent_stall`; its w
  panel has only 1 valid point (`w_reliable=False`) and alacrity predictions are not trustworthy for MM.
- Preset `stats_override` (Arsenal, Lightning, Carnage run configs pinned Crit/Alac) is now stripped in
  `simcore._build_config_dict`; without that the Build-tab stats were partially ignored for those specs.
- Heal model uses the same two-clock time factor (multi-point w panel); Corruption w = 0.342.
- Mirrored presets are regenerated only when `SwtorSim/data/run_config/custom/` is cleared; delete those files to re-mirror.

## IR-dependent default builds

The Build tab's **8.0 default build — item rating & GCD** panel selects an item rating
(352–412, step 2; live 8.0 range 352–380, 382–412 PTS/future) and a generated default build (`tank_1.5`, `tank_1.4`,
`tank_1.4_zeal`, `tank_1.5_balanced`, `dps_1.5`, `dps_1.4`, `dps_1.3`, `dps_pvp_1.4`,
`heal_1.5`, `heal_1.4`, `heal_1.3`). `lab/ir_builds.py` regenerates Mastery/Endurance/Power/
F-T Power, Armor, tertiary pool and GCD/accuracy targets from the 8.0 per-slot budget
(10 tertiary pieces × 694–1,255 + 14 augments × 147; clean pool 11,238 at IR 380, 14,608 at IR 412; live 8.0 cap is 380). Legacy/saved
presets remain in **Saved / legacy presets**; `builds.DEFAULT_BUILD`/`TANK_BUILD` constants
are kept unchanged for existing calibration tests.

## Simplified forum post

`docs/forum_post_8_0_simple.md` is the short public write-up: core assumptions, how to use
the app, target-debuff defaults, tank/heal/DPS caveats and the DPS-vs-parse explanation. The
longer equations/provenance version remains `docs/forum_post_8_0_stats.md`; both are included
in the sanitized source/dist builds.

## Sanitized distributable builds

Two whitelist-based packaging scripts create sanitized shareables under `dist/` (gitignored):

```
.venv\Scripts\python.exe tools\build_dist.py        # sanitized source tree + source zip
.venv\Scripts\python.exe tools\package_windows.py   # PyInstaller one-folder Windows app + zip
```

- `dist/SWTOR-8.0-Lab-Source.zip` (~6 MB): runnable source; needs Python 3 with
  `requirements.txt` (`START_LAB.bat` or `pythonw run.pyw`). Contains only runtime `lab/`,
  `builds/`, needed `SwtorSim` code/data (no `hashes.bin`, no `live_prev_800`),
  `docs/spec_data_8_0_0c`, build catalogues, `docs/jedipedia_tacticals.json`, and an
  **anonymized** boss survey (player/page-player fields and raw parse HTML removed).
- `dist/SWTOR-8.0-Lab-Windows.zip` (~49 MB, 128 MB extracted): PyInstaller `--onedir --windowed`
  app (`SWTOR 8.0 Lab.exe` + `_internal/`, `README_FIRST.txt`); no Python or install needed.
- Both trees carry a `DIST_BUILD` marker. In public builds `lab/dist_info.py` sets
  `IS_PUBLIC_BUILD`; the Parse Compare **Load link** button is disabled (no Parsely login/scraper
  dependency), the bundled sample parse is disabled, and status text tells users to open their
  own saved Parsely HTML file.
- Build scan (`tools/build_dist.py` + `tools/package_windows.py`): fails if any known survey
  player handle, local project/Windows path, raw parse link, raw HTML, `creds.json`, log or
  excluded folder is present. `dist/MANIFEST.json` records the Windows zip SHA-256.
- Packaging requires PyInstaller in the build venv (`uv pip install --python .venv/Scripts/python.exe pyinstaller`).
  `run.pyw` calls `multiprocessing.freeze_support()` and supports `SWTOR_LAB_SELFTEST=<json path>`
  for a headless smoke test of the packaged exe.
- Git-ready sanitized repository: `.venv\Scripts\python.exe tools\export_git_repo.py` creates
  `dist/SWTOR-8.0-Lab-Git/` (fresh `main` branch, one commit, no private history/remote) plus
  `dist/SWTOR-8.0-Lab-Git.bundle`; upload/push requires your GitHub account (no remote is set).
