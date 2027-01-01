"""Rotation guide: priority algorithm, timing/combination rules and sample-parse use counts.

Data sources (all local, no invented numbers):
- SwtorSim rotation JSON (the same file the DPS/Heal Sim runs) via rotation_logic.
- Parsed ability blueprints for names/cooldowns/activation (rotation_logic.blueprint_any).
- Top 10M dummy Parsely parse views under docs/parses/dummy_top_*.html through
  parse_evidence.extract_parse (spec-level use counts, no player names).
"""
from functools import lru_cache
from pathlib import Path
import glob
import json
import os
import re

from lab import codex, parse_evidence as PE, rotation_logic as RL, spec_builds, builds as lab_builds, formulas, ir_builds

ROOT = Path(__file__).resolve().parent.parent
PARSES = ROOT / "docs" / "parses"
ENGINE = Path(RL.ENGINE)

_COMPARE = {"lt": "<", "lte": "≤", "gt": ">", "gte": "≥", "eq": "="}
_CMP_WORD = {"lt": "less than", "lte": "at most", "gt": "more than", "gte": "at least", "eq": "equal to"}


def _norm_spec(s):
    return re.sub(r"\s*/\s*", "/", str(s or "").strip())


def _clean_name(aid):
    return str(aid or "").replace("_", " ").strip()


@lru_cache(maxsize=None)
def _abil(aid):
    bp = (RL.blueprint_any(aid) or {}) if aid else {}
    act = bp.get("activation") or {}
    return {
        "id": aid,
        "name": (bp.get("name") or _clean_name(aid).title()).strip(),
        "cooldown": float(bp.get("cooldown") or 0.0),
        "activation": act.get("type") or "",
        "cast": float(act.get("duration") or 0.0),
        "cost": bp.get("energy_cost"),
        "gcd": bool(bp.get("triggers_gcd", True)),
    }


def _aname(aid):
    return _abil(aid)["name"]


def _acd(aid):
    return _abil(aid)["cooldown"]


def _fmt_cd(cd):
    if not cd:
        return "no CD"
    return f"{cd:g}s CD"


def _cmp_text(obj, label):
    """Format a comparison dict like {'name': X, 'value': N, 'comparison': 'lt'}."""
    if not isinstance(obj, dict):
        return f"{label} {obj}"
    name = obj.get("name") or label
    nm = _aname(name) if isinstance(name, str) and " " not in name and "_" in name else name
    val = obj.get("value")
    cmp = str(obj.get("comparison") or "")
    op = _COMPARE.get(cmp, cmp or "")
    if val is None:
        return f"{nm}"
    try:
        vt = f"{float(val):g}"
    except (TypeError, ValueError):
        vt = str(val)
    return f"{nm} {op} {vt}s"


def rule_text(key, val):
    """Human-readable condition for one rotation rule."""
    if key == "caster_has_buff":
        return f"only while you have {val}"
    if key == "caster_does_not_have_buff":
        return f"only while you do not have {val}"
    if key == "caster_buff_stacks":
        if isinstance(val, (list, tuple)) and len(val) >= 2:
            name = val[0]
            n = val[1]
            cmp = _COMPARE.get(str(val[2]) if len(val) > 2 else "gte", "≥")
            return f"only with {cmp} {n} stacks of {name}"
        return f"only with buff stacks {val}"
    if key == "caster_buff_remaining":
        if isinstance(val, dict):
            name = val.get("name", "buff")
            op = _COMPARE.get(str(val.get("comparison") or ""), "")
            return f"while {name} has {op} {val.get('value', '?')} s remaining"
        return f"buff remaining {val}"
    if key == "target_doesnt_have_debuff":
        return f"only while the target lacks {val}"
    if key == "target_has_debuff":
        return f"only while the target has {val}"
    if key == "ability_cooldown":
        if isinstance(val, dict):
            name = val.get("name") or "ability"
            nm = _aname(name) if "_" in str(name) and " " not in str(name) else name
            op = _COMPARE.get(str(val.get("comparison") or ""), "")
            return f"only while {nm} has {op} {val.get('value', '?')}s left on cooldown"
        return f"only while {_cmp_text(val, 'ability')} on cooldown"
    if key == "ability_charges":
        if isinstance(val, dict):
            op = _COMPARE.get(str(val.get("comparison") or "gte"), "≥")
            return f"only while {val.get('name', 'ability')} has {op} {val.get('value', 1)} charges"
        return f"ability charges {val}"
    if key == "caster_energy":
        if isinstance(val, dict):
            op = _COMPARE.get(str(val.get("comparison") or "gte"), "≥")
            return f"only while resource is {op} {val.get('value', '?')}"
        return f"resource {val}"
    if key == "caster_energy_above":
        return f"only while resource is above {val}"
    if key == "caster_energy_below":
        return f"only while resource is below {val}"
    if key == "proc_cooldown":
        if isinstance(val, dict):
            op = _COMPARE.get(str(val.get("comparison") or "lt"), "=")
            return f"while {val.get('name', 'proc')} lockout is {op} {val.get('value', '?')} s"
        return f"proc cooldown {val}"
    if key == "proc_cooldown_above":
        if isinstance(val, dict):
            return f"while {val.get('name', 'proc')} lockout is above {val.get('value', '?')} s"
        return f"proc cooldown above {val}"
    if key == "target_hp_above_pct":
        try:
            return f"only while target HP is above {float(val) * 100:g}%"
        except Exception:
            return f"target HP above {val}"
    if key == "target_hp_pct":
        if isinstance(val, dict):
            try:
                p = float(val.get("pct", val.get("value", 0))) * 100
            except Exception:
                p = val.get("pct", val.get("value", "?"))
            op = _COMPARE.get(str(val.get("comparison") or "lte"), "≤")
            return f"only while target HP is {op} {p:g}%"
        return f"target HP {val}"
    return f"{key}: {val}"


