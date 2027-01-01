"""Stat-level build-state catalog for all DPS and heal specs (8.0.0c).

For every non-tank spec (36 DPS + 6 heals) it reads lab.spec_builds.resolve_build to get the
always-on flat stats (baseline passives + flat parts of chosen tree options), filters them to
performance-relevant keys, and enumerates all 6,561 tree combinations (8 tiers x 3) by additive
per-option deltas.  Combinations that give the same performance-flat signature collapse into one
"stat state".  Ability-specific effects (e.g. "Smash deals +20%") are not flat stats: those
options are counted as `nonflat_options` for the simulation phase (see docs/dps_heal_build_procedure.md).

Outputs docs/build_catalog_dps_heal/<folder>_<spec>.json + index.json + INDEX.md.
"""
import csv, itertools, json, os, time

from lab import spec_builds

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "build_catalog_dps_heal")

TANKS = {"Assassin/Darkness", "Shadow/Kinetic Combat", "Juggernaut/Immortal", "Guardian/Defense",
         "Powertech/Shield Tech", "Vanguard/Shield Specialist"}
HEALS = {"Sage/Seer", "Sorcerer/Corruption", "Commando/Combat Medic", "Mercenary/Bodyguard",
         "Operative/Medicine", "Scoundrel/Sawbones"}

PERF_GROUPS = [
    ("Crit chance", lambda k: k.endswith("_critical_chance")),
    ("Crit damage", lambda k: k.endswith("_critical_damage")),
    ("Alacrity", lambda k: k in ("instant_reduction_percentage", "spell_casting_reduction_percentage",
                                 "spell_channeling_reduction_percentage")),
    ("Accuracy", lambda k: k.endswith("_accuracy")),
    ("Damage bonus", lambda k: k == "damage_done_modifier_percentage" or k.endswith("_damage_bonus")),
    ("Healing bonus", lambda k: k == "healing_done_modifier_percentage" or k.startswith("healing_power_")),
    ("Mastery", lambda k: k == "mastery"),
    ("Endurance", lambda k: k == "endurance"),
    ("Armor pen", lambda k: k == "armor_penetration"),
]

def is_perf_stat(key):
    return any(pred(key) for _name, pred in PERF_GROUPS)

def role_of(spec_key):
    if spec_key in TANKS:
        return "tank"
    if spec_key in HEALS:
        return "heal"
    return "dps"

def group_perf(flat):
    """{group: sorted list of nonzero values} for display."""
    out = {}
    for name, pred in PERF_GROUPS:
        vals = sorted({round(float(v), 5) for k, v in (flat or {}).items()
                       if pred(k) and v is not None and abs(float(v)) > 1e-12})
        if vals:
            out[name] = vals
    return out

def _perf(flat):
    return {k: round(float(v), 6) for k, v in (flat or {}).items()
            if is_perf_stat(k) and v is not None and abs(float(v)) > 1e-12}

def _stem(spec_key):
    return f"{spec_key.split('/')[0].lower()}_{spec_key.split('/')[1].lower().replace(' ', '_').replace('-', '_')}"

def _has_raw_stats(spec_key, opt):
    d = spec_builds.load_spec(spec_key)
    for fq in opt.get("fqns") or [opt.get("fqn")]:
        e = d["entries"].get(fq) or {}
        if e.get("stats") or e.get("meta_stats") or e.get("stack_charges"):
            return True
    return False

