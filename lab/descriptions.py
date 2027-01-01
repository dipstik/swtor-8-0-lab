"""Human-readable descriptions for build presets, loadout items and tree options.

Descriptions for the three tank disciplines come from the curated tree_options model
(category + note). Other disciplines use the harvested 8.0.0c spec data (stat changes,
meta stats and effect triggers). Loadout items (tactical / legendary / relic) are summarized
from their parsed ability effect graphs. Tank-free model logic — no tkinter.
"""
from __future__ import annotations

import glob
import json
import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ABL_DIR = ROOT / "SwtorSim" / "data" / "extractor" / "live" / "parsed" / "abl"
SPEC_DIR = ROOT / "docs" / "spec_data_8_0_0c"

from lab import tree_options  # noqa: E402

# ---- stat label cleanup -----------------------------------------------------

_FRIENDLY = (
    ("damage_reduction_kinetic", "K/E damage reduction"),
    ("damage_reduction_energy", "K/E damage reduction"),
    ("damage_reduction_internal", "I/E damage reduction"),
    ("damage_reduction_elemental", "I/E damage reduction"),
    ("melee_defense", "M/R defense chance"),
    ("ranged_defense", "M/R defense chance"),
    ("force_defense", "F/T defense chance"),
    ("tech_defense", "F/T defense chance"),
    ("melee_glance_chance", "shield chance"),
    ("ranged_glance_chance", "shield chance"),
    ("melee_glance_absorb", "absorb"),
    ("ranged_glance_absorb", "absorb"),
    ("damage_done_modifier_percentage", "damage done"),
    ("damage_received_modifier_percentage", "damage taken"),
    ("healing_done_modifier_percentage", "healing done"),
    ("healing_received_modifier_percentage", "healing received"),
    ("critical_chance", "crit chance"),
    ("critical_damage", "crit damage"),
    ("damage_bonus", "damage bonus"),
    ("healing_power", "healing power"),
    ("alacrity", "alacrity"),
    ("accuracy", "accuracy"),
    ("penetration", "armor penetration"),
    ("armor_penetration", "armor penetration"),
    ("ability_max_range", "ability range"),
    ("eff_time_duration", "effect duration"),
    ("abl_time_cooldown", "ability cooldown"),
    ("time_cooldown", "cooldown"),
)

_SKIP_STAT_FRAGMENTS = (
    "threat_percent", "stealth", "max_health", "health_regen", "health", "movement",
    "run_speed", "weapon_damage", "ranged_damage", "melee_damage",
)


def _clean_stat_name(raw: str) -> str:
    if not raw:
        return ""
    s = str(raw)
    for pref in ("STAT_cbt_", "STAT_att_", "stat_cbt_", "stat_att_", "STAT_rtg_", "stat_rtg_", "STAT_", "stat_"):
        if s.startswith(pref):
            s = s[len(pref):]
            break
    low = s.lower()
    for needle, label in _FRIENDLY:
        if needle in low:
            return label
    for frag in _SKIP_STAT_FRAGMENTS:
        if frag in low:
            return ""
    s = s.replace("_percentage", "").replace("_modifier", "").replace("_percent", "")
    return s.replace("_", " ").strip()


def _fmt_val(v, raw_stat=""):
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if abs(v) < 1e-9:
        return None
    low = str(raw_stat or "").lower()
    # Fractional modifiers -> percent; durations/cooldowns/ranges/values remain plain.
    if abs(v) <= 2.0 and any(k in low for k in ("percent", "chance", "absorb", "defense", "reduction",
                                                "bonus", "modifier", "critical", "alacrity", "accuracy",
                                                "absorb", "damage_done", "damage_received")):
        return f"{v * 100:+.1f}%"
    if any(k in low for k in ("cooldown", "duration", "range")):
        return f"{v:+.0f}" if abs(v) >= 1 else f"{v:+.2f}"
    if abs(v) >= 10:
        return f"{v:+.0f}"
    if abs(v) >= 1:
        return f"{v:+.1f}"
    return f"{v * 100:+.1f}%"


