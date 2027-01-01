"""Level 85 SWTOR 8.0 stat formulas (rating -> percentage, derived sheets).

Constants come from the SwtorSim 8.0 live combat curves (`combat_curves.json`):
    percentage = cap * (1 - (1 - 0.01 / cap) ** ((rating / level) / k))

At level 85 this gives the familiar rating divisors K = k * 85:
    Alacrity / Accuracy  k=3.20 -> K=272
    Critical (cc and cm) k=2.41 -> K=204.85
    Mastery critical     k=12.93 -> K=1099.05
    Defense              k=5.00 -> K=425
    Shield               k=2.079 -> K=176.7
    Absorb               k=2.189 -> K=186.1
"""

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CURVES_PATH = ROOT / "SwtorSim" / "data" / "extractor" / "live" / "combat_curves.json"
LEVEL = 85

STANDARD_HEALTH = {80: 19335, 85: 21810}
STANDARD_HEALING = {80: 77045, 85: 140160}

# cap, k  (per-level-normalised divisor)
CURVES = {
    "alacrity": (0.30, 3.2),
    "accuracy": (0.30, 3.2),
    "crit": (0.30, 2.41),
    "crit_dmg": (0.30, 2.41),
    "mastery_crit": (0.20, 12.93),
    "defense": (0.30, 5.0),
    "shield": (0.50, 2.079),
    "absorb": (0.50, 2.189),
}

# Buff model (matches SwtorSim's player hydration for a raid dummy run)
CLASS_BUFF_MASTERY_MULT = 1.05      # Mark of Power / Force Valor: +5% Mastery
CLASS_BUFF_DAMAGE_MULT = 1.05       # Unnatural Might / Force Might: +5% damage done
HIDDEN_ACCURACY = 0.01              # companion/legacy hidden bonus (+1% accuracy, crit, surge)
HIDDEN_CRIT_CHANCE = 0.01
HIDDEN_CRIT_MULTIPLIER = 0.01

BASE_CRIT_CHANCE = 0.05
BASE_CRIT_MULT = 0.50
BASE_ACCURACY = 1.00
BASE_SHIELD = 0.05
BASE_ABSORB = 0.20
BASE_DEFENSE = 0.05
ENDURANCE_PER_HP = 14.0
DEFAULT_BASE_HP = 109482.0

ARMOR_LEVEL_MULTIPLIER = 389.99
ARMOR_ADDITIVE = 800.0

_defaults_cache = None


def curve_defaults():
    """Reads level-85 curves from the engine's combat_curves.json (falls back to built-ins)."""
    global _defaults_cache
    if _defaults_cache is not None:
        return _defaults_cache
    data = {}
    try:
        raw = json.loads(CURVES_PATH.read_text(encoding="utf-8"))
        mods = raw.get("modDerivedStatModifiers", {})
        mapping = {
            "alacrity": "STAT_rtg_spell_haste",
            "accuracy": "STAT_rtg_accuracy",
            "crit": "STAT_rtg_critical_chance",
            "crit_dmg": "STAT_rtg_critical_chance",
            "mastery_crit": "STAT_att_mastery",
            "defense": "STAT_rtg_defense",
            "shield": "STAT_rtg_glance_chance",
            "absorb": "STAT_rtg_glance_absorb",
        }
        for key, src in mapping.items():
            groups = mods.get(src) or []
            chosen = None
            for g in groups:
                targets = g.get("targets") or []
                if key == "crit" and any("chance" in t for t in targets):
                    chosen = g
                    break
                if key == "crit_dmg" and any("damage" in t for t in targets):
                    chosen = g
                    break
            chosen = chosen or (groups[0] if groups else None)
            if chosen:
                row = (chosen.get("levels") or {}).get(str(LEVEL)) or {}
                if row.get("divisor"):
                    data[key] = (float(row.get("cap", CURVES[key][0])), float(row["divisor"]))
    except Exception:
        data = {}
    _defaults_cache = data
    return data


def _curve(name):
    d = curve_defaults()
    return d.get(name, CURVES[name])


def dr(rating, cap, k, level=LEVEL):
    """Rating -> percentage (decimal fraction) via the diminishing returns curve."""
    rating = float(rating or 0.0)
    if rating <= 0:
        return 0.0
    base = 1.0 - (0.01 / cap)
    exponent = (rating / float(level)) / k
    return cap * (1.0 - base ** exponent)


def rating_for(pct, cap, k, level=LEVEL):
    """Inverse: rating needed to reach a percentage (decimal fraction)."""
    if pct <= 0:
        return 0.0
    pct = min(float(pct), cap * 0.999999)
    base = 1.0 - (0.01 / cap)
    exponent = math.log(1.0 - pct / cap) / math.log(base)
    return exponent * k * float(level)


def alacrity_pct(rating):
    return dr(rating, *_curve("alacrity"))


def accuracy_pct(rating):
    return dr(rating, *_curve("accuracy"))


def crit_rating_cc(rating):
    return dr(rating, *_curve("crit"))


def crit_rating_cm(rating):
    return dr(rating, *_curve("crit_dmg"))


