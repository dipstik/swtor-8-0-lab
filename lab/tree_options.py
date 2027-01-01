"""Model of every tree option for the three 8.0 tank specs (all 72 options).

Each option is classified and, where it changes steady tank mitigation under the 6.0 convention
(maintained rotational buffs/debuffs always-on, cycle-limited buffs time-weighted, long CDs
excluded), carries `fields` = additive tank-profile overrides.

Categories
  steady_mitigation      applied to the tank profile (fields)
  conditional_mitigation only under a condition not in the steady model (while stunned, ward
                         broken, CC-able add, ...) - listed with the condition
  long_cd                tied to a long-cooldown DCD / on-use ability (excluded)
  damage                 offensive only (damage/crit/threat)
  heal                   self/ally healing
  cooldown               cooldown reductions / resets of utilities or DCDs
  group_mitigation       allies only
  cc                     crowd control
  utility                movement / stealth / quality of life
  unknown                no tooltip text or effect data in 8.0.0c
"""
from lab import cycle_math

_HEAT = cycle_math.heat_screen_cycle()

def _m(category, note, **fields):
    d = {"category": category, "note": note}
    if fields:
        d["fields"] = {k: float(v) for k, v in fields.items()}
    return d

OPTIONS = {
    "Assassin/Darkness": {
        "Antagonizing Volts": _m("damage", "Depredating Volts +10% damage/crit/threat"),
        "Energized Volts": _m("damage", "Depredating Volts +20% vs mind-controlled targets, +5 Force"),
        "Chained Volts": _m("damage", "Depredating Volts arcs to nearby targets"),
        "Spike": _m("cc", "Stealth-only opener stun; 10% DR 6 s rows are tied to the opener, not rotational"),
        "Energized Shock": _m("damage", "Shock crit damage +50%, mind-control duration +3 s"),
        "Force Magnetism": _m("utility", "Force Cloak +50% speed; Force Speed +1 s and AoE slow"),
        "Dusk Ward": _m("conditional_mitigation", "Dark Ward charges reduce Force Cloak cd 2 s each; if Dark Ward breaks: enemy accuracy -20% for 6 s (conditional)"),
        "Twilight Ward": _m("cooldown", "Dark Ward charges reduce Recklessness cd 2 s each; break grants 1 Recklessness charge"),
        "Gloom Ward": _m("cooldown", "Dark Ward charges reduce Mass Mind Control cd 2 s each; break: damage/threat + resets Discharge/Wither"),
        "Dark Forces": _m("heal", "Damaging a mind-controlled target restores 2 Force and heals 2% max HP (conditional)"),
        "Reckless Defense": _m("long_cd", "Recklessness charges grant 5% DR per stack x3, 10 s (long-CD DCD)"),
        "Overcharge Saber": _m("long_cd", "50% lifesteal 15 s, heals 15% max HP (long-CD ability)"),
        "Formless Phantom": _m("conditional_mitigation", "Darkness: -30% all damage while stunned (condition: stunned)"),
        "Fade": _m("cooldown", "Force Cloak cd -30 s, duration +5 s"),
        "Dark Stability": _m("utility", "Deflection grants 6 s CC immunity"),
        "Obfuscating Speed": _m("utility", "Movement +15%, stealth level +10, Shock/Ball Lightning/Eradicate +50% speed"),
        "Force Phase": _m("utility", "Force Speed/Phantom Stride purge movement-impairing effects, 2 s immunity"),
        "Lambaste": _m("damage", "Lacerate +25% damage"),
        "Overload": _m("cc", "Knockback cone + immobilise 5 s"),
        "Severing Slash": _m("cc", "Cone damage + 50% slow 3 s (DR rows gated, not steady)"),
        "Whirlwind": _m("cc", "Trap; accuracy -20% rows gated by Dizzying Force"),
        "Reaper's Rush": _m("utility", "Phantom Stride enables Assassinate on any target for 10 s"),
        "Avoidance": _m("cooldown", "Jolt -3 s, Unbreakable Will -45 s, Force Speed -7 s"),
        "Shroud of Madness": _m("long_cd", "Force Cloak grants 2 s Force Shroud"),
    },
    "Juggernaut/Immortal": {
        "Through Strength": _m("steady_mitigation", "Aegis Assault adds 2% DR (20 s buff, 15 s cd -> maintained)", dr_active=0.02),
        "Taunting Strike": _m("damage", "Aegis Assault +20% damage/crit/threat"),
        "Aegis Shield": _m("group_mitigation", "Aegis Assault hit grants up to 8 allies a 6 s barrier (10% DR, allies only)"),
        "Overwhelming Slashes": _m("utility", "Ravage immobilises 3 s and generates 1 rage"),
        "Projected Scream": _m("damage", "Force Scream AoE + slow"),
        "Path Carver": _m("damage", "Sweeping Slash +15% damage"),
        "Critical Blow": _m("damage", "Crushing Blow crit +20%, cd -1 s per crit (nudges Leviathan's Hide uptime, not modelled)"),
        "Crushing Mark": _m("damage", "Crushing Blow +40% damage to taunted targets"),
        "Crushing Grip": _m("cooldown", "Crushing Blow hits reduce Force Choke cd 2 s each, +1 rage"),
        "War Machine": _m("steady_mitigation", "Threatening Rage +10% M/R defense 10 s on a 45 s cd (crits reduce its cd)", defense_active=cycle_math.war_machine()),
        "Marked For Death": _m("unknown", "No description or effect data in 8.0.0c"),
        "Reckoning": _m("damage", "Intercede grants next melee +20% damage; Intercede cd reduction"),
        "Extending Roar": _m("damage", "Force Scream 30 m range; Force Push +20% damage"),
        "Warmonger": _m("cooldown", "Attacks reduce Force Charge cd 1 s (1.5 s ICD); enables Vicious Throw"),
        "Unyielding": _m("utility", "+4 rage when stunned/immobilised/slept/knocked"),
        "Hardened Defense": _m("conditional_mitigation", "Immortal: -30% all damage while stunned (condition: stunned)"),
        "Field Commander": _m("utility", "Force Charge finishes Disruption cd and grants Unstoppable"),
        "Payback": _m("cooldown", "Unleash cd -30 s; Unleash heals 10% max HP on use (long CD)"),
        "Saber Reflect": _m("long_cd", "Reflects direct single-target attacks (DCD)"),
        "Intimidating Roar": _m("cc", "Fear up to 8 enemies; feared targets deal 15% less M/R damage (CC-able adds only)"),
        "Mad Dash": _m("utility", "Dash 20 m; +100% defense while dashing (brief)"),
        "Pooled Hatred": _m("damage", "Movement impaired: +10% damage on next rage ability, stacks 5"),
        "Crushing Fist": _m("damage", "Smash/Vengeful Slam sunder target armor -20%"),
        "Through Passion": _m("cooldown", "Enraged Defense cd -30 s"),
    },
    "Powertech/Shield Tech": {
        "Counter Attack": _m("damage", "Shielding grants +10% Firestorm/Rail Shot damage for 20 s (10 s ICD)"),
        "Target Rich Environment": _m("damage", "Firestorm grants +3% tech/elemental damage per enemy hit (stacks)"),
        "Heavy Flamethrower": _m("damage", "Flamethrower cone ability (immobilise; channel-modifier rows are PvP-style)"),
        "Manhunter": _m("cooldown", "Grapple gets 2 charges and finishes Rocket Punch cd"),
        "Extraction Plan": _m("utility", "Grapple pulls target/allies, extra threat"),
        "Translocate": _m("utility", "Swap places with a group member"),
        "Contracted Defense": _m("steady_mitigation", "Heat Blast + Flame Burst/Sweep stack 1% shield each, max 5 (10 s, maintained)", shield_active=0.05),
        "Heat Release": _m("steady_mitigation", "1% shield per Heat Blast target (ST 1 stack, 10 s) -> time-average", shield_active=_HEAT["heat_release_avg"]),
        "Payday": _m("steady_mitigation", "Replaces Heat Blast (same 3-stack consume + 30% absorb buff) and grants 3% shield for 10 s, refreshed by the ~9 s cycle", shield_active=0.03),
        "Mandalorian Iron": _m("steady_mitigation", "TOOLTIP_ONLY: +1% DR per stack x3 (taking direct damage, 1.2 s ICD); 8.0.0c client record empty", dr_active=0.03),
        "Reactive Missile": _m("utility", "Guard redirect reduces Sonic Missile cd 2 s"),
        "Advanced Terminator Droid": _m("cc", "Reveals/immobilises stealthed, accuracy -10% in field (operations bosses immune)"),
        "Pyro Shield": _m("long_cd", "Energy Shield reflects elemental damage to attackers (DCD)"),
        "Gyroscopic Alignment Jets": _m("utility", "CC'd: vent 20 heat, next tech ability +10% damage"),
        "Iron Will": _m("cooldown", "Determination cd -30 s, Vent Heat cd -15 s"),
        "Reflective Armor": _m("damage", "Close and Personal also deals elemental damage to attacker"),
        "Hitman": _m("conditional_mitigation", "Quell cd -2 s; Shield Tech: -30% damage while stunned (condition: stunned)"),
        "Suppressive Tools": _m("utility", "Magnetic Blast/Flame Burst/Flame Sweep/Neural Dart slows"),
        "Shield Cannon": _m("heal", "Shoulder Cannon missile heals 3% max HP (6 missiles / 90 s cd -> 18% per 90 s)"),
        "Hydraulic Overrides": _m("utility", "CC immunity, speed +60%"),
        "Electro Dart": _m("cc", "Stun"),
        "Enhanced Paralytics": _m("utility", "Electro Dart stun +1 s, Carbonize +0.5 s"),
        "Sonic Rebounder": _m("group_mitigation", "Sonic Missile reflects next single-target attack for allies (not self)"),
        "Efficient Suit": _m("utility", "Kolto Overload usable while stunned and purges stuns; Grapple/Sonic range"),
    },
}


