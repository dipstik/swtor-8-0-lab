# SWTOR 8.0 (Level 85) Tank / Heal / DPS Workbench — simplified guide

**TL;DR:** a free, portable desktop workbench for 8.0 theorycrafting: level-85 character sheet, tank DTPS/EHP/TTL, healer HPS, DPS simulation + closed-form DPS manifold, gear-budget picker, and parse comparison. Download the zip, extract it, double-click the exe. No install and no game client needed.

- Windows portable build: **[SWTOR-8.0-Lab-Windows.zip (48.8 MB)](https://github.com/dipstik/swtor-8-0-lab/releases/download/v1.0/SWTOR-8.0-Lab-Windows.zip)**
- Source build: **[SWTOR-8.0-Lab-Source.zip (6.2 MB)](https://github.com/dipstik/swtor-8-0-lab/releases/download/v1.0/SWTOR-8.0-Lab-Source.zip)**
- Git repository / release page: **[github.com/dipstik/swtor-8-0-lab](https://github.com/dipstik/swtor-8-0-lab)**
- Full equations, calibration tables and data provenance: **[detailed write-up](https://github.com/dipstik/swtor-8-0-lab/blob/main/docs/forum_post_8_0_stats.md)**

---

## Definitions & variables

### Gear and general terms

| Term | Meaning |
|---|---|
| **IR** | Item Rating — gear tier. Live 8.0 range is **352–380**; this model includes anchors up to **412** (382–412 are PTS/future item data). |
| **GCD** | Global Cooldown — base **1.5 s**, reduced by Alacrity; instant GCDs round in 0.1 s steps. |
| **Zeal / Fortune** | Guild set perks: **+5% Alacrity** / **+5% Crit chance**. Off by default; disabled in Master Mode Ops and PvP. |
| **Tertiary stat** | 8.0 fixed-gear stat line: Crit / Alacrity / Accuracy for DPS and healers; Shield / Absorb on tank pieces. 10 core slots carry one. |
| **Augment** | 14 sockets; **147 rating** each at the 8.0 tier (or 193 Endurance). |
| **Armor weight multiplier** | Scales the heavy reference armor to the class weight: Assassin/Shadow light **0.52967**; Juggernaut/Powertech heavy **1.0**. |
| **Accuracy cap** | **110% total** = **2,862** Accuracy Rating with companion/legacy base (101% at 0). Tank stance adds +10%, so 0 rating = **111%**. |
| **Alacrity GCD quanta** | 1.4 s = **2,182**; 1.3 s = **5,770**; 1.2 s = **14,376** without Zeal; with **+5% Zeal**: 595 / 3,409 / 8,815. |
| **Mastery / Power / F-T Power** | Offensive stats. `Mastery_buffed` includes the class +5% Mastery buff. Force/Tech Power adds to Power for Force/Tech abilities and healing. |
| **Bonus damage / healing** | Sheet values: bonus damage = `0.20 × Mastery_buffed + 0.23 × Power (+ F-T Power)`; bonus healing = `0.14 × Mastery_buffed + 0.17 × Power (+ 0.17 × F-T Power)`. |
| **Endurance** | `HP = base HP + 14 × Endurance`. |
| **Defense / Shield / Absorb** | Defense = chance to avoid M/R attacks; Shield = chance to shield an attack; Absorb = fraction of damage removed when shielded. |
| **DR** | Damage Reduction — armor DR plus passive/active generic/class DR. |
| **SHP** | Standard Health Percent — blueprint coefficient (`standard_health_percent_min/max`) multiplied by level-standard healing (`140,160` at level 85) for heals, or standard damage for attacks. |
| **7 dummy debuffs** | Operation Training Dummy target bundle: Sundered −20% armor; Beat Down/Marked/Vulnerable/Susceptible +5% melee/ranged/Force/Tech taken; Assailable +7% I/E; Overwhelmed +10% AoE. Only Sundered is a general 8.0 boss debuff. |
| **M/R / F/T / K/E / I/E** | Melee/Ranged, Force/Tech, Kinetic/Energy, Internal/Elemental. |

### DPS and heal model symbols

| Symbol | Meaning |
|---|---|
| `DPS(stats)` / `HPS(stats)` | Model output for a stat block. |
| `X(stats)` | Effective offense scalar: `0.20 × Mastery_buffed + 0.23 × Power`. |
| `G(stats)` | Relative throughput factor: `(1 + crit_chance × crit_modifier) × hit(accuracy) / T(alacrity)`. |
| `G / G_ref` | `G` divided by the same value at the reference build — normalizes the model to the calibration point. |
| `ref` | Reference build used to fit/normalize a profile; `X_ref`, `G_ref`, `DPS_ref`/`HPS_ref` are those values at the reference build. |
| `A`, `B` | Linear fit of DPS/HPS against `X`: `A = dDPS/dX`, `B = DPS_ref − A × X_ref`. |
| `T(alacrity)` | Blended time factor: `w × GCD(alac) + (1 − w) × cast_clock(alac)`. |
| `w` | Alacrity clock weight fitted per spec: `w = 1.0` instant-heavy (pure GCD), `w = 0.0` cast-heavy (smooth cast clock). |
| `GCD(alac)` / `cast_clock(alac)` | Instant GCD rounded up to 0.1 s / cast-channel clock rounded to 0.01 s in the closed form. |
| `hit(acc)` | `clamp(acc_total − 0.10, 0, 1)`; the 0.10 is the assumed 10% target defense. |
| `uniform(shp_min, shp_max)` | Random roll of the ability's SHP coefficient range on each cast. |
| `healing_power_coefficient` | Ability coefficient multiplying your sheet **bonus healing**. |

### Tank and parse symbols

| Symbol | Meaning |
|---|---|
| `boss_dps` | Assumed incoming **pre-mitigation** boss DPS. Default **60,000** (rounded from the 8.0 MM parse mean 55,803; per-boss 42k–69k). Tables scale linearly with it. |
| `squish` | Fraction of incoming pre-mitigation damage that gets through all defenses; `DTPS = boss_dps × squish`. |
| `DTPS` / `EHP` / `TTL` | Damage taken per second / Effective HP (`health / squish`) / Time to live (`health / DTPS`). |
| `sigma` (σ) | Standard deviation of `squish` over hit outcomes; `sigma_dtps = boss_dps × sigma`. |
| `d`, `s`, `a`, `r` | Defense chance, Shield chance, Absorb fraction, Force/Tech resist chance. |
| `kw_named` / `kw_bland` | Named M/R K/E attacks / basic (bland) M/R K/E swings. Basic swings get an extra 10% defense: `d + 0.10`. |
| `kf` / `ef` / `ew` / `god` | F/T K/E / F/T I/E / M/R I/E / untyped damage shares. |
| `fn`, `fb` | Named and basic fractions of the M/R K/E bucket. |
| `dr`, `dr_k`, `dr_e`, `dr_w`, `dr_f` | Generic DR and per-school DR: K/E, I/E, M/R, Force/Tech. |
| `p_glance`, `lambda` | Dark Ward glance probability per hit and glance event rate per second (`lambda = hits × p_glance / swing`). |
| `n_eff`, `d_eff` | Effective Dark Ward charges and duration after Dark Bastion refunds. |
| **Pre-mitigation estimate** | Recorded damage received divided by the reference-build model squish for that damage bucket. It is a model estimate, not a logged tooltip. |

## How to use the app

1. Download `SWTOR-8.0-Lab-Windows.zip`, extract the **whole folder**, and double-click **`SWTOR 8.0 Lab.exe`**.
   Keep `_internal` next to the exe. First launch may take a few seconds.
   Windows may show a SmartScreen prompt because the exe is unsigned: **More info → Run anyway**.
2. **Build & Sheet**
   - Pick your discipline at the top.
   - In **8.0 default build — item rating & GCD**, choose **Item rating** (**352–412**, step 2; live 8.0 range 352–380, 382–412 are PTS/future ratings) and a build: `tank_1.5`, `tank_1.5_balanced`, `tank_1.5_crit`, `tank_1.4`, `tank_1.4_zeal`, `dps_1.5`, `dps_1.4`, `dps_1.3`, `dps_pvp_1.4`, `heal_1.5`, `heal_1.4`, `heal_1.3`, `heal_1.2`. Selecting either dropdown loads the generated build immediately; tick **Guild Zeal (+5% Alacrity; off in MM Ops/PvP)** to lower Alacrity targets and move the saved rating into Crit.
   - Builds are regenerated from the 8.0 item budget at that IR (10 tertiary pieces + 14 augments × 147; armor, Mastery, Endurance, Power and GCD targets scale with IR).
   - Use **Save build...** next to the build selector to export the current build as JSON. Legacy preset builds have been removed.
   - Edit gear ratings on the left; the sheet and build analysis update automatically.
   - Use the discipline tree dropdowns and Tactical / Legendary / Relic dropdowns to change the loadout. The blue description lines explain the selected gear preset, tree option and item.
   - **Save build** writes a JSON you can keep/share.
3. **DPS Sim**
   - Choose the discipline, rotation, duration and seed.
   - Under **Raid debuffs on target**, choose **All 7 (dummy standard)** (default), **Sundered only (8.0 raid)**, or **None**. The result header shows the target mode used.
   - **Run Single** gives one fight + ability breakdown. **Run Monte Carlo** runs multiple seeds and reports mean/median/std/min/max.
4. **DPS Manifold**
   - Closed-form DPS grid over two stats; **hold pool constant** or **pin** a stat (e.g. Accuracy 2,862 = 110%) as needed.
   - Press **Compute manifold/profile**, then click the plot to pick a point and write it to the Build tab.
   - **Mute long CDs (keep resource CDs)** is on by default for the sustained model. Optional **Simulation grid** mode runs real engine fights per cell.
5. **Tank**
   - Choose a class preset (`Generic`, `Assassin / Darkness`, `Juggernaut / Immortal`, `Powertech / Shield Tech`).
   - The default fight is **60,000 incoming pre-mitigation DPS, 75% bland melee/ranged kinetic/energy**; edit the profile fields for your own scenario.
   - Shows squish, DTPS, EHP, TTL and confidence band, plus a rating sweep. **Apply 8.0 build** overlays the Build-tab class build state.
6. **Heal**
   - Pick a healer and heal rotation; start from **Heal default (0 accuracy)**.
   - Reports HPS mean/median/std and per-ability healing. Same numbers apply to Republic mirrors.
7. **DPS / Heal Gear Picker**
   - Explores the gear-budget pool for the active spec and fight; **Role** follows your discipline automatically.
8. **Parse Compare**
   - **Open HTML file...** with a Parsely parse page you saved yourself to compare tank builds for that fight, see the HP timeline, and inspect the **Boss timer table** (anonymous aggregate rows).
   - In the public build, **Load link** and the bundled sample parse are disabled; no credentials or player parses are included.

---

## Core assumptions (read these before quoting numbers)

### General

- **Level 85 / update 8.0 only.** All ratings use the 8.0 combat curves (alacrity/accuracy k = 3.2, crit k = 2.41, defense k = 5, shield k = 2.079, absorb k = 2.189; armor DR denominator uses 389.99 × level + 800).
- **Closed-form models are calibrated approximations, not official game formulas.** DPS manifold calibration: 57 cases across 6 specs + Corruption heal, 300 s Monte Carlo reference runs, mean |error| ~1.0%, median 0.40%, worst ~12.7% (accuracy-floor/proc-cascade cases). Results outside the calibrated range, short burst windows, or unusual rotations can differ more.
- **Gear reference / IR defaults:** the IR dropdown generates builds from 8.0 item-page anchors (352–412): IR-380 clean template = 10 tertiary pieces × 918 + 14 augments × 147 = **11,238** tertiary pool (IR 352: 10 × 694 + 2,058 = **8,998**; IR 412: 10 × 1,255 + 2,058 = **14,608**). Heavy armor **11,798 → 12,728** across IR 352→380 and **13,791** at IR 412 (medium 9,547 / light 6,742 at 380). Live 8.0 caps at IR 380; 382–412 are PTS/future item data included for future-proofing. The old fixed `DEFAULT_BUILD` upstream blueprint carries 11,903 tertiary; the IR-generated builds use the item-page template. Enter your real character-sheet armor on the Build tab if it differs.
- **8.0 fixed-stat tank pieces:** 10 pieces carry one tank tertiary; only the 14 augments (147 each) can hold Crit/Alacrity. The IR-generated default uses the 8.0 item-page anchors at IR 380: tank piece Defense ≈ 1,064 + tertiary ≈ 876 (**10,640 Defense floor**; `tank_1.5_balanced` = 10,640 / Shield 5,409 / Absorb 5,409). The legacy `TANK_BUILD` template uses 987 + 810 (9,870 floor; balanced 9,870 / 5,079 / 5,079). 0 Accuracy Rating is 111% in a tank stance (101% base + 10% stance).
- **Blue descriptions:** tank tree options use hand-written model notes for all 72 options; DPS/heal tree options are auto-summarized from 8.0.0c effect data where available (and say so when not); tactical tooltips are the in-game item text; legendaries use parsed-effect summaries; relics use on-use/on-hit notes.

### Tank model

- **“No cooldowns, just perfect execution.”** Maintained rotational buffs/debuffs are always on; stacking/windowed effects are time-weighted; long-cooldown defensive cooldowns are **excluded**. Group raid cooldowns (Bloodthirst, Predation, Supercharged Celerity, Ballistic Shield, etc.) are not modeled.
- Default fight: **60,000 pre-mitigation DPS** (rounded from the 8.0 MM parse mean 55,803; per-boss means 42k–69k), **75% bland melee/ranged kinetic/energy**, with the rest split as named attacks / Force-Tech according to the class profile. Change these fields to test other boss profiles.
- Armor is `Build Armor Rating × armor_weight_mult × (1 + class armor multiplier)` — Darkness light multiplier 0.52967 (effective DR 33.18% at reference), Juggernaut/Powertech heavy 1.0 (effective DR 39.82%).
- Tank accuracy: 110% cap is met with **0 Accuracy Rating** because of the +10% tank stance; the sheet shows 111% with companion/legacy base.
- Reference sanity check at the **60k** default (75% bland, legacy `TANK_BUILD`; generic vs class presets): DTPS ~30,540 generic; Assassin/Darkness ~16,404; Juggernaut/Immortal ~15,640; Powertech/Shield Tech ~17,205. `Tank_Balanced_NoAlac` is the balanced reference variant.

### DPS model

- **Target debuffs:** default is the **7-debuff Operation Training Dummy bundle**: Sundered −20% armor; Beat Down +5% melee taken; Marked +5% ranged taken; Vulnerable +5% Force taken; Susceptible +5% Tech taken; Assailable +7% internal/elemental taken; Overwhelmed +10% AoE taken. In general 8.0 raid content only **Sundered** has practical 100% uptime from class rotations; use **Sundered only** for a real-raid estimate, or **None** for raw dummy/baseline checks. Disabling dummy Sundered does **not** turn off Sundered applied by your own rotation.
- **Rotations are the stock SwtorSim rotation files** (plus mirrored Republic/custom files). The closed-form sustained manifold mutes long cooldown abilities (>30 s) by default with the **Mute long CDs (keep resource CDs)** toggle; engine Sim runs execute the rotation as written.
- **Closed-form DPS** uses `DPS ≈ G/G_ref × (A × X + B)` where X = Mastery/Power-effective plus the fitted alacrity/crit terms; it **does not model crit-driven extra casts/resets** for specs with strong crit feedback (Deception, Hatred, Vigilance, Vengeance, Sharpshooter, Rage/Focus). Use simulation mode for those when crit-sensitive.
- **Accuracy cap:** 110% needs **2,862** Accuracy Rating at level 85. **Alacrity GCD quanta:** 1.4 s at 2,182; 1.3 s at 5,770; 1.2 s at 14,376 (with guild Zeal +5%: 595 / 3,409 / 8,815). Zeal is a checkbox in the IR build panel and lowers the Alacrity rating needed, moving the saved budget into Crit.
- **DPS vs dummy parses:** the sim is an ideal-uptime, perfect-rotation sustained model at the listed stats; real parses include gear/consumable/uptime/crit variance and 10M-dummy kill-time timing. Example from the local leaderboard: top Powertech/Advanced Prototype dummy parse = 50,325 DPS at 199 s; sim at the same duration = 53,905 (+7.1%), and at fixed 120 s = 57,808. Use the sim for relative build/stat decisions, not as a guaranteed parse score.

### Healer model

- Heals cannot miss and healer pieces cannot roll Accuracy: use **0 Accuracy Rating** (`heal_1.3` at IR 380: Crit 5,468 / Alac 5,770 / Acc 0 → crit 37.04%, alacrity 15.39%, GCD 1.3 s; with Zeal, 3,409 Alac / 7,829 Crit; `heal_1.2` + Zeal uses 8,815 Alac / 2,423 Crit for 1.2 s GCD).
- HPS model ignores overheal, absorb shields and heal-triggered procs; ground/AoE heals tick on the dummy and count as healing done.
- Rotation benchmark caveat: the engine does **not** apply healer tree passives (Bodyguard/Medicine/Corruption tree choices show no HPS sensitivity), so do not use the heal tree options to rank healers. Republic healers are numerically identical to their Imperial counterparts.

### Parse data and provenance

- Boss timer / pre-mitigation tables use **21 anonymous tank-POV parses across 7 8.0 Master Mode bosses**; no player names, log links or raw parse pages ship with the app.
- **Pre-mitigation DPS/DTPS are model estimates**, not logged tooltips: recorded damage received is divided by the reference-build (IR 380) model squish per damage bucket. They are intended for relative boss profiling only.
- DPS/heal/tank models were calibrated against SwtorSim 8.0 live blueprints; item tooltips for tacticals come from public Jedipedia item pages; full formulas, calibration tables and boss profiles are in the detailed write-up.

---

## Credits and disclaimer

- Built on **[SwtorSim](https://github.com/Rasoubar/SwtorSim)** by Rasoubar and contributors (GPL-3.0; license and credits included in the download). The portable app is an unofficial fan-made theorycrafting tool, not affiliated with BioWare, Electronic Arts or Lucasfilm.
- Numbers are offered for discussion and build comparison — **find my errors** and post corrections/repro cases in the thread. Tank assumptions and dummy-debuff defaults are deliberate; use the toggles/fields for your own scenario.
