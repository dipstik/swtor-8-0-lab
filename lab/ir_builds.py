"""IR-dependent default builds for SWTOR 8.0 item ratings 352-412 (level 85).

Live 8.0 (Masters of the Force) gear caps at item rating 380.  Ratings 382-412 are present in
the 8.0 item data / PTS tables and are included so the defaults keep working if the cap rises.

Per-piece budgets come from 8.0 item pages (Jedipedia `itm.gen.motf` Kalikoran/Ventura pieces):
full-budget DPS/heal piece anchors at every observed rating 352..412 (interpolated between
snapshots), e.g.:

    IR   Mastery  Endurance  Power  Tertiary
    352   1383     1727       982    694
    370   1656     2076      1184    831   (interpolated)
    380   1829     2295      1311    918   (378/382 interpolation)
    412   2501     3151      1806   1255

Full set = 10 full-budget core pieces + 2 waist/wrists (full Mastery, reduced End/Power, no
tertiary) + 2 relics (reduced End/Power only, no tertiary); 10 tertiary pieces + 14 augments
x 147.  Tank pieces scale from the DPS piece with the 352/412 tank ratios; heavy armor
reference is linear (352 -> 11,798; 380 -> 12,728; 412 -> 13,791).

Tank/Heal/DPS build keys:
  tank_1.5            max Defense (10 pieces + 14 Defense augments), base 1.5 s GCD
  tank_1.5_balanced   Defense floor; all 14 augments split Shield/Absorb
  tank_1.5_crit       Defense floor; 14 Crit augments (2,058 Crit), base 1.5 s GCD
  tank_1.4            legal 1.4 s route: one DPS piece swap + 9 alacrity augments (below floor)
  tank_1.4_zeal       5 alac augments (735) + guild Zeal +5% = 1.4 s GCD (1.5 s without Zeal)
  dps_1.5             Accuracy 110% (2,862), no Alacrity, rest Critical
  dps_1.4 / dps_1.3   Accuracy 110% + Alacrity to 1.4 s / 1.3 s GCD, rest Critical
  dps_pvp_1.4         105% Accuracy + 1.4 s GCD, rest Critical
  heal_1.5/1.4/1.3/1.2  0 Accuracy; Alacrity to GCD; rest Critical (1.2 needs Zeal at IR<412)
"""
from __future__ import annotations

import math
from functools import lru_cache

from lab import formulas

IR_MIN = 352
IR_MAX = 412
LIVE_MAX_IR = 380
IR_CHOICES = tuple(range(IR_MIN, IR_MAX + 1, 2))
IR_DEFAULT = 380

BUILD_KEYS = (
    "tank_1.5",
    "tank_1.5_balanced",
    "tank_1.5_crit",
    "tank_1.4",
    "tank_1.4_zeal",
    "dps_1.5",
    "dps_1.4",
    "dps_1.3",
    "dps_pvp_1.4",
    "heal_1.5",
    "heal_1.4",
    "heal_1.3",
    "heal_1.2",
)
DEFAULT_BUILD_KEY = "dps_1.3"

AUG_COUNT = 14
AUG_UNITS = 147
N_CORE_TERT = 10          # 2 weapons + 5 armor + earpiece + 2 implants
N_WAIST = 2               # waist + wrists (full Mastery, reduced End/Power, no tertiary)
N_RELIC = 2               # End/Power only, no tertiary

