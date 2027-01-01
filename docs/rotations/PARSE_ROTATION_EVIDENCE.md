# Parse evidence for rotation logic (top dummy parses, 8.0 live)

Source: top Parsely 10M dummy parses (docs/parses/dummy_top_*.html), extracted with
`lab/parse_evidence.py`.  Option-ability inference maps observed ability names to exclusive
tree-option actives (`lab/rotation_coupling.option_actives`), giving the build columns the
player actually used.  Engine column = our shipped rotation/choices at DEFAULT_BUILD, single
seed 42, same fight duration for share comparison.

| spec | parse player | parse DPS | dur (s) | APM | inferred build columns (option ability) | engine DPS | top-5 matched |
|---|---|---|---|---|---|---|---|
| Sniper/Engineering | Shaquille O'steal | 56,344 | 177.596 | 37.84 | — | 50,939 | 5/5 |
| Assassin/Hatred | Swag | 61,812 | 161.637 | 53.08 | — | 51,551 | 5/5 |
| Juggernaut/Vengeance | Pretzel | 50,938 | 196.488 | 46.72 | L39: impale (cols [1, 2]) | 46,350 | 5/5 |
| Marauder/Carnage | Aívela | 50,338 | 198.937 | 56.4 | L23: gore (cols [1, 3]) | 48,049 | 4/5 |
| Powertech/Pyrotech | Torque | 52,697 | 190.069 | 49.88 | L39: incendiary_missile (cols [2, 3]) | 45,397 | 5/5 |
| Sage/Telekinetics | Lóve-me Baby | 49,279 | 203.332 | 52.82 | L23: power_of_the_force (cols [1]) | 48,287 | 5/5 |
| Sentinel/Combat | Ymerillah | 53,138 | 189.49 | 57.95 | L23: lance (cols [1, 2]) | 48,457 | 5/5 |
| Sorcerer/Lightning | Nealkers | 49,895 | 200.543 | 53.55 | L23: halted_offensive (cols [2]) | 48,814 | 4/5 |

## Sniper/Engineering — Shaquille O'steal (gear 380, 56,344 DPS, 177.596 s, APM 37.84)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Series of Shots | 27.21 | Series of Shots | 16.5 |
| Plasma Probe | 14.49 | Plasma Probe | 16.6 |
| Explosive Probe | 10.85 | Explosive Probe | 15.0 |
| Interrogation Probe | 10.0 | Interrogation Probe | 11.3 |
| Electrified Railgun | 9.0 | Electrified Railgun | 10.1 |
| Corrosive Dart | 4.71 | Corrosive Dart | 6.0 |
| Orbital Strike | 4.67 | Orbital Strike | 4.1 |
| Snipe | 4.43 | Snipe | 1.7 |
| EMP Discharge | 4.01 | EMP Discharge | 4.3 |
| Fragmentation Grenade | 3.79 | Fragmentation Grenade | 6.9 |

*Inferred build:* —

## Assassin/Hatred — Swag (gear 380, 61,812 DPS, 161.637 s, APM 53.08)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Leeching Strike | 23.81 | Leeching Strike | 22.5 |
| Crushed (Eradicate) | 18.85 | Crushed (Eradicate) | 20.5 |
| Creeping Terror | 10.09 | Creeping Terror | 10.8 |
| Execution | 9.19 | Execution | 10.2 |
| Eradicate | 9.08 | Crushed (Eradicate) | 20.5 |
| Discharge | 8.78 | Discharge | 9.6 |
| Thrashing Terror | 8.44 | Thrashing Terror | 7.3 |
| Death Field | 6.9 | Death Field | 7.0 |
| Thrash | 2.94 | Thrash | 1.1 |
| Lightning Charge | 1.92 | Lightning Charge | 1.4 |

*Inferred build:* —

## Juggernaut/Vengeance — Pretzel (gear 380, 50,938 DPS, 196.488 s, APM 46.72)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Bleeding (Shatter) | 16.59 | Bleeding (Shatter) | 20.1 |
| Ravage | 14.86 | Ravage | 8.3 |
| Vengeful Slam | 14.11 | Vengeful Slam | 11.4 |
| Impale | 11.54 | Impale | 13.1 |
| Force Scream | 10.09 | Force Scream | 11.1 |
| Bleeding (Eviscerate) | 6.14 | Bleeding (Eviscerate) | 6.6 |
| Hew | 5.68 | Hew | 5.4 |
| Bleeding (Draining Scream) | 5.63 | Bleeding (Draining Scream) | 6.2 |
| Bloodrage | 5.15 | Bloodrage | 4.6 |
| Shatter | 4.11 | Bleeding (Shatter) | 20.1 |