def rule_explanation(key, val, ability=None):
    """Why a rule/timing restriction matters (generic explanation from the rule semantics)."""
    if key == "ability_cooldown" and isinstance(val, dict):
        target = val.get("name", "the ability")
        tn = _aname(target) if "_" in str(target) and " " not in str(target) else target
        cmp = str(val.get("comparison") or "")
        v = val.get("value")
        if cmp == "lt":
            return (f"Use {ability} before {tn} comes off cooldown (< {v:g}s remaining): it fits into the "
                    f"tail of {tn}'s cooldown, so it does not push {tn} later and lines up with the next {tn} window.")
        if cmp == "gt":
            return (f"Use {ability} early in {tn}'s cooldown (> {v:g}s remaining) — after {tn} was just used; "
                    f"this is a post-{tn} window, not a replacement for using {tn} on cooldown.")
        return f"Cooldown alignment with {tn}: use {ability} when the condition holds to avoid delaying {tn}."
    if key == "caster_has_buff":
        return f"Wait for {val} before using {ability}: without the buff the cast/attack loses its bonus; don't spend {val} on a lower-value filler."
    if key == "caster_does_not_have_buff":
        return f"Avoid using {ability} while {val} is already up; reapplying overwrites/extends poorly and wastes a GCD."
    if key == "caster_buff_stacks":
        name = val[0] if isinstance(val, (list, tuple)) and val else "the buff"
        n = val[1] if isinstance(val, (list, tuple)) and len(val) > 1 else "enough"
        return f"Pool {name} to {n} stacks before {ability} so the payoff hits at its threshold; using it below the threshold gives less value."
    if key == "caster_buff_remaining":
        name = val.get("name", "the buff") if isinstance(val, dict) else "the buff"
        return f"Use {name} before it expires: spending {ability} while the buff is about to fall off avoids losing the remaining window."
    if key == "target_doesnt_have_debuff":
        return f"Refresh {val} only after it falls off the target; refreshing early overwrites remaining damage/time and wastes the cast."
    if key == "target_has_debuff":
        return f"Apply/set up {val} first, then use {ability}: this is the follow-up combo that only pays off while the target has that debuff."
    if key == "ability_charges":
        name = val.get("name", "the ability") if isinstance(val, dict) else "the ability"
        return f"Use {name} before its charges cap: a charge-based cooldown refills continuously, so sitting at max charges throws away recharge time."
    if key in ("caster_energy", "caster_energy_above", "caster_energy_below"):
        return f"Resource gate: use {ability} only when the resource condition allows the following cast; otherwise fall through to a cheaper step rather than starving the next CD."
    if key in ("proc_cooldown", "proc_cooldown_above"):
        name = val.get("name", "the proc") if isinstance(val, dict) else "the proc"
        return f"Proc timing: {name} is the gating proc/ICD for {ability}; use it in the window where the proc is available instead of clipping its lockout."
    if key in ("target_hp_above_pct", "target_hp_pct"):
        return f"Health-gated step: use {ability} only in the stated target-HP window so execute/phase conditions are met."
    return f"Rule from the rotation: {rule_text(key, val)}."


def rules_lines(rules):
    out = []
    if not isinstance(rules, dict):
        return out
    for k, v in rules.items():
        out.append((k, v, rule_text(k, v), rule_explanation(k, v, None)))
    return out


def _rules_for(rules, ability):
    out = []
    if not isinstance(rules, dict):
        return out
    for k, v in rules.items():
        out.append((k, v, rule_text(k, v), rule_explanation(k, v, ability)))
    return out


def _fmt_rules(rules):
    if not isinstance(rules, dict) or not rules:
        return "no extra buff/debuff rule (cooldown/resource gates only)"
    return "; ".join(rule_text(k, v) for k, v in rules.items())


def _step_label(step):
    aid = step.get("ability_id") or step.get("ability") or ""
    if not aid:
        return step.get("name") or step.get("type") or "step"
    a = _abil(aid)
    bits = [a["name"]]
    if a["cooldown"]:
        bits.append(_fmt_cd(a["cooldown"]))
    if a["activation"]:
        bits.append(f"{a['activation']} {a['cast']:g}s" if a["cast"] else a["activation"])
    return " ".join(bits)


@lru_cache(maxsize=1)
def sample_parses():
    """Normalized spec -> anonymized top-dummy parse summary (no player names)."""
    out = {}
    for fn in sorted(glob.glob(str(PARSES / "dummy_top_*.html"))):
        try:
            parse = PE.extract_parse(Path(fn).read_text(encoding="utf-8"))
        except Exception:
            continue
        key = _norm_spec(parse.get("spec"))
        if not key:
            continue
        out[key] = {
            "source": Path(fn).name,
            "gear": parse.get("gear"),
            "duration_s": parse.get("duration_s") or 0.0,
            "apm": parse.get("apm"),
            "abilities": parse.get("abilities") or [],
            "usages": parse.get("usages") or [],
            "timeline": parse.get("timeline") or [],
        }
    return out


def _parse_for(spec_norm):
    return sample_parses().get(spec_norm)


def _norm_key(name):
    return PE._norm(name)


def _tokens(name):
    return set(PE._norm(name).split())


def match_parse_ability(parse_name, rot_ids):
    pt = _tokens(parse_name)
    if not pt:
        return None
    for rid in rot_ids:
        rt = _tokens(_aname(rid))
        if rt and (pt <= rt or rt <= pt):
            return rid
    return None


def _all_rot_ids(doc):
    ids = []
    def add(aid):
        if aid and aid not in ids:
            ids.append(aid)
    def walks(steps):
        for s in steps or []:
            if not isinstance(s, dict):
                continue
            add(s.get("ability_id"))
            add(s.get("ability"))
            for o in s.get("pool") or []:
                if isinstance(o, dict):
                    add(o.get("ability_id"))
            walks(s.get("steps"))
    if isinstance(doc, list):
        walks(doc)
    elif isinstance(doc, dict):
        for k in ("pre_combat", "weave", "sequence", "steps"):
            walks(doc.get(k) if isinstance(doc.get(k), list) else [])
    return ids


def rotation_path_for(spec_key, rotation_rel=None):
    cur = _norm_spec(spec_key)
    spec = next((s for s in codex.list_specs() if _norm_spec(s["key"]) == cur), None)
    if rotation_rel:
        rel = str(rotation_rel)
        p = Path(rel)
        if not p.is_absolute():
            for base in (ROOT, ENGINE):
                cand = base / rel
                if cand.exists():
                    return cand, spec
        elif p.exists():
            return p, spec
    if not spec:
        return None, None
    try:
        preset = codex.ensure_preset(spec)
        rel = preset.get("rotation_path")
        if rel:
            p = Path(rel)
            if not p.is_absolute():
                p = ENGINE / rel
            if p.exists():
                return p, spec
            p2 = ROOT / rel
            if p2.exists():
                return p2, spec
    except Exception:
        pass
    # Fallback: rotation library files for the spec folder (e.g. powertech shieldtech)
    try:
        cls_folder = str(spec.get("class") or "").lower().replace(" ", "")
        stem = Path(str(spec.get("path") or "")).stem
        for folder in (stem, stem.replace("_", ""), spec.get("spec", "").lower().replace(" ", "_")):
            files = codex.rotation_files_for(spec.get("path", ""), cls_folder, folder)
            if files:
                p = ENGINE / files[0][1]
                if p.exists():
                    return p, spec
    except Exception:
        pass
    return None, spec