# Observed 8.0 full-budget DPS/heal piece stats by item rating (Jedipedia item pages).
# Ratings not in this dict (380, 388, 390, 392, 404, 406, 408, etc.) are linearly interpolated.
_DPS_ANCHORS = {
    352: (1383, 1727, 982, 694),
    358: (1468, 1837, 1046, 737),
    362: (1529, 1914, 1090, 767),
    368: (1623, 2034, 1160, 815),
    374: (1723, 2160, 1233, 865),
    376: (1758, 2205, 1258, 882),
    378: (1793, 2249, 1284, 900),
    382: (1865, 2341, 1337, 936),
    384: (1903, 2388, 1364, 955),
    386: (1940, 2436, 1393, 974),
    394: (2099, 2638, 1510, 1054),
    398: (2183, 2745, 1571, 1096),
    402: (2270, 2855, 1635, 1139),
    410: (2453, 3089, 1770, 1231),
    412: (2501, 3151, 1806, 1255),
}
_ANCHOR_IRS = sorted(_DPS_ANCHORS)


def available_irs():
    return list(IR_CHOICES)


def validate_ir(ir):
    try:
        val = int(round(float(ir)))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid item rating: {ir!r}") from exc
    if val not in IR_CHOICES:
        raise ValueError(f"Item rating must be an even value {IR_MIN}..{IR_MAX}")
    return val


def is_live_ir(ir):
    return validate_ir(ir) <= LIVE_MAX_IR


def _dps_piece_tuple(ir):
    ir = validate_ir(ir)
    if ir in _DPS_ANCHORS:
        return _DPS_ANCHORS[ir]
    lo = max(k for k in _ANCHOR_IRS if k < ir)
    hi = min(k for k in _ANCHOR_IRS if k > ir)
    t = (ir - lo) / float(hi - lo)
    a, b = _DPS_ANCHORS[lo], _DPS_ANCHORS[hi]
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(4))


def full_piece_stats(ir, role="dps"):
    """Stats on a full-budget tertiary piece (weapon, chest/head/legs/hands/feet, ear, implant)."""
    ir = validate_ir(ir)
    m, e, p, tert = (int(round(v)) for v in _dps_piece_tuple(ir))
    if role != "tank":
        return {"Mastery": m, "Endurance": e, "Power": p, "Defense": 0, "Tertiary": tert}
    t = (ir - IR_MIN) / float(IR_MAX - IR_MIN)
    r_m = (1321 / 1383) + ((2394 / 2501) - (1321 / 1383)) * t
    r_e = (1977 / 1727) + ((3586 / 3151) - (1977 / 1727)) * t
    r_d = (793 / 982) + ((1476 / 1806) - (793 / 982)) * t
    r_t = (661 / 694) + ((1199 / 1255) - (661 / 694)) * t
    return {
        "Mastery": int(round(m * r_m)),
        "Endurance": int(round(e * r_e)),
        "Power": 0,
        "Defense": int(round(p * r_d)),
        "Tertiary": int(round(tert * r_t)),
    }


def waist_piece_stats(ir, role="dps"):
    """Waist/wrists: full Mastery, reduced Endurance/Power, no tertiary."""
    full = full_piece_stats(ir, role)
    return {
        "Mastery": full["Mastery"],
        "Endurance": int(round(full["Endurance"] * 0.7014)),
        "Power": int(round(full["Power"] * 0.5210)),
        "Defense": 0,
        "Tertiary": 0,
    }


def relic_stats(ir):
    """8.0 relics: reduced Endurance/Power only plus their proc (no tertiary)."""
    ir = validate_ir(ir)
    t = (ir - IR_MIN) / float(IR_MAX - IR_MIN)
    return {"Endurance": int(round(840 + (1509 - 840) * t)),
            "Power": int(round(312 + (590 - 312) * t))}


def armor_rating(ir):
    """Heavy 7-slot armor reference; linear live anchor slope (352: 11,798; 380: 12,728)."""
    ir = validate_ir(ir)
    return int(round(11798 + (ir - 352) * (12728 - 11798) / 28.0))


