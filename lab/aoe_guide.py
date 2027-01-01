"""AOE guide: suggested multi-target priority sequences for 2-5 targets.

Data-derived heuristic from 8.0.0c ability blueprints and the current loadout:
- AOE classification: top-level aoe_ability/aoe_abilities/is_aoe tag, or an unconditional
  aoe_* target override on the primary (entry) effect. Secondary cleave branches alone are
  not counted as primary AOE.
- Target caps come from blueprint max_targets.
- Raw coefficient = sum of damage-action coeffs in the blueprint (not a simulation; do not
  present it as DPS).
- Single-target fallback comes from the active rotation file.
"""
from functools import lru_cache
import json
import re

from lab import rotation_logic as RL, spec_builds

_TARGET_COUNTS = (2, 3, 4, 5)


@lru_cache(maxsize=None)
def _abil_meta(aid):
    bp = RL.blueprint_any(aid) or {}
    act = (bp.get("activation") or {}).get("type") or ""
    tags = [str(t).lower() for t in (bp.get("tags") or [])]
    raw = json.dumps(bp)
    vals = []
    saw_damage = [False]

    def walk(o):
        if isinstance(o, dict):
            if o.get("action_type") == "damage":
                saw_damage[0] = True
                try:
                    vals.append(float(o.get("coeff") or 0.0))
                except Exception:
                    pass
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(bp.get("effects") or [])
    caps = [int(x) for x in re.findall(r'"max_targets":\s*(\d+)', raw)]
    cap = max(caps) if caps else 0
    is_aoe = any(("aoe_ability" in t or "aoe_abilities" in t or t.endswith(".is_aoe")) for t in tags)
    if not is_aoe:
        for eff in bp.get("effects") or []:
            if not eff.get("entry"):
                continue
            for br in eff.get("branches") or []:
                tos = br.get("target_overrides") or []
                if any(str(t.get("type") or "").startswith("aoe_") for t in tos):
                    conds = br.get("conditions")
                    if conds and "if_primary_target" in json.dumps(conds):
                        continue
                    if not conds:
                        is_aoe = True
                        break
    is_dot = any(("damage_over_time" in t or t.endswith(".dot")) for t in tags)
    if not is_dot:
        for eff in bp.get("effects") or []:
            if not eff.get("entry"):
                continue
            if eff.get("duration") and eff.get("tick_interval"):
                is_dot = True
                break
    return {
        "id": aid,
        "name": (bp.get("name") or aid.replace("_", " ").title()).strip(),
        "cooldown": float(bp.get("cooldown") or 0.0),
        "activation": act,
        "cast": float((bp.get("activation") or {}).get("duration") or 0.0),
        "cost": bp.get("energy_cost"),
        "tags": tags,
        "is_aoe": is_aoe,
        "is_dot": is_dot,
        "cap": cap,
        "coeff_sum": sum(vals),
        "coeff_max": max(vals) if vals else 0.0,
        "damaging": bool(saw_damage[0]),
    }


def _coeff_txt(v):
    return f"{v:.2f}" if isinstance(v, (int, float)) and v > 0 else "n/a"


def _aoe_abilities(spec_key, choices=None):
    cur = spec_key.replace(" / ", "/").strip()
    try:
        info = RL.spec_ability_logic(cur, choices)
    except Exception:
        return [], cur
    seen = set()
    out = []
    for ab in info.get("abilities") or []:
        aid = ab.get("ability_id")
        if not aid or aid in seen:
            continue
        seen.add(aid)
        m = _abil_meta(aid)
        if not (m["is_aoe"] and m["damaging"]):
            continue
        if not m["cap"]:
            m["cap"] = 8  # typical AOE cap when blueprint omits it; flagged in output
        out.append(m)
    return out, cur


def _st_fallback(spec_key, rotation_rel=None):
    from lab import rotation_guide as RG
    try:
        rp, spec = RG.rotation_path_for(spec_key, rotation_rel)
        if not rp or not rp.exists():
            return None
        doc = RL.load_rotation(str(rp))
        ids = RG._all_rot_ids(doc)
        seq = RL.rotation_steps(doc)
        # prefer the bottom of the last priority block; otherwise last non-AOE rotation step
        candidates = []
        for st in seq:
            if isinstance(st, dict) and st.get("type") == "priority_block":
                pool = [o for o in (st.get("pool") or []) if isinstance(o, dict)]
                if pool:
                    aid = pool[-1].get("ability_id") or pool[-1].get("ability")
                    if aid:
                        candidates.insert(0, aid)
        for aid in candidates:
            m = _abil_meta(aid)
            if m["damaging"] and not m["is_aoe"]:
                return m
        drop = set()
        for st in reversed(seq):
            if not isinstance(st, dict) or st.get("type") == "loop_anchor":
                continue
            aid = st.get("ability_id") or st.get("ability")
            if aid and aid not in drop:
                drop.add(aid)
                m = _abil_meta(aid)
                if m["damaging"] and not m["is_aoe"]:
                    return m
        if drop:
            return _abil_meta(next(iter(drop)))
        if candidates:
            return _abil_meta(candidates[0])
    except Exception:
        pass
    return None


