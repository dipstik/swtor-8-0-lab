"""Closed-form tank / mitigation model (level 85), with 8.0 class presets and the user's squish model.

Definitions
-----------
Damage profile weights (fractions summing to 1):
    kw_named  M/R kinetic/energy, big "named" abilities (boss accuracy 110% -> hit = 1 - d)
    kw_bland  M/R kinetic/energy, basic "bland" swings (the model gives them defense d + 0.10)
    ew        M/R internal/elemental
    kf        F/T kinetic/energy
    ef        F/T internal/elemental

Squish (fraction of incoming damage taken after avoidance/mitigation):
    kw_squish(d,s,a) = (1-d) * ((1-s) + s*(1-a)) * (1 - (dr_k + dr_w + dr))
    ew_squish(d,s,a) = (1-d) * ((1-s) + s*(1-a)) * (1 - (dr_e + dr_w + dr))
    kf_squish(r,s,a) = (1-r) * ((1-s) + s*(1-a)) * (1 - (dr_f + dr_k + dr))
    ef_squish(r)     = (1-r) * (1 - (dr_e + dr_f + dr))
    squish = kw*(fn*kw_squish(d) + fb*kw_squish(d+0.1)) + ew*ew_squish + kf*kf_squish + ef*ef_squish

Per-stat totals: sheet (rating + 5% base) + class passive + active bonuses. No cooldown modelling
("perfect execution"): passive and active/maintained bonuses are both always on.
`stat_breakdown` (in effective_stats) splits each of Defense / Shield / Absorb / Crit / Alacrity /
Accuracy into base+passive (before gear & rotational buffs) / gear (Build tab ratings + Mastery crit)
/ rotation (maintained/short-CD buffs, no long CDs; Dark Ward-Bulwark dynamic averaged) / total.
Crit passive carries the 8.0 class buff (+5% crit, live Mark of Power / Unnatural Might / Hunter's
Boon data) and accuracy passive the tank stance (+10%); the +1% legacy/companion crit & accuracy
hidden bonus is inside formulas.sheet_from_build.
Dark Ward / Dark Bulwark (Sin/Shadow) is dynamic under the current proc rules (8.0 parsed data):
15 charges, 20 s, a glancing hit consumes a charge and adds a Dark Bulwark stack (1% absorb each,
cap 10 = 8 base + 2 Dark Bastion), Dark Bastion's 20% refund restores the charge and adds 1 s to the
ward. Expected average stacks come from an exact swing-by-swing binomial ward cycle (bulwark_cycle);
bulwark_stacks_closed_form reproduces the classic E(n,p)/P(m,p)/A(T,p) closed form (23.75 s ward,
19 charges, 10 stacks, swing 0.85 s -> absorb% = (-16.85 p^3 + 5.1771 p^2 + 14.7145 p - 0.2669)/100).
Sigma is the per-hit standard deviation of squish across defended/resisted/shielded/full-hit outcomes.
"""

import functools
import math

from lab.formulas import (
    BASE_ABSORB, BASE_ACCURACY, BASE_CRIT_CHANCE, BASE_DEFENSE, BASE_SHIELD,
    ENDURANCE_PER_HP, HIDDEN_ACCURACY, HIDDEN_CRIT_CHANCE, armor_dr, sheet_from_build,
)

WEIGHT_KEYS = ["kw_named", "kw_bland", "kf", "ef", "ew"]

