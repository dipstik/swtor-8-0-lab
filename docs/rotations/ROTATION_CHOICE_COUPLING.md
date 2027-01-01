# Build-choice <-> rotation coupling (8.0)

Rotation files are written for concrete ability_ids.  The table lists tree-option active
abilities referenced by rotation steps where only SOME columns grant the ability:
picking a column in `missing_cols` removes that ability from the loadout.  A missing
FIXED step deadlocks the rotation (permanent stall, ~0 DPS); a missing optional/priority
option is skipped with a warning.  These tiers were penalised unfairly in fixed-rotation
choice scans (the option itself was never tested with a matching rotation).

Total coupled references: 23 (11 fixed, 12 optional) across 21 specs.

| spec | tier | rotation | ability | severity | granted by cols | missing in cols |
|---|---|---|---|---|---|---|
| Guardian/Vigilance | L39 | Vigilance_Rotation.json | overhead_slash | fixed | 2, 3 | 1 |
| Juggernaut/Vengeance | L39 | Vengeance_Rotation.json | impale | fixed | 1, 2 | 3 |
| Marauder/Carnage | L23 | Carnage_Rotation.json | gore | fixed | 1, 3 | 2 |
| Operative/Lethality | L68 | Lethality_Rotation.json | holotraverse | fixed | 3 | 1, 2 |
| Powertech/Pyrotech | L39 | Pyrotech_Rotation.json | incendiary_missile | fixed | 2, 3 | 1 |
| Powertech/Shield Tech | L23 | Shieldtech_Rotation.json | heavy_flamethrower | fixed | 3 | 1, 2 |
| Sage/Telekinetics | L23 | Telekinetics_Rotation.json | power_of_the_force | fixed | 1 | 2, 3 |
| Scoundrel/Ruffian | L68 | Ruffian_Rotation.json | trick_move | fixed | 3 | 1, 2 |
| Sentinel/Combat | L23 | Combat_Rotation.json | lance | fixed | 1, 2 | 3 |
| Sorcerer/Lightning | L23 | Lightning_Rotation.json | halted_offensive | fixed | 2 | 1, 3 |
| Vanguard/Plasmatech | L39 | Plasmatech_Rotation.json | incendiary_round | fixed | 1, 2 | 3 |
| Gunslinger/Dirty Fighting | L43 | Dirty Fighting_Rotation.json | illegal_mods | optional | 3 | 1, 2 |
| Gunslinger/Saboteur | L27 | Saboteur_Rotation.json | quickdraw | optional | 1 | 2, 3 |
| Marauder/Annihilation | L39 | Annihilation_Rotation.json | rupture | optional | 1, 3 | 2 |
| Operative/Concealment | L39 | Concealment_Rotation.json | crippling_slice | optional | 2, 3 | 1 |
| Operative/Concealment | L68 | Concealment_Rotation.json | holotraverse | optional | 3 | 1, 2 |
| Sage/Seer | L68 | Seer_Rotation.json | telekinetic_blitz | optional | 1 | 2, 3 |
| Scoundrel/Scrapper | L39 | Scrapper_Rotation.json | shank_shot | optional | 2, 3 | 1 |
| Scoundrel/Scrapper | L68 | Scrapper_Rotation.json | trick_move | optional | 3 | 1, 2 |
| Sentinel/Watchman | L39 | Watchman_Rotation.json | cauterize | optional | 2, 3 | 1 |
| Sniper/Engineering | L27 | Engineering_Rotation.json | takedown | optional | 2 | 1, 3 |
| Sniper/Virulence | L43 | Virulence_Rotation.json | target_acquired | optional | 2 | 1, 3 |
| Sorcerer/Corruption | L68 | Corruption_Rotation.json | volt_rush | optional | 3 | 1, 2 |

## Proof (new engine, 30 s single seed / 12x60 s for Vengeance)

- Sage/Telekinetics L23 c2/c3 (no Power of the Force): **0 DPS, permanent stall** vs c1 58,797
- Marauder/Carnage L23 c2 Driving Gore (no Gore): **8,876 DPS, stall** vs 47,757
- Sentinel/Combat L23 c3 Driving Lance (no Lance): **8,857 DPS, stall** vs 47,757
- Powertech/Pyrotech L39 c1 Mandalorian Warhead (no Incendiary Missile): **3,656 DPS, stall** vs 61,809
- Vanguard/Plasmatech L39 c3 Armor Piercing Round (no Incendiary Round): **3,656 DPS, stall** vs 62,374
- Juggernaut/Vengeance L39 c3 Skewering Strike (no Impale): **2,004 DPS** (12x60 s) vs c2 45,565

## Consequence for the choice scan

The earlier fixed-rotation scan (`engine_mc_scan.json`) therefore under-rates these tiers'
alternatives and the 'shipped choices optimal' conclusion is only valid among choices that keep
the rotation's mandatory abilities.  A proper choice comparison needs a rotation variant per
build (upstream's new `optional: true` priority blocks / a rewritten rotation), or those combos
must be marked 'rotation rewrite needed' rather than scored.
