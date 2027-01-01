# 8.0 DPS, Heal & Tank Stats (Level 85)

**8.0.0c · level 85 · equations, assumptions, and where the numbers came from**

This is a stat/model reference for DPS, healers and tanks in 8.0. It started as a tank model (in the spirit of the old 6.0 tank stats thread) and grew to cover the DPS closed-form manifold and healer HPS model from the same workbench. Every equation, preset and validation number below is traceable to the 8.0.0c client data, the open-source SwtorSim engine, and 8.0 Master Mode tank parses.

Please find my errors — corrections and gearing assumptions of interest are welcome.

---

## TL;DR / quick answers

- **DPS**
  - **110% accuracy needs 2,862 Accuracy Rating** (with the +1% companion/legacy hidden bonus already in the sheet). 0 rating = 101%.
  - Alacrity is quantised on the GCD: **1.4 s @ 2,182 · 1.3 s @ 5,770 · 1.2 s @ 14,376** rating without guild Zeal; with **+5% Zeal** those drop to **595 / 3,409 / 8,815**.
  - Mastery and Power are close on bonus damage (`0.20 × buffed Mastery` vs `0.23 × Power`); which one wins depends on your spec's crit/proc response. Use the manifold or gear picker per spec rather than a single universal split.
- **Healers**
  - **Accuracy Rating should be 0.** Heals cannot miss, and healer gear cannot roll Accuracy. 0 rating gives 101% total (base 100% + companion 1%); the 110% target does not apply to heals.
  - Example IR-380 clean build: **`heal_1.3` = Critical 5,468 / Alacrity 5,770 / Power 0 / Accuracy 0** → crit **37.04%**, alacrity **15.39%** (GCD 1.3 s). Tick **Guild Zeal (+5% Alacrity)**: the same 1.3 s GCD needs only **3,409** Alacrity, freeing **2,361** rating for Crit (**Crit 7,829**, crit **40.97%**). `heal_1.2` + Zeal uses **8,815** Alacrity / **2,423** Crit to reach **1.2 s GCD** at IR 380; without Zeal, 1.2 s needs 14,376 rating and is only reachable at IR 412 (pool 14,608 → Crit 232).
- **Tanks**
  - You get **111% accuracy with 0 Accuracy Rating** in a tank stance: 100% base + 10% stance (Dark Charge / Soresu Form / Ion Gas Cylinder) + 1% companion/legacy → 110% PvE cap met.
  - The legacy `TANK_BUILD` template uses tank piece **Defense 987 + Shield/Absorb 810** (10-piece floor **9,870**; balanced 9,870 / 5,079 / 5,079). The IR-generated IR-380 default uses the 8.0 item-page anchors: **Defense ≈ 1,064 + tertiary ≈ 876** (floor **10,640**; `tank_1.5` = Def 12,698 / Shield 4,380 / Absorb 4,380; `tank_1.5_balanced` = 10,640 / 5,409 / 5,409).
  - **Crit does not enter DTPS/EHP/TTL.** On the 60k sample profile at IR 380, trading 2,058 Defense for Crit (`tank_1.5` → `tank_1.5_crit`: Defense 12,698 → 10,640, Crit 0 → 2,058) makes DTPS **~1.8–2.0% worse**; putting the same Defense into Shield/Absorb (`tank_1.5_balanced`: 10,640 / 5,409 / 5,409) makes DTPS **~0.2–2.1% better**.
  - Suggested no-alacrity build: `tank_1.5_balanced` at IR 380 = **Defense 10,640 / Shield 5,409 / Absorb 5,409 / Crit 0 / Alac 0**. Suggested 1.4 s GCD route: `tank_1.4` swaps one DPS piece and uses 9 Alacrity augments (2,241 rating; Defense 10,311 / Shield 4,380 / Absorb 3,504, below the floor), or `tank_1.4_zeal` uses 5 Alacrity augments (735) + guild Zeal (Def 11,963 / Shield 4,380 / Absorb 4,380); the 14 tank augments alone cap at 2,058 rating, below the 2,182 threshold. Guild Zeal checkbox applies the same +5% Alacrity to any default build.
  - 8.0 MM tank parses: recorded DTPS averages ~18.8k, estimated **pre-mitigation boss DPS ~55.8k** (66.2% removed by the reference tank model); 8.0 boss profiles are roughly **60.5% M/R K/E, 6.3% F/T K/E, 32.8% F/T I/E** by damage (83.6% / 1.5% / 14.2% by hit count).

---

## Updates

- **v1 (8.0.0c, level 85):** initial post covering DPS, heals and tank; 8.0.0c curves and class data; 8.0 MM tank parse survey and pre-mitigation estimates; healer no-Accuracy preset.

---

## References and where the data came from