def _trigger_label(t):
    t = str(t or "").lower()
    mapping = {
        "on_apply": "on apply", "on_ability_activate": "on ability activate",
        "on_ability_post_activate": "after ability use", "on_damage_dealt": "on damage dealt",
        "on_damage_taken": "on damage taken", "on_tick": "on tick",
        "on_healing_dealt": "on healing done", "on_healing_taken": "on healing taken",
        "on_stack_charge_increased": "when stacks increase", "on_effect_received": "when an effect is received",
        "on_spell_hit": "on spell hit", "on_melee_hit": "on melee hit",
    }
    return mapping.get(t, t.replace("_", " "))


def _tag_label(tag):
    s = str(tag or "")
    s = s.replace("tag.abl.", "").replace("abl.", "")
    parts = [x for x in s.split(".") if x]
    if not parts:
        return ""
    last = parts[-1]
    if last in ("direct_damage", "is_aoe", "damage_over_time"):
        return {"direct_damage": "direct damage", "is_aoe": "AoE", "damage_over_time": "damage over time"}.get(last, last)
    known = {
        "rb_dd": "Retractable Blade damage",
        "rb_bleed": "Retractable Blade bleed",
        "mag_shot": "Mag Shot",
        "rail_shot": "Rail Shot",
        "high_impact_round": "High Impact Round",
        "healing_scan": "Healing Scan",
        "emergency_scan": "Emergency Scan",
        "advanced_medical_probe": "Advanced Medical Probe",
        "bacta_infusion": "Bacta Infusion",
        "reaping_strike": "Reaping Strike",
        "tactical_surge": "Tactical Surge",
        "gut_bleed": "Gut bleed",
        "magnetic_blast": "Magnetic Blast",
        "power_yield": "Power Yield",
    }
    if last in known:
        return known[last]
    return last.replace("_", " ").strip().title()


META_STAT_LABELS = {
    44: "healing received", 46: "damage taken", 48: "armor", 62: "cast time", 63: "channel time",
    64: "ability cooldown", 65: "effect duration", 66: "GCD", 68: "Force cost", 69: "energy cost",
    70: "resource cost", 71: "max range", 74: "absorb per hit", 78: "damage done", 79: "damage done",
    81: "threat", 82: "healing done", 83: "healing done", 92: "Force restore", 94: "energy restore",
    114: "M/R accuracy", 115: "M/R defense", 116: "M/R crit chance", 117: "M/R crit damage",
    118: "shield chance", 119: "absorb", 120: "M/R accuracy", 121: "M/R defense",
    122: "ranged crit chance", 123: "ranged crit damage", 124: "ranged shield chance",
    125: "ranged absorb", 128: "shield rating", 129: "Force damage bonus", 130: "Tech damage bonus",
    133: "Force crit chance", 134: "Force crit damage", 135: "Tech crit chance", 136: "Tech crit damage",
    139: "healing power", 154: "accuracy rating", 155: "Power", 156: "critical rating",
    158: "Force power", 160: "absorb rating", 161: "Tech power", 163: "defense rating",
    165: "heat generation", 166: "armor penetration",
}

_COOLDOWN_LIKE_IDS = {62, 63, 64, 65, 66, 68, 69, 70, 71, 92, 94, 165}


def _fmt_meta_amount(amt, stat_id=None):
    try:
        amt = float(amt)
    except (TypeError, ValueError):
        return ""
    if abs(amt) < 1e-9:
        return ""
    sid = int(stat_id) if stat_id not in (None, "") else None
    label = META_STAT_LABELS.get(sid, "")
    if sid in _COOLDOWN_LIKE_IDS:
        if "cost" in label.lower():
            return f"{amt:+g}"
        if "range" in label.lower():
            return f"{amt:+g} m"
        return f"{amt:+g} s"
    if abs(amt) <= 2.0:
        return f"{amt * 100:+.0f}%"
    return f"{amt:+g}"


