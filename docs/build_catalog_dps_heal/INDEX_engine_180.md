# Engine tree-choice scan (DPS & heal, 8.0 live engine)

Reference build: `DEFAULT_BUILD` (L85); 180 s fight, seed 42; metric = DPS (dps specs) /
HPS (heal specs, heal rotation).  `optimized` = coordinate ascent from the preset's
shipped choices; `Δ%` vs the shipped baseline.

| spec | role | baseline | optimized | Δ% | best single-tier changes (tier: col Δ%) |
|---|---|---|---|---|---|
| Assassin/Deception | dps | 48,523 | 49,029 | +1.04% | L43 c2 +1.04% |
| Assassin/Hatred | dps | 53,654 | 53,654 | +0.00% | — |
| Commando/Assault Specialist | dps | 45,605 | 45,605 | +0.00% | — |
| Commando/Combat Medic | heal | 0 | 0 | n/a (baseline 0) | — |
| Commando/Gunnery | dps | 47,632 | 48,728 | +2.30% | L23 c3 +2.30%; L51 c2 +3.06% |
| Guardian/Focus | dps | 49,409 | 49,511 | +0.21% | L27 c1 +0.21% |
| Guardian/Vigilance | dps | 47,519 | 47,638 | +0.25% | L27 c1 +0.13%; L51 c1 +0.12% |
| Gunslinger/Dirty Fighting | dps | 51,284 | 51,992 | +1.38% | L51 c1 +1.38%; L64 c2 +1.28%; L64 c3 +1.28% |
| Gunslinger/Saboteur | dps | 52,136 | 52,467 | +0.63% | L51 c1 +0.17%; L64 c2 +0.81%; L64 c3 +0.81% |
| Gunslinger/Sharpshooter | dps | 47,834 | 50,388 | +5.34% | L64 c1 +5.34% |
| Juggernaut/Rage | dps | 49,409 | 49,511 | +0.21% | L27 c1 +0.21% |
| Juggernaut/Vengeance | dps | 48,318 | 48,371 | +0.11% | L51 c1 +0.11% |
| Marauder/Annihilation | dps | 49,628 | 50,004 | +0.76% | L27 c2 +0.76% |
| Marauder/Carnage | dps | 49,443 | 49,443 | +0.00% | — |
| Marauder/Fury | dps | 48,706 | 50,832 | +4.37% | L73 c2 +4.37%; L73 c3 +4.37% |
| Mercenary/Arsenal | dps | 48,167 | 48,604 | +0.91% | L39 c1 +0.91%; L51 c1 +1.60% |
| Mercenary/Bodyguard | heal | 4,512 | 4,512 | +0.00% | — |
| Mercenary/Innovative Ordnance | dps | 47,221 | 47,221 | +0.00% | — |
| Operative/Concealment | dps | 50,930 | 50,930 | +0.00% | — |
| Operative/Lethality | dps | 50,789 | 50,789 | +0.00% | — |
| Operative/Medicine | heal | 9,760 | 9,760 | +0.00% | — |
| Powertech/Advanced Prototype | dps | 53,137 | 53,614 | +0.90% | L51 c3 +0.90%; L68 c1 +0.07% |
| Powertech/Pyrotech | dps | 48,962 | 49,184 | +0.45% | L51 c3 +0.45% |
| Sage/Balance | dps | 50,737 | 50,745 | +0.02% | L23 c3 +0.02% |
| Sage/Seer | heal | 4,717 | 4,717 | +0.00% | — |
| Sage/Telekinetics | dps | 49,830 | 49,830 | +0.00% | — |
| Scoundrel/Ruffian | dps | 43,689 | 43,689 | +0.00% | — |
| Scoundrel/Sawbones | heal | 4,080 | 4,080 | +0.00% | — |
| Scoundrel/Scrapper | dps | 50,932 | 50,932 | +0.00% | — |
| Sentinel/Combat | dps | 49,443 | 49,443 | +0.00% | — |
| Sentinel/Concentration | dps | 45,883 | 47,694 | +3.95% | L73 c2 +3.95%; L73 c3 +3.95% |
| Sentinel/Watchman | dps | 49,383 | 49,383 | +0.00% | — |
| Shadow/Infiltration | dps | 48,523 | 49,029 | +1.04% | L43 c3 +1.04% |
| Shadow/Serenity | dps | 53,676 | 53,676 | +0.00% | — |
| Sniper/Engineering | dps | 52,799 | 53,672 | +1.65% | L27 c1 +0.06%; L27 c3 +0.01%; L64 c2 +1.65%; L64 c3 +1.65% |
| Sniper/Marksmanship | dps | 49,795 | 50,329 | +1.07% | L64 c1 +1.07% |
| Sniper/Virulence | dps | 51,114 | 51,390 | +0.54% | L51 c1 +0.54% |
| Sorcerer/Corruption | heal | 11,371 | 11,371 | +0.00% | — |
| Sorcerer/Lightning | dps | 50,808 | 50,808 | +0.00% | — |
| Sorcerer/Madness | dps | 50,737 | 50,737 | +0.00% | — |
| Vanguard/Plasmatech | dps | 49,925 | 49,925 | +0.00% | — |
| Vanguard/Tactics | dps | 53,224 | 53,224 | +0.00% | — |
