# 8.0 Master-Mode boss parse table — swing timers, damage types & fractions

Derived from `docs/parses/8_0_mm_tank_survey.jsonl`: **21 tank-POV parses across 7 8.0 Master-Mode bosses** (8M; tank classes Assassin/Darkness,
Shadow/Kinetic Combat, Powertech/Shield Tech; gear 352–380).
All amounts are recorded damage taken (post-mitigation) from Parsely's Damage Received table, plus an estimated pre-mitigation view (reference 8.0
tank build 380 with each parse's class preset). `Hits` are attack rolls (including dodged/parried/missed/absorbed outcomes). `Avg hit` is recorded
damage per landed roll (rolls minus avoided outcomes from log cadence). DTPS is the mean of per-parse ability DTPS.

## Boss summary — school buckets (hits% / damage%)

`kw` = M/R K/E (melee or ranged physical), `kf` = F/T K/E, `ef` = F/T I/E, `ew` = M/R I/E, `god` = untyped/God. Buckets follow the lab's
`parse_ingest.bucket_of` mapping; `Kinetisch` is normalized to `Kinetic`.

| Boss | Parses | Fight s | DTPS | Hits | Damage | kw M/R K/E | kf F/T K/E | ef F/T I/E | ew M/R I/E | God |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex (7) (`aivela-and-esne`) | 2 | 558 | 16,471 | 1,625 | 18,376,632 | 94.5 / 64.6 | 0.7 / 6.5 | 4.9 / 28.9 | 0.0 / 0.0 | 0.0 / 0.0 |
| Crimson Stalker (19) (`encounter-one`) | 3 | 364 | 12,501 | 1,417 | 13,987,550 | 98.0 / 90.3 | 1.1 / 8.4 | 0.9 / 1.2 | 0.0 / 0.0 | 0.0 / 0.0 |
| Crimson Stalker (5) (`encounter-two`) | 3 | 271 | 14,125 | 861 | 11,558,659 | 90.6 / 66.1 | 0.3 / 1.4 | 8.8 / 28.8 | 0.0 / 0.0 | 0.2 / 3.6 |
| Titax (`mutant-trandoshan-squad`) | 2 | 395 | 25,942 | 847 | 20,513,248 | 54.2 / 23.6 | 0.1 / 0.1 | 45.6 / 76.3 | 0.0 / 0.0 | 0.1 / 0.0 |
| Nefra, Who Bars the Way (`nefra`) | 4 | 305 | 23,057 | 1,381 | 28,181,251 | 69.4 / 60.7 | 0.0 / 0.0 | 26.6 / 38.8 | 0.0 / 0.0 | 3.9 / 0.5 |
| Red (`the-pack-leader`) | 3 | 288 | 17,135 | 321 | 14,687,539 | 74.5 / 75.2 | 0.3 / 0.5 | 25.2 / 24.3 | 0.0 / 0.0 | 0.0 / 0.0 |
| TYTH (`tyth`) | 4 | 386 | 21,525 | 1,346 | 33,195,981 | 86.1 / 59.8 | 6.3 / 18.7 | 7.6 / 21.5 | 0.0 / 0.0 | 0.0 / 0.0 |
| ALL BOSSES (pooled) (`ALL`) | 21 | 354 | 18,783 | 7,798 | 140,500,860 | 83.6 / 60.5 | 1.5 / 6.3 | 14.2 / 32.8 | 0.0 / 0.0 | 0.7 / 0.4 |

## Boss summary — delivery & melee/ranged split (hits% / damage%)

Delivery follows the Parsely Type cell parenthetical (`Melee`, `Ranged`, `Force`, `Tech`, `God`, or untyped). `M/R total` = Melee + Ranged; `Melee of
M/R` is the melee share of M/R hits. `Basic kw` = share of kw/god hits whose ability name starts with `Melee Attack` / `Ranged Attack` (bland swings
for the tank profile).