# Class assumption presets rebuilt from the 8.0 live game data (SwtorSim parsed abilities/talents,
# update 8.0 "Masters of the Force").  Values are bonuses ON TOP of the sheet (the sheet already
# carries the 5% base defense, 5% base shield, 20% base absorb).  "passive" = always-on stance /
# class buff / passive talent; "active" = maintained buffs / procs assumed always up (the user's
# "no cooldowns, perfect execution" convention).  Long-cooldown DCDs are NOT included.
TANK_PRESETS = {
    "Custom (generic)": {
        "armor_mult": 0.0,
        "armor_weight_mult": 1.0,
        "defense_passive": 0.0, "defense_active": 0.0,
        "resist_passive": 0.0, "resist_active": 0.0,
        "shield_passive": 0.0, "shield_active": 0.0,
        "absorb_passive": 0.0, "absorb_active": 0.0,
        "dr_passive": 0.0, "dr_active": 0.0,
        "dr_k": 0.0, "dr_e": 0.0, "dr_w": 0.0, "dr_f": 0.0,
        "dw_dynamic": 0.0, "dw_swing": 3.08, "dw_hits": 3.0, "dw_charges": 15.0, "dw_refund": 0.20,
        "dw_max_stacks": 10.0, "dw_bulwark_flat": 0.0,
        "crit_passive": 0.0, "crit_active": 0.0,
        "alacrity_passive": 0.0, "alacrity_active": 0.0,
        "accuracy_passive": 0.0, "accuracy_active": 0.0,
    },
    "Assassin / Darkness (Shadow / Kinetic Combat)": {
        # Dark Charge: armor rating +130%, shield +15%, threat +100%, accuracy +10%, damage done -10%
        # Swelling Shadows: +5% DR (all), armor rating +20%
        "armor_mult": 1.50,
        "armor_weight_mult": 0.52967,   # light armor / heavy reference (IR 380: 6,516 / 12,303)
        # Lightning Reflexes +4% M/R defense; Premonition +2% defense (all 4 rolls) + 4% absorb
        "defense_passive": 0.06, "defense_active": 0.05,   # active: Discharge -5% target accuracy
        # Premonition also raises F/T defense (resist) by 2%
        "resist_passive": 0.02, "resist_active": 0.0,
        # Dark Charge 15% passive; Dark Ward 15% + Dark Bastion 3% = 18% active
        "shield_passive": 0.15, "shield_active": 0.18,
        # Premonition 4% passive; Dark Bulwark 10 stacks x 1% (8 + 2 from Dark Bastion) + Redirected Wrath 2%
        "absorb_passive": 0.04, "absorb_active": 0.12,
        # Swelling Shadows 5% + Shroud of Darkness 2% = 7% passive
        # active: Harnessed Darkness 3x1% + Redirected Wrath 2%
        "dr_passive": 0.07, "dr_active": 0.05,
        # i/e DR: Tainted Blood 10% + Mark of Power 10%
        "dr_k": 0.0, "dr_e": 0.20, "dr_w": 0.0, "dr_f": 0.0,
        # Dark Ward dynamic: 15 charges, 20% refund(+1 s), 20 s, 10 stacks (Dark Bastion),
        # 1% absorb/stack, 10 s CD with Dark Bastion. The static 0.12 absorb_active = 10% Bulwark
        # + 2% Redirected Wrath; dw_bulwark_flat = the 10% Dark Bulwark part replaced by the
        # time-averaged stacks from the ward-cycle model.
        "dw_dynamic": 1.0, "dw_swing": 3.08, "dw_hits": 3.0, "dw_charges": 15.0, "dw_refund": 0.20,
        "dw_max_stacks": 10.0, "dw_bulwark_flat": 0.10,
        # live 8.0: class buff (Mark of Power) +5% crit; Dark Charge +10% accuracy; legacy +1% in the sheet
        "crit_passive": 0.05, "crit_active": 0.0,
        "alacrity_passive": 0.0, "alacrity_active": 0.0,
        "accuracy_passive": 0.10, "accuracy_active": 0.0,
    },
    "Juggernaut / Immortal (Guardian / Defense)": {
        # Soresu Form: armor +61.5%, DR 6%, shield +15%; Rule of Two: armor +15%
        "armor_mult": 0.765,
        "armor_weight_mult": 1.0,       # heavy armor
        # Lash Out +3% M/R defense passive; active: Blade Barricade 5% + Defensive Slashes 2% (all 4 rolls)
        "defense_passive": 0.03, "defense_active": 0.07,
        "resist_passive": 0.0, "resist_active": 0.07,
        # Soresu 15% + Conquering Defense 4%
        "shield_passive": 0.19, "shield_active": 0.0,
        "absorb_passive": 0.0, "absorb_active": 0.03,      # Aegis Assault 3% absorb (20 s)
        # passive: Soresu 6%; active: Aegis Assault 3% + Leviathan's Hide 2.5% (1 stack) + Through Strength 2%
        "dr_passive": 0.06, "dr_active": 0.075,
        # i/e DR: Unnatural Might 10% + Dark Blood 5%
        "dr_k": 0.0, "dr_e": 0.15, "dr_w": 0.0, "dr_f": 0.0,
        "dw_dynamic": 0.0, "dw_swing": 3.08, "dw_hits": 3.0, "dw_charges": 15.0, "dw_refund": 0.20,
        "dw_max_stacks": 10.0, "dw_bulwark_flat": 0.0,
        # live 8.0: class buff (Unnatural Might) +5% crit; Soresu Form +10% accuracy; legacy +1% in the sheet
        "crit_passive": 0.05, "crit_active": 0.0,
        "alacrity_passive": 0.0, "alacrity_active": 0.0,
        "accuracy_passive": 0.10, "accuracy_active": 0.0,
    },
    "Powertech / Shield Tech (Vanguard / Shield Specialist)": {
        # Ion Gas Cylinder: armor +61.5%, shield +15%, DR 5%, accuracy +10%; Power Armor: DR 2%, armor +15%
        "armor_mult": 0.765,
        "armor_weight_mult": 1.0,       # heavy armor
        # Deflective Plating +4% M/R defense
        "defense_passive": 0.04, "defense_active": 0.0,
        "resist_passive": 0.0, "resist_active": 0.0,
        # Ion Gas 15% + Shield Vents 2% (Shield Enhancers / Contracted Defense stacks not counted)
        "shield_passive": 0.17, "shield_active": 0.0,
        # Ablative Upgrades 4% passive; Heat Screen 6 stacks x 1% active (Heat Blast 25-30%/6 s not counted)
        "absorb_passive": 0.04, "absorb_active": 0.06,
        # Ion Gas 5% + Power Armor 2% + Deflective Plating 2% = 9% passive; active: Firestorm 3%
        "dr_passive": 0.09, "dr_active": 0.03,
        # i/e DR: Hunter's Boon 10%
        "dr_k": 0.0, "dr_e": 0.10, "dr_w": 0.0, "dr_f": 0.0,
        "dw_dynamic": 0.0, "dw_swing": 3.08, "dw_hits": 3.0, "dw_charges": 15.0, "dw_refund": 0.20,
        "dw_max_stacks": 10.0, "dw_bulwark_flat": 0.0,
        # live 8.0: class buff (Hunter's Boon) +5% crit; Ion Gas Cylinder +10% accuracy; legacy +1% in the sheet
        "crit_passive": 0.05, "crit_active": 0.0,
        "alacrity_passive": 0.0, "alacrity_active": 0.0,
        "accuracy_passive": 0.10, "accuracy_active": 0.0,
    },
}