_CLASS_RESOURCE = {
    "Sorcerer": "Force", "Sage": "Force", "Assassin": "Force", "Shadow": "Force",
    "Juggernaut": "Rage", "Marauder": "Rage", "Guardian": "Focus", "Sentinel": "Focus",
    "Powertech": "Heat", "Mercenary": "Heat", "Vanguard": "Energy Cells", "Commando": "Energy Cells",
    "Operative": "Energy", "Scoundrel": "Energy", "Sniper": "Energy", "Gunslinger": "Energy",
}


def _iter_step_rules(steps, context, out):
    """Collect (context, ability_id, rules) from loop/priority/weave step dicts."""
    for idx, st in enumerate(steps or [], 1):
        if not isinstance(st, dict):
            continue
        if st.get("type") == "priority_block":
            title = st.get("name") or "Priority Window"
            for j, o in enumerate(st.get("pool") or [], 1):
                if isinstance(o, dict):
                    out.append((f"{title} #{j}", o.get("ability_id") or o.get("ability"), o.get("rules") or {}))
        else:
            out.append((f"{context} #{idx}", st.get("ability_id") or st.get("ability"), st.get("rules") or {}))


@lru_cache(maxsize=None)
def alacrity_scaled_gates(spec_key):
    """Discipline passives/abilities with trigger interval_61 ICDs (engine scales these by total alacrity)."""
    cur = _norm_spec(spec_key)
    try:
        data = spec_builds.load_spec(cur)
    except Exception:
        return []
    out = []
    for fqn, ent in (data.get("entries") or {}).items():
        rel = ent.get("path")
        if not rel:
            continue
        bp_path = ENGINE / "data" / "extractor" / "live" / rel
        if not bp_path.exists():
            continue
        try:
            with open(bp_path, encoding="utf-8") as fh:
                bp = json.load(fh)
        except Exception:
            continue
        icds = []
        triggers = []
        def walk(o):
            if isinstance(o, dict):
                iv = o.get("intervals")
                if isinstance(iv, dict) and iv.get("interval_61") is not None:
                    try:
                        v = float(iv.get("interval_61") or 0.0)
                    except Exception:
                        v = 0.0
                    if v > 0:
                        icds.append(v)
                        trg = o.get("trigger")
                        if trg:
                            triggers.append(trg)
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)
        walk(bp.get("effects") or [])
        if not icds:
            continue
        raw = json.dumps(bp).lower()
        resource_linked = any(k in raw for k in ("ta_granter", "energy_recovery", "restore_action_points",
                                                 "restore_energy", "heat_reduction", "vent_heat"))
        out.append({
            "name": ent.get("name") or bp.get("name") or fqn.split(".")[-1],
            "type": ent.get("type") or bp.get("type") or "",
            "fqn": fqn,
            "icds": sorted(set(icds)),
            "triggers": sorted(set(triggers)),
            "resource_linked": resource_linked,
        })
    return out