| Boss | Melee | Ranged | Force | Tech | God/untyped | M/R total | Melee of M/R | Basic kw |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Codex (7) (`aivela-and-esne`) | 92.2 / 61.6 | 2.2 / 3.0 | 3.6 / 19.2 | 2.0 / 16.2 | 0.0 / 0.0 | 94.5 / 64.6 | 97.7% | 34.5% |
| Crimson Stalker (19) (`encounter-one`) | 82.7 / 70.8 | 15.2 / 19.5 | 2.0 / 9.7 | 0.0 / 0.0 | 0.0 / 0.0 | 98.0 / 90.3 | 84.4% | 0.0% |
| Crimson Stalker (5) (`encounter-two`) | 78.0 / 54.7 | 12.5 / 11.5 | 0.5 / 1.6 | 8.7 / 28.6 | 0.2 / 3.6 | 90.6 / 66.1 | 86.2% | 0.0% |
| Titax (`mutant-trandoshan-squad`) | 54.2 / 23.6 | 0.0 / 0.0 | 3.8 / 7.4 | 42.0 / 69.0 | 0.0 / 0.0 | 54.2 / 23.6 | 100.0% | 0.0% |
| Nefra, Who Bars the Way (`nefra`) | 69.4 / 60.7 | 0.0 / 0.0 | 26.6 / 38.8 | 0.0 / 0.0 | 3.9 / 0.5 | 69.4 / 60.7 | 100.0% | 0.0% |
| Red (`the-pack-leader`) | 74.5 / 75.2 | 0.0 / 0.0 | 8.4 / 18.7 | 17.1 / 6.0 | 0.0 / 0.0 | 74.5 / 75.2 | 100.0% | 0.0% |
| TYTH (`tyth`) | 83.7 / 59.6 | 2.5 / 0.2 | 0.0 / 0.0 | 11.7 / 39.7 | 2.2 / 0.4 | 86.1 / 59.8 | 97.2% | 45.6% |
| ALL BOSSES (pooled) (`ALL`) | 78.6 / 57.2 | 5.0 / 3.3 | 6.6 / 14.4 | 8.7 / 24.6 | 1.1 / 0.5 | 83.6 / 60.5 | 94.0% | 16.1% |

## Boss pre-mitigation estimates — reference tank build (380)

**Model estimate, not a logged tooltip.** Estimated pre-mitigation = recorded Damage Received damage / reference tank model squish multiplier for its
bucket (avoidance x shield/absorb x armor/passive DR), using builds.TANK_BUILD (gear 380) with the parsed tank's class preset, that parse's damage-
bucket mix, basic-swing share and main swing geometry. God rows are treated as named M/R K/E and basic-named swings use the bland kw multiplier.
Avoided rolls are grossed up via model avoidance. This is a model estimate, not a logged tooltip. Pre DPS = pre damage / fight duration (pooled); pre
avg hit = pre damage / all hit rolls (average raw per roll, multi-hit bursts split per hit).

| Boss | Parses | Post DTPS | Est. pre DPS | Est. pre total dmg | Mitigation removed | Top pre-mitigation abilities |
|---|---:|---:|---:|---:|---:|---|
| Codex (7) (`aivela-and-esne`) | 2 | 16,471 | 53,302 | 59,469,589 | 69.1% | Ranged Attack (32.1%); Pulse Fire (21.3%); Polarized Ranged Attack (Positive) (14.4%) |
| Crimson Stalker (19) (`encounter-one`) | 3 | 12,501 | 46,729 | 51,069,080 | 72.6% | High-Energy Cleaning Solution (34.3%); Containment Taser (20.2%); Maul (17.5%) |
| Crimson Stalker (5) (`encounter-two`) | 3 | 14,125 | 42,686 | 34,697,836 | 66.7% | Maul (45.0%); Devour (16.7%); Containment Taser (14.0%) |
| Titax (`mutant-trandoshan-squad`) | 2 | 25,942 | 49,045 | 38,781,922 | 47.1% | Frigid Claws (29.8%); Radiation Burns (15.8%); Tx-1Ch E. Gas (12.6%) |
| Nefra, Who Bars the Way (`nefra`) | 4 | 23,057 | 65,168 | 79,603,964 | 64.6% | Twin Attack (79.5%); Voice of the Masters (Any) (19.8%); Nightmare Twin Attack (0.7%) |
| Red (`the-pack-leader`) | 3 | 17,135 | 52,976 | 45,724,144 | 67.9% | Eviscerate (57.9%); Envenomed Bite (24.0%); The Horns (6.5%) |
| TYTH (`tyth`) | 4 | 21,525 | 68,576 | 105,838,147 | 68.6% | Melee Attack (34.6%); Guardian Blast (22.7%); Sweep (17.6%) |
| ALL BOSSES (pooled) (`ALL`) | 21 | 18,783 | 55,803 | 415,184,682 | 66.2% | Twin Attack (15.2%); Melee Attack (8.8%); Eviscerate (6.4%) |

Estimated pre-mitigation damage share by bucket (damage%):

| Boss | kw M/R K/E | kf F/T K/E | ef F/T I/E | ew M/R I/E | God |
|---|---:|---:|---:|---:|---:|
| Codex (7) (`aivela-and-esne`) | 81.4% | 5.2% | 13.4% | 0.0% | 0.0% |
| Crimson Stalker (19) (`encounter-one`) | 93.5% | 6.0% | 0.5% | 0.0% | 0.0% |
| Crimson Stalker (5) (`encounter-two`) | 80.7% | 1.2% | 13.4% | 0.0% | 4.6% |
| Titax (`mutant-trandoshan-squad`) | 46.0% | 0.1% | 53.9% | 0.0% | 0.0% |
| Nefra, Who Bars the Way (`nefra`) | 79.5% | 0.0% | 19.8% | 0.0% | 0.7% |
| Red (`the-pack-leader`) | 88.4% | 0.4% | 11.2% | 0.0% | 0.0% |
| TYTH (`tyth`) | 75.3% | 15.0% | 9.7% | 0.0% | 0.0% |
| ALL BOSSES (pooled) (`ALL`) | 78.4% | 5.5% | 15.6% | 0.0% | 0.5% |