def build_spec_catalog(spec_key, out_dir=OUT, verbose=False):
    rows = spec_builds.choice_rows(spec_key)
    levels = sorted(rows)
    default = {l: 1 for l in levels}
    base_flat = spec_builds.resolve_build(spec_key, default)["flat"]
    base_perf = _perf(base_flat)
    per_level = {}
    nonflat = []
    for lvl in levels:
        opts = []
        for o in rows[lvl]:
            col = o["column"]
            if col == 1:
                opts.append({"col": col, "name": o["name"], "delta": {}})
                continue
            ov_flat = spec_builds.resolve_build(spec_key, {**default, lvl: col})["flat"]
            delta = {}
            for k in set(ov_flat) | set(base_flat):
                dv = float(ov_flat.get(k, 0.0)) - float(base_flat.get(k, 0.0))
                if abs(dv) > 1e-12 and is_perf_stat(k):
                    delta[k] = round(dv, 6)
            if not delta and _has_raw_stats(spec_key, o):
                nonflat.append({"level": lvl, "column": col, "name": o["name"]})
            opts.append({"col": col, "name": o["name"], "delta": delta})
        per_level[lvl] = opts

    sig_to_state = {}
    states = []
    n = 0
    for combo in itertools.product(*[per_level[l] for l in levels]):
        n += 1
        delta = {}
        for o in combo:
            for k, v in o["delta"].items():
                delta[k] = round(delta.get(k, 0.0) + v, 6)
        sig = tuple(sorted((k, round(v, 5)) for k, v in delta.items() if abs(v) > 1e-12))
        if sig in sig_to_state:
            continue
        sid = f"S{len(states) + 1}"
        sig_to_state[sig] = sid
        total = dict(base_perf)
        for k, v in delta.items():
            total[k] = round(total.get(k, 0.0) + v, 6)
        states.append({"id": sid,
                       "label": " ".join(f"L{l}:{o['col']}" for l, o in zip(levels, combo)),
                       "choices": {f"L{l}": o["col"] for l, o in zip(levels, combo)},
                       "delta": delta, "total": total, "groups": group_perf(total)})
    # option-level summary (for the index / procedure coverage)
    perf_opts = [f"L{lvl}c{o['col']} {o['name']}" for lvl in levels for o in per_level[lvl]
                 if o["delta"]]
    doc = {"spec": spec_key, "role": role_of(spec_key), "n_combos": n, "n_states": len(states),
           "base_perf": base_perf, "base_groups": group_perf(base_perf),
           "per_level": {f"L{l}": per_level[l] for l in levels},
           "n_perf_options": len(perf_opts), "perf_options": perf_opts,
           "nonflat_options": nonflat, "n_nonflat_options": len(nonflat),
           "states": states}
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, _stem(spec_key) + ".json")
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    if verbose:
        print(f"{spec_key:28s} [{doc['role']}] combos {n} states {len(states)} perf-opts {len(perf_opts)} nonflat {len(nonflat)}")
    return doc, path

def build_all(out_dir=OUT, roles=("dps", "heal")):
    os.makedirs(out_dir, exist_ok=True)
    keys = [k for k in spec_builds.spec_keys() if role_of(k) in roles]
    index = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "roles": list(roles), "specs": {}}
    for k in keys:
        doc, path = build_spec_catalog(k, out_dir=out_dir)
        index["specs"][k] = {"role": doc["role"], "file": os.path.basename(path),
                             "n_combos": doc["n_combos"], "n_states": doc["n_states"],
                             "n_perf_options": doc["n_perf_options"],
                             "perf_options": doc["perf_options"],
                             "n_nonflat_options": doc["n_nonflat_options"]}
    with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1)
    by_role = {}
    for v in index["specs"].values():
        r = by_role.setdefault(v["role"], {"specs": 0, "with_perf_opts": 0, "states": 0, "perf_opts": 0, "nonflat": 0})
        r["specs"] += 1
        r["with_perf_opts"] += 1 if v["n_perf_options"] else 0
        r["states"] += v["n_states"]
        r["perf_opts"] += v["n_perf_options"]
        r["nonflat"] += v["n_nonflat_options"]
    index["summary"] = by_role
    with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1)
    lines = ["# 8.0 DPS & heal build-state catalog (stat level)", "",
             f"{index['generated']} · specs: {len(keys)} (DPS + heal) · levels: 8 tiers x 3 = 6,561 combos per spec", "",
             "| spec | role | stat states | perf-changing options | ability-specific (nonflat) options |",
             "|---|---|---|---|---|"]
    for k in sorted(index["specs"], key=lambda x: (index["specs"][x]["role"], x)):
        v = index["specs"][k]
        lines.append(f"| {k} | {v['role']} | {v['n_states']} | {v['n_perf_options']} | {v['n_nonflat_options']} |")
    with open(os.path.join(out_dir, "INDEX.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return index
