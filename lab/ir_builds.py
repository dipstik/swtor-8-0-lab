"""8.0 item-rating-dependent default builds (level 85).

The Build tab's default build family is generated from the live 8.0 (Masters of the Force)
item budget instead of one fixed hard-coded stat block:

    item rating (IR)  352 .. 380 in steps of 2 (live 8.0 cap = 380)

Per-piece budgets are anchored at the in-game 352 Kalikoran values and the IR-380 template
used by the lab (linear in displayed rating across the live range; quality tiers map to the
same live upgrade path).  Full set = 12 core slots (2 weapons, 5 full armor, 2 waist/wrists
with full Mastery + reduced End/Power, earpiece, 2 implants) + 2 relics (End/Power only).
10 of the core slots carry a tertiary; relics and waist/wrists do not.  Augments are
14 x 147 (fixed 8.0 tier) at all ratings.

Roles / GCD targets:
  tank_1.5            max Defense (10 pieces + 14 Defense augments), 1.5 s base GCD
  tank_1.4            legal 1.4 s route: one tank piece swapped for a DPS piece + 10 alac augments
                      (Defense drops below the 9,870 floor at IR 380)
  tank_1.4_zeal       5 alac augments (735) + guild Zeal +5% = 1.4 s GCD (1.5 s without Zeal)
  tank_1.5_balanced   Defense floor; all 14 augments split Shield/Absorb
  dps_1.5             Accuracy 110% (2,862), no Alacrity, rest Critical
  dps_1.4 / dps_1.3   Accuracy 110% + Alacrity to 1.4 s / 1.3 s GCD, rest Critical
  dps_pvp_1.4         105% Accuracy + 1.4 s GCD, rest Critical
  heal_1.5/1.4/1.3    0 Accuracy; Alacrity to GCD; rest Critical
"""
from __future__ import annotations

import math
from functools import lru_cache

from lab import formulas

IR_CHOICES = tuple(range(352, 381, 2))
IR_DEFAULT = 380

BUILD_KEYS = (
    "tank_1.5",
    "tank_1.4",
    "tank_1.4_zeal",
    "tank_1.5_balanced",
    "dps_1.5",
    "dps_1.4",
    "dps_1.3",
    "dps_pvp_1.4",
    "heal_1.5",
    "heal_1.4",
    "heal_1.3",
)
DEFAULT_BUILD_KEY = "dps_1.3"

AUG_COUNT = 14
AUG_UNITS = 147
N_CORE_TERT = 10          # 2 weapons + 5 armor + earpiece + 2 implants
N_WAIST = 2               # waist + wrists (full Mastery, reduced End/Power, no tertiary)
N_RELIC = 2               # End/Power only, no tertiary


def _lerp(a, b, ir):
    t = (float(ir) - 352.0) / (380.0 - 352.0)
    return a + (b - a) * t


def available_irs():
    return list(IR_CHOICES)


def validate_ir(ir):
    try:
        val = int(round(float(ir)))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid item rating: {ir!r}") from exc
    if val < IR_CHOICES[0] or val > IR_CHOICES[-1] or val not in IR_CHOICES:
        raise ValueError(f"Item rating must be one of {IR_CHOICES[0]}..{IR_CHOICES[-1]} step 2")
    return val