def _meta_summary(meta_stats):
    parts = []
    for m in meta_stats or []:
        if not isinstance(m, dict):
            continue
        amt = m.get("amount")
        if amt is None:
            continue
        tags = m.get("tags") or []
        tagtxt = "/".join(dict.fromkeys(_tag_label(t) for t in tags[:3] if t and _tag_label(t)))
        if not tagtxt:
            continue
        sid = m.get("stat_id")
        label = META_STAT_LABELS.get(int(sid)) if sid not in (None, "") else ""
        val = _fmt_meta_amount(amt, sid)
        if not val:
            continue
        dur = m.get("duration")
        dur_txt = f" ({float(dur):g}s)" if dur else ""
        if label:
            row = f"{tagtxt}: {label} {val}{dur_txt}"
        else:
            row = f"{tagtxt} modifier {val}{dur_txt}"
        if row not in parts:
            parts.append(row)
    return "; ".join(parts[:4])


def _join_unique(items, max_n=6):
    out = []
    for x in items:
        if x and x not in out:
            out.append(x)
    if len(out) > max_n:
        out = out[:max_n] + [f"+{len(out) - max_n} more"]
    return ", ".join(out)


def _summarize_stats(stats, effect_summary=None):
    """Summarize spec_data-style stat rows into a short sentence."""
    rows = []
    for st in stats or []:
        if not isinstance(st, dict):
            continue
        raw = st.get("raw") or st.get("stat") or ""
        label = _clean_stat_name(raw)
        if not label:
            continue
        op = st.get("op", "")
        val = st.get("value")
        if val is None:
            val = st.get("max") if st.get("max") is not None else st.get("min")
        if val is None:
            continue
        v = _fmt_val(val, raw)
        if not v:
            continue
        dur = st.get("duration")
        trig = st.get("trigger") or []
        trig = [_trigger_label(t) for t in trig if t]
        extra = []
        if dur:
            extra.append(f"{float(dur):g}s")
        stacks = (st.get("stacks") or {}).get("max") or (st.get("stacks") or {}).get("max_stack_count")
        if stacks:
            extra.append(f"max {stacks}")
        if trig and "on apply" not in trig:
            extra.append("triggers " + "/".join(trig[:2]))
        row = f"{label} {v}" + (f" ({', '.join(extra)})" if extra else "")
        if row not in rows:
            rows.append(row)
    if rows:
        return "; ".join(rows[:5])
    # meta stats / effect triggers
    metas = []
    for m in []:
        pass
    return ""


def _spec_index():
    out = {}
    for f in glob.glob(str(SPEC_DIR / "*.json")):
        b = os.path.basename(f)
        if b in ("index.json", "audit_summary.json"):
            continue
        try:
            j = json.load(open(f, encoding="utf-8"))
        except Exception:
            continue
        out[f"{j.get('class')} / {j.get('spec')}"] = j
    return out


def describe_tree_option(spec_key, name):
    """Short description of one tree option for a spec. Never raises."""
    try:
        spec = _spec_index().get(spec_key)
        if not spec:
            return "No spec data available."
        # Curated tank descriptions first (72 options across the three tank specs).
        curated = tree_options.OPTIONS.get(spec_key.replace(" / ", "/"), {})
        if name in curated:
            m = curated[name]
            cat = m.get("category", "").replace("_", " ")
            note = m.get("note", "")
            return f"{cat}: {note}" if cat else note
        # find tree row and its 8.0.0c entry
        row = None
        for r in spec.get("tree") or []:
            if r.get("name") == name:
                row = r
                break
        entry = None
        if row:
            entry = (spec.get("entries") or {}).get(row.get("fqn"))
        if entry is None:
            entry = next((e for e in (spec.get("entries") or {}).values() if e.get("name") == name), None)
        if not entry:
            return "No description/effect data in 8.0.0c."
        desc = _summarize_stats(entry.get("stats") or [])
        meta = _meta_summary(entry.get("meta_stats") or [])
        if desc and meta:
            desc = desc + "; " + meta
        elif meta:
            desc = meta
        if not desc:
            # effect trigger summary
            es = entry.get("effect_summary") or []
            trigs = []
            effs = []
            for x in es:
                if not isinstance(x, dict):
                    continue
                effs.extend([x.get("effect")] * 1 if x.get("effect") else [])
                trigs.extend(_trigger_label(t) for t in (x.get("trigger") or []) if t)
            if trigs:
                desc = "Effect triggers: " + _join_unique(trigs, 4)
                if effs:
                    desc += f" ({_join_unique(effs, 2)})"
            else:
                desc = "No direct stat/effect data in 8.0.0c (utility or conditional talent)."
        if entry.get("type") == "active":
            cd = entry.get("cooldown")
            if cd:
                desc = f"Active ({float(cd):g}s cd): " + desc
            else:
                desc = "Active: " + desc
        return desc
    except Exception:
        return "Description unavailable."