def mastery_crit_pct(mastery):
    return dr(mastery, *_curve("mastery_crit"))


def defense_pct(rating):
    return dr(rating, *_curve("defense"))


def shield_pct(rating):
    return dr(rating, *_curve("shield"))


def absorb_pct(rating):
    return dr(rating, *_curve("absorb"))


def gcd_seconds(alacrity):
    """Alacrity-scaled 1.5 s GCD, rounded up to the game's 0.1 s step."""
    raw = 1.5 / (1.0 + max(0.0, float(alacrity)))
    return math.ceil(round(raw * 10.0, 6)) / 10.0


def armor_dr(armor_rating, level=LEVEL):
    armor = max(0.0, float(armor_rating or 0.0))
    if armor <= 0:
        return 0.0
    return armor / (armor + ARMOR_LEVEL_MULTIPLIER * level + ARMOR_ADDITIVE)


def sheet_from_build(build, level=LEVEL, buffs=True):
    """Computes the level-85 character sheet from a build dict of ratings.

    Build keys (all ratings, integers): Mastery, Endurance, Power, Force-Tech Power,
    Critical Rating, Alacrity Rating, Accuracy Rating, Defense Rating, Shield Rating,
    Absorb Rating, Armor Rating, Base HP, Base Defense %.
    """
    g = lambda k: float(build.get(k, 0) or 0)
    mastery = g("Mastery")
    power = g("Power")
    ftp = g("Force-Tech Power")
    crit_r = g("Critical Rating")
    alac_r = g("Alacrity Rating")
    acc_r = g("Accuracy Rating")
    endurance = g("Endurance")
    def_r = g("Defense Rating")
    shd_r = g("Shield Rating")
    abs_r = g("Absorb Rating")
    armor_r = g("Armor Rating")
    base_hp = g("Base HP") or DEFAULT_BASE_HP
    base_def = float(build.get("Base Defense", BASE_DEFENSE) or 0.0)

    mastery_mult = CLASS_BUFF_MASTERY_MULT if buffs else 1.0
    dmg_mult = CLASS_BUFF_DAMAGE_MULT if buffs else 1.0
    mastery_eff = mastery * mastery_mult

    crit_cc = crit_rating_cc(crit_r)
    crit_cm = crit_rating_cm(crit_r)
    m_cc = mastery_crit_pct(mastery_eff)
    crit_chance = BASE_CRIT_CHANCE + crit_cc + m_cc
    crit_mod = BASE_CRIT_MULT + crit_cm
    if buffs:
        crit_chance += HIDDEN_CRIT_CHANCE
        crit_mod += HIDDEN_CRIT_MULTIPLIER

    alac = alacrity_pct(alac_r)
    acc_rating_pct = accuracy_pct(acc_r)
    acc_total = BASE_ACCURACY + acc_rating_pct + (HIDDEN_ACCURACY if buffs else 0.0)

    bonus_damage_shared = (mastery_eff * 0.20 + power * 0.23) * dmg_mult
    bonus_damage_ft = (mastery_eff * 0.20 + power * 0.23 + ftp * 0.23) * dmg_mult
    bonus_healing = mastery_eff * 0.14 + power * 0.17 + ftp * 0.17

    defense = base_def + defense_pct(def_r)
    shield = BASE_SHIELD + shield_pct(shd_r)
    absorb = BASE_ABSORB + absorb_pct(abs_r)
    armor = armor_dr(armor_r, level)
    health = base_hp + ENDURANCE_PER_HP * endurance

    # Ratings needed for common alacrity GCD tiers (1.5 s base GCD)
    tiers = {}
    for gcd_target in (1.4, 1.3, 1.2, 1.1, 1.0):
        need_alac = 1.5 / gcd_target - 1.0
        tiers[gcd_target] = {
            "alacrity_pct": need_alac,
            "rating": rating_for(need_alac, *_curve("alacrity"), level=level),
        }

    return {
        "level": level,
        "mastery": mastery,
        "mastery_eff": mastery_eff,
        "power": power,
        "ft_power": ftp,
        "endurance": endurance,
        "crit_rating": crit_r,
        "alacrity_rating": alac_r,
        "accuracy_rating": acc_r,
        "crit_rating_cc": crit_cc,
        "crit_rating_cm": crit_cm,
        "mastery_crit": m_cc,
        "crit_chance": crit_chance,
        "crit_modifier": crit_mod,
        "alacrity": alac,
        "gcd": gcd_seconds(alac),
        "accuracy_rating_pct": acc_rating_pct,
        "accuracy_total": acc_total,
        "bonus_damage_mr": bonus_damage_shared,
        "bonus_damage_ft": bonus_damage_ft,
        "bonus_healing": bonus_healing,
        "standard_health": STANDARD_HEALTH.get(level, 21810),
        "standard_healing": STANDARD_HEALING.get(level, 140160),
        "health": health,
        "base_defense": base_def,
        "defense_rating": def_r,
        "shield_rating": shd_r,
        "absorb_rating": abs_r,
        "defense_rating_pct": defense_pct(def_r),
        "shield_rating_pct": shield_pct(shd_r),
        "absorb_rating_pct": absorb_pct(abs_r),
        "defense": defense,
        "shield": shield,
        "absorb": absorb,
        "armor_rating": armor_r,
        "armor_dr": armor,
        "gcd_tiers": tiers,
        "accuracy_110_rating": rating_for(0.09, *_curve("accuracy"), level=level),
    }


