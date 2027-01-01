# 8.0 tank build catalog — optimization scan & preset comparison

## Assassin/Darkness

- states: 1 (from 6,561 tree combos); Pareto frontier (min DTPS, max TTL): S1
- best DTPS: **4,017.0** / TTL 164.7 s (S1 L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1)
- worst DTPS: 4,017.0 / TTL 164.7 s (S1 L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1)
- preset vs build: preset 3,996.6 DTPS / 153.0 s / HP 611,522 -> build 4,017.0 / 164.7 s / HP 661,726 (Δ +20.4 DTPS, +11.7 s)
- field attribution (preset -> build, one field at a time):

| field | preset | build | one-field ΔDTPS | one-field ΔTTL |
|---|---|---|---|---|
| absorb_active | 0.12 | 0.11 | +20.4 | -0.8 |
| endurance_pct | 0 | 0.1 | +0.0 | +12.6 |

  (cumulative check: 4,017.0 DTPS / 164.7 s)
- fight-profile sensitivity (best state):
  - default 75% melee: S1 4,017.0 DTPS / 164.7 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - all melee (m=1.0): S1 2,763.1 DTPS / 239.5 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - low melee (m=0.1): S1 4,408.5 DTPS / 150.1 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - F/T mixed K/E+I/E (m=0.1): S1 8,379.6 DTPS / 79.0 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1

## Juggernaut/Immortal

- states: 4 (from 6,561 tree combos); Pareto frontier (min DTPS, max TTL): S1
- best DTPS: **4,680.4** / TTL 136.0 s (S1 L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1)
- worst DTPS: 5,001.0 / TTL 127.3 s (S4 L23:2 L27:1 L39:1 L43:2 L51:1 L64:1 L68:1 L73:1)
- marginal values by tier choice:
  - L23: c1 4,680 DTPS / 136.0 s (Δ +0 DTPS, +0.0 s); c2 4,886 DTPS / 130.3 s (Δ +206 DTPS, -5.7 s)
  - L43: c1 4,680 DTPS / 136.0 s (Δ +0 DTPS, +0.0 s); c2 4,790 DTPS / 132.9 s (Δ +109 DTPS, -3.1 s)
- preset vs build: preset 4,989.1 DTPS / 122.6 s / HP 611,522 -> build 4,680.4 / 136.0 s / HP 636,624 (Δ -308.6 DTPS, +13.4 s)
- field attribution (preset -> build, one field at a time):

| field | preset | build | one-field ΔDTPS | one-field ΔTTL |
|---|---|---|---|---|
| defense_active | 0.07 | 0.142222 | -351.5 | +9.3 |
| dr_active | 0.075 | 0.070833 | +46.6 | -1.1 |
| endurance_pct | 0 | 0.05 | +0.0 | +5.0 |

  (cumulative check: 4,680.4 DTPS / 136.0 s)
- fight-profile sensitivity (best state):
  - default 75% melee: S1 4,680.4 DTPS / 136.0 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - all melee (m=1.0): S1 3,401.2 DTPS / 187.2 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - low melee (m=0.1): S1 5,829.2 DTPS / 109.2 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - F/T mixed K/E+I/E (m=0.1): S1 9,104.1 DTPS / 69.9 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1

## Powertech/Shield Tech

- states: 6 (from 6,561 tree combos); Pareto frontier (min DTPS, max TTL): S1
- best DTPS: **4,793.3** / TTL 132.8 s (S1 L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1)
- worst DTPS: 5,240.0 / TTL 121.5 s (S4 L23:1 L27:1 L39:2 L43:2 L51:1 L64:1 L68:1 L73:1)
- marginal values by tier choice:
  - L39: c1 4,793 DTPS / 132.8 s (Δ +0 DTPS, +0.0 s); c2 4,920 DTPS / 129.4 s (Δ +126 DTPS, -3.4 s); c3 4,858 DTPS / 131.0 s (Δ +65 DTPS, -1.8 s)
  - L43: c1 4,793 DTPS / 132.8 s (Δ +0 DTPS, +0.0 s); c2 5,104 DTPS / 124.7 s (Δ +311 DTPS, -8.1 s)
- preset vs build: preset 5,630.8 DTPS / 108.6 s / HP 611,522 -> build 4,793.3 / 132.8 s / HP 636,624 (Δ -837.5 DTPS, +24.2 s)
- field attribution (preset -> build, one field at a time):

| field | preset | build | one-field ΔDTPS | one-field ΔTTL |
|---|---|---|---|---|
| shield_active | 0 | 0.08 | -193.0 | +3.9 |
| absorb_active | 0.06 | 0.252592 | -394.1 | +8.2 |
| dr_active | 0.03 | 0.046667 | -199.8 | +4.0 |
| endurance_pct | 0 | 0.05 | +0.0 | +4.5 |

  (cumulative check: 4,793.3 DTPS / 132.8 s)
- fight-profile sensitivity (best state):
  - default 75% melee: S1 4,793.3 DTPS / 132.8 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - all melee (m=1.0): S1 3,432.6 DTPS / 185.5 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - low melee (m=0.1): S1 5,089.8 DTPS / 125.1 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1
  - F/T mixed K/E+I/E (m=0.1): S1 9,586.5 DTPS / 66.4 s — L23:1 L27:1 L39:1 L43:1 L51:1 L64:1 L68:1 L73:1

