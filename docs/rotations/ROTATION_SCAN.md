# Rotation library benchmark (8.0 live engine)

Each rotation: spec's shipped preset choices, `DEFAULT_BUILD`, 20 seeds x 120 s;
mean ± stderr.  Reference = the spec's shipped preset rotation (Δ% on the primary
metric: DPS, or HPS for rotations whose name contains 'Heal').  'stalls' = runs that
hit a permanent stall.

## Specs with more than one rotation

| spec | rotation | custom | primary | mean ±SE | Δ% vs shipped | stalls |
|---|---|---|---|---|---|---|
| Assassin/Darkness | Darkness_Rotation.json | no | dps | 26,967.7 ±147.7 | — (shipped) | 0 |
| Assassin/Darkness | darkness.json | no | dps | 24,107.3 ±152.9 | -10.61% | 0 |
| Gunslinger/Dirty Fighting | Dirty Fighting_Rotation.json | yes | dps | 50,612.0 ±130.1 | — (shipped) | 0 |
| Gunslinger/Dirty Fighting | slingertest.json | no | dps | 9,446.5 ±33.9 | -81.34% | 0 |
| Marauder/Annihilation | Annihilation_Rotation.json | no | dps | 47,835.0 ±207.0 | — (shipped) | 0 |
| Marauder/Annihilation | DSTTest.json | no | dps | 13,959.6 ±62.6 | -70.82% | 0 |
| Mercenary/Bodyguard | Bodyguard_Rotation.json | no | dps | 17,921.7 ±70.2 | — (shipped) | 0 |
| Mercenary/Bodyguard | Bodyguard_Heal_Rotation.json | no | hps | 4,860.2 ±48.4 | n/a | 7 |
| Operative/Medicine | Medicine_Rotation.json | no | dps | 19,396.0 ±95.5 | — (shipped) | 0 |
| Operative/Medicine | Medicine_Heal_Rotation.json | no | hps | 11,139.1 ±75.0 | n/a | 0 |
| Sniper/Engineering | Engineering_Rotation.json | no | dps | 52,422.1 ±276.4 | — (shipped) | 0 |
| Sniper/Engineering | snipertest.json | no | dps | 10,084.6 ±68.8 | -80.76% | 0 |
| Sorcerer/Corruption | Corruption_Rotation.json | no | dps | 18,403.7 ±79.2 | — (shipped) | 0 |
| Sorcerer/Corruption | Corruption_Heal_Rotation.json | no | hps | 11,856.6 ±60.9 | n/a | 0 |

## All rotations

