"""Suggest discipline-tree choices that favor AOE, from harvested 8.0.0c tree metadata.

Signals (all data-derived; missing data is reported, not guessed):
- the option grants an active ability whose blueprint is a primary AOE ability;
- meta_stats tags reference an AOE ability or carry an is_aoe/area tag;
- generic offensive stat rows (lower weight; useful for AOE throughput too).
"""
from functools import lru_cache
import re

from lab import spec_builds as SB

_OFFENSIVE_STATS = {
    "damage_done_modifier_percentage", "mastery", "power", "force_power", "tech_power",
    "critical_chance", "critical_modifier", "force_critical_chance", "tech_critical_chance",
    "melee_critical_chance", "ranged_critical_chance",
    "force_critical_modifier", "tech_critical_modifier", "melee_critical_modifier", "ranged_critical_modifier",
    "alacrity", "instant_reduction_percentage", "spell_casting_reduction_percentage",
    "spell_channeling_reduction_percentage",
    "force_damage", "tech_damage", "melee_damage", "ranged_damage",
    "force_accuracy", "tech_accuracy", "melee_accuracy", "ranged_accuracy",
}


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s or "").lower()).strip("_")


@lru_cache(maxsize=4096)
def _abil_is_aoe(cid):
    try:
        from lab import aoe_guide, rotation_logic as RL
        if RL.blueprint_any(cid) is None:
            return None
        m = aoe_guide._abil_meta(cid)
        return bool(m.get("is_aoe") and m.get("damaging"))
    except Exception:
        return None


@lru_cache(maxsize=4096)
def _tag_is_aoe(tag):
    t = str(tag or "").lower()
    if not t:
        return False
    if "is_aoe" in t or ".aoe" in t or "_aoe" in t or "area" in t:
        return True
    # Try the last path segment and trimmed prefixes (e.g. corrosive_grenade_initial_damage)
    seg = t.split(".")[-1]
    toks = seg.split("_")
    for n in range(len(toks), 1, -1):
        cid = "_".join(toks[:n])
        if _abil_is_aoe(cid) is True:
            return True
    return False


def _fmt_amount(v):
    try:
        v = float(v)
    except Exception:
        return str(v)
    if abs(v) <= 1.5:
        return f"{v * 100:+.2f}%"
    return f"{v:+.2f}"


def _ability_slug_from_entry(e):
    name = e.get("name") or ""
    fq = e.get("fqn") or ""
    cands = [_slug(name)]
    if fq:
        cands.append(_slug(fq.split(".")[-1]))
    return cands


def option_info(spec_key, opt):
    d = SB.load_spec(spec_key)
    entries = d.get("entries") or {}
    grants, mods, defensive, generic, missing = [], [], [], [], []
    for fq in opt.get("fqns") or []:
        e = entries.get(fq)
        if not e:
            missing.append(fq)
            continue
        if e.get("type") == "active":
            for cid in _ability_slug_from_entry(e):
                if _abil_is_aoe(cid) is True:
                    grants.append(e.get("name") or cid)
                    break
        for ms in e.get("meta_stats") or []:
            tags = ms.get("tags") or []
            for tag in tags:
                if _tag_is_aoe(tag):
                    amt = ms.get("amount")
                    try:
                        is_neg = float(amt) < 0
                    except Exception:
                        is_neg = False
                    # negative is_aoe modifiers are defensive (AOE damage reduction), not AOE damage
                    if is_neg and "is_aoe" in str(tag).lower():
                        defensive.append((tag, amt))
                    else:
                        mods.append((tag, amt))
        seen_generic = set()
        for st in e.get("stats") or []:
            if st.get("value") is None:
                continue
            stat = st.get("stat")
            if stat in _OFFENSIVE_STATS and stat not in seen_generic:
                try:
                    pos = float(st.get("value") or 0.0) > 0
                except Exception:
                    pos = False
                if pos:
                    seen_generic.add(stat)
                    generic.append((stat, st.get("value")))
    score = 0.0
    score += 100.0 * len(set(grants))
    for _tag, amt in mods:
        try:
            score += 20.0 + abs(float(amt or 0.0)) * 40.0
        except Exception:
            score += 20.0
    for _stat, _v in generic:
        score += 1.0
    return {"level": opt.get("column"), "name": opt.get("name"), "fqns": opt.get("fqns"),
            "grants": sorted(set(grants)), "mods": mods, "defensive": defensive,
            "generic": generic, "missing": missing,
            "score": score}