# ---- loadout / gear summaries ----------------------------------------------

@lru_cache(maxsize=1)
def _itm_paths():
    idx = {}
    for pat in ("itm/tactical/**/*.json", "itm/legendary/**/*.json", "itm/relic/**/*.json"):
        for f in glob.glob(os.path.join(str(ABL_DIR), pat), recursive=True):
            try:
                b = json.load(open(f, encoding="utf-8"))
            except Exception:
                continue
            if b.get("fqn"):
                idx[b["fqn"]] = (f, b)
    return idx


def _summarize_parsed_effects(rec):
    stats = []
    metas = []
    trigs = []
    names = []
    visited = set()

    def walk(ability, depth=0, inherited_dur=None):
        if depth > 6 or not isinstance(ability, dict):
            return
        by = {e.get("number"): e for e in (ability.get("effects") or []) if isinstance(e, dict)}

        def visit(eff, dur=None):
            if not isinstance(eff, dict):
                return
            d = eff.get("duration") if eff.get("duration") is not None else dur
            if eff.get("name"):
                names.append(eff["name"])
            for br in eff.get("branches") or []:
                if not isinstance(br, dict):
                    continue
                br_trigs = [t.get("trigger") for t in (br.get("triggers") or [])
                            if isinstance(t, dict) and t.get("trigger")]
                trigs.extend(br_trigs)
                for act in br.get("actions") or []:
                    if not isinstance(act, dict):
                        continue
                    at = act.get("action_type")
                    if at == "modify_stat":
                        pct = act.get("amount_percent")
                        mn, mx = act.get("amount_min"), act.get("amount_max")
                        val = pct if pct else (mx if mx is not None else mn)
                        stats.append({"raw": act.get("stat"), "value": val, "pct": pct,
                                      "min": mn, "max": mx, "duration": d,
                                      "trigger": br_trigs,
                                      "stacks": {"max": (eff.get("stack_charge") or {}).get("max_stack")
                                                 or (eff.get("stack_charge") or {}).get("max")}})
                    elif at == "modify_meta_stat":
                        fl = act.get("floats") or {}
                        metas.append({"tags": act.get("tags"), "amount": fl.get("amount"),
                                      "stat_id": (act.get("ints") or {}).get("stat"),
                                      "duration": d, "trigger": br_trigs})
                    elif at == "call_effect":
                        num = act.get("effect")
                        if num in by and (id(ability), num, depth) not in visited:
                            visited.add((id(ability), num, depth))
                            visit(by[num], d)

        for e in ability.get("effects") or []:
            if isinstance(e, dict) and e.get("entry", True):
                visit(e)

    walk(rec)
    return stats, metas, trigs, names


@lru_cache(maxsize=1)
def _tactical_effects():
    """Item-tooltip descriptions scraped from Jedipedia item pages (docs/jedipedia_tacticals.json)."""
    p = ROOT / "docs" / "jedipedia_tacticals.json"
    if not p.exists():
        return {}
    try:
        raw = json.load(open(p, encoding="utf-8"))
    except Exception:
        return {}
    return {fqn: (rec.get("effect") or "").strip() for fqn, rec in raw.items() if isinstance(rec, dict)}