def option_model(spec_key, name):
    """Model dict for a tree option; KeyError if the option is not classified."""
    return OPTIONS[spec_key][name]


def all_covered(spec_key, tree_rows):
    """Returns (missing, total) option names for a spec's choice_rows() dict."""
    names = [o["name"] for lvl in tree_rows for o in tree_rows[lvl]]
    miss = [n for n in names if n not in OPTIONS.get(spec_key, {})]
    return miss, len(names)


def steady_fields(spec_key, choices):
    """Sum of `fields` from the chosen options (choices = {level: option dict with 'name'})."""
    out = {}
    for lvl, opt in (choices or {}).items():
        m = OPTIONS.get(spec_key, {}).get(opt.get("name"))
        if m and m.get("fields"):
            for k, v in m["fields"].items():
                out[k] = round(out.get(k, 0.0) + float(v), 6)
    return out


def categories(spec_key, choices=None):
    """Category counts for the spec (or for the chosen option set)."""
    from collections import Counter
    c = Counter()
    if choices is None:
        for m in OPTIONS.get(spec_key, {}).values():
            c[m["category"]] += 1
    else:
        for opt in choices.values():
            m = OPTIONS.get(spec_key, {}).get(opt.get("name"))
            c[m["category"] if m else "unmapped"] += 1
    return dict(c)