## Per-boss ability tables — swing timers, types & amounts

`Type [bucket]` keeps the raw Parsely Type (multi-type actions show all types). `Timer med` = activation interval median (mean across parses of each
parse's median interval); `Timer reg` = mean of per-parse regular-interval means. `h/a` = hits per activation (multi-hit bursts show > 1; the timer is
between activations, not between individual hits). `—` = no interval available (single activation per parse, e.g. Turret Shot). `Pre dmg`, `Pre %`,
`Pre avg hit` and `Pre DPS` are the model pre-mitigation estimates: `Pre avg hit` = pre damage / all hit rolls.


### Codex (7) (`aivela-and-esne`) — 2 parses · mean fight 558 s · mean DTPS 16,471 · est. pre DPS 53,302 (69.1% removed)
Tanks: 1x Assassin/Darkness, 1x Shadow/Kinetic Combat. Hits 1,625, recorded damage 18,376,632, est. pre-mitigation damage 59,469,589. Basic share of kw 34.5%.

| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ranged Attack | Energy (Melee) [kw] | 530 | 106 | 5.00 | 2.15 | 1.82 | 4,222,782 | 23.0% | 19,089,334 | 32.1% | 17,306 | 36,018 | 0–65,766 | 3,785 | 17,109 | 54.0% | 27.9% |
| Pulse Fire | Energy (Melee) / Energy (Ranged) [kw] | 616 | 590 | 1.04 | 1.38 | 1.05 | 3,299,352 | 18.0% | 12,660,083 | 21.3% | 10,028 | 20,552 | 0–49,410 | 2,957 | 11,347 | 46.6% | 32.6% |
| Polarized Ranged Attack (Positive) | Energy (Melee) [kw] | 205 | 41 | 5.00 | 2.61 | 1.83 | 2,233,949 | 12.2% | 8,536,218 | 14.4% | 25,678 | 41,640 | 4,581–100,527 | 2,002 | 7,651 | 57.6% | 27.3% |
| Polarized Ranged Attack (Negative) | Energy (Melee) [kw] | 180 | 36 | 5.00 | 2.15 | 1.84 | 2,095,175 | 11.4% | 8,083,361 | 13.6% | 23,024 | 44,908 | 3,598–56,004 | 1,878 | 7,245 | 49.4% | 35.0% |
| Radiance | Elemental (Force) [ef] | 43 | 43 | 1.00 | 7.72 | 3.44 | 2,038,017 | 11.1% | 3,058,249 | 5.1% | 50,950 | 71,122 | 24,133–110,529 | 1,827 | 2,741 | 7.0% | 0.0% |
| Charge Fire | Energy (Tech) [kf] | 11 | 11 | 1.00 | 9.78 | 7.63 | 1,200,950 | 6.5% | 3,081,509 | 5.2% | 109,177 | 280,137 | 38,875–193,641 | 1,076 | 2,762 | 0.0% | 72.7% |
| Polarized Energy Burst | Elemental (Tech) [ef] | 6 | 6 | 1.00 | 48.76 | 18.80 | 896,774 | 4.9% | 1,345,699 | 2.3% | 224,194 | 224,283 | 214,322–247,314 | 804 | 1,206 | 33.3% | 0.0% |
| Purification | Elemental (Force) [ef] | 4 | 4 | 1.00 | 53.82 | 53.82 | 890,952 | 4.8% | 1,336,963 | 2.2% | 222,738 | 334,241 | 211,251–243,995 | 799 | 1,198 | 0.0% | 0.0% |
| Overdrive Energy Burst | Elemental (Tech) [ef] | 2 | 2 | 1.00 | 12.87 | 12.87 | 572,290 | 3.1% | 858,779 | 1.4% | 572,290 | 429,389 | 572,290–572,290 | 1,026 | 770 | 50.0% | 0.0% |
| Destructive Interference | Elemental (Force) [ef] | 10 | 8 | 1.25 | 51.24 | 44.18 | 394,942 | 2.1% | 592,650 | 1.0% | 43,882 | 59,265 | 26,674–52,763 | 354 | 531 | 10.0% | 0.0% |
| Polarized Charge Fire (Negative) | Elemental (Force) [ef] | 1 | 1 | 1.00 | — | — | 207,951 | 1.1% | 312,051 | 0.5% | 207,951 | 312,051 | 207,951–207,951 | 373 | 280 | 0.0% | 0.0% |
| Super Energy Burst | Elemental (Tech) [ef] | 7 | 6 | 1.17 | 30.05 | 0.99 | 204,580 | 1.1% | 306,993 | 0.5% | 204,580 | 43,856 | 0–204,580 | 183 | 275 | 85.7% | 0.0% |
| Residual Burn | Internal (Tech) [ef] | 6 | 6 | 1.00 | 2.94 | 2.94 | 106,539 | 0.6% | 159,872 | 0.3% | 21,308 | 26,645 | 20,631–21,554 | 95 | 143 | 16.7% | 0.0% |
| Polarized Pulse Fire (Negative) | Energy (Ranged) [kw] | 4 | 4 | 1.00 | 1.60 | 1.57 | 12,379 | 0.1% | 47,829 | 0.1% | 6,190 | 11,957 | 2,991–9,388 | 22 | 43 | 50.0% | 50.0% |