def alacrity_resource_report(spec_key, build, top, loop_steps, weave):
    """Alacrity sensitivity and resource-management notes derived from the rotation + current build."""
    lines = ["=== ALACRITY & RESOURCE MANAGEMENT NOTES ==="]
    cur = _norm_spec(spec_key)
    cls = cur.split("/")[0] if "/" in cur else cur
    resource_name = _CLASS_RESOURCE.get(cls, "class resource")

    # Build-derived GCD / next breakpoint
    if build:
        try:
            b = lab_builds.normalize_build(build)
            sh = formulas.sheet_from_build(b)
            ar = float(b.get("Alacrity Rating", 0) or 0)
            ap = float(sh.get("alacrity", 0.0) or 0.0)
            gcd = float(sh.get("gcd", 1.5) or 1.5)
            gpm = 60.0 / gcd if gcd else 0.0
            lines.append(f"Current build: Alacrity Rating {ar:,.0f} -> {ap*100:.2f}% alacrity -> GCD {gcd:.1f}s "
                         f"({gpm:.1f} GCDs/min).")
            nxt = {1.5: 1.4, 1.4: 1.3, 1.3: 1.2}.get(round(gcd, 1))
            if nxt:
                try:
                    need = ir_builds.alacrity_target(nxt)
                except Exception:
                    need = None
                if need is not None:
                    ng = 60.0 / nxt
                    extra = f" (+{(ng/gpm - 1)*100:.1f}% more GCD decisions/min)" if gpm else ""
                    lines.append(f"Next GCD breakpoint: {nxt:.1f}s at {need:,} Alacrity Rating "
                                 f"({max(0.0, need - ar):,.0f} more rating from this build){extra}.")
            else:
                lines.append("Already at the 1.2s GCD floor (further alacrity only speeds casts/channels; GCD cannot drop below 1.2s).")
        except Exception as exc:
            lines.append(f"Current build GCD could not be computed ({exc}); GCD breakpoints without Zeal: "
                         "1.4s=2,182, 1.3s=5,770, 1.2s=14,376 Alacrity Rating.")
    else:
        lines.append("GCD breakpoints (no Guild Zeal): 1.4s = 2,182; 1.3s = 5,770; 1.2s = 14,376 Alacrity Rating. "
                     "GCD rounds to 0.1s quanta, so only crossing a breakpoint adds GCD slots.")

    # Does alacrity change the rotation?
    rule_items = []
    if isinstance(weave, list):
        _iter_step_rules(weave, "weave", rule_items)
    _iter_step_rules(loop_steps, "loop", rule_items)
    alac_rules = [k for _c, _a, rules in rule_items for k in rules if "alac" in str(k).lower() or "haste" in str(k).lower()]
    abs_rules = [k for _c, _a, rules in rule_items
                 for k in rules if k in ("ability_cooldown", "proc_cooldown", "proc_cooldown_above",
                                         "caster_buff_remaining", "lead_time", "target_hp_above_pct", "target_hp_pct")]
    lines.append("")
    if alac_rules:
        lines.append(f"Alacrity-gated rules in rotation: {len(alac_rules)} found (listed in the trigger model). "
                     "These are the rules whose outcome can change directly with GCD/alacrity.")
    else:
        lines.append("Does alacrity change the rotation order? The rotation JSON has no alacrity/GCD predicate, so "
                     "the opener and priority list are authored in the same order across GCD tiers. Alacrity changes "
                     "cadence/throughput and proc/cooldown timing: the engine re-scans the same list more often per "
                     "minute, scales cooldowns by current Alacrity CDR (rounded up to 0.1s), and scales trigger ICDs "
                     "(below) — so which conditional entries are ready when does change with alacrity.")
    if abs_rules:
        from collections import Counter
        cnt = Counter(abs_rules)
        txt = ", ".join(f"{k} x{n}" for k, n in cnt.most_common())
        lines.append(f"Absolute-timing rule thresholds in the loop: {sum(cnt.values())} ({txt}). These values are "
                     "seconds; with higher alacrity both GCD and cooldowns shorten, so the same threshold arrives more "
                     "often per fight. Do not hard-code a fixed button count for a proc/CD window — follow the priority "
                     "scan each decision.")

    # Alacrity-scaled discipline trigger ICDs (engine scales interval_61 by total alacrity)
    rot_names = {_aname(rid).lower() for rid in _all_rot_ids(top)}
    try:
        gated = alacrity_scaled_gates(cur)
    except Exception:
        gated = []
    rel_gates = []
    for g in gated:
        mx = max(g["icds"] or [0])
        if mx < 1.0 and not g.get("resource_linked"):
            continue
        is_rot = str(g["name"]).lower() in rot_names
        if is_rot or g["resource_linked"] or (g.get("type") == "passive" and mx >= 3.0):
            rel_gates.append(g)
    rel_gates.sort(key=lambda g: (-max(g["icds"] or [0]), str(g["name"]).lower()))
    lines.append("")
    if rel_gates:
        lines.append("Alacrity-scaled proc/ICD gates in discipline data (trigger interval_61; the engine shrinks this "
                     "by total alacrity, so proc/ICD windows come up faster at higher alacrity):")
        for g in rel_gates[:12]:
            ics = ", ".join(f"{v:g}s" for v in g["icds"])
            tags = []
            if g["resource_linked"]:
                tags.append("resource/TA-linked")
            if str(g["name"]).lower() in rot_names:
                tags.append("used by rotation")
            extra = f" [{'; '.join(tags)}]" if tags else ""
            lines.append(f"  - {g['name']} ({g.get('type') or 'ability'}) — {ics} alacrity-scaled ICD{extra}")
        lines.append("  These are real alacrity gates even when the rotation JSON has no alacrity predicate: the "
                     "ICD/proc rate changes with alacrity, so proc uptime, resource/TA generation and how often "
                     "conditional entries become legal all shift with your Alacrity Rating.")
        gnames = {str(g["name"]).lower() for g in rel_gates}
        if any(n in gnames for n in ("fatality", "corrosive return", "quickening")):
            lines.append("  Lethality/Ruffian alacrity gate: Fatality (plus Quickening/Corrosive Return where present) "
                         "carries a 10s alacrity-scaled ICD and is TA/resource-linked. The shipped Lethality rotation "
                         "is a fixed sequence with no conditional branches, so alacrity does not change its order — "
                         "but the Shiv → Corrosive Assault TA-refund/Energy loop is timed against those shortened ICDs, "
                         "which is why Lethality has an alacrity gate despite an empty rules block.")
    else:
        lines.append("No alacrity-scaled trigger ICDs (interval_61) were found in this discipline's harvested data.")

    # Resources: gates, costs, resource-linked abilities
    gates = []
    for ctx, aid, rules in rule_items:
        for k, v in rules.items():
            if "energy" in str(k).lower():
                gates.append(f"  - [{ctx}] {_aname(aid) if aid else 'step'} — {rule_text(k, v)}")
    lines.append("")
    if gates:
        lines.append(f"Resource gates in the steady-state loop ({len(gates)}):")
        lines.extend(gates)
        lines.append(f"  At higher alacrity these thresholds are crossed more often: when {resource_name} is low, the "
                     "gated spenders are skipped and the rotation falls through to cheaper/filler entries, which changes "
                     "the observed cast mix without changing the priority order. Keep resource generators/recovery aligned.")
    else:
        lines.append(f"No explicit {resource_name} threshold rules exist in this rotation's loop. Resource pressure is "
                     "implicit through ability costs + the engine's resource bar; a faster GCD spends resource faster per "
                     "minute even though the rotation code has no 'if low resource' branch.")

    # Fallback filler and costs
    fillers = []
    for st in loop_steps or []:
        if not isinstance(st, dict):
            continue
        if st.get("type") == "priority_block":
            pool = [o for o in (st.get("pool") or []) if isinstance(o, dict)]
            if pool:
                fillers.append((st.get("name") or "Priority Window", pool[-1].get("ability_id") or pool[-1].get("ability")))
        elif st.get("ability_id") or st.get("ability"):
            fillers.append(("loop step", st.get("ability_id") or st.get("ability")))
    if fillers:
        seen_f = set()
        for ctx, aid in fillers:
            if not aid or aid in seen_f:
                continue
            seen_f.add(aid)
            a = _abil(aid)
            cost = a.get("cost")
            if isinstance(cost, (int, float)) and cost > 0:
                txt = f"{cost:g} {resource_name} per cast"
            else:
                txt = "no positive resource cost in blueprint (neutral/generator or engine-managed)"
            lines.append(f"Fallback filler: {a['name']} ({ctx}) — {txt}.")
    # top positive costs among rotation abilities
    rid_all = _all_rot_ids(top)
    costs = []
    for rid in rid_all:
        a = _abil(rid)
        c = a.get("cost")
        if isinstance(c, (int, float)) and c > 0:
            costs.append((c, a["name"]))
    if costs:
        costs.sort(key=lambda x: (-x[0], x[1]))
        top_costs = ", ".join(f"{nm} {c:g}" for c, nm in costs[:8])
        lines.append(f"Highest {resource_name} costs in the rotation: {top_costs}.")
    # resource-linked abilities
    rl = []
    for rid in rid_all:
        try:
            if RL.is_resource_cd(rid):
                rl.append(_aname(rid))
        except Exception:
            pass
    if rl:
        lines.append("Resource-linked abilities in the rotation (blueprint restore/regen/energy actions; may be conditional): "
                     + ", ".join(rl[:10]) + ("..." if len(rl) > 10 else ""))
    lines.append("Rule of thumb: more alacrity = more GCD decisions/min, faster cooldowns (engine scales cooldown by "
                 "current Alacrity CDR, ceil 0.1s) and higher resource spend/min; proc/buff rule thresholds are still "
                 "expressed in seconds. If resource slips, the same priority list shifts toward cheaper fillers — so "
                 "alacrity upgrades should be checked for resource stability, not just GCD tier.")
    return lines