# Human-readable sources for the stat build-up table (per class preset; custom has none).
# Keys: stat -> {"passive": ..., "rotation": ...}; the +1% legacy/companion hidden bonus for
# crit & accuracy lives in formulas.sheet_from_build and is named in the notes.
TANK_PRESET_NOTES = {
    "Assassin / Darkness (Shadow / Kinetic Combat)": {
        "Defense": {"passive": "Lightning Reflexes 4 + Premonition 2", "rotation": "Discharge -5% target accuracy"},
        "Shield": {"passive": "Dark Charge 15", "rotation": "Dark Ward 15 + Dark Bastion 3"},
        "Absorb": {"passive": "Premonition 4", "rotation": "Dark Bulwark dynamic (avg stacks) + Redirected Wrath 2"},
        "Crit": {"passive": "class buff 5 + legacy 1", "rotation": ""},
        "Alacrity": {"passive": "", "rotation": ""},
        "Accuracy": {"passive": "stance 10 + legacy 1", "rotation": ""},
    },
    "Juggernaut / Immortal (Guardian / Defense)": {
        "Defense": {"passive": "Lash Out 3", "rotation": "Blade Barricade 5 + Defensive Slashes 2"},
        "Shield": {"passive": "Soresu Form 15 + Conquering Defense 4", "rotation": ""},
        "Absorb": {"passive": "", "rotation": "Aegis Assault 3"},
        "Crit": {"passive": "class buff 5 + legacy 1", "rotation": ""},
        "Alacrity": {"passive": "", "rotation": ""},
        "Accuracy": {"passive": "stance 10 + legacy 1", "rotation": ""},
    },
    "Powertech / Shield Tech (Vanguard / Shield Specialist)": {
        "Defense": {"passive": "Deflective Plating 4", "rotation": ""},
        "Shield": {"passive": "Ion Gas 15 + Shield Vents 2", "rotation": ""},
        "Absorb": {"passive": "Ablative Upgrades 4", "rotation": "Heat Screen 6 stacks x 1"},
        "Crit": {"passive": "class buff 5 + legacy 1", "rotation": ""},
        "Alacrity": {"passive": "", "rotation": ""},
        "Accuracy": {"passive": "stance 10 + legacy 1", "rotation": ""},
    },
}

STAT_ORDER = ("Defense", "Shield", "Absorb", "Crit", "Alacrity", "Accuracy")

DEFAULT_BOSS_DPS = 60000.0  # round 8.0 MM parse-mean pre-mitigation DPS (survey mean 55,803; per-boss 42k-69k)

PROFILE_FIELDS = [
    ("boss_dps", "Boss DPS (pre-mitigation)", DEFAULT_BOSS_DPS),
    ("melee_model", "Use melee fraction m (1/0)", 0.0),
    ("melee_fraction", "Melee fraction m (1.0-0.1)", 0.75),
    ("bland_fraction", "Bland fraction of melee", 0.75),
    ("ft_ke_share", "F/T K/E share of non-melee", 1.0),
    ("kw_named", "M/R K/E named share", 0.0),
    ("kw_bland", "M/R K/E bland share", 0.75),
    ("kf", "F/T K/E share", 0.15),
    ("ef", "F/T I/E share", 0.10),
    ("ew", "M/R I/E share", 0.0),
    ("armor_mult", "Armor rating multiplier", 0.0),
    ("armor_weight_mult", "Armor weight multiplier (1.0 heavy, 0.53 light)", 1.0),
    ("defense_passive", "Defense passive", 0.0),
    ("defense_active", "Defense active", 0.0),
    ("resist_passive", "I/E resist passive", 0.0),
    ("resist_active", "I/E resist active", 0.0),
    ("shield_passive", "Shield passive", 0.0),
    ("shield_active", "Shield active", 0.0),
    ("absorb_passive", "Absorb passive", 0.0),
    ("absorb_active", "Absorb active", 0.0),
    ("dr_passive", "Overall DR passive", 0.0),
    ("dr_active", "Overall DR active", 0.0),
    ("dr_k", "DR vs K/E", 0.0),
    ("dr_e", "DR vs I/E", 0.0),
    ("dr_w", "DR vs M/R attacks", 0.0),
    ("dr_f", "DR vs F/T attacks", 0.0),
    ("dw_dynamic", "Dark Ward dynamic (1/0)", 0.0),
    ("dw_swing", "Boss swing interval (s)", 3.08),
    ("dw_hits", "Boss hits per swing", 3.0),
    ("dw_charges", "Dark Ward charges", 15.0),
    ("dw_dur", "Dark Ward duration (s)", 20.0),
    ("dw_cd", "Dark Ward cooldown (s)", 10.0),
    ("dw_refund", "Dark Ward refund chance", 0.20),
    ("dw_max_stacks", "Dark Bulwark max stacks", 10.0),
    ("dw_bulwark_flat", "Static bulwark absorb in active", 0.0),
    ("crit_passive", "Crit passive", 0.0),
    ("crit_active", "Crit active", 0.0),
    ("alacrity_passive", "Alacrity passive", 0.0),
    ("alacrity_active", "Alacrity active", 0.0),
    ("accuracy_passive", "Accuracy passive", 0.0),
    ("accuracy_active", "Accuracy active", 0.0),
    ("endurance_pct", "Endurance bonus % (health)", 0.0),
    ("guild_zeal", "Guild Zeal alacrity (+0.05)", 0.0),
    ("guild_fortune", "Guild Fortune crit (+0.05)", 0.0),
]

DEFAULT_PROFILE = {key: default for key, _, default in PROFILE_FIELDS}