RELIC_NOTES = {
    "onuse.dps_alacrity": "On use: +Alacrity Rating for 30 s (2 min cooldown).",
    "onuse.dps_crit": "On use: +Critical Rating for 30 s (2 min cooldown).",
    "onuse.dps_power": "On use: +Power for 30 s (2 min cooldown).",
    "onuse.tank_defense": "On use: +Defense Rating for 30 s (2 min cooldown).",
    "onuse.tank_shield": "On use: +Shield Rating for 30 s (2 min cooldown).",
    "onhit.absorb_shield": "On hit: chance to gain an absorb shield.",
    "onhit.dps_critrating": "On hit: chance to build Critical Rating (stacks).",
    "onhit.dps_damage_internal": "On hit: chance to deal internal damage.",
    "onhit.dps_damage_energy": "On hit: chance to deal energy damage.",
    "onhit.dps_damage_elemental": "On hit: chance to deal elemental damage.",
    "onhit.dps_damage_kinetic": "On hit: chance to deal kinetic damage.",
    "onhit.dps_power": "On hit: chance to build Power (stacks).",
    "onhit.heal_hot": "On hit: chance to heal over time.",
    "onhit.primary_stat": "On hit: chance to build Mastery (stacks).",
    "onhit.tank_absorb": "On hit: chance to build Absorb Rating (stacks).",
    "onhit.tank_defense": "On hit: chance to build Defense Rating (stacks).",
}


def _relic_note(fqn):
    low = str(fqn or "").lower()
    for needle, note in RELIC_NOTES.items():
        if needle in low:
            return note
    return ""


def describe_loadout_item(fqn, name=None, kind=None):
    """Short description for a tactical, legendary or relic item. Never raises."""
    try:
        low_fqn = str(fqn or "").lower()
        if ".tactical." in low_fqn:
            tn = _tactical_effects().get(fqn)
            if tn:
                return tn
        if ".relic." in low_fqn:
            rn = _relic_note(fqn)
            if rn:
                return rn
        found = _itm_paths().get(fqn)
        if not found:
            # fall back to name-based suffix hints for relics
            low = str(fqn or "").lower()
            if ".relic." in low:
                return _relic_fallback(low)
            return "No effect data available in the 8.0.0c extract."
        _path, rec = found
        stats, metas, trigs, names = _summarize_parsed_effects(rec)
        desc = _summarize_stats(stats)
        meta_desc = _meta_summary(metas)
        if desc and meta_desc:
            desc += "; " + meta_desc
        elif meta_desc:
            desc = meta_desc
        kind_txt = ""
        low = str(fqn or "").lower()
        if ".relic." in low:
            kind_txt = "On use" if ".onuse." in low else "On hit"
        if desc:
            prefix_bits = []
            if kind_txt:
                prefix_bits.append(kind_txt)
            if trigs:
                t = _join_unique([_trigger_label(x) for x in trigs], 3)
                if t and "on apply" not in t:
                    prefix_bits.append("triggers " + t)
            if prefix_bits:
                desc = " · ".join(prefix_bits) + ": " + desc
            return desc
        if kind_txt:
            return f"{kind_txt} effect: see in-game tooltip (effect data not exposed by the extract)."
        if trigs:
            return "Triggers: " + _join_unique([_trigger_label(x) for x in trigs], 5)
        return "No direct stat/effect data exposed by the 8.0.0c extract (mechanical proc)."
    except Exception:
        return "Description unavailable."


def _relic_fallback(low):
    if "onuse" in low:
        stat = low.split(".")[2] if len(low.split(".")) > 2 else "relic"
        return f"On use: {stat.replace('_', ' ')} boost for 30 s (2 min cooldown)."
    if "onhit" in low:
        return "On hit: chance to trigger a damage/heal/defensive effect."
    return "Relic effect."


# ---- build presets ---------------------------------------------------------