def primary_stats(ir, role="dps"):
    """Full-set primary stats (12 core slots + 2 relics) at IR."""
    ir = validate_ir(ir)
    full = full_piece_stats(ir, role)
    waist = waist_piece_stats(ir, role)
    relic = relic_stats(ir)
    mastery = N_CORE_TERT * full["Mastery"] + N_WAIST * waist["Mastery"]
    endurance = N_CORE_TERT * full["Endurance"] + N_WAIST * waist["Endurance"] + N_RELIC * relic["Endurance"]
    power = N_CORE_TERT * full["Power"] + N_WAIST * waist["Power"] + N_RELIC * relic["Power"]
    if role == "tank":
        power = 0
        m380 = full_piece_stats(380, "tank")["Mastery"]
        ftp = int(round(9783.0 * full["Mastery"] / m380))
    else:
        p380 = full_piece_stats(380, "dps")["Power"]
        ftp = int(round(11740.0 * full["Power"] / p380))
    return {"Mastery": int(mastery), "Endurance": int(endurance), "Power": int(power),
            "Force-Tech Power": int(ftp)}


def tertiary_pool(ir, role="dps"):
    """Crit+Alac+Acc gear pool (DPS/heal): 10 pieces x slot tertiary + 14 augments x 147."""
    ir = validate_ir(ir)
    if role == "tank":
        return None
    t = full_piece_stats(ir, role)["Tertiary"]
    return N_CORE_TERT * t + AUG_COUNT * AUG_UNITS


def tank_piece_tertiary(ir):
    return full_piece_stats(ir, "tank")["Tertiary"]


def tank_defense_floor(ir):
    return N_CORE_TERT * full_piece_stats(ir, "tank")["Defense"]


@lru_cache(maxsize=128)
def _rating_for_gcd(gcd, zeal=False):
    """Minimum integer Alacrity Rating that reaches the target GCD after 0.1 s quantisation."""
    target = float(gcd)
    bonus = 0.05 if zeal else 0.0
    lo, hi = 0, 60000
    while lo < hi:
        mid = (lo + hi) // 2
        if formulas.gcd_seconds(formulas.alacrity_pct(mid) + bonus) <= target + 1e-9:
            hi = mid
        else:
            lo = mid + 1
    return lo if lo < 60000 else None


def _rating_for_accuracy(total_pct):
    need = float(total_pct) - 1.0 - formulas.HIDDEN_ACCURACY
    if need <= 0:
        return 0
    val = formulas.rating_for(need, *formulas._curve("accuracy"), level=85)
    return int(math.ceil(val)) if val is not None else None


def alacrity_target(gcd, zeal=False):
    return _rating_for_gcd(float(gcd), bool(zeal))


def accuracy_target(total_pct=1.10):
    return _rating_for_accuracy(float(total_pct))


def _base_build(ir, role):
    prim = primary_stats(ir, role)
    return {
        "Mastery": prim["Mastery"],
        "Endurance": prim["Endurance"],
        "Power": prim["Power"],
        "Force-Tech Power": prim["Force-Tech Power"],
        "Critical Rating": 0,
        "Alacrity Rating": 0,
        "Accuracy Rating": 0,
        "Defense Rating": 0,
        "Shield Rating": 0,
        "Absorb Rating": 0,
        "Armor Rating": armor_rating(ir),
        "Base HP": 109482,
        "Base Defense": 0.05,
        "Budget": 0,
    }


def _split_tank_tertiary(ir, pieces=10, shield_pieces=None):
    t = tank_piece_tertiary(ir)
    if shield_pieces is None:
        shield_pieces = (pieces + 1) // 2
    absorb_pieces = pieces - shield_pieces
    return shield_pieces * t, absorb_pieces * t


def _gcd_from_key(key):
    for part in key.split("_"):
        try:
            g = float(part)
        except ValueError:
            continue
        if g in (1.4, 1.3, 1.5, 1.2):
            return g
    return None


