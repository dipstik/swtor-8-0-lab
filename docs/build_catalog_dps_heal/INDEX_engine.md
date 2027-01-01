# Engine tree-choice scan (DPS & heal, 8.0 live engine)

Reference build: `DEFAULT_BUILD` (L85); 30 s fight, seed 42; metric = DPS (dps specs) /
HPS (heal specs, heal rotation).  `optimized` = coordinate ascent from the preset's
shipped choices; `Δ%` vs the shipped baseline.

| spec | role | baseline | optimized | Δ% | best single-tier changes (tier: col Δ%) |
|---|---|---|---|---|---|
| Assassin/Deception | dps | 45,062 | 47,462 | +5.33% | L39 c1 +0.71%; L43 c2 +4.34%; L43 c3 +4.64% |
| Assassin/Hatred | dps | 49,546 | 49,546 | +0.00% | — |
| Commando/Assault Specialist | dps | 46,997 | 47,505 | +1.08% | L23 c2 +1.08%; L39 c1 +0.55% |
| Commando/Combat Medic | heal | 0 | 0 | n/a (baseline 0) | — |
| Commando/Gunnery | dps | 54,480 | 54,480 | +0.00% | — |
| Guardian/Focus | dps | 52,038 | 52,038 | +0.00% | — |
| Guardian/Vigilance | dps | 46,070 | 46,166 | +0.21% | L51 c1 +0.21% |
| Gunslinger/Dirty Fighting | dps | 59,832 | 60,898 | +1.78% | L43 c1 +1.78%; L64 c2 +2.98%; L64 c3 +2.98% |
| Gunslinger/Saboteur | dps | 54,637 | 55,650 | +1.85% | L27 c2 +0.26%; L51 c1 +1.61% |
| Gunslinger/Sharpshooter | dps | 53,075 | 55,688 | +4.92% | L39 c2 +1.47%; L64 c1 +3.69% |
| Juggernaut/Rage | dps | 52,038 | 52,038 | +0.00% | — |
| Juggernaut/Vengeance | dps | 45,087 | 46,900 | +4.02% | L23 c2 +3.22%; L23 c3 +0.23%; L39 c1 +0.74%; L51 c1 +0.35% |
| Marauder/Annihilation | dps | 46,410 | 46,410 | +0.00% | — |
| Marauder/Carnage | dps | 47,757 | 48,815 | +2.21% | L73 c2 +2.21%; L73 c3 +2.21% |
| Marauder/Fury | dps | 49,648 | 49,648 | +0.00% | — |
| Mercenary/Arsenal | dps | 54,497 | 54,497 | +0.00% | — |
| Mercenary/Bodyguard | heal | 6,599 | 6,599 | +0.00% | — |
| Mercenary/Innovative Ordnance | dps | 48,864 | 48,994 | +0.27% | L51 c1 +0.27% |
| Operative/Concealment | dps | 56,160 | 56,511 | +0.62% | L23 c2 +0.62% |
| Operative/Lethality | dps | 47,579 | 47,579 | +0.00% | — |
| Operative/Medicine | heal | 17,545 | 17,545 | +0.00% | — |
| Powertech/Advanced Prototype | dps | 79,130 | 81,359 | +2.82% | L68 c1 +2.82% |
| Powertech/Pyrotech | dps | 61,809 | 61,892 | +0.13% | L68 c1 +0.13% |
| Sage/Balance | dps | 54,115 | 55,499 | +2.56% | L23 c2 +1.34%; L23 c3 +2.56% |
| Sage/Seer | heal | 6,894 | 6,894 | +0.00% | — |
| Sage/Telekinetics | dps | 58,796 | 58,796 | +0.00% | — |
| Scoundrel/Ruffian | dps | 48,794 | 48,794 | +0.00% | — |
| Scoundrel/Sawbones | heal | 7,374 | 7,374 | +0.00% | — |
| Scoundrel/Scrapper | dps | 56,160 | 56,511 | +0.62% | L23 c2 +0.62% |
| Sentinel/Combat | dps | 47,757 | 48,815 | +2.21% | L73 c2 +2.21%; L73 c3 +2.21% |
| Sentinel/Concentration | dps | 47,241 | 47,241 | +0.00% | — |
| Sentinel/Watchman | dps | 46,872 | 46,872 | +0.00% | — |
| Shadow/Infiltration | dps | 45,062 | 47,462 | +5.33% | L39 c3 +0.71%; L43 c2 +4.64%; L43 c3 +4.34% |
| Shadow/Serenity | dps | 49,680 | 49,680 | +0.00% | — |
| Sniper/Engineering | dps | 52,785 | 54,442 | +3.14% | L64 c2 +2.89%; L64 c3 +2.89% |
| Sniper/Marksmanship | dps | 50,692 | 53,338 | +5.22% | L39 c1 +1.16%; L39 c2 +5.00%; L51 c1 +0.04% |
| Sniper/Virulence | dps | 59,554 | 61,612 | +3.46% | L64 c2 +3.46%; L64 c3 +3.46% |
| Sorcerer/Corruption | heal | 12,293 | 12,293 | +0.00% | — |
| Sorcerer/Lightning | dps | 59,790 | 59,790 | +0.00% | — |
| Sorcerer/Madness | dps | 54,115 | 54,838 | +1.34% | L23 c2 +1.34% |
| Vanguard/Plasmatech | dps | 62,374 | 62,374 | +0.00% | — |
| Vanguard/Tactics | dps | 78,466 | 78,585 | +0.15% | L39 c2 +0.15%; L68 c1 +0.68% |