### Crimson Stalker (19) (`encounter-one`) — 3 parses · mean fight 364 s · mean DTPS 12,501 · est. pre DPS 46,729 (72.6% removed)
Tanks: 1x Assassin/Darkness, 1x Powertech/Shield Tech, 1x Shadow/Kinetic Combat. Hits 1,417, recorded damage 13,987,550, est. pre-mitigation damage 51,069,080. Basic share of kw 0.0%.

| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| High-Energy Cleaning Solution | Energy (Melee) [kw] | 510 | 170 | 3.00 | 0.64 | 0.58 | 4,647,394 | 33.2% | 17,537,950 | 34.3% | 51,638 | 34,388 | 4,535–186,570 | 4,189 | 16,048 | 82.4% | 6.5% |
| Containment Taser | Energy (Ranged) [kw] | 216 | 54 | 4.00 | 3.09 | 3.06 | 2,726,935 | 19.5% | 10,311,211 | 20.2% | 35,415 | 47,737 | 3,343–65,189 | 2,480 | 9,435 | 64.4% | 18.5% |
| Maul | Energy (Melee) [kw] | 399 | 131 | 3.05 | 1.52 | 0.95 | 2,410,908 | 17.2% | 8,936,569 | 17.5% | 14,882 | 22,397 | 1,451–62,498 | 2,236 | 8,177 | 59.4% | 19.3% |
| Envenomed Bite | Energy (Melee) [kw] | 170 | 158 | 1.08 | 1.41 | 1.01 | 1,972,474 | 14.1% | 7,597,918 | 14.9% | 20,984 | 44,694 | 1,187–41,350 | 1,625 | 6,952 | 44.7% | 31.2% |
| Trample | Kinetic (Force) [kf] | 7 | 7 | 1.00 | 59.07 | 59.07 | 874,990 | 6.3% | 2,274,394 | 4.5% | 124,999 | 324,913 | 50,886–193,318 | 820 | 2,081 | 0.0% | 42.9% |
| The Horns | Energy (Melee) [kw] | 6 | 3 | 2.00 | 171.66 | 171.66 | 302,494 | 2.2% | 1,161,415 | 2.3% | 100,831 | 193,569 | 50,970–172,083 | 368 | 1,063 | 50.0% | 33.3% |
| Devour | Energy (Melee) [kw] | 12 | 4 | 3.00 | 23.89 | 0.43 | 282,661 | 2.0% | 1,073,586 | 2.1% | 40,380 | 89,465 | 15,866–68,271 | 356 | 982 | 41.7% | 33.3% |
| Bite | Energy (Melee) [kw] | 42 | 13 | 3.23 | 1.38 | 0.89 | 222,112 | 1.6% | 864,347 | 1.7% | 10,096 | 20,580 | 6,024–19,083 | 324 | 791 | 47.6% | 42.9% |
| Pounce | Kinetic (Force) [kf] | 4 | 4 | 1.00 | 36.73 | 18.66 | 220,120 | 1.6% | 574,345 | 1.1% | 55,030 | 143,586 | 35,267–76,703 | 508 | 526 | 0.0% | 50.0% |
| Ruinous Corrosion | Elemental (Force) [ef] | 11 | 10 | 1.10 | 113.55 | 113.10 | 173,950 | 1.2% | 253,758 | 0.5% | 15,814 | 23,069 | 14,322–18,951 | 213 | 232 | 0.0% | 0.0% |
| Maim | Energy (Melee) [kw] | 33 | 9 | 3.67 | 66.34 | 57.55 | 69,856 | 0.5% | 267,158 | 0.5% | 4,366 | 8,096 | 604–7,791 | 62 | 244 | 51.5% | 24.2% |
| Photosensitivity | Kinetic (Force) [kf] | 2 | 2 | 1.00 | 14.67 | 14.67 | 50,617 | 0.4% | 130,300 | 0.3% | 25,308 | 65,150 | 21,987–28,630 | 153 | 119 | 0.0% | 0.0% |
| Dismember | Kinetic (Force) [kf] | 3 | 3 | 1.00 | 1.07 | 1.07 | 33,039 | 0.2% | 86,130 | 0.2% | 11,013 | 28,710 | 2,473–17,479 | 43 | 79 | 0.0% | 33.3% |
| Power Surge | Elemental (Force) [ef] | 2 | 2 | 1.00 | — | — | 0 | 0.0% | 0 | 0.0% | 0 | 0 | 0–0 | 0 | 0 | 0.0% | 0.0% |