def _f(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def _clamp01(x):
    return max(0.0, min(1.0, x))


def profile_from_melee(m, bland_fraction=0.75, ft_ke_share=1.0, boss_dps=DEFAULT_BOSS_DPS, base=None):
    """Builds the weight block from the dipstik-style melee fraction m (1.0 = all M/R, 0.1 = mostly F/T).

    kw = m (split named/bland by bland_fraction); non-melee = 1 - m split F/T K/E vs F/T I/E.
    """
    m = max(0.0, min(1.0, _f(m, 0.75)))
    fb = max(0.0, min(1.0, _f(bland_fraction, 0.75)))
    ftk = max(0.0, min(1.0, _f(ft_ke_share, 1.0)))
    prof = dict(DEFAULT_PROFILE)
    prof.update(dict(base or {}))
    prof.update({
        "boss_dps": _f(boss_dps, DEFAULT_BOSS_DPS),
        "melee_model": 1.0,
        "melee_fraction": m,
        "bland_fraction": fb,
        "ft_ke_share": ftk,
        "kw_named": m * (1.0 - fb),
        "kw_bland": m * fb,
        "kf": (1.0 - m) * ftk,
        "ef": (1.0 - m) * (1.0 - ftk),
        "ew": 0.0,
    })
    return prof


def _weights(profile):
    if int(_f(profile.get("melee_model", 0.0))) != 0:
        m = max(0.0, min(1.0, _f(profile.get("melee_fraction", 0.75), 0.75)))
        fb = max(0.0, min(1.0, _f(profile.get("bland_fraction", 0.75), 0.75)))
        ftk = max(0.0, min(1.0, _f(profile.get("ft_ke_share", 1.0), 1.0)))
        return {"kw_named": m * (1.0 - fb), "kw_bland": m * fb,
                "kf": (1.0 - m) * ftk, "ef": (1.0 - m) * (1.0 - ftk), "ew": 0.0}
    w = {k: max(0.0, _f(profile.get(k, 0.0))) for k in WEIGHT_KEYS}
    total = sum(w.values())
    if total <= 0:
        w = {"kw_named": 0.0, "kw_bland": 0.75, "kf": 0.15, "ef": 0.10, "ew": 0.0}
        total = 1.0
    if abs(total - 1.0) > 1e-9:
        w = {k: v / total for k, v in w.items()}
    return w


def _p_glance(defense, shield, resist, weights):
    """Per-swing Dark Ward proc (glance) chance from defense/shield/resist and the damage weights.

    Defense/resist rolls come first: a defended or resisted hit cannot be shielded.  The shieldable
    categories are kw (named/bland), ew and kf; ef is neither defended nor shielded.
        p = s * [ kw_named*(1-d) + kw_bland*(1-(d+0.1)) + ew*(1-d) + kf*(1-r) ]
    """
    d = _clamp01(defense); s = _clamp01(shield); r = _clamp01(resist)
    return s * (weights["kw_named"] * (1.0 - d)
                + weights["kw_bland"] * (1.0 - _clamp01(d + 0.10))
                + weights["ew"] * (1.0 - d)
                + weights["kf"] * (1.0 - r))


def bulwark_stacks_closed_form(p, swing=0.85, duration=23.75, charges=19, max_stacks=10):
    """Classic closed-form average Dark Bulwark stacks over one ward (E(n,p) / P(m,p) / A(T,p)).

    Effective ward: `duration` s (23.75 = 20 s + 0.2 x 18.75 glances x 1 s), `charges` (19 = 15/0.8)
    and `max_stacks` (10, Dark Bulwark 8 + 2 Dark Bastion).  m = floor(duration / swing) swings:
        E(n,p) = sum_i C(n,i) p^i (1-p)^(n-i) * (i if i <= max_stacks else max_stacks if i < charges else 0)
        P(m,p) = C(m,charges) p^charges (1-p)^(m-charges)
        A(T,p) = (1/m) sum_{n=1..m} E(n,p)                                      if m < charges
               = sum_{i=0..m-charges} [sum_{n=1..charges+i} E(n,p)] P(charges+i,p)/(charges+i)
                 + (1 - sum_{n=charges..m} P(n,p)) * sum_{n=1..m} E(n,p) / m      otherwise
    At swing 0.85 this equals the published cubic stacks = -16.85 p^3 + 5.1771 p^2 + 14.7145 p - 0.2669
    (absorb% = stacks / 100) for p in 0.3..0.675.
    """
    p = _clamp01(p)
    swing = max(1e-3, _f(swing, 0.85))
    m = int(math.floor(_f(duration, 23.75) / swing + 1e-12))
    if m < 1:
        return 0.0
    charges = max(1, int(round(_f(charges, 19))))
    cap = max(0.0, _f(max_stacks, 10.0))

    def e_n(n):
        tot = 0.0
        for i in range(1, n + 1):
            if i <= cap:
                w = i
            elif i < charges:
                w = cap
            else:
                w = 0.0
            if w:
                tot += math.comb(n, i) * p ** i * (1.0 - p) ** (n - i) * w
        return tot

    def p_n(n):
        if n < charges:
            return 0.0
        return math.comb(n, charges) * p ** charges * (1.0 - p) ** (n - charges)

    e_vals = [0.0] + [e_n(n) for n in range(1, m + 1)]
    if m < charges:
        return sum(e_vals[1:m + 1]) / m
    prefix = [0.0] * (m + 1)
    for n in range(1, m + 1):
        prefix[n] = prefix[n - 1] + e_vals[n]
    term1 = 0.0
    for i in range(0, m - charges + 1):
        n = charges + i
        term1 += prefix[n] * p_n(n) / n
    term2 = (1.0 - sum(p_n(n) for n in range(charges, m + 1))) * prefix[m] / m
    return term1 + term2


@functools.lru_cache(maxsize=8192)
def bulwark_cycle(p, swing=0.85, charges=15.0, refund=0.20, base_dur=20.0, refund_ext=1.0,
                  max_stacks=10.0, cooldown=10.0, max_swings=600, hits=1):
    """Exact expected Dark Ward / Dark Bulwark cycle under the current proc rules (swing binomial DP).

    State = (charges left, refunds so far); the glance count is charges - charges_left + refunds
    (stacks = min(glances, max_stacks)).  Swings land every `swing` s; the ward is up while
    t < base_dur + refunds*refund_ext and charges_left > 0.  Every swing procs a glance with
    probability p: charge -1 and stack +1; with probability `refund` (Dark Bastion) the charge is
    restored and the duration grows by `refund_ext` s.  Reaching 0 charges ends the ward (and clears
    its stacks); otherwise it expires at base_dur + refunds*refund_ext.  The stacks integral over
    the active window gives the average stacks a player sees.
    Returns avg_stacks (active-time average), avg_glances, duration (expected active time),
    uptime (vs cooldown), swings, n_eff = ceil(charges/(1-refund)) (= 19) and d_eff =
    base_dur + refund*(charges/(1-refund))*refund_ext (= 23.75 s for 15 / 0.2 / 1.0 / 20).
    """
    p = _clamp01(p)
    swing = max(1e-3, _f(swing, 0.85))
    charges = max(1, int(round(_f(charges, 15.0))))
    refund = _clamp01(_f(refund, 0.20))
    base_dur = max(1e-3, _f(base_dur, 20.0))
    refund_ext = max(0.0, _f(refund_ext, 1.0))
    cap = max(0.0, _f(max_stacks, 10.0))
    cd = max(1e-3, _f(cooldown, 10.0))
    hits = max(1, int(round(_f(hits, 1.0))))
    states = {(charges, 0): 1.0}
    t = 0.0
    s = 0
    stack_int = 0.0
    glance_int = 0.0
    active = 0.0
    while states and s < max_swings:
        s += 1
        t_next = s * swing
        live = {}
        for (ch, rf), pr in states.items():
            expiry = base_dur + rf * refund_ext
            dt = min(t_next, expiry) - t
            if dt > 0.0:
                g = charges - ch + rf
                stack_int += pr * dt * min(cap, g)
                glance_int += pr * dt * g
                active += pr * dt
            if t_next < expiry - 1e-12:
                live[(ch, rf)] = pr
        # the swing lands `hits` hit rolls at this instant (e.g. Nefra Twin Attack = 3 hits)
        for _ in range(hits):
            nxt = {}
            for (ch, rf), pr in live.items():
                nxt[(ch, rf)] = nxt.get((ch, rf), 0.0) + pr * (1.0 - p)
                nxt[(ch, rf + 1)] = nxt.get((ch, rf + 1), 0.0) + pr * p * refund
                if ch - 1 > 0:
                    nxt[(ch - 1, rf)] = nxt.get((ch - 1, rf), 0.0) + pr * p * (1.0 - refund)
            live = {k: v for k, v in nxt.items() if v > 1e-15}
        states = live
        t = t_next
    n_eff = int(math.ceil(charges / max(1e-6, 1.0 - refund) - 1e-9))
    d_eff = base_dur + refund * (charges / max(1e-6, 1.0 - refund)) * refund_ext
    if active <= 0.0:
        return {"p": p, "avg_stacks": 0.0, "avg_glances": 0.0, "duration": 0.0,
                "uptime": 0.0, "swings": s, "n_eff": n_eff, "d_eff": d_eff}
    duration = active
    uptime = 1.0 if duration >= cd else max(0.0, duration / cd)
    m_swings = int(math.floor(d_eff / swing + 1e-12))
    return {"p": p, "avg_stacks": stack_int / active, "avg_glances": glance_int / active,
            "duration": duration, "uptime": uptime, "swings": m_swings, "n_eff": n_eff, "d_eff": d_eff,
            "hits": hits}


def dark_ward_model(defense, shield, resist, weights, swing=0.85, charges=15.0, refund=0.20,
                    base_dur=20.0, cooldown=10.0, max_stacks=10.0, stack_absorb=0.01, refund_ext=1.0,
                    hits=1.0):
    """Time-averaged Dark Ward / Dark Bulwark contribution under the current proc rules.

    p_glance = _p_glance(defense, shield, resist, weights) is the chance one hit roll procs the ward
    (glance); lambda = hits * p_glance / swing is the glance event rate (events/s) for reference.  The ward then runs as the
    exact swing-by-swing binomial cycle of bulwark_cycle (15 charges, 20% refund = charge +1 and +1 s
    duration, stacks cap 10, ward ends at 0 charges or expiry), giving avg_stacks (time average),
    avg_absorb = avg_stacks * stack_absorb, expected active duration and uptime vs the cooldown.
    """
    charges = max(1.0, _f(charges, 15.0))
    refund = max(0.0, min(0.99, _f(refund, 0.20)))
    swing = max(1e-3, _f(swing, 0.85))
    base_dur = max(1e-3, _f(base_dur, 20.0))
    cooldown = max(1e-3, _f(cooldown, 10.0))
    max_stacks = max(0.0, _f(max_stacks, 10.0))
    p_glance = _p_glance(defense, shield, resist, weights)
    hits = max(1, int(round(_f(hits, 1.0))))
    # per-hit glance probability -> events per second (a swing lands `hits` rolls)
    lam = hits * p_glance / swing
    cyc = bulwark_cycle(round(p_glance, 6), swing=swing, charges=charges, refund=refund, base_dur=base_dur,
                        refund_ext=refund_ext, max_stacks=max_stacks, cooldown=cooldown, hits=hits)
    t_charges = (charges / max(1e-6, 1.0 - refund)) / lam if lam > 1e-9 else float("inf")
    t_dur = base_dur / max(1e-6, 1.0 - refund * lam * max(0.0, _f(refund_ext, 1.0)))
    avg_stacks = cyc["avg_stacks"]
    return {"p_glance": p_glance, "lambda": lam, "duration": cyc["duration"],
            "events": cyc["avg_glances"], "avg_glances": cyc["avg_glances"],
            "t_charges": t_charges, "t_dur": t_dur, "swings": cyc["swings"],
            "n_eff": cyc["n_eff"], "d_eff": cyc["d_eff"],
            "swing": swing, "hits": hits, "hits_per_s": hits / swing,
            "avg_stacks": avg_stacks, "avg_absorb": avg_stacks * _f(stack_absorb, 0.01),
            "uptime": cyc["uptime"]}


def _stat_parts(base, passive, gear, total):
    """Breakdown row for the stat build-up table; rotation is the remainder actually applied."""
    rot = total - (base + passive + gear)
    if abs(rot) < 1e-12:
        rot = 0.0
    return {"base": base, "passive": passive, "gear": gear, "rotation": rot, "total": total}


def effective_stats(build, profile):
    p = {**DEFAULT_PROFILE, **dict(profile or {})}
    sheet = sheet_from_build(build)
    armor_rating_eff = (sheet["armor_rating"] * _f(p.get("armor_weight_mult", 1.0))
                        * (1.0 + max(0.0, _f(p.get("armor_mult")))))
    dr_armor = armor_dr(armor_rating_eff)
    # Armor DR counts as K/E damage reduction (dr_k bucket)
    dr_k = _clamp01(_f(p.get("dr_k")) + dr_armor)
    dr_e = _clamp01(_f(p.get("dr_e")))
    dr_w = _clamp01(_f(p.get("dr_w")))
    dr_f = _clamp01(_f(p.get("dr_f")))
    dr = _clamp01(_f(p.get("dr_passive")) + _f(p.get("dr_active")))

    defense = _clamp01(sheet["defense"] + _f(p.get("defense_passive")) + _f(p.get("defense_active")))
    resist = _clamp01(_f(p.get("resist_passive")) + _f(p.get("resist_active")))
    shield_active = _f(p.get("shield_active"))
    shield_base = _clamp01(sheet["shield"] + _f(p.get("shield_passive")))
    shield = _clamp01(shield_base + shield_active)
    absorb_base = _clamp01(sheet["absorb"] + _f(p.get("absorb_passive")) + _f(p.get("absorb_active")))
    absorb = absorb_base
    w = _weights(p)
    dw = None
    if int(_f(p.get("dw_dynamic"))) != 0:
        dw = dark_ward_model(defense, shield, resist, w,
                             swing=_f(p.get("dw_swing"), 0.85),
                             charges=_f(p.get("dw_charges"), 15.0),
                             refund=_f(p.get("dw_refund"), 0.20),
                             base_dur=_f(p.get("dw_dur"), 20.0), cooldown=_f(p.get("dw_cd"), 10.0),
                             max_stacks=_f(p.get("dw_max_stacks"), 10.0),
                             stack_absorb=0.01, hits=_f(p.get("dw_hits"), 1.0))
        flat = _f(p.get("dw_bulwark_flat"))
        up = dw["uptime"]
        shield = _clamp01(shield_base + shield_active * up)
        absorb = _clamp01(absorb_base - flat * up + dw["avg_absorb"] * up)
    p_ward = dw["p_glance"] if dw else _p_glance(defense, shield, resist, w)

    # crit / alacrity / accuracy (informational for the tank: they do not enter DTPS)
    crit_passive = _f(p.get("crit_passive")) + _f(p.get("guild_fortune")); crit_active = _f(p.get("crit_active"))
    alac_passive = _f(p.get("alacrity_passive")) + _f(p.get("guild_zeal")); alac_active = _f(p.get("alacrity_active"))
    acc_passive = _f(p.get("accuracy_passive")); acc_active = _f(p.get("accuracy_active"))
    crit_chance = max(0.0, sheet["crit_chance"] + crit_passive + crit_active)
    alacrity = max(0.0, sheet["alacrity"] + alac_passive + alac_active)
    accuracy = max(0.0, sheet["accuracy_total"] + acc_passive + acc_active)

    breakdown = {
        "Defense": _stat_parts(sheet["defense"] - sheet["defense_rating_pct"], _f(p.get("defense_passive")),
                               sheet["defense_rating_pct"], defense),
        "Shield": _stat_parts(sheet["shield"] - sheet["shield_rating_pct"], _f(p.get("shield_passive")),
                              sheet["shield_rating_pct"], shield),
        "Absorb": _stat_parts(sheet["absorb"] - sheet["absorb_rating_pct"], _f(p.get("absorb_passive")),
                              sheet["absorb_rating_pct"], absorb),
        "Crit": _stat_parts(BASE_CRIT_CHANCE, HIDDEN_CRIT_CHANCE + crit_passive,
                            sheet["crit_rating_cc"] + sheet["mastery_crit"], crit_chance),
        "Alacrity": _stat_parts(0.0, alac_passive, sheet["alacrity"], alacrity),
        "Accuracy": _stat_parts(BASE_ACCURACY, HIDDEN_ACCURACY + acc_passive,
                                sheet["accuracy_rating_pct"], accuracy),
    }
    return {
        "sheet": sheet,
        "weights": w,
        "armor_rating_eff": armor_rating_eff,
        "armor_dr": dr_armor,
        "dr_k_armor": dr_k,
        "dr_e": dr_e, "dr_w": dr_w, "dr_f": dr_f,
        "dr_overall": dr,
        "defense": defense, "resist": resist,
        "shield": shield, "absorb": absorb,
        "crit_chance": crit_chance, "alacrity": alacrity, "accuracy": accuracy,
        "stat_breakdown": breakdown,
        "p_ward": p_ward,
        "dark_ward": dw,
        "profile": p,
    }


def _mit(dr_a, dr_b, dr):
    return max(0.0, 1.0 - (dr_a + dr_b + dr))


def squish_components(eff):
    """Per-category squish multipliers and weights."""
    w = eff["weights"]
    d, s, a, r = eff["defense"], eff["shield"], eff["absorb"], eff["resist"]
    m_kw = _mit(eff["dr_k_armor"], eff["dr_w"], eff["dr_overall"])
    m_ew = _mit(eff["dr_e"], eff["dr_w"], eff["dr_overall"])
    m_kf = _mit(eff["dr_f"], eff["dr_k_armor"], eff["dr_overall"])
    m_ef = _mit(eff["dr_e"], eff["dr_f"], eff["dr_overall"])

    def avoid_shield(dc, m):
        dc = _clamp01(dc)
        return (1.0 - dc) * ((1.0 - s) + s * (1.0 - a)) * m

    def ft(dc, m):
        return (1.0 - _clamp01(dc)) * m

    return {
        "m_kw": m_kw, "m_ew": m_ew, "m_kf": m_kf, "m_ef": m_ef,
        "s_kw_named": avoid_shield(d, m_kw),
        "s_kw_bland": avoid_shield(d + 0.10, m_kw),
        "s_ew": avoid_shield(d, m_ew),
        "s_kf": avoid_shield(r, m_kf),
        "s_ef": ft(r, m_ef),
    }


def _category_variance(dc, s, a, m, defense_roll=True):
    """Variance of the per-hit squish outcome (defended/resisted = 0, shielded = (1-a)m, full = m)."""
    dc = _clamp01(dc)
    s = _clamp01(s); a = _clamp01(a)
    mean = (1.0 - dc) * ((1.0 - s) + s * (1.0 - a)) * m
    ex2 = (1.0 - dc) * ((1.0 - s) * m * m + s * ((1.0 - a) * m) ** 2)
    return max(0.0, ex2 - mean * mean), mean


def dtps(build, profile=None):
    """Expected DTPS (squish model), per-category breakdown, sigma, EHP and TTL."""
    p = {**DEFAULT_PROFILE, **dict(profile or {})}
    eff = effective_stats(build, p)
    w = eff["weights"]
    comp = squish_components(eff)
    kw = w["kw_bland"] + w["kw_named"]
    fn = w["kw_named"] / kw if kw > 0 else 0.0
    fb = w["kw_bland"] / kw if kw > 0 else 0.0
    squish = (kw * (fn * comp["s_kw_named"] + fb * comp["s_kw_bland"])
              + w["ew"] * comp["s_ew"] + w["kf"] * comp["s_kf"] + w["ef"] * comp["s_ef"])
    d, s, a, r = eff["defense"], eff["shield"], eff["absorb"], eff["resist"]
    var_total = 0.0
    var_total += kw * (fn * _category_variance(d, s, a, comp["m_kw"])[0] + fb * _category_variance(d + 0.10, s, a, comp["m_kw"])[0])
    var_total += w["ew"] * _category_variance(d, s, a, comp["m_ew"])[0]
    var_total += w["kf"] * _category_variance(r, s, a, comp["m_kf"])[0]
    # ef: resisted (r) or full hit; mean = (1-r) m
    m_ef = comp["m_ef"]
    mean_ef = (1.0 - _clamp01(r)) * m_ef
    var_ef = max(0.0, (1.0 - _clamp01(r)) * m_ef * m_ef - mean_ef * mean_ef)
    var_total += w["ef"] * var_ef
    sigma = math.sqrt(max(0.0, var_total))

    boss_dps = _f(p.get("boss_dps"), DEFAULT_BOSS_DPS)
    out_dtps = boss_dps * squish
    health = eff["sheet"]["health"] + ENDURANCE_PER_HP * eff["sheet"]["endurance"] * _f(p.get("endurance_pct"))
    schools = {
        "MR_KE_named": kw * fn * comp["s_kw_named"],
        "MR_KE_bland": kw * fb * comp["s_kw_bland"],
        "MR_IE": w["ew"] * comp["s_ew"],
        "FT_KE": w["kf"] * comp["s_kf"],
        "FT_IE": w["ef"] * comp["s_ef"],
    }
    return {
        "dtps": out_dtps,
        "squish": squish,
        "damage_taken_pct": squish * 100.0,
        "sigma": sigma,
        "sigma_dtps": sigma * boss_dps,
        "schools": {k: {"weight": v / squish if squish > 0 else 0.0, "contribution": v, "dtps": boss_dps * v} for k, v in schools.items()},
        "components": comp,
        "dark_ward": eff.get("dark_ward"),
        "effective": eff,
        "sheet": eff["sheet"],
        "health": health,
        "ehp": health / squish if squish > 0 else float("inf"),
        "ttl": health / out_dtps if out_dtps > 0 else float("inf"),
    }


def tank_manifold(build, profile=None, x_key="Defense Rating", y_key="Shield Rating",
                  remain_key="Absorb Rating", n=21, pool_total=None, defense_floor_rating=None):
    """Closed-form DTPS grid over two tank ratings with the third absorbing the pool remainder.

    x = Defense Rating starts at the 8.0 tank-piece Defense floor (defense_floor; pass
    defense_floor_rating=0 to disable) so the unattaiable low-Defense region is excluded.
    """
    p = {**DEFAULT_PROFILE, **dict(profile or {})}
    pool = float(pool_total if pool_total is not None else
                 (float(build.get(x_key, 0)) + float(build.get(y_key, 0)) + float(build.get(remain_key, 0))))
    floor = defense_floor() if defense_floor_rating is None else max(0.0, float(defense_floor_rating))
    floor = min(floor, pool)
    n = max(2, int(n))
    xs = [floor + (pool - floor) * i / (n - 1) for i in range(n)]
    ys = [(pool - floor) * j / (n - 1) for j in range(n)]
    z = [[None for _ in range(n)] for _ in range(n)]
    best = None
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            rem = pool - x - y
            if rem < -1e-6:
                continue
            b = dict(build)
            b[x_key] = round(x)
            b[y_key] = round(y)
            b[remain_key] = max(0.0, round(rem))
            val = dtps(b, p)["dtps"]
            z[j][i] = val
            if best is None or val < best["dtps"]:
                best = {"dtps": val, "x": x, "y": y, "remain": max(0.0, rem), "stats": b}
    return {"xs": xs, "ys": ys, "z": z, "best": best, "stat_x": x_key, "stat_y": y_key,
            "pool_key": remain_key, "pool_total": pool, "defense_floor": floor, "kind": "dtps"}

def _tank_rating_pool(build, keys=("Defense Rating", "Shield Rating", "Absorb Rating")):
    return float(sum(float(build.get(k, 0) or 0) for k in keys))


def defense_floor(pool=None):
    """Minimum Defense rating forced by the 8.0 fixed-stat tank pieces (from gear_pool.json).

    Each tank piece always carries its Defense value (Power is replaced on the tank template and
    the 380 customization only swaps Shield <-> Absorb), so the split optimizers must keep at
    least that much Defense rating.
    """
    try:
        from lab import gear_pool
        gp = pool or gear_pool.load_pool()
        g = next((x for x in gp.get("groups", []) if x.get("key") == "piece"), None)
        if not g:
            return 0.0
        opts = list(g["options"].values())
        per = min(float(o.get("Defense Rating", 0) or 0) for o in opts) if opts else 0.0
        return float(g.get("count", 0)) * per
    except Exception:
        return 0.0


def optimize_split(build, profile=None, pool=None, coarse=17, refine=8, defense_floor_rating=None):
    """Finds the Defense/Shield/Absorb rating split that minimizes DTPS for a fixed pool.

    Closed-form objective: only the ratio between the three ratings matters, so we search the
    defence share x and shield share y (absorb = 1 - x - y) on a coarse simplex grid, then refine
    around the best cell twice.  Defense rating is constrained to at least the 8.0 tank-piece
    floor (defense_floor(); override with defense_floor_rating, 0 disables the constraint).
    """
    p = {**DEFAULT_PROFILE, **dict(profile or {})}
    pool = float(pool if pool is not None else _tank_rating_pool(build))
    base = dict(build)
    floor = defense_floor() if defense_floor_rating is None else max(0.0, float(defense_floor_rating))
    floor = min(floor, pool)
    x_min = floor / pool if pool > 0 else 0.0

    def evaluate(x, y):
        if x < -1e-9 or y < -1e-9 or x + y > 1.0 + 1e-9:
            return None, None
        if pool * max(0.0, x) < floor - 0.5:
            return None, None
        b = dict(base)
        b["Defense Rating"] = round(pool * max(0.0, x))
        b["Shield Rating"] = round(pool * max(0.0, y))
        b["Absorb Rating"] = max(0.0, round(pool * max(0.0, 1.0 - x - y)))
        res = dtps(b, p)
        return res["dtps"], res

    step = 1.0 / max(1, coarse - 1)
    best = None
    for i in range(coarse):
        for j in range(coarse - i):
            x = i * step
            y = j * step
            val, res = evaluate(x, y)
            if val is not None and (best is None or val < best[0]):
                best = (val, x, y, res)
    if best is None:
        return None
    # local refinement rounds
    span = step
    for _ in range(2):
        cx, cy = best[1], best[2]
        n = max(3, refine)
        step2 = span / (n - 1)
        for i in range(n):
            for j in range(n):
                x = cx + (i - (n - 1) / 2.0) * step2
                y = cy + (j - (n - 1) / 2.0) * step2
                val, res = evaluate(x, y)
                if val is not None and (best is None or val < best[0]):
                    best = (val, x, y, res)
        span = step2 * 2
    val, x, y, res = best
    return {
        "dtps": val,
        "defense_rating": int(round(pool * x)),
        "shield_rating": int(round(pool * y)),
        "absorb_rating": int(round(pool * max(0.0, 1.0 - x - y))),
        "pool": pool,
        "defense_floor": floor,
        "squish": res["squish"],
        "sigma": res["sigma"],
        "effective": res["effective"],
    }


def melee_sweep(build, base_profile=None, m_values=None, bland_fraction=None, ft_ke_share=None,
                pool=None, coarse=13, defense_floor_rating=None):
    """Tabulated solution for melee fractions m = 1.0 down to 0.1 (dipstik-style table).

    Defense rating is constrained to the 8.0 tank-piece floor (defense_floor), same as
    optimize_split; pass defense_floor_rating=0 to allow Defense 0.
    """
    if m_values is None:
        m_values = [round(1.0 - 0.1 * i, 1) for i in range(10)]  # 1.0 .. 0.1
    base = {**DEFAULT_PROFILE, **dict(base_profile or {})}
    bland = _f(bland_fraction if bland_fraction is not None else base.get("bland_fraction", 0.75), 0.75)
    ftk = _f(ft_ke_share if ft_ke_share is not None else base.get("ft_ke_share", 1.0), 1.0)
    boss = _f(base.get("boss_dps", DEFAULT_BOSS_DPS), DEFAULT_BOSS_DPS)
    pool_val = float(pool if pool is not None else _tank_rating_pool(build))
    floor = defense_floor() if defense_floor_rating is None else max(0.0, float(defense_floor_rating))
    rows = []
    for m in m_values:
        prof = profile_from_melee(m, bland, ftk, boss, base=base)
        opt = optimize_split(build, prof, pool=pool_val, coarse=coarse, defense_floor_rating=floor)
        if opt is None:
            continue
        rows.append({
            "m": m,
            "defense_rating": opt["defense_rating"],
            "shield_rating": opt["shield_rating"],
            "absorb_rating": opt["absorb_rating"],
            "dtps": opt["dtps"],
            "squish": opt["squish"],
            "sigma": opt["sigma"],
            "profile": prof,
        })
    return {"pool": pool_val, "rows": rows, "bland_fraction": bland, "ft_ke_share": ftk,
            "boss_dps": boss, "defense_floor": floor}

def stat_build_up_text(eff, preset_key=None, width=58):
    """Stat build-up table: passive (before gear & rotation) -> gear -> rotation -> total.

    passive = base + class passives/stance + always-on class buff & legacy bonus (no gear, no
    rotational buffs); gear = Build tab ratings (+ Mastery crit for crit chance); rotation =
    maintained/short-CD buffs with no long CDs (Dark Ward/Bulwark dynamic averaged by uptime).
    """
    import textwrap
    bd = eff.get("stat_breakdown") or {}
    if not bd:
        return ""
    lines = ["STAT BUILD-UP (passive = before gear, no long CDs)",
             f"{'':<8}{'passive':>8}{'gear':>9}{'rotation':>9}{'total':>9}"]
    for stat in STAT_ORDER:
        row = bd.get(stat)
        if not row:
            continue
        lines.append(f"{stat:<8}{row['base'] * 100 + row['passive'] * 100:>7.2f}%"
                     f"{row['gear'] * 100:>+8.2f}%{row['rotation'] * 100:>+8.2f}%"
                     f"{row['total'] * 100:>8.2f}%")
    lines += [
        "  base %: def 5, sh 5, abs 20, crit 5, alac 0, acc 100",
        "  passive = base + class/stance passives, class buff",
        "            (+5% crit), legacy/companion (+1% crit, acc)",
        "  gear = Build tab ratings (crit incl. Mastery crit)",
        "  rotation = maintained/short-CD buffs (no long CDs)",
    ]
    notes = TANK_PRESET_NOTES.get(preset_key or "")
    if notes:
        for tag, field in (("passive", "passive"), ("rotation", "rotation")):
            parts = []
            for stat in STAT_ORDER:
                val = (notes.get(stat) or {}).get(field)
                if val:
                    parts.append(f"{stat} {val}")
            if parts:
                txt = f"  {tag}: " + "; ".join(parts)
                lines.extend(textwrap.wrap(txt, width=width, subsequent_indent="    ",
                                           break_long_words=False, break_on_hyphens=False) or [txt])
    return "\n".join(lines)
