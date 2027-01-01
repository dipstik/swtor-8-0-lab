# Build-difference rotation variants — first pass (fixed couplings)

Monte Carlo 16 seeds x 120 s (seed 9100), DEFAULT_BUILD. Adapted rotation = shipped
rotation with the missing ability replaced by a damaging active granted by the chosen column
(same/near cooldown) or the step removed when the column only grants utility. Variants are
in `research/rotation_variants/`.

| spec | tier | col | missing -> replacement | baseline | broken (shipped rot) | adapted rot | Δ adapted vs baseline | stalls (b/a) |
|---|---|---|---|---|---|---|---|---|
| Guardian/Vigilance | L39 | c1 | overhead_slash -> leaping_strike | 46,960 | 972 | 44,845 | -4.50% | 16/0 |
| Juggernaut/Vengeance | L39 | c3 | impale -> skewering_strike | 46,202 | 972 | 44,845 | -2.94% | 16/0 |
| Marauder/Carnage | L23 | c2 | gore -> driving_gore | 48,706 | 2,045 | 48,706 | +0.00% | 16/0 |
| Operative/Lethality | L68 | c1 | holotraverse -> removed | 49,818 | 16,895 | 31,624 | -36.52% | 16/16 |
| Operative/Lethality | L68 | c2 | holotraverse -> removed | 49,818 | 16,895 | 31,624 | -36.52% | 16/16 |
| Powertech/Pyrotech | L39 | c1 | incendiary_missile -> mandalorian_warhead | 49,464 | 817 | 42,697 | -13.68% | 16/0 |
| Powertech/Shield Tech | L23 | c1 | heavy_flamethrower -> firestorm | 32,190 | 0 | 31,366 | -2.56% | 16/0 |
| Powertech/Shield Tech | L23 | c2 | heavy_flamethrower -> firestorm | 32,190 | 0 | 32,004 | -0.58% | 16/0 |
| Sage/Telekinetics | L23 | c2 | power_of_the_force -> telekinetic_wave | 49,426 | 0 | 46,923 | -5.06% | 16/0 |
| Sage/Telekinetics | L23 | c3 | power_of_the_force -> telekinetic_wave | 49,426 | 0 | 46,923 | -5.06% | 16/0 |
| Scoundrel/Ruffian | L68 | c1 | trick_move -> removed | 38,999 | 16,774 | 31,349 | -19.61% | 16/16 |
| Scoundrel/Ruffian | L68 | c2 | trick_move -> removed | 38,999 | 16,774 | 31,349 | -19.61% | 16/16 |
| Sentinel/Combat | L23 | c3 | lance -> driving_lance | 48,704 | 2,045 | 48,704 | +0.00% | 16/0 |
| Sorcerer/Lightning | L23 | c1 | halted_offensive -> chain_lightning | 50,313 | 0 | 47,718 | -5.16% | 16/0 |
| Sorcerer/Lightning | L23 | c3 | halted_offensive -> chain_lightning | 50,313 | 0 | 47,718 | -5.16% | 16/0 |
| Vanguard/Plasmatech | L39 | c3 | incendiary_round -> armor_piercing_round | 50,082 | 817 | 42,464 | -15.21% | 16/0 |

Adapted variants that beat the shipped baseline: 0 of 16.

Note: these are first-pass mechanical swaps (step replacement) without re-tuning priority order,
rules/proc conditions or cooldown alignment; a winning row is a rotation/build candidate for deeper
tuning, and losing rows may still improve after proper rewrite.