def suggestion_lines(spec_key, choices=None):
    try:
        spec_key = str(spec_key or "").strip().replace(" / ", "/")
        rows = SB.choice_rows(spec_key)
        picked = SB.resolve_choices(spec_key, choices or {})
    except Exception as exc:
        return [f"=== SUGGESTED TREE CHANGES FOR AOE MAXIMIZATION ===\n(tree data unavailable: {exc})"]
    lines = ["=== SUGGESTED TREE CHANGES FOR AOE MAXIMIZATION ===",
             "SOURCE: harvested 8.0.0c tree meta_stats/active entries (is_aoe tags, AOE ability",
             "references, granted AOE actives; generic offensive stats weighted separately).",
             "Tree data cannot prove a DPS gain by itself: apply a choice, then re-run the sim/manifold."]
    cur_desc = []
    for lvl in sorted(rows):
        p = picked.get(lvl) or {}
        cur_desc.append(f"L{lvl} {p.get('name', '?')} (col {p.get('column', '?')})")
    lines.append("Current choices: " + "; ".join(cur_desc))
    changed = []
    no_signal = []
    defensive_only = []
    any_signal = False
    for lvl in sorted(rows):
        opts = rows[lvl]
        infos = [(o, option_info(spec_key, o)) for o in opts]
        p = picked.get(lvl) or {}
        cur_col = p.get("column")
        cur_info = next((inf for o, inf in infos if o.get("column") == cur_col), None)
        has_dmg_signal = any(inf["grants"] or inf["mods"] for _o, inf in infos)
        has_def_signal = any(inf["defensive"] for _o, inf in infos)
        if not has_dmg_signal and not has_def_signal:
            no_signal.append(f"L{lvl}")
        elif not has_dmg_signal and has_def_signal:
            defensive_only.append(f"L{lvl}")
        for o, inf in infos:
            if inf["defensive"]:
                tags = "; ".join(f"{t} {_fmt_amount(a)} (AOE damage reduction, defensive)" for t, a in inf["defensive"][:2])
                lines.append(f"  L{lvl} col{o.get('column')} {o.get('name')} [current | {tags}]" if o.get("column") == cur_col
                             else f"  L{lvl} col{o.get('column')} {o.get('name')} [{tags}]")
        best_opt, best_inf = max(infos, key=lambda t: (t[1]["score"], -int(t[0].get("column") or 0)))
        if not (best_inf["grants"] or best_inf["mods"]):
            continue
        any_signal = True
        for o, inf in infos:
            if not (inf["grants"] or inf["mods"]):
                continue
            tags = []
            if o.get("column") == cur_col:
                tags.append("current")
            if inf["grants"]:
                tags.append("grants AOE: " + ", ".join(inf["grants"]))
            for tag, amt in inf["mods"][:4]:
                tags.append(f"AOE modifier: {tag} {_fmt_amount(amt)}")
            if inf["missing"] and not (inf["grants"] or inf["mods"]):
                tags.append("data missing")
            lines.append(f"  L{lvl} col{o.get('column')} {o.get('name')}" +
                         (f" [{' | '.join(tags)}]" if tags else ""))
        if best_opt.get("column") != cur_col and best_inf["score"] > (cur_info["score"] if cur_info else 0) + 1.0:
            why = []
            if best_inf["grants"]:
                why.append("grants AOE " + ", ".join(best_inf["grants"]))
            for tag, amt in best_inf["mods"][:3]:
                why.append(f"{tag} {_fmt_amount(amt)}")
            changed.append(f"  L{lvl}: switch {cur_info['name'] if cur_info else p.get('name', '?')} (col{cur_col}) "
                           f"-> {best_opt.get('name')} (col{best_opt.get('column')})  [" + "; ".join(why) + "]")
    if changed:
        lines.append("RECOMMENDED AOE TREE CHANGES:")
        lines.extend(changed)
    elif any_signal:
        lines.append("RECOMMENDED AOE TREE CHANGES: none - current choices already take the strongest")
        lines.append("AOE-signal option at every level with AOE-specific tree data.")
    else:
        lines.append("RECOMMENDED AOE TREE CHANGES: no AOE-specific tree signals found for this discipline.")
    if defensive_only:
        lines.append("Levels with AOE-defensive (damage reduction) options only, not AOE damage: " + ", ".join(defensive_only))
    if no_signal:
        lines.append("Levels with no AOE-specific meta/active signal (generic choices only): " + ", ".join(no_signal))
    generic_lines = []
    for lvl in sorted(rows):
        for o in rows[lvl]:
            inf = option_info(spec_key, o)
            if inf["generic"] and not (inf["grants"] or inf["mods"]):
                cur = (picked.get(lvl) or {}).get("column")
                tag = " [current]" if o.get("column") == cur else ""
                generic_lines.append(f"  L{lvl} col{o.get('column')} {o.get('name')}{tag}: " +
                                     ", ".join(f"{s} {_fmt_amount(v)}" for s, v in inf["generic"][:5]))
    if generic_lines:
        lines.append("Generic offensive tree options (not AOE-specific; may improve AOE throughput):")
        lines.extend(generic_lines[:16])
    return lines