def build(ir, key=DEFAULT_BUILD_KEY, zeal=False):
    """Return a normalized-ready build dict for IR + build key.

    zeal=True applies guild Zeal (+5% Alacrity), lowering the Alacrity rating needed
    for the same GCD and moving the saved rating into Critical.
    """
    ir = validate_ir(ir)
    if key not in BUILD_KEYS:
        raise ValueError(f"Unknown IR build key: {key!r} (choices: {', '.join(BUILD_KEYS)})")
    use_zeal = bool(zeal or key == "tank_1.4_zeal")

    if key.startswith("tank"):
        b = _base_build(ir, "tank")
        floor = tank_defense_floor(ir)
        if key == "tank_1.5":
            b["Defense Rating"] = floor + AUG_COUNT * AUG_UNITS
            b["Shield Rating"], b["Absorb Rating"] = _split_tank_tertiary(ir)
        elif key == "tank_1.5_balanced":
            b["Defense Rating"] = floor
            sh, ab = _split_tank_tertiary(ir)
            b["Shield Rating"] = sh + 7 * AUG_UNITS
            b["Absorb Rating"] = ab + 7 * AUG_UNITS
        elif key == "tank_1.5_crit":
            b["Defense Rating"] = floor
            b["Shield Rating"], b["Absorb Rating"] = _split_tank_tertiary(ir)
            b["Critical Rating"] = AUG_COUNT * AUG_UNITS
        elif key == "tank_1.4_zeal" or (key == "tank_1.4" and use_zeal):
            b["Alacrity Rating"] = 5 * AUG_UNITS
            b["Defense Rating"] = floor + (AUG_COUNT - 5) * AUG_UNITS
            b["Shield Rating"], b["Absorb Rating"] = _split_tank_tertiary(ir)
        elif key == "tank_1.4":
            dps_full = full_piece_stats(ir, "dps")
            tank_full = full_piece_stats(ir, "tank")
            b["Mastery"] += dps_full["Mastery"] - tank_full["Mastery"]
            b["Endurance"] += dps_full["Endurance"] - tank_full["Endurance"]
            b["Power"] += dps_full["Power"]
            need = _rating_for_gcd(1.4, False)
            k_aug = max(0, int(math.ceil((need - dps_full["Tertiary"]) / AUG_UNITS)))
            k_aug = min(k_aug, AUG_COUNT)
            b["Alacrity Rating"] = dps_full["Tertiary"] + k_aug * AUG_UNITS
            b["Defense Rating"] = 9 * tank_full["Defense"] + (AUG_COUNT - k_aug) * AUG_UNITS
            sh, ab = _split_tank_tertiary(ir, pieces=9)
            b["Shield Rating"], b["Absorb Rating"] = sh, ab
        return b

    role = "heal" if key.startswith("heal") else "dps"
    b = _base_build(ir, role)
    pool = tertiary_pool(ir, role)
    acc = 0 if role == "heal" else min(pool, accuracy_target(1.05 if "pvp" in key else 1.10))
    gcd = _gcd_from_key(key)
    alac = 0 if (gcd is None or gcd >= 1.5) else min(max(0, pool - acc), alacrity_target(gcd, use_zeal))
    crit = max(0, pool - acc - alac)
    b["Accuracy Rating"] = int(acc)
    b["Alacrity Rating"] = int(alac)
    b["Critical Rating"] = int(crit)
    return b