### Crimson Stalker (5) (`encounter-two`) — 3 parses · mean fight 271 s · mean DTPS 14,125 · est. pre DPS 42,686 (66.7% removed)
Tanks: 1x Assassin/Darkness, 1x Powertech/Shield Tech, 1x Shadow/Kinetic Combat. Hits 861, recorded damage 11,558,659, est. pre-mitigation damage 34,697,836. Basic share of kw 0.0%.

| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Maul | Energy (Melee) [kw] | 481 | 155 | 3.10 | 1.48 | 0.71 | 4,259,484 | 36.9% | 15,598,551 | 45.0% | 15,377 | 32,429 | 0–123,080 | 5,198 | 19,190 | 42.4% | 28.1% |
| Sanitizing Fire | Internal (Tech) [ef] | 75 | 75 | 1.00 | 1.01 | 1.01 | 3,310,820 | 28.6% | 4,638,210 | 13.4% | 47,983 | 61,843 | 24,014–97,259 | 4,064 | 5,706 | 8.0% | 0.0% |
| Devour | Energy (Melee) [kw] | 90 | 44 | 2.05 | 1.77 | 1.71 | 1,566,841 | 13.6% | 5,782,913 | 16.7% | 50,543 | 64,255 | 0–70,649 | 1,902 | 7,114 | 65.6% | 14.4% |
| Containment Taser | Energy (Ranged) [kw] | 108 | 27 | 4.00 | 3.08 | 3.06 | 1,328,488 | 11.5% | 4,848,646 | 14.0% | 36,902 | 44,895 | 10,443–66,589 | 1,615 | 5,965 | 66.7% | 19.4% |
| Turret Shot | God (God) [god] | 2 | 2 | 1.00 | — | — | 419,928 | 3.6% | 1,612,454 | 4.6% | 209,964 | 806,227 | 209,964–209,964 | 793 | 1,984 | 0.0% | 0.0% |
| Maim | Energy (Melee) [kw] | 54 | 14 | 3.86 | 1.12 | 0.71 | 225,759 | 2.0% | 816,676 | 2.4% | 5,644 | 15,124 | 2,239–7,264 | 274 | 1,005 | 25.9% | 22.2% |
| Envenomed Bite | Energy (Melee) [kw] | 31 | 23 | 1.35 | 1.19 | 1.12 | 207,871 | 1.8% | 738,806 | 2.1% | 23,097 | 23,832 | 0–34,534 | 246 | 909 | 71.0% | 16.1% |
| Pounce | Kinetic (Force) [kf] | 3 | 3 | 1.00 | 94.17 | 94.17 | 161,685 | 1.4% | 415,316 | 1.2% | 53,895 | 138,439 | 27,310–93,776 | 308 | 511 | 0.0% | 100.0% |
| Claw | Energy (Melee) [kw] | 16 | 16 | 1.00 | 0.36 | 0.34 | 57,068 | 0.5% | 219,708 | 0.6% | 28,534 | 13,732 | 0–28,534 | 101 | 270 | 87.5% | 12.5% |
| Ruinous Corrosion | Elemental (Force) [ef] | 1 | 1 | 1.00 | — | — | 20,715 | 0.2% | 26,558 | 0.1% | 20,715 | 26,558 | 20,715–20,715 | 74 | 33 | 0.0% | 0.0% |

### Titax (`mutant-trandoshan-squad`) — 2 parses · mean fight 395 s · mean DTPS 25,942 · est. pre DPS 49,045 (47.1% removed)
Tanks: 1x Powertech/Shield Tech, 1x Shadow/Kinetic Combat. Hits 847, recorded damage 20,513,248, est. pre-mitigation damage 38,781,922. Basic share of kw 0.0%.

| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Radiation Burns | Internal (Tech) [ef] | 124 | 124 | 1.00 | 1.00 | 1.00 | 4,532,545 | 22.1% | 6,134,834 | 15.8% | 41,968 | 49,474 | 23,809–49,082 | 5,732 | 7,758 | 12.9% | 0.0% |
| Tx-1Ch E. Gas | Internal (Tech) [ef] | 18 | 18 | 1.00 | 8.29 | 7.66 | 3,816,505 | 18.6% | 4,892,955 | 12.6% | 212,028 | 271,831 | 143,565–251,704 | 9,653 | 6,188 | 0.0% | 0.0% |
| Frigid Claws | Energy (Melee) [kw] | 201 | 67 | 3.00 | 2.10 | 2.07 | 3,074,726 | 15.0% | 11,564,620 | 29.8% | 33,421 | 57,535 | 7,762–81,440 | 7,777 | 14,625 | 54.2% | 31.3% |
| Caustic Plume | Elemental (Tech) [ef] | 152 | 236 | 1.06 | 1.61 | 1.14 | 1,715,712 | 8.4% | 2,367,029 | 6.1% | 11,711 | 15,573 | 4,967–15,732 | 2,170 | 2,993 | 3.6% | 0.0% |
| Scorching Flames | Elemental (Tech) [ef] | 21 | 21 | 1.00 | 0.52 | 0.52 | 1,458,436 | 7.1% | 2,032,057 | 5.2% | 132,585 | 96,765 | 123,746–143,192 | 1,844 | 2,570 | 47.6% | 0.0% |
| Ayhis & Eru | Elemental (Tech) [ef] | 15 | 15 | 1.00 | 0.60 | 0.54 | 1,370,167 | 6.7% | 1,756,624 | 4.5% | 91,344 | 117,108 | 68,791–99,983 | 3,466 | 2,222 | 0.0% | 0.0% |
| Envenomed Strike | Energy (Melee) [kw] | 30 | 30 | 1.00 | 8.21 | 7.54 | 1,269,444 | 6.2% | 4,502,086 | 11.6% | 105,787 | 150,070 | 24,086–196,020 | 3,211 | 5,694 | 60.0% | 26.7% |
| The Fires of Greus | Elemental (Force) [ef] | 24 | 24 | 1.00 | 2.01 | 1.99 | 1,148,539 | 5.6% | 1,480,775 | 3.8% | 49,936 | 61,699 | 33,444–100,332 | 1,452 | 1,873 | 4.2% | 0.0% |
| Electrical Overload | Elemental (Tech) [ef] | 21 | 21 | 1.00 | 1.03 | 1.04 | 911,285 | 4.4% | 1,305,363 | 3.4% | 45,564 | 62,160 | 31,176–63,807 | 1,152 | 1,651 | 4.8% | 0.0% |
| Pummel | Energy (Melee) [kw] | 228 | 76 | 3.00 | 2.11 | 2.06 | 503,334 | 2.5% | 1,785,075 | 4.6% | 3,545 | 7,829 | 738–8,228 | 1,273 | 2,257 | 37.7% | 36.8% |
| Venom of Hissyphis (Any) | Internal (Force) [ef] | 8 | 8 | 1.00 | 16.60 | 15.06 | 366,699 | 1.8% | 470,127 | 1.2% | 45,837 | 58,766 | 39,154–56,634 | 927 | 595 | 0.0% | 0.0% |
| Crush the Weak | Elemental (Tech) / Kinetic (Tech) [ef] | 4 | 4 | 1.00 | 196.35 | 196.35 | 343,974 | 1.7% | 483,701 | 1.2% | 85,994 | 120,925 | 13,831–135,684 | 435 | 612 | 0.0% | 25.0% |
| Rampant Mutation | God (Tech) [god] | 1 | 1 | 1.00 | — | — | 1,882 | 0.0% | 6,675 | 0.0% | 1,882 | 6,675 | 1,882–1,882 | 5 | 8 | 0.0% | 100.0% |

### Nefra, Who Bars the Way (`nefra`) — 4 parses · mean fight 305 s · mean DTPS 23,057 · est. pre DPS 65,168 (64.6% removed)
Tanks: 3x Assassin/Darkness, 1x Powertech/Shield Tech. Hits 1,381, recorded damage 28,181,251, est. pre-mitigation damage 79,603,964. Basic share of kw 0.0%.

| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Twin Attack | Energy (Melee) [kw] | 959 | 321 | 2.99 | 3.11 | 3.14 | 17,101,949 | 60.7% | 63,294,374 | 79.5% | 39,046 | 66,000 | 0–186,392 | 14,031 | 51,816 | 54.3% | 27.0% |
| Voice of the Masters (Any) | Internal (Force) [ef] | 368 | 368 | 1.00 | 1.00 | 1.01 | 10,930,295 | 38.8% | 15,753,144 | 19.8% | 30,877 | 42,807 | 14,097–91,876 | 8,900 | 12,896 | 3.8% | 0.0% |
| Nightmare Twin Attack | God (God) [god] | 54 | 18 | 3.00 | 56.44 | 56.40 | 149,007 | 0.5% | 556,446 | 0.7% | 5,731 | 10,305 | 0–12,998 | 126 | 456 | 51.9% | 24.1% |

### Red (`the-pack-leader`) — 3 parses · mean fight 288 s · mean DTPS 17,135 · est. pre DPS 52,976 (67.9% removed)
Tanks: 1x Assassin/Darkness, 1x Powertech/Shield Tech, 1x Shadow/Kinetic Combat. Hits 321, recorded damage 14,687,539, est. pre-mitigation damage 45,724,144. Basic share of kw 0.0%.

| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Eviscerate | Energy (Melee) [kw] | 125 | 125 | 1.00 | 3.10 | 3.06 | 7,157,345 | 48.7% | 26,487,933 | 57.9% | 125,567 | 211,903 | 0–274,072 | 8,687 | 30,689 | 54.4% | 24.8% |
| Envenomed Bite | Energy (Melee) [kw] | 102 | 100 | 1.02 | 0.82 | 0.62 | 3,055,398 | 20.8% | 10,968,311 | 24.0% | 66,422 | 107,532 | 0–132,724 | 3,306 | 12,708 | 54.9% | 24.5% |
| Festering Wound | Internal (Force) [ef] | 21 | 19 | 1.11 | 43.13 | 33.13 | 2,007,459 | 13.7% | 2,936,428 | 6.4% | 125,466 | 139,830 | 27,074–475,879 | 2,387 | 3,402 | 23.8% | 0.0% |
| The Horns | Energy (Melee) [kw] | 12 | 6 | 2.00 | 41.88 | 30.45 | 835,065 | 5.7% | 2,967,281 | 6.5% | 92,785 | 247,273 | 33,323–152,460 | 1,334 | 3,438 | 25.0% | 25.0% |
| Acidic Jet | Elemental (Force) [ef] | 2 | 2 | 1.00 | 0.53 | 0.53 | 588,924 | 4.0% | 755,031 | 1.7% | 294,462 | 377,515 | 297,240–291,684 | 1,852 | 875 | 0.0% | 0.0% |
| Red Venom | Internal (Tech) [ef] | 24 | 24 | 1.00 | 90.68 | 90.39 | 508,161 | 3.5% | 757,303 | 1.7% | 23,098 | 31,554 | 14,013–40,397 | 590 | 877 | 8.3% | 0.0% |
| Venomous Bile | Internal (Tech) [ef] | 31 | 31 | 1.00 | 2.00 | 2.01 | 380,300 | 2.6% | 543,991 | 1.2% | 13,582 | 17,548 | 3,919–40,363 | 464 | 630 | 9.7% | 0.0% |
| Chemical Burn | Elemental (Force) [ef] | 3 | 3 | 1.00 | 2.99 | 2.99 | 78,512 | 0.5% | 117,815 | 0.3% | 39,256 | 39,272 | 38,455–40,057 | 346 | 137 | 33.3% | 0.0% |
| Trample | Kinetic (Force) [kf] | 1 | 1 | 1.00 | — | — | 76,375 | 0.5% | 190,051 | 0.4% | 76,375 | 190,051 | 76,375–76,375 | 240 | 220 | 0.0% | 100.0% |

### TYTH (`tyth`) — 4 parses · mean fight 386 s · mean DTPS 21,525 · est. pre DPS 68,576 (68.6% removed)
Tanks: 2x Assassin/Darkness, 1x Powertech/Shield Tech, 1x Shadow/Kinetic Combat. Hits 1,346, recorded damage 33,195,981, est. pre-mitigation damage 105,838,147. Basic share of kw 45.6%.

| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Melee Attack | Energy (Melee) [kw] | 495 | 165 | 3.00 | 3.04 | 1.87 | 8,355,217 | 25.2% | 36,633,665 | 34.6% | 36,807 | 74,007 | 0–86,817 | 5,368 | 23,736 | 54.1% | 23.4% |
| Guardian Blast | Energy (Melee) [kw] | 382 | 366 | 1.04 | 0.78 | 0.47 | 6,427,819 | 19.4% | 24,057,334 | 22.7% | 29,758 | 62,977 | 6,175–71,992 | 4,241 | 15,588 | 43.5% | 27.0% |
| Energy Wave | Energy (Tech) [kf] | 49 | 49 | 1.00 | 18.77 | 12.34 | 5,206,559 | 15.7% | 13,310,322 | 12.6% | 162,705 | 271,639 | 12,605–347,898 | 3,362 | 8,624 | 34.7% | 30.6% |
| Sweep | Energy (Melee) [kw] | 249 | 83 | 3.00 | 6.36 | 6.38 | 5,005,249 | 15.1% | 18,678,789 | 17.6% | 43,149 | 75,015 | 3,883–100,693 | 3,261 | 12,103 | 53.4% | 24.5% |
| Energy Pulse | Elemental (Tech) [ef] | 27 | 27 | 1.00 | 1.84 | 1.75 | 2,649,649 | 8.0% | 3,809,966 | 3.6% | 101,910 | 141,110 | 69,453–169,176 | 1,697 | 2,469 | 3.7% | 0.0% |
| Volatile Platform | Internal (Tech) [ef] | 57 | 42 | 1.36 | 25.08 | 17.42 | 2,242,532 | 6.8% | 3,184,946 | 3.0% | 41,528 | 55,876 | 23,698–96,671 | 1,447 | 2,064 | 5.3% | 0.0% |
| Magma Burst | Elemental (Tech) [ef] | 18 | 18 | 1.00 | 2.66 | 2.37 | 2,234,924 | 6.7% | 3,278,564 | 3.1% | 124,162 | 182,142 | 48,121–229,281 | 1,411 | 2,124 | 0.0% | 0.0% |
| Energy Lance | Energy (Tech) [kf] | 7 | 7 | 1.00 | 71.40 | 48.57 | 850,771 | 2.6% | 2,164,746 | 2.0% | 121,539 | 309,249 | 79,846–195,791 | 785 | 1,403 | 0.0% | 71.4% |
| Multi-Phase Shield | Kinetic [kf] | 29 | 29 | 1.00 | 2.14 | 1.41 | 145,958 | 0.4% | 372,828 | 0.4% | 5,033 | 12,856 | 51–23,070 | 95 | 242 | 0.0% | 0.0% |
| Ranged Attack | Energy (Ranged) [kw] | 33 | 26 | 1.27 | 0.60 | 0.38 | 77,303 | 0.2% | 346,987 | 0.3% | 7,028 | 10,515 | 0–16,896 | 72 | 225 | 66.7% | 21.2% |