def format_sheet(sheet, role="dps", accuracy_bonus=0.0, accuracy_bonus_label="tank stance"):
    """Formats the sheet as monospace text for the Build tab.

    accuracy_bonus is an always-on discipline passive not in sheet_from_build (e.g. the
    +10% tank stance accuracy); it is shown on the Accuracy total line without changing the
    gear-derived sheet dict used by calibration.
    """
    p = lambda v: f"{v * 100:.2f}%"
    accuracy_bonus = float(accuracy_bonus or 0.0)
    accuracy_total = float(sheet["accuracy_total"]) + accuracy_bonus
    if accuracy_bonus > 0.0:
        accuracy_hint = (f"(base {p(sheet['accuracy_total'])} + {accuracy_bonus_label} "
                         f"{accuracy_bonus * 100:+.0f}%; 110% cap met)")
    else:
        accuracy_hint = f"(110% needs {sheet['accuracy_110_rating']:,.0f} rating)"
    lines = [
        f"LEVEL {sheet['level']} CHARACTER SHEET",
        "=" * 46,
        f"Mastery (buffed)   {sheet['mastery_eff']:>10,.0f}   (raw {sheet['mastery']:,.0f})",
        f"Power              {sheet['power']:>10,.0f}",
        f"Force/Tech Power   {sheet['ft_power']:>10,.0f}",
        f"Endurance          {sheet['endurance']:>10,.0f}",
        "-" * 46,
        f"Bonus Damage M/R   {sheet['bonus_damage_mr']:>10,.1f}",
        f"Bonus Damage F/T   {sheet['bonus_damage_ft']:>10,.1f}",
        f"Bonus Healing      {sheet['bonus_healing']:>10,.1f}",
        "-" * 46,
        f"Critical Rating    {sheet['crit_rating']:>10,.0f}",
        f"  from rating  CC  {p(sheet['crit_rating_cc']):>10}   CM {p(sheet['crit_rating_cm'])}",
        f"  from Mastery CC  {p(sheet['mastery_crit']):>10}",
        f"Critical Chance    {p(sheet['crit_chance']):>10}",
        f"Critical Mult.     {p(sheet['crit_modifier']):>10}   (extra damage on crit)",
        "-" * 46,
        f"Accuracy Rating    {sheet['accuracy_rating']:>10,.0f}   ({p(sheet['accuracy_rating_pct'])} from rating)",
        f"Accuracy total     {p(accuracy_total):>10}   {accuracy_hint}",
        f"Alacrity Rating    {sheet['alacrity_rating']:>10,.0f}",
        f"Alacrity           {p(sheet['alacrity']):>10}   GCD {sheet['gcd']:.1f}s",
    ]
    src = "dps"
    if role == "heal":
        lines.append("-" * 46)
        lines.append(f"HPS uses bonus healing {sheet['bonus_healing']:,.1f}, crit {p(sheet['crit_chance'])}, GCD {sheet['gcd']:.1f}s")
    if role == "tank" or sheet.get("defense_rating", 0) or sheet.get("shield", 0) > BASE_SHIELD or sheet.get("absorb", 0) > BASE_ABSORB:
        lines += [
            "-" * 46,
            "TANK / MITIGATION",
            f"Defense Rating     {sheet['defense_rating']:>10,.0f}   ({p(sheet['defense_rating_pct'])} from rating)",
            f"Shield Rating      {sheet['shield_rating']:>10,.0f}   ({p(sheet['shield_rating_pct'])} from rating)",
            f"Absorb Rating      {sheet['absorb_rating']:>10,.0f}   ({p(sheet['absorb_rating_pct'])} from rating)",
            f"Defense Chance     {p(sheet['defense']):>10}",
            f"Shield Chance      {p(sheet['shield']):>10}",
            f"Shield Absorption  {p(sheet['absorb']):>10}",
            f"Armor Rating       {sheet['armor_rating']:>10,.0f}",
            f"Armor DR (K/E)     {p(sheet['armor_dr']):>10}",
            f"Health             {sheet['health']:>10,.0f}",
        ]
    lines.append("=" * 46)
    lines.append("GCD breakpoints (1.5s base):")
    for gcd_t, t in sheet["gcd_tiers"].items():
        if t["alacrity_pct"] > CURVES["alacrity"][0]:
            lines.append(f"  {gcd_t:.1f}s = {t['alacrity_pct']*100:6.4f}%  (above the 30% alacrity cap)")
        else:
            lines.append(f"  {gcd_t:.1f}s = {t['alacrity_pct']*100:6.4f}% = {t['rating']:,.0f} rating")
    return "\n".join(lines)