def build_info(ir, key=DEFAULT_BUILD_KEY, zeal=False):
    """Metadata + readable note for a generated build."""
    ir = validate_ir(ir)
    use_zeal = bool(zeal or key == "tank_1.4_zeal")
    b = build(ir, key, use_zeal)
    note = ""
    if key == "tank_1.4":
        if use_zeal:
            note = "1.4 s GCD via 5 alacrity augments (735 rating) + guild Zeal +5%; 1.5 s without Zeal; Zeal is off in MM ops/PvP"
        else:
            need = _rating_for_gcd(1.4, False)
            dps_t = full_piece_stats(ir, "dps")["Tertiary"]
            k = max(0, int(math.ceil((need - dps_t) / AUG_UNITS)))
            note = (f"1.4 s GCD via one DPS piece swap + {k} alacrity augments "
                    f"(Defense below the {tank_defense_floor(ir):,} floor; no Zeal needed)")
    elif key == "tank_1.4_zeal":
        note = "1.4 s GCD only with guild Zeal +5% alacrity (5 augments = 735 rating); shows 1.5 s without Zeal; Zeal is off in MM ops/PvP"
    elif key == "tank_1.5":
        note = "Base 1.5 s GCD; all 14 augments Defense, 10 tank pieces Defense + Shield/Absorb"
    elif key == "tank_1.5_balanced":
        note = "Base 1.5 s GCD; Defense floor, 14 augments split Shield/Absorb"
    elif key == "tank_1.5_crit":
        note = "Base 1.5 s GCD; Defense floor, Shield/Absorb pieces, 14 Crit augments (+2,058 Crit; DTPS cost vs balanced)"
    else:
        kind = "Heal" if key.startswith("heal") else ("DPS" if key.startswith("dps") else "Tank")
        if key == "dps_pvp_1.4":
            kind = "DPS PvP"
        targets = []
        if b["Accuracy Rating"]:
            targets.append(f"Accuracy {b['Accuracy Rating']:,}")
        if b["Alacrity Rating"]:
            targets.append(f"Alacrity {b['Alacrity Rating']:,}")
        targets.append(f"Crit {b['Critical Rating']:,}")
        note = f"{kind} build; " + " / ".join(targets)
        gcd = _gcd_from_key(key)
        if gcd is not None and gcd < 1.5:
            need = alacrity_target(gcd, use_zeal)
            if need is not None and b["Alacrity Rating"] < need:
                note += (f"; {gcd:g} s GCD target needs {need:,} Alacrity at this IR — "
                         f"pool only allows {b['Alacrity Rating']:,}, so this does not reach {gcd:g} s")
    if use_zeal and key not in ("tank_1.4_zeal",):
        note += " · Guild Zeal (+5% Alacrity) applied"
    return {"ir": ir, "key": key, "build": b, "note": note}


def describe(ir, key=DEFAULT_BUILD_KEY, zeal=False):
    ir = validate_ir(ir)
    use_zeal = bool(zeal or key == "tank_1.4_zeal")
    b = build(ir, key, use_zeal)
    info = build_info(ir, key, use_zeal)
    scope = "" if ir <= LIVE_MAX_IR else " (PTS/future rating; live 8.0 cap is 380)"
    parts = [f"IR {ir}{scope} · {key} — {info['note']}"]
    if key.startswith("tank"):
        parts.append(f"Shield {b['Shield Rating']:,} / Absorb {b['Absorb Rating']:,} / Defense {b['Defense Rating']:,}; "
                     f"Crit {b['Critical Rating']:,} / Alac {b['Alacrity Rating']:,}; "
                     f"Armor {b['Armor Rating']:,}; Accuracy 0 (111% in tank stance)")
        parts.append(f"Mastery {b['Mastery']:,} / End {b['Endurance']:,} / Power {b['Power']:,} / F-T {b['Force-Tech Power']:,}")
    else:
        role = "heal" if key.startswith("heal") else "dps"
        pool = tertiary_pool(ir, role)
        per = full_piece_stats(ir, role)["Tertiary"]
        parts.append(f"Tertiary pool {pool:,} = 10 × {per:,} pieces + 14 × 147 augments; "
                     f"Mastery {b['Mastery']:,} / End {b['Endurance']:,} / Power {b['Power']:,}")
        if key.startswith("heal"):
            parts.append("Accuracy 0 (heals cannot miss; healer pieces cannot roll Accuracy)")
        elif "pvp" in key:
            parts.append("105% Accuracy target (PvP); 110% PvE target is 2,862 rating")
        else:
            parts.append("Accuracy 2,862 = 110% with companion/legacy base; all 7 dummy debuffs are the default DPS target")
    return " | ".join(parts)
