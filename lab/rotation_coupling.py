"""Build-choice <-> rotation coupling (8.0): which tree options change the abilities a rotation casts.

Rotation files reference concrete ability_ids.  Some tree options grant/replace active abilities that
the shipped rotation uses as mandatory ('fixed') or optional/priority steps.  Picking another column
in that tier removes the ability -> the engine warns "Rotation ability X is not in the loadout; that
step or option is never cast" and a missing FIXED step deadlocks the rotation (permanent stall, ~0 DPS).
So a build-choice DPS comparison with a fixed rotation unfairly penalises those alternatives (they
need a different rotation), and some option-granted abilities are never used by the shipped rotation.

Outputs the coupling table used by docs/rotations/ROTATION_CHOICE_COUPLING.md.
"""
import json, os, re, sys

from lab import rotation_scan, spec_builds

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "SwtorSim")
OUT = os.path.join(ROOT, "docs", "rotations")

def snake(name):
    return re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")

def collect_step_ids(steps, fixed, optional):
    """Ability ids used by fixed steps and by optional / priority_block steps (recursive)."""
    for s in steps or []:
        if not isinstance(s, dict):
            continue
        t = s.get("type")
        if t == "fixed":
            if s.get("ability_id"):
                fixed.add(s["ability_id"])
        elif t == "optional":
            if s.get("ability_id"):
                optional.add(s["ability_id"])
        elif t == "priority_block":
            for o in (s.get("pool") or []):
                if isinstance(o, dict) and o.get("ability_id"):
                    optional.add(o["ability_id"])
        if s.get("steps"):
            collect_step_ids(s["steps"], fixed, optional)

def rotation_refs():
    """{spec: [(label, fixed_ids, optional_ids)]} from the rotation library."""
    out = {}
    for it in rotation_scan.inventory():
        path = os.path.join(ENGINE, it["rel"])
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        steps = d if isinstance(d, list) else (d.get("sequence") or [])
        fixed, optional = set(), set()
        collect_step_ids(steps, fixed, optional)
        out.setdefault(it["spec"], []).append((it["label"], fixed, optional))
    return out

def option_actives(spec):
    """{level: {column: set(ability snake names)}} for active (non-passive) option entries."""
    d = spec_builds.load_spec(spec)
    rows = spec_builds.choice_rows(spec)
    out = {}
    if not rows:
        return out
    for lvl in sorted(rows):
        cols = {}
        for o in rows[lvl]:
            acts = set()
            for fq in o["fqns"]:
                e = d["entries"].get(fq) or {}
                if e.get("type") == "active":
                    acts.add(snake(e.get("name")))
            cols[int(o["column"])] = acts
        out[int(lvl)] = cols
    return out

def couplings(specs=None):
    """List of choice <-> rotation references where at least one column lacks the ability.

    Each entry: spec, level, rotation, ability, severity ('fixed'|'optional'), available_cols,
    missing_cols.
    """
    refs = rotation_refs()
    out = []
    for spec in sorted(refs):
        if specs and spec not in specs:
            continue
        acts_by_lvl = option_actives(spec)
        if not acts_by_lvl:
            continue
        for lvl, cols in acts_by_lvl.items():
            all_acts = set().union(*cols.values()) if cols else set()
            common = set.intersection(*cols.values()) if cols else set()
            exclusive = all_acts - common
            for ab in sorted(exclusive):
                avail = sorted(c for c, acts in cols.items() if ab in acts)
                miss = sorted(c for c, acts in cols.items() if ab not in acts)
                for label, fixed, optional in refs[spec]:
                    if ab in fixed:
                        sev = "fixed"
                    elif ab in optional:
                        sev = "optional"
                    else:
                        continue
                    out.append({"spec": spec, "level": lvl, "rotation": label, "ability": ab,
                                "severity": sev, "available_cols": avail, "missing_cols": miss})
    return out

def report(couplings_list=None, path=None):
    cs = couplings_list if couplings_list is not None else couplings()
    fixed = [c for c in cs if c["severity"] == "fixed"]
    optional = [c for c in cs if c["severity"] == "optional"]
    lines = ["# Build-choice <-> rotation coupling (8.0)", "",
             "Rotation files are written for concrete ability_ids.  The table lists tree-option active",
             "abilities referenced by rotation steps where only SOME columns grant the ability:",
             "picking a column in `missing_cols` removes that ability from the loadout.  A missing",
             "FIXED step deadlocks the rotation (permanent stall, ~0 DPS); a missing optional/priority",
             "option is skipped with a warning.  These tiers were penalised unfairly in fixed-rotation",
             "choice scans (the option itself was never tested with a matching rotation).", "",
             f"Total coupled references: {len(cs)} ({len(fixed)} fixed, {len(optional)} optional) across "
             f"{len({c['spec'] for c in cs})} specs.", "",
             "| spec | tier | rotation | ability | severity | granted by cols | missing in cols |",
             "|---|---|---|---|---|---|---|"]
    for c in sorted(fixed + optional, key=lambda x: (x["severity"] != "fixed", x["spec"], x["level"])):
        lines.append(f"| {c['spec']} | L{c['level']} | {c['rotation']} | {c['ability']} | {c['severity']} | "
                     f"{', '.join(map(str, c['available_cols']))} | {', '.join(map(str, c['missing_cols']))} |")
    lines += ["", "## Proof (new engine, 30 s single seed / 12x60 s for Vengeance)", "",
              "- Sage/Telekinetics L23 c2/c3 (no Power of the Force): **0 DPS, permanent stall** vs c1 58,797",
              "- Marauder/Carnage L23 c2 Driving Gore (no Gore): **8,876 DPS, stall** vs 47,757",
              "- Sentinel/Combat L23 c3 Driving Lance (no Lance): **8,857 DPS, stall** vs 47,757",
              "- Powertech/Pyrotech L39 c1 Mandalorian Warhead (no Incendiary Missile): **3,656 DPS, stall** vs 61,809",
              "- Vanguard/Plasmatech L39 c3 Armor Piercing Round (no Incendiary Round): **3,656 DPS, stall** vs 62,374",
              "- Juggernaut/Vengeance L39 c3 Skewering Strike (no Impale): **2,004 DPS** (12x60 s) vs c2 45,565",
              "", "## Consequence for the choice scan", "",
              "The earlier fixed-rotation scan (`engine_mc_scan.json`) therefore under-rates these tiers'",
              "alternatives and the 'shipped choices optimal' conclusion is only valid among choices that keep",
              "the rotation's mandatory abilities.  A proper choice comparison needs a rotation variant per",
              "build (upstream's new `optional: true` priority blocks / a rewritten rotation), or those combos",
              "must be marked 'rotation rewrite needed' rather than scored.", ""]
    p = path or os.path.join(OUT, "ROTATION_CHOICE_COUPLING.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return p
