"""Healing calculation for SWTOR friendly heal actions (HPS model).

Heal actions in the extracted data carry four terms:
    ability heal = healing_power_coefficient * bonus_healing
                 + uniform(shp_min, shp_max) * standard_healing(level)
                 + uniform(amount_min, amount_max)
                 + amount_percent * target max health

Bonus healing = 0.14 * Mastery + 0.17 * Power + 0.17 * Force/Tech Power
(the Force-Tech power term uses Tech Power for tech-classified actions, else Force Power).
Heals always land, can crit for 1 + Critical Modifier, and are not reduced by armor.
"""

import random

from src.swtorsim.combat_curves import player_standard_healing


def _spell_type(action) -> int:
    ints = action.get("ints") or {}
    try:
        return int(ints.get("spell_type") or 0)
    except (TypeError, ValueError):
        return 0


def bonus_healing(caster, action) -> float:
    """Character-sheet bonus healing for the action's power type."""
    stats = getattr(caster, "stats", {}) or {}
    base = float(stats.get("Mastery", 0.0)) * 0.14 + float(stats.get("Power", 0.0)) * 0.17
    spell_type = _spell_type(action)
    if spell_type == 2:
        ft_power = float(stats.get("Tech Power", 0.0))
    else:
        ft_power = float(stats.get("Force Power", stats.get("Tech Power", 0.0)))
    return base + ft_power * 0.17


def calculate_heal(caster, action, target):
    """Returns (heal_amount, is_crit) for one heal action."""
    floats = action.get("floats") or {}

    def _f(key, default=0.0):
        try:
            return float(floats.get(key, default) or 0.0)
        except (TypeError, ValueError):
            return default

    coeff = _f("healing_power_coefficient")
    shp_min = _f("standard_health_percent_min")
    shp_max = _f("standard_health_percent_max")
    amount_min = _f("amount_min")
    amount_max = _f("amount_max")
    amount_percent = _f("amount_percent")

    standard_healing = None
    stats = getattr(caster, "stats", {}) or {}
    if "Standard_healing" in stats and stats["Standard_healing"]:
        standard_healing = float(stats["Standard_healing"])
    if standard_healing is None:
        level = int(getattr(caster, "level", 80) or 80)
        standard_healing = float(player_standard_healing(level))

    amount = coeff * bonus_healing(caster, action)
    amount += random.uniform(shp_min, shp_max) * standard_healing
    amount += random.uniform(amount_min, amount_max)
    if amount_percent:
        max_hp = float(getattr(target, "max_hp", 0) or 0)
        if not max_hp:
            max_hp = float(getattr(caster, "max_hp", 0) or 0)
        amount += amount_percent * max_hp

    crit_chance = float(stats.get("Critical Chance", 0.0) or 0.0)
    crit_mult = float(stats.get("Critical Modifier", 0.5) or 0.5)
    is_crit = False
    if crit_chance > 0 and random.random() < crit_chance:
        is_crit = True
        if crit_chance > 1.0:
            amount *= 1.0 + crit_mult * crit_chance
        else:
            amount *= 1.0 + crit_mult

    return max(0.0, amount), is_crit


def handle_heal_action(sim, caster, target, action, source_name, ability=None, context=None):
    """Executes a heal action, logging it on the telemetry tracker."""
    amount, is_crit = calculate_heal(caster, action, target)
    tracker = getattr(sim, "tracker", None)
    current_time = float(getattr(sim, "current_time", 0.0) or 0.0)
    if tracker is not None and hasattr(tracker, "log_heal"):
        tracker.log_heal(source_name, amount, is_crit, caster, current_time)
    from src.swtorsim.engine import sim_log

    sim_log(
        sim,
        f"HEAL | {source_name:<28} | {amount:10,.0f}{'*' if is_crit else ' '} | target={getattr(target, 'name', '?')}",
        timestamp=current_time,
    )
    return True