- **8.0.0c client data** — level-85 combat curves, ability/talent records and discipline trees extracted from the 8.0.0c client into the SwtorSim data set (`combat_curves.json`, `parsed/abl`, `parsed/tal`, gear/ability/talent records). 48 disciplines were harvested and audited; class passives/stances below come from those records and were cross-checked against the 8.0 community planner data (SoupPotato's 8.0 Combat Style Planner).
- **SwtorSim** — open-source SWTOR simulator (https://github.com/Rasoubar/SwtorSim) used as the engine: level-85 player sheet hydration, ability/rotation execution, alacrity/GCD/cast timing, DPS and our healing extension. Rotations are per-spec rotation files shipped with SwtorSim, adapted where needed for 8.0.
- **8.0 Master Mode tank parses** — 21 anonymous tank-point-of-view parses across 7 8M Master Mode bosses (Assassin/Darkness, Shadow/Kinetic Combat and Powertech/Shield Tech; gear rating 352–380) from the Parsely operations leaderboard. Parsely's Damage Received table supplies recorded hits/damage and per-ability outcomes; its log view supplies hit cadence (activations, hits per activation, interval medians/regular means, dodge/miss/resist/shield outcomes). Parses are aggregated to class/spec level only — no player names or log links in the outputs.
- **Dummy parse data** — 8.0 dummy leaderboard parses used for rotation evidence and sanity checks (APM/ability shares), not as a calibration target for the closed-form DPS curve.
- **Our calibration runs** — deterministic 300 s fights (same seed, endless dummy `dummy_hp = 10^12`) over 6 DPS specs and Corruption heal for the closed-form models, plus the tank model validated against the parsed profiles.
- **Workbench / sheets:** `[paste public workbench or sheet link here]`
- **Source/data notes:** `[paste repository link here]`

If you want to reproduce a number: the workbench (Build & Sheet, DPS Sim/Manifold, Tank, Parse Compare) is the same calculator these tables were generated from.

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
| **Alacrity GCD quanta** | 1.4 s = **2,182**; 1.3 s = **5,770**; 1.2 s = **14,376** rating (without Zeal). |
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

## Level-85 base character sheet

From the 8.0 combat curves (`combat_curves.json`), every rating curve uses:

```
pct(rating) = cap × (1 − (1 − 0.01 / cap) ^ ((rating / 85) / k))
```

| Stat | cap | k | K = k × 85 |
| --- | ---: | ---: | ---: |
| Alacrity | 30% | 3.20 | 272 |
| Accuracy | 30% | 3.20 | 272 |
| Critical chance & multiplier | 30% | 2.41 | 204.85 |
| Mastery critical chance | 20% | 12.93 | 1,099.05 |
| Defense | 30% | 5.00 | 425 |
| Shield | 50% | 2.079 | 176.7 |
| Absorb | 50% | 2.189 | 186.1 |

Derived sheet (matches SwtorSim's hydrated level-85 player exactly):

```
Bonus damage M/R   = 1.05 × (0.20 × Mastery_buffed + 0.23 × Power)
Bonus damage F/T   = 1.05 × (0.20 × Mastery_buffed + 0.23 × Power + 0.23 × Force/Tech Power)
Bonus healing      = 0.14 × Mastery_buffed + 0.17 × Power + 0.17 × Force/Tech Power
Crit chance        = 5% + crit_rating_chance + mastery_crit_chance + 1% hidden
Crit multiplier    = 50% + crit_rating_multiplier + 1% hidden
Accuracy total     = 100% + accuracy_rating_pct + 1% hidden
GCD                = ceil_to_0.1s(1.5 / (1 + alacrity))
Armor DR           = armor_rating / (armor_rating + 389.99 × 85 + 800)
Health             = BaseHP + 14 × Endurance
Defense            = 5% + defense_rating_pct
Shield             = 5% + shield_rating_pct
Absorb             = 20% + absorb_rating_pct
Standard health (85)  = 21,810
Standard healing (85) = 140,160
```

Buffs applied to the sheet: **class buffs** (+5% Mastery, +5% Endurance, +5% damage/healing, +10% I/E DR; the class-buff crit component is called out separately below) and **companion/legacy** (+1% accuracy, crit and surge). Tank presets additionally carry the always-on tank stance (+10% accuracy) and +5% crit as an editable profile passive. For example, a clean DPS build of **23,098 Mastery / 18,498 Power / 11,740 F-T Power / 2,945 Crit / 6,048 Alacrity / 2,910 Accuracy / 23,868 Endurance** gives:

- Mastery (buffed) 24,253
- Bonus damage 9,560.4 M/R · 12,395.6 F/T · Bonus healing 8,535.9
- Crit 31.12% (crit mult 62.57%)
- Alacrity 15.88% → GCD 1.3 s
- Accuracy 110.13% (2,910 rating)

---

## DPS

### Closed-form DPS manifold

```
DPS(stats) = [G(stats) / G(ref)] × (A × X(stats) + B)

X(stats)  = 0.20 × Mastery_buffed + 0.23 × Power
G(stats)  = (1 + crit_chance × crit_modifier) × hit(accuracy) / T(alacrity)

hit(acc)  = clamp(acc_total − 0.10, 0, 1)      # target dummy has 10% defense
T(alac)   = w × GCD(alac) + (1 − w) × cast_clock(alac)
GCD(alac)        = ceil_to_0.1s(1.5 / (1 + alac))     # instant GCD quanta
cast_clock(alac) = round_to_0.01s(1.5 / (1 + alac))   # cast/channel quanta in the closed form
```

`hit(acc)` is why **110% is the operation target**: at 110% total accuracy, `acc_total − 0.10 = 1.0`, so there is no miss chance against the level-85 dummy/boss assumption; below 110% you lose a proportional share of all hits, and above it the term is clamped at 1. 0 Accuracy Rating = 101% total, so DPS needs **2,862 rating** for 110.00%.

`T(alac)` uses two clocks because SWTOR rounds instant GCDs to **0.1 s** steps while casts and channels scale more smoothly (the current SwtorSim engine rounds cast/channel to 4 decimals and snaps to 0.1 s frames with frame timing; the closed-form manifold keeps a 0.01 s cast clock as a fitted approximation). `w` is fitted per spec by least squares over an alacrity panel (ratings 3,000 / 6,000 / 9,000 / 12,000 / 14,500, plus the reference point when distant):

- PT Advanced Prototype: **w = 1.000** (panel rms 1.71%) — instant-heavy
- Arsenal: **w = 0.000** (2.51%) — cast-heavy
- Sorcerer Lightning: **w = 0.389** (0.98%)
- Marauder Annihilation: **w = 0.739** (1.22%)
- Juggernaut Rage: **w = 1.000** (1.93%)
- Sniper Marksmanship has only one valid panel point because its vendored rotation deadlocks at several alacrity ratings — its `w` is flagged unreliable.

`A` and `B` are fitted from two deterministic fights: the reference build, and reference + 1,000 Power (`A = dDPS/dX`, `B = DPS_ref − A·X_ref`).

### Alacrity GCD quanta

| GCD target | Alacrity % needed | Rating (no Zeal) | Rating (+5% guild Zeal) |
| ---: | ---: | ---: | ---: |
| 1.4 s | 7.1429% | 2,182 | 595 |
| 1.3 s | 15.3846% | 5,770 | 3,409 |
| 1.2 s | 25.0000% | 14,376 | 8,815 |
| 1.1 s | 36.3636% | above 30% cap — unreachable | — |
| 1.0 s | 50.0000% | above 30% cap — unreachable | — |

Alacrity only moves the GCD when you cross a quantum; in between, the GCD is flat (0.1 s steps). Cast/channel specs still gain smooth cast-speed benefit between GCD quanta, which is what the `w` blend captures.

### DPS assumptions

- Level-85 combat curves above; class buffs and companion/legacy hidden bonuses on.
- Endless target (`dummy_hp = 10^12`) so the fight runs the full duration; target has 10% defense (the dummy standard).
- Deterministic 300 s calibration fights, same seed; character stats from the build sheet; rotations from the SwtorSim rotation files with the **Mute long CDs (keep resource CDs)** toggle.
- The closed form is a **stat-response model**, not a rotation simulator: it reproduces the reference fight and the Power slope exactly, then approximates crit/alacrity/accuracy changes via `G`/`T`. Big alacrity jumps can change rotation breakpoints and proc alignment that a single time factor cannot capture; rank order across a gear grid is reliable.
- **Target debuffs:** calibration fights use the Operation Training Dummy bundle of seven raid debuffs: **Sundered −20% armor**, Beat Down +5% melee taken, Marked +5% ranged taken, Vulnerable +5% Force taken, Susceptible +5% Tech taken, Assailable +7% Internal/Elemental taken, Overwhelmed +10% AoE taken. In 8.0.0c class data the only general real boss debuff with practical 100% uptime is **Sundered** (every combat spec has a 45 s source; same-category debuffs do not stack); the other six are training-dummy standards, not general 8.0 class debuffs (8.0 has no general vulnerability debuff outside short stun/stealth windows). Because most DPS rotations self-apply Sundered, turning the dummy bundle off is a modest change for some specs (Powertech AP, 120 s check: all seven 57,210 DPS → Sundered-only 56,466 → none 56,296, about −1.3% to −1.6%) and a larger one for specs that rely on the target debuff; the closed-form calibration numbers include all seven. The workbench now exposes toggles for all seven (All 7 dummy standard default / Sundered only / None), and profiles and gear-picker results refit when changed.

### Calibration (current run)

Current calibration file: **57 cases, 6 DPS specs + Corruption heal, 300 s** — mean |error| **1.04%**, median **0.40%**, max **12.65%**. Reference and profile-fit points are exact by construction. The worst cases are accuracy drops that cascade through proc-dependent rotations (Annihilation accuracy −1500; AP/Lightning accuracy → 0). Example, Powertech Advanced Prototype:

| Case (300 s) | Predicted DPS | Simulated DPS | Error |
|---|---:|---:|---:|
| Crit +2,000 | 56,803 | 56,703 | +0.18% |
| Crit −2,000 | 53,330 | 53,663 | −0.62% |
| Alacrity −1,500 | 48,318 | 47,394 | +1.95% |
| Alacrity +1,000 | 52,035 | 51,261 | +1.51% |
| Alacrity +5,000 | 52,035 | 51,933 | +0.20% |
| Power −3,000 / Mastery +3,000 | 52,102 | 52,221 | −0.23% |
| Mastery −5,000 / Power +5,000 | 51,830 | 52,065 | −0.45% |
| Accuracy −1,500 | 49,867 | 49,800 | +0.14% |

### DPS gearing notes

- **Accuracy:** 2,862 rating for 110.00% total (101% at 0 + 9% from rating). Anything past 110% does nothing in the model. Accuracy is worth checking first on any DPS build because missing also breaks procs.
- **Crit vs Power/Mastery:** crit chance comes from both crit rating and buffed Mastery, and crit rating also raises crit multiplier; the value of crit therefore depends on your rotation's hit/cast frequency and proc behaviour. The manifold's X/Y grid lets you trade any two stats with the third held constant (or pinned/remainder-constrained).
- **Alacrity:** land on a quantum you can actually reach; the sheet's GCD table is the quick check. Do not treat fractional progress between GCD quanta as a gain for instant-heavy specs.
- **Gear pool:** the workbench models 8.0 fixed-stat gear from item-page anchors over IR 352–412 (live 8.0 cap 380; 382–412 PTS/future). Clean IR-380 template = 10 tertiary pieces × 918 + 14 augments × 147 = **11,238** units (IR 352: 10 × 694 + 2,058 = 8,998; IR 412: 10 × 1,255 + 2,058 = 14,608). the Build tab's IR dropdown regenerates the default role/GCD builds (`tank_1.5`, `tank_1.5_balanced`, `tank_1.5_crit`, `tank_1.4`, `tank_1.4_zeal`, `dps_1.5/1.4/1.3`, `dps_pvp_1.4`, `heal_1.5/1.4/1.3/1.2`) from that budget, with a **Guild Zeal (+5% Alacrity)** checkbox that lowers Alacrity targets and moves the saved rating into Crit (legacy preset builds removed). The legacy upstream SwtorSim blueprint (`L85_13gcd_yellow`, DEFAULT_BUILD) carries 11,903 tertiary (Crit 2,945 + Alac 6,048 + Acc 2,910) and is retained for calibration tests; the gear picker rescales its piece/augment chunks to whichever pool the active build carries using the same item-page 918 / 11,238 IR-380 baseline, and writes the chosen Critical / Alacrity / Accuracy (DPS) back to the Build tab.

---

## Healers

### Heal amount and crit

SwtorSim's healing effect uses:

```
heal = healing_power_coefficient × bonus_healing
     + uniform(shp_min, shp_max) × standard_healing(level)
     + uniform(amount_min, amount_max)
     + amount_percent × target_max_hp

crit chance     = Critical Chance (with >100% overflow)
crit multiplier = 1 + Critical Modifier
```

Verified against a Corruption/Innervate cast at level 85 (bonus healing 8,535.9, `shp = 0.05`):

- normal: `8,535.9 + 0.05 × 140,160 = 15,544`
- crit: `15,544 × 1.6257 = 25,270`

Both values appear verbatim in the engine log.

### Closed-form HPS model

```
HPS(stats) = [Gh(stats) / Gh(ref)] × (A × Xh(stats) + B)

Xh(stats)  = 0.14 × Mastery_buffed + 0.17 × (Power + Force/Tech Power)
Gh(stats)  = (1 + crit_chance × crit_modifier) / T(alacrity)
T(alac)    = w × GCD(alac) + (1 − w) × cast_clock(alac)
```

`A` and `B` are fitted from a reference heal fight and reference + 1,000 Power; `w` comes from the same alacrity panel as DPS. Current Corruption fit (300 s): **A = 0.6516, B = 4,566.9, w = 0.000**, panel fit rms **1.07%** (only the 12,000-rating panel point was valid). Calibration over six cases:

| Case | Predicted HPS | Simulated HPS | Error |
|---|---:|---:|---:|
| Reference | 10,129.2 | 10,129.2 | 0.00% |
| Crit +2,000 | 11,057.5 | 11,086.9 | −0.26% |
| Alacrity −1,500 | 9,824.6 | 9,923.1 | −0.99% |
| Alacrity +2,000 | 10,370.4 | 10,328.7 | +0.40% |
| Power +2,000 | 10,350.8 | 10,350.8 | 0.00% |
| Mastery +3,000 | 10,464.7 | 10,462.6 | +0.02% |

Mean |error| **0.28%**, max **0.99%** on that panel.

### Healer assumptions and limitations

- Heals cannot miss: **there is no accuracy term**. Accuracy Rating on a healer build is dead budget; healer gear cannot roll Accuracy at all (only Critical/Alacrity on pieces; Critical/Alacrity/Power on augments).
- Heal rotations: Corruption (Sorcerer), Medicine (Operative), Bodyguard (Mercenary); Republic mirrors are numerically identical.
- **Not modelled:** overheal, absorb shields (Static Barrier), healing-received buffs, heal-triggered procs, and the 8.0 healer tree passives in the engine (the heal stats are stat-level only). HoT ticks and ground/AoE heals count as healing done on the dummy.
- The engine rotations are first-pass priority lists; treat absolute HPS as a comparative tool, not a benchmark of a perfect player.

### Healer stat findings

- **Accuracy 0** is the first rule. A 2,910-Accuracy DPS build spends real tertiary budget on a stat that does nothing for heals.
- Over the IR-380 clean 11,238 tertiary pool, the heal defaults put all non-Alacrity budget into Crit: **`heal_1.3` = Critical 5,468 / Alacrity 5,770 / Accuracy 0** (crit **37.04%**, alacrity **15.39%**, GCD 1.3 s). With **Guild Zeal (+5% Alacrity)**, the same 1.3 s GCD needs only **3,409** Alacrity and moves **2,361** rating into Crit (Crit **7,829**, crit **40.97%**); `heal_1.2` + Zeal reaches **1.2 s GCD** with **8,815** Alacrity / **2,423** Crit. Any Accuracy Rating on a healer is dead budget; Power on augments is an option the picker explores, not a requirement.
- Crit is strong for healers because it raises both chance and multiplier of every heal; alacrity is mostly a GCD/cast-clock question. Use the heal gear picker to check your own pool/slot mix rather than copying 5,824/6,079 blindly.

---

## Tanks

### Squish / DTPS equations

Profile weights (fractions): `kw_named` (M/R K/E named attacks), `kw_bland` (basic M/R K/E swings), `kf` (F/T K/E), `ef` (F/T I/E), `ew` (M/R I/E).

```
effective_armor = Armor Rating × armor_weight_mult × (1 + armor_mult)
armor_dr        = effective_armor / (effective_armor + 389.99 × level + 800)

kw_squish(d) = (1 − d) × [(1 − s) + s × (1 − a)] × (1 − (dr_k + dr_w + dr))
ew_squish(d) = (1 − d) × [(1 − s) + s × (1 − a)] × (1 − (dr_e + dr_w + dr))
kf_squish(r) = (1 − r) × [(1 − s) + s × (1 − a)] × (1 − (dr_f + dr_k + dr))
ef_squish(r) = (1 − r) × (1 − (dr_e + dr_f + dr))

squish  = kw × (fn × kw_squish(d) + fb × kw_squish(d + 0.10))
        + ew × ew_squish + kf × kf_squish + ef × ef_squish

DTPS = boss_dps × squish
EHP  = health / squish
TTL  = health / DTPS
sigma = sqrt( Σ_ij P_ij × (squish_ij − squish)^2 )
```

- `d` = defense chance, `s` = shield chance, `a` = absorb chance, `r` = resist chance (F/T defense).
- `fn`/`fb` = named/bland fractions of M/R K/E; basic swings get the extra 10% defense (the `d + 0.10` term) — that is the old "bland melee" assumption.
- `sigma` runs over defended/resisted/shielded/full-hit outcomes for each damage category; `sigma_dtps = boss_dps × sigma`.
- `dr_k` = armor DR + passive/active generic DR for K/E; `dr_e` = I/E DR; `dr_w` = M/R DR; `dr_f` = F/T DR; `dr` = generic DR.

### Assumptions (same convention as before)

- **No long cooldowns, just perfect execution.** Maintained short-CD buffs, stances and procs are treated as always on; long-DCDs (Saber Ward, Deflection, Energy Shield, Endure Pain, Overcharge Saber, Recklessness, etc.) and sub-40% effects are not included.
- **Default boss profile: 75% bland M/R K/E.** For real fights, replace the weights with a parsed profile; the boss timer/parse table gives per-boss weights and swing timers.
- **Default boss DPS: 60,000 pre-mitigation DPS** (rounded from the 8.0 MM parse pooled mean 55,803; per-boss means 42k–69k; 20,000 is the normalized comparison scale; scale linearly: DTPS = boss_dps × squish).
- Class presets model passives, stances and maintained actives from 8.0.0c data; **set bonuses, amps and tactical/legendary procs are not modelled** in the tank presets.
- **Armor Rating (IR 380)** is derived from in-game piece armor anchors. Exact heavy scaling from the 306→352 screenshots: chest 1,867 → 2,145 (**+278 / 46 = 6.0435 armor per rating** → 2,314 at 380), wrists 1,167 → 1,341 (**+174 / 46 = 3.7826/rating** → 1,447); wrist/chest = **exact 5/8**. Head/chest/legs share the large-slot coefficient 1.0; hands, feet, wrists and waist all share 0.625 (5/8), verified in game; weight ratios heavy:medium:light = 1 : 0.750 : 0.530. Summing 7 slots gives **heavy 12,728 (reference Build-tab base), medium 9,547, light 6,742**; tank profiles apply `armor_weight_mult` (light 0.52967 for Assassin/Shadow, heavy 1.0 for Juggernaut/Powertech) before the class armor multiplier. Enter your real character-sheet armor rating on the Build tab if it differs.
- Tank accuracy: 0 Accuracy Rating = **111%** effective in stance (100 + 10 stance + 1 companion/legacy), so the 110% cap is met for free. Do not put Accuracy Rating on tank gear.

### 8.0 tank class presets

| | Assassin / Darkness (Shadow / Kinetic Combat) | Juggernaut / Immortal (Guardian / Defense) | Powertech / Shield Tech (Vanguard / Shield Specialist) |
|---|---|---|---|
| Armor weight | 0.52967 (light) | 1.0 (heavy) | 1.0 (heavy) |
| Armor rating | +150% (Dark Charge +130%, Swelling Shadows +20%) | +76.5% (Soresu +61.5%, Rule of Two +15%) | +76.5% (Ion Gas Cylinder +61.5%, Power Armor +15%) |
| Defense passive / active | +6% (Lightning Reflexes 4, Premonition 2) / +5% (Discharge −5% target accuracy) | +3% (Lash Out) / +7% (Blade Barricade 5, Defensive Slashes 2) | +4% (Deflective Plating) / 0 |
| Resist passive / active | +2% (Premonition) / 0 | 0 / +7% (same two, all four rolls) | 0 / 0 |
| Shield passive / active | +15% (Dark Charge) / +18% (Dark Ward 15, Dark Bastion 3) | +19% (Soresu 15, Conquering Defense 4) / 0 | +17% (Ion Gas 15, Shield Vents 2) / 0 |
| Absorb passive / active | +4% (Premonition) / +12% (Dark Bulwark 10 × 1% with Dark Bastion, Redirected Wrath 2%) | 0 / +3% (Aegis Assault) | +4% (Ablative Upgrades) / +6% (Heat Screen 6 stacks) |
| Generic DR passive / active | +7% (Swelling Shadows 5, Shroud of Darkness 2) / +5% (Harnessed Darkness 3, Redirected Wrath 2) | +6% (Soresu) / +7.5% (Aegis Assault 3, Leviathan's Hide 2.5, Through Strength 2) | +9% (Ion Gas 5, Power Armor 2, Deflective Plating 2) / +3% (Firestorm) |
| I/E DR | +10% Tainted Blood + 10% Mark of Power = +20% | +5% Dark Blood + 10% Unnatural Might = +15% | +10% Hunter's Boon |
| Crit passive | +5% class buff | +5% class buff | +5% class buff |
| Accuracy passive | +10% Dark Charge | +10% Soresu Form | +10% Ion Gas Cylinder |

`*_passive` = always-on before gear; `*_active` = maintained short-CD / rotational effect included under perfect execution. Dark Ward/Bulwark for Darkness is dynamic (below), not a flat 18%+12%.

For reference, the Assassin/Darkness stat build-up with the lab tank build + 8.0 tank preset:

```
STAT BUILD-UP (passive = before gear/rotation, no long CDs)
         passive     gear      rot    total
Defense   11.00%   +18.41%    +5.00%    34.41%
Shield    20.00%   +18.53%   +18.00%    56.53%
Absorb    24.00%   +17.79%    +4.87%    46.66%
Crit      11.00%   +18.69%    +0.00%    29.69%
Alacrity   0.00%    +7.54%    +0.00%     7.54%
Accuracy 111.00%    +0.00%    +0.00%   111.00%
```

(Crit includes the +5% class buff; the plain Build-tab sheet shows 5 points less crit because it only adds the sheet buffs. Accuracy total includes the +10% stance.)

### Dark Ward / Dark Bulwark dynamic (Darkness)

Current proc rules used:

- Dark Ward: off-GCD instant, 20 s duration, 15 charges, 10 s cooldown with Dark Bastion.
- Each glancing hit consumes one charge and adds one Dark Bulwark stack (+1% glance absorb per stack, cap 10 = 8 base + 2 Dark Bastion).
- Dark Bastion: 20% chance that a charge-consuming glance refunds the charge **and adds +1 s** to the ward.
- Stacks reset on each Dark Ward apply. Defense/resist rolls happen first: a defended/resisted hit cannot be shielded.

Chance one hit roll procs the ward:

```
p_glance = s × [ kw_named × (1 − d) + kw_bland × (1 − (d + 0.10)) + ew × (1 − d) + kf × (1 − r) ]
lambda   = hits × p_glance / swing          # glance events per second
```

We model the ward with an **exact swing-by-swing binomial DP** (`bulwark_cycle`): state = charges left and refunds so far; a swing can proc with p (charge −1, stack +1), refund with 20% (charge restored, expiry +1 s), or miss; the ward ends at 0 charges or expiry. This gives the active-time average stacks; effective inputs are `n_eff = ceil(15 / 0.8) = 19` charges and `d_eff = 20 + 0.2 × 18.75 = 23.75 s`, with 10 max stacks.

The older 0.85 s-swing regression (`stacks = −16.85 p³ + 5.1771 p² + 14.7145 p − 0.2669`) is kept only as a reference: it assumes a fixed 23.75 s ward and sits above the exact cycle at lower proc rates. For multi-hit swings the DP uses the actual hit rolls per swing. At the Nefra-derived default **3.08 s × 3 hits** (Twin Attack), the lab tank build at 20k boss DPS gives p_glance 0.319/hit, expected ward life ~21.2 s, **2.87 average stacks → +2.87% absorb** (vs the old 10% flat assumption), DTPS 3,997 vs 3,851 with the static value. Spacing the same hit rate evenly at 1.027 s × 1 gives 3.19 stacks; fewer/more hits per swing changes the refund/charge dynamics slightly.

### Tank gearing assumptions (8.0, IR 380)

8.0 gear is fixed-stat: 10 pieces carry a tertiary (2 weapons + 5 armor + earpiece + 2 implants), waist/wrists none. At IR 380:

| Group | Count | Values | Options |
|---|---:|---|---|
| Tank pieces | 10 | Defense 987 + tertiary 810 | Shielder (Def + Shield) / Abs (Def + Absorb) |
| Augments | 14 | 147 points (or 193 Endurance) | Defense / Shield / Absorb / DPS tertiary (via `Aug DPS` count) / Endurance |

Example reference tank build (`Lab: Tank_NoAlacrity`/`TANK_BUILD` basis): Mastery 24,976 · Endurance 35,860 · Power 0 · F-T Power 9,783 · Crit 1,000 · Alacrity 0 or 2,322 · Accuracy 0 · Defense 11,928 · Shield 4,050 · Absorb 4,050 · Armor 12,728 (heavy reference; Assassin uses × 0.52967 = 6,742) · Base HP 109,482 · Base Defense 5%. Defense 11,928 = 10 × 987 + 14 × 147 (all augments Defense); Shield/Absorb 4,050 = 5 × 810 each; Defense floor alone is **9,870**. The legacy TANK_BUILD reference above uses the original 380 template (987 Def / 810 shield-or-absorb / 9,870 floor); the new IR-generated defaults use the 8.0 item-page anchors (IR 380: tank piece Def ≈ 1,064 / tert ≈ 876, floor 10,640, heavy armor 12,728).

Lab tank variants (same Mastery/Endurance/Power/F-T/HP/Armor; Accuracy always 0):

| Preset | Def | Shield | Absorb | Crit | Alac | Purpose |
|---|---:|---:|---:|---:|---:|---|
| Tank_NoAlacrity | 11,928 | 4,050 | 4,050 | 1,000 | 0 | GCD 1.5 s; all augments Defense |
| Tank_14GCD | 11,928 | 4,050 | 4,050 | 1,000 | 2,182 | 1.4 s GCD (stat-target what-if; the Alacrity has to come from somewhere) |
| Tank_14GCD_Zeal | 11,193 | 4,050 | 4,050 | 1,000 | 735 | 1.4 s GCD with +5% guild Zeal (595 rating is the exact threshold) |
| Tank_Balanced_NoAlac | 9,870 | 5,079 | 5,079 | 0 | 0 | Defense floor; 2,058 Def moved to Shield/Absorb |
| Tank_NoAlac_CritAugs | 9,870 | 4,050 | 4,050 | 3,058 | 0 | Defense floor; 2,058 Def augments moved to Crit (the bad trade) |

Alacrity does not enter tank DTPS/EHP/TTL at all (it only changes how fast you press buttons); Crit does not enter them either. Those slots are for threat/damage or GCD comfort.

### Tank results at the default profile (60k boss, 75% bland M/R K/E, heavy armor 12,728 / light × 0.52967)

| Build | Generic | Assassin/Darkness | Juggernaut/Immortal | Powertech/Shield Tech |
|---|---:|---:|---:|---:|
| Tank_NoAlacrity / Tank_14GCD (same tank stats) | 30,540.1 DTPS · 50.90% taken · 1,201,414 EHP · 20.0 s TTL | 16,403.8 · 27.34% · 2,236,758 · 37.3 s | 15,639.9 · 26.07% · 2,346,004 · 39.1 s | 17,204.5 · 28.67% · 2,132,662 · 35.5 s |
| Tank_Balanced_NoAlac (Def 9,870 / Shield+Absorb 5,079 each) | 30,390.4 · 50.65% · 1,207,332 · 20.1 s | 15,888.3 · 26.48% · 2,309,332 · 38.5 s | 15,419.7 · 25.70% · 2,379,516 · 39.7 s | 16,875.6 · 28.13% · 2,174,224 · 36.2 s |
| Tank_NoAlac_CritAugs (Def 9,870 / Crit 3,058) | 31,156.4 · 51.93% · 1,177,648 · 19.6 s | 16,766.6 · 27.94% · 2,188,352 · 36.5 s | 15,998.8 · 26.66% · 2,293,386 · 38.2 s | 17,565.8 · 29.28% · 2,088,796 · 34.8 s |

Trade-off summary: moving 2,058 Defense into **Crit** raises DTPS by about **+2.0% to +2.3%** on this profile (and lowers EHP/TTL); moving the same 2,058 Defense into **Shield/Absorb** lowers DTPS by about **−0.5% to −3.1%** (biggest gain on the light-armor Assassin). Crit is not a mitigation stat for tanks — its value is threat/damage/solo play, which this model does not score. On the sample profile, `Defense 9,870 / Shield 5,079 / Absorb 5,079` is better than the reference 11,928/4,050/4,050 for every class, and better than the crit-augment version.

### 8.0 boss profiles from Master Mode tank parses

Dataset: **21 tank-POV parses across 7 bosses**, 8M Master Mode, gear 352–380 (Assassin/Darkness, Shadow/Kinetic Combat, Powertech/Shield Tech). Damage shares below use the workbench's buckets: `kw` = M/R K/E, `kf` = F/T K/E, `ef` = F/T I/E, `ew` = M/R I/E, `god` = untyped.

Recorded DTPS (post-mitigation, mean per parse) and estimated pre-mitigation boss DPS:

| Boss | Parses | Recorded DTPS | Est. pre-mitigation DPS | Mitigation removed | Top pre-mitigation abilities |
|---|---:|---:|---:|---:|---|
| Aivela & Esne | 2 | 16,471 | 53,302 | 69.1% | Ranged Attack 32.1%; Pulse Fire 21.3%; Polarized Ranged Attack + 14.4% |
| Encounter One | 3 | 12,501 | 46,729 | 72.6% | High-Energy Cleaning Solution 34.3%; Containment Taser 20.2%; Maul 17.5% |
| Encounter Two | 3 | 14,125 | 42,686 | 66.7% | Maul 45.0%; Devour 16.7%; Containment Taser 14.0% |
| Mutant Trandoshan Squad | 2 | 25,942 | 49,045 | 47.1% | Frigid Claws 29.8%; Radiation Burns 15.8%; Tx-1Ch E. Gas 12.6% |
| Nefra, Who Bars the Way | 4 | 23,057 | 65,168 | 64.6% | Twin Attack 79.5%; Voice of the Masters 19.8%; Nightmare Twin Attack 0.7% |
| Pack Leader | 3 | 17,135 | 52,976 | 67.9% | Eviscerate 57.9%; Envenomed Bite 24.0%; The Horns 6.5% |
| Tyth | 4 | 21,525 | 68,576 | 68.6% | Melee Attack 34.6%; Guardian Blast 22.7%; Sweep 17.6% |
| **All pooled** | **21** | **18,783** | **55,803** | **66.2%** | Twin Attack 15.2%; Melee Attack 8.8%; Eviscerate 6.4% |

Pooled school buckets (hits% / damage%): **kw 83.6 / 60.5**, **kf 1.5 / 6.3**, **ef 14.2 / 32.8**, **ew 0 / 0**, **god 0.7 / 0.4**. Delivery by damage: melee 57.2%, ranged 3.3%, force 14.4%, tech 24.6%, god/untyped 0.5%. Basic attacks (`Melee Attack`/`Ranged Attack`) are 16.1% of kw/god hits (34.5% on Aivela & Esne, 45.6% on Tyth). So the default 75% bland M/R profile is in the right neighbourhood for M/R-heavy bosses, but Tyth/Aivela have substantial tech/K/E or ranged components and Mutant/Nefra have 76%/39% F/T I/E — use per-boss weights where it matters.

Swing timers (activation median; multi-hit bursts shown as `timer × hits per activation`; full 21-parse table is in the workbench):

| Boss | Main swings / streams |
|---|---|
| Nefra | Twin Attack **3.11 s × 2.99 hits**; Voice of the Masters **1.00 s** stream; Nightmare Twin Attack 56.4 s × 3 |
| Tyth | Melee Attack **3.04 s × 3**; Sweep **6.36 s × 3**; Guardian Blast **0.78 s** stream |
| Aivela & Esne | Ranged Attack **2.15 s × 5**; Polarized Ranged Attack **2.61 s × 5** / **2.15 s × 5**; Pulse Fire **1.38 s** stream |
| Pack Leader | Eviscerate **3.10 s × 1**; Envenomed Bite **0.89 s**; The Horns 41.9 s × 2 |
| Encounter One | High-Energy Cleaning Solution **0.64 s × 3**; Maul **1.52 s × 3.05**; Containment Taser **3.09 s × 4** |
| Encounter Two | Maul **1.48 s × 3.10**; Containment Taser **3.08 s × 4**; Sanitizing Fire **1.01 s** stream |
| Mutant squad | Frigid Claws **2.10 s × 3**; Pummel **2.11 s × 3**; Radiation Burns **1.00 s** stream |

Estimating pre-mitigation numbers: each recorded Damage Received row is divided by the reference tank model's squish for its bucket (avoidance × shield/absorb × armor/passive DR) using the 8.0 tank build (gear 380) + the parse's tank class preset + that parse's bucket mix/basic share/main swing geometry. It is a **model estimate, not a logged tooltip**: parsed tanks were gear 352–380 with unknown exact stat splits, so use the pre numbers for relative comparison (which abilities/bosses are raw-heavy) and calibrating boss DPS, not as exact ability tooltips. Pooled estimated pre-mitigation shares: kw 78.4%, kf 5.5%, ef 15.6%, ew 0%, god 0.5%.

Parse data caveats: Parsely's Type column is occasionally inconsistent with ability names — e.g. Aivela & Esne `Ranged Attack` and both `Polarized Ranged Attack` rows are typed `Energy (Melee)`, `Pulse Fire` has both Melee and Ranged rows, `Crush the Weak` appears as Kinetic (Tech) and Elemental (Tech), `Multi-Phase Shield` is untyped Kinetic/Kinetisch, and `God` rows are untyped. Raw types are kept in the table; the delivery split follows the raw Type cell, so Aivela's melee/ranged split looks more melee-heavy than the names suggest. Sample is 8M MM tank POVs only (2–4 parses per boss) and records post-mitigation damage, so absolute DTPS depends on tank class/gear.

---

## Known bugs / limitations

- Tank model: no long cooldowns, no set bonuses/amps/tactical or legendary procs, no sub-40% effects; maintained short-CD buffs are assumed always on ("no cooldowns, just perfect execution").
- Tank armor ratings are derived from in-game IR-380 per-slot anchors: heavy 12,728, medium 9,547, light 6,742. Head/chest/legs (large slots = 1.0) and hands/feet/wrists/waist (5/8 = 0.625) are verified in game; weight ratios come from the heavy/medium/light anchors. If your sheet's total differs, enter it on the Build tab.
- Pre-mitigation parse numbers are model estimates from a reference gear-380 tank; parsed gear was 352–380.
- DPS manifold: calibrated on 6 specs + Corruption heal at 300 s; large alacrity changes/proc alignment and accuracy-loss cascades are approximate (mean |error| ~1%, worst ~12.7% on an Annihilation accuracy-drop case). Healer tree passives are not applied in the engine yet.
- Heal model: overheal, absorb shields, healing-received buffs and heal-triggered procs are not modelled; healer rotations are first-pass priority lists.
- Parsely type labels and tiny sample size as listed above; no player names or log links are included.

## Tell me what to add

Useful next checks: more 8M tank parses per boss (especially F/T-heavy fights), healer parses to validate the HPS model in real fights, and any spec-specific rotation breakpoints where the closed-form time blend misses. Please find my errors.

---

*Workbench built on SwtorSim 8.0.0c client data + 8.0 Master Mode tank parses. Numbers are level 85, 8.0.0c.*