# ---------------------------------------------------------------- per-slot budgets
def full_piece_stats(ir, role="dps"):
    """Stats on a full-budget tertiary piece (weapon, chest/head/legs/hands/feet, ear, implant)."""
    ir = validate_ir(ir)
    if role == "tank":
        return {
            "Mastery": int(round(_lerp(1321, 1618, ir))),
            "Endurance": int(round(_lerp(1977, 2410, ir))),
            "Power": 0,
            "Defense": int(round(_lerp(793, 987, ir))),
            "Tertiary": int(round(_lerp(661, 810, ir))),
        }
    return {
        "Mastery": int(round(_lerp(1383, 1690, ir))),
        "Endurance": int(round(_lerp(1727, 2118, ir))),
        "Power": int(round(_lerp(982, 1208, ir))),
        "Defense": 0,
        "Tertiary": int(round(_lerp(694, 848, ir))),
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
    return {"Endurance": int(round(_lerp(840, 1152, ir))),
            "Power": int(round(_lerp(312, 442, ir)))}


def armor_rating(ir):
    """Heavy 7-slot armor reference at the chosen IR (352 -> 11,798; 380 -> 12,728)."""
    ir = validate_ir(ir)
    return int(round(_lerp(11798, 12728, ir)))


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
        ftp380 = 9783.0
        ftp = int(round(ftp380 * full["Mastery"] / 1618.0))
    else:
        ftp380 = 11740.0
        ftp = int(round(ftp380 * full["Power"] / 1208.0))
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


@lru_cache(maxsize=64)
def _rating_for_gcd(gcd):
    need = 1.5 / float(gcd) - 1.0
    val = formulas.rating_for(need, *formulas._curve("alacrity"), level=85)
    return int(math.ceil(val)) if val is not None else None


def _rating_for_accuracy(total_pct):
    need = float(total_pct) - 1.0 - formulas.HIDDEN_ACCURACY
    if need <= 0:
        return 0
    val = formulas.rating_for(need, *formulas._curve("accuracy"), level=85)
    return int(math.ceil(val)) if val is not None else None


def alacrity_target(gcd):
    return _rating_for_gcd(float(gcd))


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


def build(ir, key=DEFAULT_BUILD_KEY):
    """Return a normalized-ready build dict for IR + build key."""
    ir = validate_ir(ir)
    if key not in BUILD_KEYS:
        raise ValueError(f"Unknown IR build key: {key!r} (choices: {', '.join(BUILD_KEYS)})")

    if key.startswith("tank"):
        b = _base_build(ir, "tank")
        floor = tank_defense_floor(ir)
        t = tank_piece_tertiary(ir)
        if key == "tank_1.5":
            b["Defense Rating"] = floor + AUG_COUNT * AUG_UNITS
            b["Shield Rating"], b["Absorb Rating"] = _split_tank_tertiary(ir)
        elif key == "tank_1.5_balanced":
            b["Defense Rating"] = floor
            sh, ab = _split_tank_tertiary(ir)
            b["Shield Rating"] = sh + 7 * AUG_UNITS
            b["Absorb Rating"] = ab + 7 * AUG_UNITS
        elif key == "tank_1.4_zeal":
            alac = 5 * AUG_UNITS
            b["Alacrity Rating"] = alac
            b["Defense Rating"] = floor + (AUG_COUNT - 5) * AUG_UNITS
            b["Shield Rating"], b["Absorb Rating"] = _split_tank_tertiary(ir)
        elif key == "tank_1.4":
            # One tank tertiary piece swapped for a DPS piece; 10 alacrity augments.
            dps_full = full_piece_stats(ir, "dps")
            tank_full = full_piece_stats(ir, "tank")
            b["Mastery"] += dps_full["Mastery"] - tank_full["Mastery"]
            b["Endurance"] += dps_full["Endurance"] - tank_full["Endurance"]
            b["Power"] += dps_full["Power"]
            need = _rating_for_gcd(1.4)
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
    if role == "heal":
        acc = 0
    else:
        acc_total = 1.05 if "pvp" in key else 1.10
        acc = min(pool, accuracy_target(acc_total))
    gcd = None
    for part in key.split("_"):
        try:
            g = float(part)
        except ValueError:
            continue
        if g in (1.4, 1.3, 1.5):
            gcd = g
            break
    if gcd is None or gcd >= 1.5:
        alac = 0
    else:
        alac_need = alacrity_target(gcd)
        alac = min(max(0, pool - acc), alac_need)
    crit = max(0, pool - acc - alac)
    b["Accuracy Rating"] = int(acc)
    b["Alacrity Rating"] = int(alac)
    b["Critical Rating"] = int(crit)
    return b


def build_info(ir, key=DEFAULT_BUILD_KEY):
    """Metadata + readable note for a generated build."""
    ir = validate_ir(ir)
    b = build(ir, key)
    note = ""
    if key == "tank_1.4":
        need = _rating_for_gcd(1.4)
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
    return {"ir": ir, "key": key, "build": b, "note": note}


def describe(ir, key=DEFAULT_BUILD_KEY):
    ir = validate_ir(ir)
    b = build(ir, key)
    info = build_info(ir, key)
    parts = [f"IR {ir} · {key} — {info['note']}"]
    if key.startswith("tank"):
        parts.append(f"Shield {b['Shield Rating']:,} / Absorb {b['Absorb Rating']:,} / Defense {b['Defense Rating']:,}; "
                     f"Armor {b['Armor Rating']:,}; Accuracy 0 (111% in tank stance)")
        parts.append(f"Mastery {b['Mastery']:,} / End {b['Endurance']:,} / Power {b['Power']:,} / F-T {b['Force-Tech Power']:,}")
    else:
        pool = tertiary_pool(ir, "heal" if key.startswith("heal") else "dps")
        per = full_piece_stats(ir, "heal" if key.startswith("heal") else "dps")["Tertiary"]
        parts.append(f"Tertiary pool {pool:,} = 10 × {per:,} pieces + 14 × 147 augments; "
                     f"Mastery {b['Mastery']:,} / End {b['Endurance']:,} / Power {b['Power']:,}")
        if key.startswith("heal"):
            parts.append("Accuracy 0 (heals cannot miss; healer pieces cannot roll Accuracy)")
        elif "pvp" in key:
            parts.append("105% Accuracy target (PvP); 110% PvE target is 2,862 rating")
        else:
            parts.append("Accuracy 2,862 = 110% with companion/legacy base; all 7 dummy debuffs are the default DPS target")
    return " | ".join(parts)