*Inferred build:* L39: impale (cols [1, 2])

## Marauder/Carnage — Aívela (gear 373, 50,338 DPS, 198.937 s, APM 56.4)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Massacre | 43.1 | Massacre | 29.7 |
| Devastating Blast | 30.15 | Devastating Blast | 40.1 |
| Ataru Form | 8.32 | Ataru Form | 12.2 |
| Vicious Throw | 4.73 | Vicious Throw | 6.9 |
| Battering Assault | 4.6 | Battering Assault | 3.2 |
| Gore | 4.01 | Gore | 3.5 |
| Ravage | 3.97 | Ravage | 2.6 |
| Dual Saber Throw | 1.12 | Dual Saber Throw | 1.9 |

*Inferred build:* L23: gore (cols [1, 3])

## Powertech/Pyrotech — Torque (gear 380, 52,697 DPS, 190.069 s, APM 49.88)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Flaming Fist | 17.12 | Flaming Fist | 9.8 |
| Flame Burst | 12.03 | Flame Burst | 12.6 |
| Burning | 10.23 | Burning | 11.2 |
| Immolate | 9.84 | Immolate | 8.7 |
| Scorch | 8.46 | Scorch | 10.2 |
| Searing Wave | 7.64 | Searing Wave | 7.5 |
| Burning (Primed Rail Shot) | 7.32 | Burning | 11.2 |
| Rail Shot | 7.03 | Burning (Primed Rail Shot) | 8.1 |
| Burning (Incendiary Missile) | 5.34 | Burning | 11.2 |
| Burning (Shoulder Cannon) | 4.1 | Burning | 11.2 |

*Inferred build:* L39: incendiary_missile (cols [2, 3])

## Sage/Telekinetics — Lóve-me Baby (gear 380, 49,279 DPS, 203.332 s, APM 52.82)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Turbulence | 16.57 | Turbulence | 18.3 |
| Power of the Force | 14.7 | Power of the Force | 13.1 |
| Telekinetic Burst | 13.29 | Telekinetic Burst | 10.1 |
| Weaken Mind | 10.88 | Weaken Mind | 11.6 |
| Mind Crush | 10.4 | Mind Crush | 11.8 |
| Kinetic Channel | 9.17 | Kinetic Channel | 8.6 |
| Telekinetic Gust | 6.05 | Telekinetic Gust | 6.0 |
| Project | 5.47 | Project | 8.1 |
| Crushed (Force) | 4.46 | Crushed (Force) | 5.0 |
| Tornadowatch | 3.54 | Tornadowatch | 3.9 |

*Inferred build:* L23: power_of_the_force (cols [1])

## Sentinel/Combat — Ymerillah (gear 375, 53,138 DPS, 189.49 s, APM 57.95)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Blade Rush | 39.53 | Blade Rush | 29.1 |
| Clashing Blast | 30.92 | Clashing Blast | 40.8 |
| Ataru Form | 8.45 | Ataru Form | 12.0 |
| Dispatch | 7.05 | Dispatch | 7.2 |
| Lance | 5.61 | Lance | 3.6 |
| Zealous Strike | 4.22 | Zealous Strike | 3.1 |
| Blade Barrage | 3.11 | Blade Barrage | 2.3 |
| Twin Saber Throw | 1.11 | Twin Saber Throw | 1.9 |

*Inferred build:* L23: lance (cols [1, 2])

## Sorcerer/Lightning — Nealkers (gear 380, 49,895 DPS, 200.543 s, APM 53.55)

| parse ability | parse share % | engine ability | engine share % |
|---|---|---|---|
| Thundering Blast | 16.6 | Thundering Blast | 18.1 |
| Halted Offensive | 15.18 | Halted Offensive  | 12.2 |
| Lightning Bolt | 12.28 | Lightning Bolt | 10.0 |
| Affliction | 11.57 | Affliction | 11.6 |
| Lightning Torrent | 7.98 | Lightning Torrent | 8.3 |
| Crushing Darkness | 7.84 | Crushing Darkness | 11.8 |
| Shock | 6.94 | Shock | 7.6 |
| Crushed (Crushing Darkness) | 6.68 | Crushing Darkness | 11.8 |
| Lightning Flash | 6.2 | Lightning Flash | 6.0 |
| Stormwatch | 4.31 | Stormwatch | 4.1 |

*Inferred build:* L23: halted_offensive (cols [2])