def rotation_guide_text(spec_key, rotation_rel=None, choices=None, build=None):
    cur = _norm_spec(spec_key)
    lines = ["ROTATION GUIDE", "", f"Discipline: {cur or '(none selected)'}"]
    rp, spec = rotation_path_for(cur, rotation_rel)
    if not rp or not rp.exists():
        lines.append("No rotation file found for this discipline.")
        return "\n".join(lines)
    try:
        doc = RL.load_rotation(str(rp))
    except Exception as exc:
        lines.append(f"Could not load rotation {rp.name}: {exc}")
        return "\n".join(lines)
    lines.append(f"Rotation file: {rp.name}")
    if choices:
        try:
            rows = spec_builds.choice_rows(cur) if cur else {}
            names = []
            for lv in sorted(choices, key=lambda x: int(x)):
                col = choices[lv]
                by_col = {int(o["column"]): o for o in rows.get(int(lv), [])} if rows else {}
                try:
                    opt = by_col.get(int(col))
                except (TypeError, ValueError):
                    opt = None
                names.append(f"L{lv}: {opt.get('name') if opt else col}")
            lines.append("Build tree choices: " + "; ".join(names))
        except Exception:
            pass
    lines.append("")
    lines.append("NOTE: the ordered sequence and conditional rules below come from the rotation JSON that the "
                 "simulator executes. Where a real sample parse exists, the parse section first lists actual ability "
                 "Uses from the parse's Usage table, then the observed action order from its timeline, and the "
                 "cross-check compares both against this rotation. The timeline records what happened in one fight; "
                 "the rotation JSON supplies the conditional 'why' (buff/debuff/cooldown/resource gates).")

    # ---- Sample parse counts
    parse = _parse_for(cur)
    timeline = []
    opener_window = []
    mid_win = []
    pair_list = []
    lines.append("")
    lines.append("=== ABILITY USE COUNTS FROM SAMPLE PARSE (ordered by uses) ===")
    if parse:
        dur = float(parse.get("duration_s") or 0.0)
        apm = parse.get("apm")
        hdr = [f"Sample: top Parsely 10M dummy parse (anonymized spec-level data, {parse['source']})"]
        bits = []
        if parse.get("gear"):
            bits.append(f"gear rating {parse['gear']}")
        if dur:
            bits.append(f"duration {dur:.3f}s")
        if apm:
            bits.append(f"APM {apm:g}")
        hdr.append(" | ".join(bits))
        lines.extend(hdr)
        ab = parse["abilities"]
        usages = parse.get("usages") or []
        pseudo = {"shattered armor", "10,000,000 health"}
        clean_usages = [u for u in usages if str(u.get("name") or "").strip().lower() not in pseudo]
        rot_ids = _all_rot_ids(doc)
        if clean_usages:
            lines.append(f"Real use counts from the parser's Usage table ({len(clean_usages)} abilities, sorted by number "
                         "of uses; the table is direct activations, not DoT/HoT tick hits).")
            lines.append("")
            lines.append(f"{'Ability':<34}{'Uses':>6}{'Uses/min':>10}{'Avg gap':>9}{'First':>10}  Rotation ability")
            lines.append("-" * 86)
            for u in sorted(clean_usages, key=lambda x: (-(x.get("uses") or 0), str(x.get("name") or "").lower()))[:24]:
                uses = int(u.get("uses") or 0)
                per_min = (uses / dur * 60.0) if dur else 0.0
                gap = u.get("avg_gap")
                gap_txt = f"{gap:.1f}s" if isinstance(gap, (int, float)) and gap > 0 else "-"
                first = u.get("first")
                first_txt = f"{first:+.2f}s" if isinstance(first, (int, float)) and first < 0 else (
                    f"{first:.2f}s" if isinstance(first, (int, float)) else "-")
                match = match_parse_ability(u.get("name") or "", rot_ids)
                mt = _aname(match) if match else "—"
                lines.append(f"{str(u.get('name') or '')[:33]:<34}{uses:>6,}{per_min:>10.2f}{gap_txt:>9}{first_txt:>10}  {mt}")
            lines.append("")
            lines.append("How to read the count: this is the observed use specimen for the rotation. High-use rows are the "
                         "filler/priority backbone (e.g. Lightning Bolt 49 uses); low-use rows are cooldown/window tools. "
                         "Avg gap is the parse's mean interval between uses; compare it with the cooldown below to see "
                         "whether an ability is pressed on cooldown or held for a condition.")
        else:
            # fallback for parse pages without a Usage table
            total_hits = sum(int(a.get("hits") or 0) for a in ab)
            lines.append(f"Parse has no Usage table; Damage Done hits: {total_hits:,} across {len(ab)} abilities "
                         "(direct-hit ≈ uses; DoT/HoT ticks count each tick).")
            lines.append("")
            lines.append(f"{'Ability':<34}{'Hits':>8}{'Hits/min':>10}{'Share %':>9}  Rotation ability")
            lines.append("-" * 84)
            for a in sorted(ab, key=lambda x: (-(x.get("hits") or 0), -(x.get("share_pct") or 0)))[:18]:
                hits = int(a.get("hits") or 0)
                per_min = (hits / dur * 60.0) if dur else 0.0
                sh = a.get("share_pct")
                sh_txt = f"{sh:.2f}" if isinstance(sh, (int, float)) else "-"
                match = match_parse_ability(a.get("name") or "", rot_ids)
                mt = _aname(match) if match else "—"
                lines.append(f"{str(a.get('name') or '')[:33]:<34}{hits:>8,}{per_min:>10.2f}{sh_txt:>9}  {mt}")

        # ---- Timeline-derived opener/steady-state samples (rendered in their sections below)
        timeline = [e for e in (parse.get("timeline") or [])
                    if str(e.get("action") or "").strip().lower() not in pseudo]
        opener_window = timeline[:20]
        if len(timeline) > 24 and dur:
            mid_t = dur * 0.5
            mid_i = next((i for i, e in enumerate(timeline)
                          if isinstance(e.get("t"), (int, float)) and e.get("t") >= mid_t), None)
            if mid_i is not None and mid_i + 20 <= len(timeline):
                mid_win = timeline[mid_i:mid_i + 20]
        tl_ids = []
        for e in timeline:
            rid = match_parse_ability(e.get("action") or "", rot_ids)
            if rid:
                tl_ids.append(_aname(rid))
        if len(tl_ids) >= 2:
            from collections import Counter
            pairs = Counter((a, b) for a, b in zip(tl_ids, tl_ids[1:]) if a != b)
            pair_list = pairs.most_common(8)
        lines.append("")
        lines.append("Observed opener and steady-state loop samples from the parse timeline are shown in the "
                     "OPENER GUIDE and STEADY STATE GUIDE sections below.")
        lines.append("")
        lines.append("PARSE CROSS-CHECK (observed sample vs this rotation)")
        top_names = [u.get("name") or "" for u in clean_usages[:5]] if clean_usages else [a.get("name") or "" for a in ab[:5]]
        matched_top = [n for n in top_names if match_parse_ability(n, rot_ids)]
        unmatched_top = [n for n in top_names if n not in matched_top]
        top_basis = "use count" if clean_usages else "damage"
        lines.append(f"  Top-5 abilities by {top_basis} present in rotation: {len(matched_top)}/{len(top_names)}"
                     + (f" (unmatched: {', '.join(unmatched_top)})" if unmatched_top else ""))
        observed_ids = set()
        obs_source = clean_usages if clean_usages else ab
        for a in obs_source:
            rid = match_parse_ability(a.get("name") or "", rot_ids)
            if rid:
                observed_ids.add(rid)
        damaging = []
        nondamage = []
        for rid in rot_ids:
            bp = RL.blueprint_any(rid) or {}
            try:
                dmg = bool(RL._has_damage(bp.get("effects"))) if bp else False
            except Exception:
                dmg = False
            (damaging if dmg else nondamage).append(rid)
        seen_dmg = [r for r in damaging if r in observed_ids]
        lines.append(f"  Damaging rotation abilities observed in parse: {len(seen_dmg)}/{len(damaging)}"
                     + (f" (not observed: {', '.join(_aname(r) for r in damaging if r not in observed_ids)})"
                        if len(seen_dmg) < len(damaging) else ""))
        if nondamage:
            obs_nd = [r for r in nondamage if r in observed_ids]
            txt_nd = ", ".join(_aname(r) for r in nondamage[:8]) + ("..." if len(nondamage) > 8 else "")
            extra = ""
            if obs_nd:
                extra = " (observed in parse: " + ", ".join(_aname(r) for r in obs_nd[:6]) + ")"
            lines.append("  Blueprint has no direct-damage action (cooldown/buff/utility or tick/DoT effect): " + txt_nd + extra)
        # usage cadence checks: exact ability-name matches from the Usage table
        exact = {}
        for u in clean_usages:
            exact.setdefault(_norm_key(u.get("name") or ""), u)
        cad_lines = []
        for rid in damaging:
            a = _abil(rid)
            cd = a["cooldown"]
            nm = a["name"]
            pu = exact.get(_norm_key(nm))
            if cd >= 4.0 and pu and int(pu.get("uses") or 0) > 0:
                uses = int(pu.get("uses") or 0)
                ceil = dur / cd if dur else 0.0
                if ceil > 0:
                    ratio = uses / ceil
                    if ratio > 1.10:
                        verdict = f"{uses} uses vs ~{ceil:.1f} cooldown ceiling ({ratio*100:.0f}%) - at/above ceiling (resets/procs or pre-cast/extra uses)"
                    elif ratio >= 0.75:
                        verdict = f"{uses} uses ≈ ~{ceil:.1f} cooldown ceiling ({ratio*100:.0f}%) - used near cooldown"
                    else:
                        verdict = f"{uses} uses vs ~{ceil:.1f} cooldown ceiling ({ratio*100:.0f}%) - below ceiling (conditional/gated or cast-time limited)"
                    cad_lines.append(f"  Cadence check: {nm} ({cd:g}s CD): {verdict}")
        if cad_lines:
            lines.extend(cad_lines)
        lines.append("  Limit: the parse confirms ability presence, actual use counts, cadence and this fight's observed "
                     "action order; a timeline records what happened, not which rule fired each decision. Conditional "
                     "priority logic comes from the rotation JSON (and the DPS Sim action log can replay it step by step).")
    else:
        lines.append("No top dummy parse sample is available for this discipline in docs/parses; "
                     "the priority algorithm below is still read from the shipped rotation JSON (unverified against a sample parse).")

    # ---- Split into opener guide and steady-state guide
    top = doc if isinstance(doc, dict) else {"sequence": doc}
    seq = RL.rotation_steps(top)
    pre = top.get("pre_combat")
    weave = top.get("weave")
    has_anchor = any(isinstance(st, dict) and st.get("type") == "loop_anchor" for st in seq)
    n_pri = sum(1 for st in seq if isinstance(st, dict) and st.get("type") == "priority_block")
    opener_steps = []
    loop_steps = []
    if has_anchor:
        in_loop = False
        for st in seq:
            if not isinstance(st, dict):
                continue
            if st.get("type") == "loop_anchor":
                in_loop = True
                continue
            (loop_steps if in_loop else opener_steps).append(st)
    elif n_pri:
        i0 = next((i for i, st in enumerate(seq)
                   if isinstance(st, dict) and st.get("type") == "priority_block"), len(seq))
        opener_steps = [st for st in seq[:i0] if isinstance(st, dict)]
        loop_steps = [st for st in seq[i0:] if isinstance(st, dict)]
    else:
        opener_steps = [st for st in seq if isinstance(st, dict)]
        loop_steps = []

    def _fmt_t(e):
        t = e.get("t")
        if not isinstance(t, (int, float)):
            return "?"
        return f"{t:+.3f}s" if t < 0 else f"+{t:.3f}s"

    def _rule_group(k):
        if k in ("ability_cooldown", "ability_charges"):
            return "off-cd"
        if k in ("proc_cooldown", "proc_cooldown_above", "caster_has_buff", "caster_does_not_have_buff",
                 "caster_buff_stacks", "caster_buff_remaining"):
            return "proc/buff"
        if k in ("target_has_debuff", "target_doesnt_have_debuff"):
            return "debuff"
        if k in ("target_hp_above_pct", "target_hp_pct"):
            return "hp"
        if "energy" in k:
            return "resource"
        return "other"

    def _render_pre():
        if not pre:
            return
        lines.append("")
        lines.append("PRE-COMBAT / PRE-PULL")
        items = pre if isinstance(pre, list) else [pre]
        for i, st in enumerate(items, 1):
            if not isinstance(st, dict):
                continue
            aid = st.get("ability_id") or st.get("ability") or st.get("name") or "?"
            nm = _aname(aid) if aid and not str(aid).startswith("L") and str(aid) != st.get("name") else str(aid)
            rules = st.get("rules") or {}
            lines.append(f"  {i}. {nm} — {_fmt_rules(rules)}")
            for _k, _v, _rt, ex in _rules_for(rules, nm):
                lines.append(f"       why: {ex}")
            if not rules:
                lines.append("       why: set up before the pull so it is active/on cooldown from the opening GCD.")

    def _render_weave():
        if not weave:
            return
        lines.append("")
        lines.append("OFF-GCD WEAVE PRIORITY (evaluated between casts from pull onward; first legal entry wins)")
        items = weave if isinstance(weave, list) else [weave]
        for i, st in enumerate(items, 1):
            if not isinstance(st, dict):
                continue
            aid = st.get("ability_id") or st.get("ability")
            nm = _aname(aid)
            rules = st.get("rules") or {}
            lt = st.get("lead_time")
            lead = f" [lead_time {lt:g}s]" if isinstance(lt, (int, float)) else ""
            lines.append(f"  {i}. {nm} ({_fmt_cd(_acd(aid))}){lead} — {_fmt_rules(rules)}")
            for _k, _v, _rt, ex in _rules_for(rules, nm):
                lines.append(f"       why: {ex}")
            if not rules:
                lines.append("       why: off-GCD/instant weave available — use it when ready without replacing the next GCD cast.")

    def _render_step(st, prefix, where):
        typ = st.get("type")
        aid = st.get("ability_id") or st.get("ability") or ""
        nm = _step_label(st)
        rules = st.get("rules") or {}
        lt = st.get("lead_time")
        lead = f" [lead_time {lt:g}s]" if isinstance(lt, (int, float)) else ""
        if typ == "optional":
            lines.append(f"{prefix}(optional) {nm}{lead} — {_fmt_rules(rules)}")
            for _k, _v, _rt, ex in _rules_for(rules, aid):
                lines.append(f"       why: {ex}")
            if not rules:
                lines.append("       why: optional weave/filler step; it runs only when the engine reaches it and the cooldown/resource gate passes.")
        else:
            lines.append(f"{prefix}{nm}{lead} — {_fmt_rules(rules)}")
            for _k, _v, _rt, ex in _rules_for(rules, aid):
                lines.append(f"       why: {ex}")
            if where == "opener" and not rules:
                lines.append("       why: fixed opener cast — the authored order starts its cooldown/setup before the later buttons and prevents delaying the opener.")
            elif where == "loop" and not rules:
                lines.append("       why: fixed loop step — runs in this slot on each pass; the loop anchor returns to it after the priority window(s).")

    # ---- OPENER GUIDE
    lines.append("")
    lines.append("=== OPENER GUIDE ===")
    lines.append("One-time pull sequence: starts long cooldowns, applies the first DoTs/debuffs and places off-GCD buffs "
                 "before the steady-state loop begins.")
    _render_pre()
    _render_weave()
    if opener_steps:
        lines.append("")
        if has_anchor:
            lines.append("ROTATION JSON OPENER — fixed/optional sequence before the loop_anchor")
        else:
            lines.append("ROTATION JSON OPENER — fixed/optional sequence (no loop_anchor in this file)")
        oi = 0
        for st in opener_steps:
            if st.get("type") == "priority_block":
                continue
            oi += 1
            _render_step(st, f"  {oi}. ", "opener")
    else:
        lines.append("")
        lines.append("ROTATION JSON OPENER — no fixed opener steps before the loop/priority block.")
    if opener_window:
        lines.append("")
        lines.append("PARSED SAMPLE OPENER (observed timeline, first 20 actions)")
        for e in opener_window:
            tag = " (pre-cast)" if e.get("precast") else ""
            lines.append(f"  {_fmt_t(e):>10}  {e.get('action')}{tag}")
        if len(timeline) > 20:
            lines.append(f"  ... ({len(timeline) - 20} more timeline actions; steady-state window below)")
        lines.append("  Note: the real parse's opener shows the pull in practice; the rotation JSON above is the "
                     "simulator's exact authored opener (utility/weave timings can differ by fight or raid buffs).")
    elif parse:
        lines.append("")
        lines.append("PARSED SAMPLE OPENER — sample parse has no ability timeline table.")
    else:
        lines.append("")
        lines.append("PARSED SAMPLE OPENER — no sample parse available for this discipline.")

    # ---- STEADY STATE GUIDE
    lines.append("")
    lines.append("=== STEADY STATE GUIDE — PRIORITY ALGORITHM (proc- and off-cooldown-aware) ===")
    lines.append("Repeatable loop: at each decision the engine checks the off-GCD weave list, then any fixed loop step, "
                 "then scans each priority window from top to bottom. The first entry whose cooldown, resource, "
                 "proc/buff and debuff rules all pass wins; lower entries are fallbacks, not skipped.")
    lines.append("")
    lines.append("STEADY-STATE DECISION ORDER:")
    lines.append("  1. Off-GCD weave checks (listed in the Opener Guide; same list runs all fight; does not consume the next GCD).")
    if loop_steps:
        lines.append("  2. Fixed/optional loop body entries in order (below), then priority window(s).")
        lines.append("  3. In each priority window: scan top-to-bottom; cast the first entry whose cooldown, resource and rule conditions pass.")
        lines.append("  4. Re-evaluate after every cast; the bottom entry is the fallback filler when higher entries are gated/on cooldown.")
    else:
        lines.append("  2. No fixed loop body in this file — scan the priority window(s) below top-to-bottom each decision.")
        lines.append("  3. First legal entry wins; bottom entry is the fallback filler.")
    if not loop_steps and not has_anchor and not n_pri:
        lines.append("")
        lines.append("NOTE: this rotation JSON has no loop_anchor or priority_block; its authored sequence above repeats "
                     "in file order as the steady-state behavior.")
    elif not loop_steps and not n_pri:
        lines.append("")
        lines.append("NOTE: loop_anchor exists but no steps follow it in the file; the opener sequence is what repeats.")

    # Render loop body & priority windows
    if loop_steps:
        lines.append("")
        lines.append("LOOP BODY (after loop_anchor)" if has_anchor else "LOOP BODY / PRIORITY WINDOWS")
        pi = 0
        for st in loop_steps:
            typ = st.get("type")
            if typ == "priority_block":
                pi += 1
                pool = st.get("pool") or []
                title = st.get("name") or f"Priority Window {pi}"
                lines.append("")
                lines.append(f"PRIORITY WINDOW — {title} (evaluated top-to-bottom; first legal entry wins)")
                for i, o in enumerate(pool, 1):
                    if not isinstance(o, dict):
                        continue
                    aid = o.get("ability_id") or o.get("ability") or ""
                    nm = _aname(aid)
                    rules = o.get("rules") or {}
                    tags = sorted({_rule_group(k) for k in rules})
                    tag_txt = " [" + "/".join(tags) + "]" if tags else " [unconditional]"
                    lt = o.get("lead_time")
                    lead = f" [lead_time {lt:g}s]" if isinstance(lt, (int, float)) else ""
                    lines.append(f"  #{i} {nm} ({_fmt_cd(_acd(aid))}){lead}{tag_txt} — {_fmt_rules(rules)}")
                    for _k, _v, _rt, ex in _rules_for(rules, nm):
                        lines.append(f"       why: {ex}")
                    if not rules:
                        if i == len(pool):
                            lines.append("       why: lowest-priority fallback in this window; it fills the GCD when every higher conditional step is blocked or on cooldown.")
                        else:
                            lines.append("       why: unconditional priority entry — use it as soon as its cooldown/resource gate allows, before falling down to lower entries.")
            else:
                _render_step(st, "  - ", "loop")
    elif n_pri:
        pass

    # Trigger model: categorize steady-state + weave rules into proc/off-CD/debuff/resource/hp
    groups = {
        "off-cd": ("OFF-COOLDOWN-AWARE TRIGGERS (ability cooldown / charges)",
                   "Checked against the target/other ability's cooldown timer: use the entry in the window where the condition holds."),
        "proc/buff": ("PROC / BUFF-AWARE TRIGGERS (procs, buffs, stacks, remaining time, ICD)",
                      "Checked against buffs/procs: wait for the proc/buff and spend it before it expires or clips."),
        "debuff": ("TARGET DEBUFF / DoT-AWARE TRIGGERS",
                   "Checked against target debuffs: apply/setup first, then follow up while active; refresh only when missing."),
        "resource": ("RESOURCE GATES", "Checked against your resource pool: don't starve the next cooldown."),
        "hp": ("TARGET HP / EXECUTE WINDOWS", "Checked against target HP percentage."),
        "other": ("OTHER RULES", "Other rotation rule predicate."),
    }
    trig = {k: [] for k in groups}
    seen_trig = set()

    def _add_trig(aid, rules, context):
        if not isinstance(rules, dict):
            return
        nm = _aname(aid) if aid else "step"
        for k, v in rules.items():
            grp = _rule_group(k)
            if grp not in trig:
                grp = "other"
            txt = f"  - [{context}] {nm} — {rule_text(k, v)}: {rule_explanation(k, v, nm)}"
            key = (grp, context, nm, k, repr(v))
            if key in seen_trig:
                continue
            seen_trig.add(key)
            trig[grp].append(txt)

    if isinstance(weave, list):
        for i, st in enumerate(weave, 1):
            if isinstance(st, dict):
                _add_trig(st.get("ability_id") or st.get("ability"), st.get("rules") or {}, f"weave #{i}")
    for st in loop_steps:
        if not isinstance(st, dict):
            continue
        if st.get("type") == "priority_block":
            title = st.get("name") or "Priority Window"
            for i, o in enumerate(st.get("pool") or [], 1):
                if isinstance(o, dict):
                    _add_trig(o.get("ability_id") or o.get("ability"), o.get("rules") or {}, f"{title} #{i}")
        else:
            _add_trig(st.get("ability_id") or st.get("ability"), st.get("rules") or {}, "loop fixed/optional")
    lines.append("")
    lines.append("PROC- AND OFF-COOLDOWN-AWARE TRIGGER MODEL (from the rotation's steady-state rules)")
    if not any(trig.values()):
        lines.append("  This rotation has no conditional proc/buff/off-CD/debuff/resource rules in its loop; "
                     "steady state is pure priority order + cooldown/resource gates.")
    else:
        for g in ("off-cd", "proc/buff", "debuff", "resource", "hp", "other"):
            if not trig[g]:
                continue
            title, blurb = groups[g]
            lines.append("")
            lines.append(f"{title}")
            lines.append(f"  ({blurb})")
            lines.extend(trig[g])

    lines.append("")
    lines.extend(alacrity_resource_report(cur, build, top, loop_steps, weave))

    # Observed steady-state parse window & pairs
    lines.append("")
    if mid_win:
        lines.append("PARSED SAMPLE STEADY-STATE WINDOW (20 actions starting near 50% of the fight; beyond the opener)")
        for e in mid_win:
            lines.append(f"  {_fmt_t(e):>10}  {e.get('action')}")
        if len(timeline) > 45:
            lines.append("  (mid-fight window only; see the full timeline in the parse view for every action)")
    elif parse:
        lines.append("PARSED SAMPLE STEADY-STATE WINDOW — sample parse timeline has no mid-fight window available.")
    else:
        lines.append("PARSED SAMPLE STEADY-STATE WINDOW — no sample parse available for this discipline.")
    if pair_list:
        lines.append("")
        lines.append("Most frequent observed adjacent pairs across the whole parse timeline (different abilities):")
        for (a, b), n in pair_list:
            lines.append(f"  {a} → {b}: {n}")

    # ---- Timing/combinations summary
    combos = []
    seen = set()

    def scan(aid, rules, context):
        if not isinstance(rules, dict):
            return
        nm = _aname(aid) if aid else "step"
        for k, v in rules.items():
            ex = rule_explanation(k, v, nm)
            key = (nm, k, repr(v), ex)
            if key in seen:
                continue
            seen.add(key)
            combos.append(f"[{context}] {nm}: {ex}")

    def walk_steps(steps, context="rotation"):
        for s in steps or []:
            if not isinstance(s, dict):
                continue
            if s.get("type") == "priority_block":
                for o in s.get("pool") or []:
                    if isinstance(o, dict):
                        scan(o.get("ability_id") or o.get("ability"), o.get("rules") or {}, s.get("name") or "priority")
            else:
                if s.get("type") == "loop_anchor":
                    continue
                scan(s.get("ability_id") or s.get("ability"), s.get("rules") or {}, context)
                if s.get("steps"):
                    walk_steps(s.get("steps"), context)

    if isinstance(pre, list):
        for s in pre:
            if isinstance(s, dict):
                scan(s.get("ability_id") or s.get("ability"), s.get("rules") or {}, "pre-combat")
    if isinstance(weave, list):
        for s in weave:
            if isinstance(s, dict):
                scan(s.get("ability_id") or s.get("ability"), s.get("rules") or {}, "weave")
    walk_steps(seq, "sequence")
    lines.append("")
    lines.append("=== TIMING & ABILITY COMBINATIONS (derived from the rules above; proc / off-CD / combo details) ===")
    if combos:
        lines.extend("  - " + c for c in combos)
    else:
        lines.append("  (this rotation has no conditional rules; priority is pure order + cooldown/resource gates)")
    lines.append("")
    lines.append("Why following the sequence maximizes: the rotation is authored so cooldown-gated, buff-gated, "
                 "debuff-gated and resource-gated buttons are checked in value order, and setup abilities precede the "
                 "buttons that consume them. Skipping a setup step or pressing a lower entry early either clips a "
                 "remaining cooldown/DoT or leaves a buff/debuff condition false, so the simulator gets fewer legal "
                 "high-value casts per GCD than the ordered list.")
    return "\n".join(lines)