def aoe_guide_text(spec_key, rotation_rel=None, choices=None, build=None):
    lines = ["AOE GUIDE — SUGGESTED PRIORITIES FOR 2 / 3 / 4 / 5 TARGETS",
             f"Discipline: {(spec_key or '(none selected)').strip()}"]
    aoes, cur = _aoe_abilities(spec_key or "", choices)
    fallback = _st_fallback(spec_key or "", rotation_rel)
    lines.append("")
    lines.append("SOURCE / LIMITS")
    lines.append("  Derived from 8.0.0c ability blueprints for the current discipline + selected tree choices: "
                 "primary AOE tag or unconditional aoe_sphere/aoe_cone target override, target cap max_targets, "
                 "cooldown/cast type, and raw damage-action coefficient sum. Coefficients are blueprint sums, not a "
                 "multi-target simulation and not DPS; use them only to rank AOE tools against each other/against the "
                 "single-target filler. Always keep AOE targets clustered/in range for sphere/cone effects.")
    if fallback:
        lines.append(f"  Single-target fallback (from Rotation guide): {fallback['name']} "
                     f"(raw coeff {_coeff_txt(fallback['coeff_sum'])}, {_fmt_cd(fallback['cooldown'])}).")
    else:
        lines.append("  Single-target fallback: current rotation (Rotation guide).")
    lines.append("")

    # Suggested tree changes for AOE maximization (data-derived from 8.0.0c tree metadata)
    try:
        from lab import aoe_builds
        lines.extend(aoe_builds.suggestion_lines(spec_key, choices))
    except Exception as exc:
        lines.append(f"=== SUGGESTED TREE CHANGES FOR AOE MAXIMIZATION ===\n(tree analysis unavailable: {exc})")
    lines.append("")

    if not aoes:
        lines.append("No damaging primary AOE abilities are present in the current loadout/tree choices. "
                     "At 2-5 targets continue the single-target rotation and cleave with it; check tree choices or "
                     "tacticals for AOE tools.")
        return "\n".join(lines)

    # AOE kit table
    lines.append("CURRENT AOE KIT (damaging AOE-tagged / primary AOE abilities in the current loadout)")
    lines.append(f"{'Ability':<28}{'Max targets':>12}{'Cooldown':>10}{'Cast':>12}{'Raw coeff':>11}  Role")
    lines.append("-" * 90)
    def role_of(m):
        if m["is_dot"]:
            return "DoT/setup"
        if m["cooldown"] >= 4.0:
            return "cooldown AOE"
        if m["activation"] == "channel":
            return "channel/spam AOE"
        return "spam AOE"
    def sort_key(m):
        order = {"DoT/setup": 0, "cooldown AOE": 1, "channel/spam AOE": 2, "spam AOE": 3}
        return (order.get(role_of(m), 9), -m["coeff_sum"], m["cooldown"], m["name"].lower())
    aoes.sort(key=sort_key)
    for m in aoes:
        cast_txt = f"{m['activation'] or '?'} {m['cast']:g}s" if m["cast"] else (m["activation"] or "-")
        lines.append(f"{m['name'][:27]:<28}{m['cap']:>12}{_fmt_cd(m['cooldown']):>10}"
                     f"{cast_txt[:11]:>12}{_coeff_txt(m['coeff_sum']):>11}  {role_of(m)}")
    lines.append("")

    # Suggested sequences per target count
    filler_c = fallback["coeff_sum"] if fallback else 0.0
    lines.append("SUGGESTED ROTATIONS BY TARGET COUNT")
    lines.append("  Priority logic: apply AOE DoT/setup effects first (so they tick through later casts), then use "
                 "cooldown AOE on cooldown, then channel/spam AOE as filler; drop back to the single-target rotation "
                 "when AOE tools are unavailable or their estimated value does not beat the single-target filler.")
    for n in _TARGET_COUNTS:
        lines.append("")
        lines.append(f"AT {n} TARGET{'S' if n > 1 else ''}")
        used = []
        held = []
        for m in aoes:
            hits = min(n, m["cap"])
            est = m["coeff_sum"] * hits
            beats = (filler_c <= 0.0) or (est >= filler_c)
            (used if beats else held).append((m, hits, est))
        if used:
            used.sort(key=lambda t: (0 if role_of(t[0]) == "DoT/setup" else 1, -t[2], t[0]["name"].lower()))
        if not used:
            lines.append(f"  No AOE tool beats the single-target filler estimate ({_coeff_txt(filler_c)}) at {n} targets: "
                         "continue the single-target rotation.")
        else:
            seq_no = 0
            for m, hits, est in used:
                seq_no += 1
                cap_txt = f"up to {m['cap']}"
                extra = "" if filler_c <= 0 else f"; est. vs ST filler {_coeff_txt(filler_c)}"
                lines.append(f"  {seq_no}. {m['name']} ({cap_txt}, {_fmt_cd(m['cooldown'])}, {role_of(m)}) — "
                             f"raw coeff {_coeff_txt(m['coeff_sum'])} x {hits} targets = {_coeff_txt(est)}{extra}")
            fb = f" then single-target rotation ({fallback['name']})" if fallback else " then single-target rotation"
            lines.append(f"  Fallback when AOE tools are on cooldown or not usable:{fb}.")
            if held:
                names = ", ".join(f"{m['name']} (est. {_coeff_txt(est)})" for m, _h, est in held)
                lines.append(f"  Hold / optional at {n} targets (below ST filler estimate {_coeff_txt(filler_c)}): {names}.")
        lines.append("  Notes: AOE DoTs/ground first keep ticking while you cast the rest; cooldown AOE should be "
                     "used before spam filler; re-apply DoTs before they fall off rather than clipping early. "
                     "Hold/optional entries with DoT spread, debuff or execute utility can still be worth one cast "
                     "even if their raw coefficient is below the filler estimate.")
    return "\n".join(lines)


def _fmt_cd(cd):
    return f"{cd:g}s CD" if cd else "no CD"