## Notes & caveats

- **Timer meaning:** multi-hit bursts (h/a > 1) have one activation timer but several hit rolls inside the burst; for single-hit streams (h/a ≈ 1,
  e.g. Voice of the Masters 1.00 s, Sanitizing Fire 1.01 s, Radiation Burns 1.00 s) the timer is the stream cadence. Dark Ward/Bulwark uses the burst
  swing interval and hits/activation.
- **Parsely Type inconsistencies retained:** Aivela & Esne `Ranged Attack` and both `Polarized Ranged Attack` rows are typed `Energy (Melee)` (names
  say Ranged); `Pulse Fire` has both `Energy (Melee)` and `Energy (Ranged)` rows; `Crush the Weak` appears as `Kinetic (Tech)` and `Elemental (Tech)`;
  `Multi-Phase Shield` is untyped `Kinetic`/`Kinetisch` (lab bucket `kf`, delivery `untyped`); `God` rows (e.g. Nightmare Twin Attack, Turret Shot,
  Rampant Mutation) are untyped. Delivery fractions follow the raw Type cell, so Aivela & Esne looks melee-heavy despite the Ranged Attack names.
- **Weights for the tank model:** use the school buckets by damage share as `kw` (M/R K/E, includes melee and ranged), `kf`, `ef`, `ew`, `god`; `basic
  kw` gives the bland share of kw/god hits (`Melee Attack` / `Ranged Attack`). No boss has M/R I/E (`ew`) rows. `god` is kept separate here;
  `parse_ingest.bucket_of` maps it to kw when building a profile.
- **Pre-mitigation estimates (how to read them):** recorded damage is divided by the reference tank model's squish for that row's bucket using
  `builds.TANK_BUILD` (8.0 tank build, gear 380) plus the parsed tank's class preset, the parse's bucket damage mix, basic-swing share and main swing
  geometry (Darkness gets its dynamic Dark Ward/Bulwark cycle). Avoidance, shield/absorb and armor/passive DR are all removed, so pre values answer
  'what would this boss do to an unmitigated target?'. Parsed tanks were gear 352–380 and may have played different stat splits, so treat pre numbers
  as ± model estimates, strongest for relative per-ability/per-boss comparisons; per-parse inputs/outputs are in `8_0_mm_boss_timers.json` under
  `bosses[*].pre_mitigation.per_parse`. `Pre avg hit` divides by all hit rolls (avoided rolls grossed up as full raw hits via the model). God/untyped
  rows use the named kw multiplier; basic-named swings use the bland kw multiplier.
- **Sample limits:** 8M Master-Mode tank POVs only (2–4 parses per boss, 21 total; Assassin/Darkness, Shadow/Kinetic Combat, Powertech/Shield Tech;
  gear 352–380). Amounts scale with tank mitigation/gear and fight length; cadence and type fractions are the stable parts. `Power Surge` has 2 hits
  and 0 recorded damage (listed for completeness).
- **Swing geometry summary:** Nefra Twin Attack 3.11 s × 2.99 hits (plus Voice of the Masters at 1.00 s, 38.8% of damage); Tyth Melee Attack 3.02 s ×
  3.0 + Sweep 6.28 s × 3.0, Guardian Blast 0.78 s stream; Aivela & Esne Ranged/Polarized volleys 2.15–2.61 s × 5 hits + Pulse Fire 1.38 s stream; Pack
  Leader Eviscerate 3.10 s + Envenomed Bite 0.89 s; Encounter One High-Energy Cleaning Solution 0.62 s × 3, Maul 1.50 s × 3.05, Containment Taser 3.10
  s × 4; Encounter Two Maul 1.41 s × 3.1, Containment Taser 3.08 s × 4 + Sanitizing Fire 1.01 s; Mutant squad Frigid Claws 2.10 s × 3 and Pummel 2.11
  s × 3 + Radiation Burns 1.00 s stream.