| spec | rotation | custom | metric | mean ±SE | Δ% vs shipped | stalls |
|---|---|---|---|---|---|---|
| Assassin/Darkness | Darkness_Rotation.json | no | dps | 26,967.7 ±147.7 | — (shipped) | 0 |
| Assassin/Darkness | darkness.json | no | dps | 24,107.3 ±152.9 | -10.61% | 0 |
| Assassin/Deception | Deception_Rotation.json | no | dps | 46,397.8 ±225.6 | — (shipped) | 0 |
| Assassin/Hatred | Hatred_Rotation.json | no | dps | 48,946.1 ±240.0 | — (shipped) | 0 |
| Commando/Assault Specialist | IO_Rotation.json | yes | dps | 43,719.4 ±198.1 | — (shipped) | 0 |
| Commando/Combat Medic | Combat Medic_Rotation.json | yes | dps | 17,822.9 ±96.8 | — (shipped) | 0 |
| Commando/Gunnery | Gunnery_Rotation.json | yes | dps | 48,003.8 ±167.1 | — (shipped) | 0 |
| Guardian/Focus | Focus_Rotation.json | yes | dps | 48,854.6 ±191.8 | — (shipped) | 0 |
| Guardian/Vigilance | Vigilance_Rotation.json | yes | dps | 46,781.2 ±132.2 | — (shipped) | 0 |
| Gunslinger/Dirty Fighting | Dirty Fighting_Rotation.json | yes | dps | 50,612.0 ±130.1 | — (shipped) | 0 |
| Gunslinger/Dirty Fighting | slingertest.json | no | dps | 9,446.5 ±33.9 | -81.34% | 0 |
| Gunslinger/Saboteur | Saboteur_Rotation.json | yes | dps | 51,027.0 ±265.7 | — (shipped) | 0 |
| Gunslinger/Sharpshooter | Sharpshooter_Rotation.json | yes | dps | 48,773.6 ±189.4 | — (shipped) | 0 |
| Juggernaut/Immortal | Immortal_Rotation.json | no | dps | 25,176.5 ±89.4 | — (shipped) | 0 |
| Juggernaut/Rage | Rage_Rotation.json | no | dps | 48,854.6 ±191.8 | — (shipped) | 0 |
| Juggernaut/Vengeance | Vengeance_Rotation.json | no | dps | 46,407.2 ±164.9 | — (shipped) | 0 |
| Marauder/Annihilation | Annihilation_Rotation.json | no | dps | 47,835.0 ±207.0 | — (shipped) | 0 |
| Marauder/Annihilation | DSTTest.json | no | dps | 13,959.6 ±62.6 | -70.82% | 0 |
| Marauder/Carnage | Carnage_Rotation.json | no | dps | 48,690.1 ±57.8 | — (shipped) | 0 |
| Marauder/Fury | Fury_Rotation.json | no | dps | 48,374.2 ±146.1 | — (shipped) | 0 |
| Mercenary/Arsenal | Arsenal_Rotation.json | no | dps | 47,845.9 ±221.0 | — (shipped) | 0 |
| Mercenary/Bodyguard | Bodyguard_Rotation.json | no | dps | 17,921.7 ±70.2 | — (shipped) | 0 |
| Mercenary/Bodyguard | Bodyguard_Heal_Rotation.json | no | hps | 4,860.2 ±48.4 | n/a | 7 |
| Mercenary/Innovative Ordnance | IO_Rotation.json | no | dps | 45,028.4 ±185.3 | — (shipped) | 0 |
| Operative/Concealment | Concealment_Rotation.json | no | dps | 49,868.3 ±266.8 | — (shipped) | 0 |
| Operative/Lethality | Lethality_Rotation.json | no | dps | 49,988.2 ±167.3 | — (shipped) | 0 |
| Operative/Medicine | Medicine_Rotation.json | no | dps | 19,396.0 ±95.5 | — (shipped) | 0 |
| Operative/Medicine | Medicine_Heal_Rotation.json | no | hps | 11,139.1 ±75.0 | n/a | 0 |
| Powertech/Advanced Prototype | Advanced_Prototype_Rotation.json | no | dps | 56,047.9 ±238.3 | — (shipped) | 0 |
| Powertech/Pyrotech | Pyrotech_Rotation.json | no | dps | 49,817.3 ±208.2 | — (shipped) | 0 |
| Powertech/Shield Tech | Shieldtech_Rotation.json | no | dps | 32,160.3 ±110.0 | n/a | 0 |
| Sage/Balance | Balance_Rotation.json | yes | dps | 50,319.9 ±166.1 | — (shipped) | 0 |
| Sage/Seer | Seer_Rotation.json | yes | dps | 17,449.8 ±80.5 | — (shipped) | 0 |
| Sage/Telekinetics | Telekinetics_Rotation.json | yes | dps | 49,592.5 ±238.2 | — (shipped) | 0 |
| Scoundrel/Ruffian | Ruffian_Rotation.json | yes | dps | 39,369.4 ±155.0 | — (shipped) | 0 |
| Scoundrel/Sawbones | Sawbones_Rotation.json | yes | dps | 19,363.5 ±67.4 | — (shipped) | 0 |
| Scoundrel/Scrapper | Scrapper_Rotation.json | yes | dps | 49,905.1 ±243.4 | — (shipped) | 0 |
| Sentinel/Combat | Combat_Rotation.json | yes | dps | 48,692.5 ±57.2 | — (shipped) | 0 |
| Sentinel/Concentration | Concentration_Rotation.json | yes | dps | 45,465.2 ±125.5 | — (shipped) | 0 |
| Sentinel/Watchman | Watchman_Rotation.json | yes | dps | 47,614.0 ±159.5 | — (shipped) | 0 |
| Shadow/Infiltration | Infiltration_Rotation.json | yes | dps | 46,397.8 ±225.6 | — (shipped) | 0 |
| Shadow/Serenity | Serenity_Rotation.json | yes | dps | 48,964.5 ±238.7 | — (shipped) | 0 |
| Sniper/Engineering | Engineering_Rotation.json | no | dps | 52,422.1 ±276.4 | — (shipped) | 0 |
| Sniper/Engineering | snipertest.json | no | dps | 10,084.6 ±68.8 | -80.76% | 0 |
| Sniper/Marksmanship | Marksmanship_Rotation.json | no | dps | 48,989.7 ±219.9 | — (shipped) | 0 |
| Sniper/Virulence | Virulence_Rotation.json | no | dps | 50,246.8 ±118.6 | — (shipped) | 0 |
| Sorcerer/Corruption | Corruption_Rotation.json | no | dps | 18,403.7 ±79.2 | — (shipped) | 0 |
| Sorcerer/Corruption | Corruption_Heal_Rotation.json | no | hps | 11,856.6 ±60.9 | n/a | 0 |
| Sorcerer/Lightning | Lightning_Rotation.json | no | dps | 50,709.8 ±284.6 | — (shipped) | 0 |
| Sorcerer/Madness | Madness_Rotation.json | no | dps | 50,319.9 ±166.1 | — (shipped) | 0 |
| Vanguard/Plasmatech | Plasmatech_Rotation.json | yes | dps | 49,649.2 ±187.6 | — (shipped) | 0 |
| Vanguard/Tactics | Tactics_Rotation.json | yes | dps | 56,184.4 ±245.4 | — (shipped) | 0 |