BUILD_NOTES = {
    "Tank_NoAlacrity": "8.0 IR 380 tank reference: 0 Alacrity (1.5 s GCD), Defense 11,928, Shield 4,050, Absorb 4,050, Crit 1,000 filler; all 14 augments Defense; heavy armor 12,728, Assassin/Shadow light ×0.52967; 111% accuracy with tank stance. Baseline for tank DTPS/EHP/TTL.",
    "Tank_14GCD": "Reference tank stats with 2,182 Alacrity for a 1.4 s GCD (no guild Zeal) as a stat-target what-if; Alacrity does not enter tank DTPS/EHP/TTL, so tank results match Tank_NoAlacrity — the points would have to come from somewhere in practice.",
    "Tank_14GCD_Zeal": "1.4 s GCD with +5% guild Zeal: 735 Alacrity (595 rating is the exact threshold), paid for by dropping Defense to 11,193; same Shield/Absorb/Crit as the reference tank. Tank DTPS is within ~0.1% of the no-alacrity reference.",
    "Tank_Balanced_NoAlac": "Defense-floor tank: 9,870 Defense (10 × 987, no Defense augments), 2,058 moved into Shield/Absorb to 5,079 each, 0 Crit/Alacrity. Best steady mitigation of the lab gear variants (DTPS −0.1% to −2.0% vs reference, largest gain on light-armor Assassin).",
    "Tank_NoAlac_CritAugs": "Defense-floor tank with 2,058 moved from Defense into Crit (Crit 3,058, Defense 9,870, Shield/Absorb 4,050). Shows the cost of treating crit as a tank stat: DTPS +1.9% to +2.1% vs reference.",
    "Heal_NoAccuracy": "Healer preset with Accuracy 0 (heals cannot miss): Critical 5,824, Alacrity 6,079, Power 0; crit 38.11%, alacrity 15.94% (GCD 1.3 s), about +5.9% predicted HPS vs a 2,910-Accuracy DPS build for Sorcerer/Corruption.",
    "default": "Lab default level-85 DPS/heal stat blueprint: 23,098 Mastery, 23,868 Endurance, 18,498 Power, 11,740 F-T Power, 2,945 Crit, 6,048 Alacrity, 2,910 Accuracy; class + companion buffs applied (110.13% accuracy, GCD 1.3 s).",
    "tank": "Lab level-85 tank reference: Mastery 24,976, Endurance 35,860, F-T Power 9,783, Crit 1,000, Alacrity 2,322, Defense 11,928, Shield 4,050, Absorb 4,050, Armor 12,728, Base HP 109,482; 0 Accuracy (111% in stance).",
}


def _infer_role(name, b):
    low = str(name).lower()
    if "tank" in low or (b.get("Defense Rating", 0) + b.get("Shield Rating", 0) + b.get("Absorb Rating", 0) > 4000):
        return "Tank"
    if "heal" in low:
        return "Heal"
    return "DPS"


def describe_build(name, build):
    """Description of a gear/build preset; curated for lab builds, auto-summary for others."""
    try:
        # lab preset key match after stripping "Lab:" prefix
        key = str(name or "").replace("Lab: ", "").strip()
        for k in (key, Path(key).stem if key.lower().endswith(".json") else None):
            if k and k in BUILD_NOTES:
                return BUILD_NOTES[k]
        if name in BUILD_NOTES:
            return BUILD_NOTES[name]
        low = key.lower()
        if low.startswith("tank"):
            return BUILD_NOTES["tank"]
        if "default 1.3" in low or low.startswith("default"):
            return BUILD_NOTES["default"]
        b = {}
        for k, v in (build or {}).items():
            try:
                b[k] = float(v)
            except (TypeError, ValueError):
                pass
        role = _infer_role(name, b)
        bits = [f"{role} gear preset"]
        def add(label, key, pct=False):
            if b.get(key):
                bits.append(f"{label} {b[key]:,.0f}")
        add("Mastery", "Mastery")
        add("Power", "Power")
        add("Crit", "Critical Rating")
        add("Alacrity", "Alacrity Rating")
        if b.get("Accuracy Rating") is not None:
            bits.append(f"Accuracy {b['Accuracy Rating']:,.0f}")
        add("Defense", "Defense Rating")
        add("Shield", "Shield Rating")
        add("Absorb", "Absorb Rating")
        add("Armor", "Armor Rating")
        tail = " · ".join(bits)
        if role == "Heal":
            tail += " · heals cannot miss: Accuracy Rating is wasted on a healer build."
        elif role == "Tank":
            tail += " · 0 Accuracy = 111% in tank stance; long cooldowns not modelled."
        else:
            tail += " · 110% accuracy target; class + companion buffs applied."
        return tail.rstrip(".") + "."
    except Exception:
        return "No description available."
