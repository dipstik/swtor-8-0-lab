# Long cooldowns in the stock rotation library (8.0)

Question: are long CDs excluded?  Answer: excluded from the *closed-form steady-state modelling*
assumptions (tank/squish/stat uptime, user rule: no raid/long CDs assumed), NOT from the shipped
rotation files or the engine simulations.  Stock rotations deliberately use personal long CDs
as burst/execute/utility steps, mostly in `optional` steps or `weave` (off-GCD) so they never block
the loop; a few are fixed in the loop.  Our engine MC runs (rotation_scan, choice scan, variant
scan) execute the rotations as-is, so long CDs that come off cooldown inside the fight duration
contribute (e.g. 120 s fight: <=120 s CDs fire once, 45 s twice, 180 s never).

Inventory: 228 references to abilities with cooldown > 30 s in 45/52 files
(45 specs, 53 distinct abilities).

### Placement of >30 s references

| placement | count |
|---|---|
| sequence / optional | 91 |
| weave / plain | 62 |
| sequence / priority_block | 37 |
| weave/other / optional | 20 |
| sequence / fixed | 18 |

### Fixed long-CD steps (18 references, 14 files)

| spec | ability | cooldown | rotation file |
|---|---|---|---|
| Assassin/Deception | Recklessness | 90 s | Deception_Rotation.json |
| Commando/Assault Specialist | Electro Net | 90 s | IO_Rotation.json |
| Commando/Gunnery | Electro Net | 90 s | Gunnery_Rotation.json |
| Gunslinger/Saboteur | Bombing Run | 45 s | Saboteur_Rotation.json |
| Marauder/Carnage | Rabid | 120 s | Carnage_Rotation.json |
| Mercenary/Arsenal | Electro Net | 90 s | Arsenal_Rotation.json |
| Mercenary/Innovative Ordnance | Electro Net | 90 s | IO_Rotation.json |
| Operative/Concealment | Experimental Stim | 120 s | Concealment_Rotation.json |
| Operative/Lethality | Experimental Stim | 120 s | Lethality_Rotation.json |
| Operative/Lethality | Holotraverse | 35 s | Lethality_Rotation.json |
| Operative/Lethality | Holotraverse | 35 s | Lethality_Rotation.json |
| Scoundrel/Ruffian | Trick Move | 35 s | Ruffian_Rotation.json |
| Scoundrel/Ruffian | Trick Move | 35 s | Ruffian_Rotation.json |
| Scoundrel/Ruffian | Truculence | 120 s | Ruffian_Rotation.json |
| Scoundrel/Scrapper | Truculence | 120 s | Scrapper_Rotation.json |
| Sentinel/Combat | Enlightenment | 120 s | Combat_Rotation.json |
| Shadow/Infiltration | Force Potency | 90 s | Infiltration_Rotation.json |
| Sniper/Engineering | Orbital Strike | 45 s | Engineering_Rotation.json |

Note: some fixed long-CD steps are build-dependent abilities (Holotraverse/Trick Move at L68,
Heavy Flamethrower style talent replacements); when a build lacks them the fixed step stalls the
rotation (see ROTATION_CHOICE_COUPLING.md).  Non-fixed long CDs sit in optional steps / weave /
priority pools and are skipped cleanly when unavailable.
