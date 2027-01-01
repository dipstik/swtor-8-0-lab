"""Full 8.0 tank build/state catalog: every tree combination (8 tiers x 3 = 6,561 per spec)
plus the distinct tank states they resolve to.

For each spec, every combination of tree options is resolved through
spec_builds.tank_profile_from_build() (option deltas vs the column-1 baseline) and evaluated with
tank.dtps() on builds.TANK_BUILD and the default fight profile (60k boss, 75% melee, no raid
cooldowns).  Outputs under docs/build_catalog/:
  <folder>_<spec>.csv          6,561 rows: L23..L73, state, dtps, ttl, squish, ehp, health, sigma
  <folder>_<spec>_states.json  distinct states: id, label, overrides, metrics
  index.json / INDEX.md        summary + best/worst per spec + preset comparison

Model constants kept outside the build (not build choices): Sin Dark Ward geometry
dw_dynamic=1 / dw_bulwark_flat=0.10 (Dark Ward/Bulwark dynamic cycle in tank.dark_ward_model).
"""
import csv, itertools, json, os, time

from lab import builds as _builds, builds as builds_mod, spec_builds, tank

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "build_catalog")
TANK_SPECS = ("Assassin/Darkness", "Juggernaut/Immortal", "Powertech/Shield Tech")

MODEL_PARAMS = spec_builds.TANK_MODEL_PARAMS

def _spec_deltas(spec_key):
    rows = spec_builds.choice_rows(spec_key)
    levels = sorted(rows)
    default = {l: 1 for l in levels}
    base_ov = spec_builds.tank_profile_from_build(spec_key, default)
    def delta(a, b):
        d = {}
        for k in set(a) | set(b):
            v = float(b.get(k, 0.0)) - float(a.get(k, 0.0))
            if abs(v) > 1e-12:
                d[k] = v
        return d
    per_level = {}
    for lvl in levels:
        opts = []
        for o in rows[lvl]:
            col = o["column"]
            if col == 1:
                opts.append({"col": col, "name": o["name"], "fqns": o.get("fqns", [o["fqn"]]), "delta": {}})
            else:
                ov = spec_builds.tank_profile_from_build(spec_key, {**default, lvl: col})
                opts.append({"col": col, "name": o["name"], "fqns": o.get("fqns", [o["fqn"]]), "delta": delta(base_ov, ov)})
        per_level[lvl] = opts
    return levels, base_ov, per_level

def _prof_for(spec_key, base_ov, choices_delta, build, fight_profile):
    prof = dict(tank.DEFAULT_PROFILE)
    prof.update(MODEL_PARAMS.get(spec_key, {}))
    if fight_profile:
        prof.update(fight_profile)
    for k, v in (choices_delta or {}).items():
        prof[k] = round(prof.get(k, 0.0) + v, 6)
    return prof

def _sig(ov):
    return tuple(sorted((k, round(float(v), 6)) for k, v in ov.items()))

def build_catalog(spec_key, build=None, fight_profile=None, out_dir=OUT, verbose=True):
    """Builds the catalog for one spec; returns summary dict (also writes CSV + states JSON)."""
    build = build or _builds.TANK_BUILD
    os.makedirs(out_dir, exist_ok=True)
    levels, base_ov, per_level = _spec_deltas(spec_key)
    folder = spec_key.split("/")[0].lower()
    spec_name = spec_key.split("/")[1]
    stem = f"{folder}_{spec_name.lower().replace(' ', '_')}"
    all_fields = sorted({k for lvl in levels for o in per_level[lvl] for k in o["delta"]} | set(base_ov))

    states = []          # ordered list of state dicts
    sig_to_id = {}
    rows = []            # (choices code, state id, metrics)
    for combo in itertools.product(*[per_level[l] for l in levels]):
        ov = dict(base_ov)
        cols = []
        for lvl, o in zip(levels, combo):
            cols.append(o["col"])
            for k, v in o["delta"].items():
                ov[k] = round(ov.get(k, 0.0) + v, 6)
        sig = _sig(ov)
        sid = sig_to_id.get(sig)
        if sid is None:
            prof = _prof_for(spec_key, base_ov, None, build, fight_profile)
            prof.update(ov)
            res = tank.dtps(build, prof)
            sid = f"S{len(states) + 1}"
            sig_to_id[sig] = sid
            states.append({
                "id": sid,
                "choices": {f"L{l}": o["col"] for l, o in zip(levels, combo)},
                "label": " ".join(f"L{l}:{o['col']}" for l, o in zip(levels, combo)),
                "overrides": {k: round(float(ov.get(k, 0.0)), 6) for k in all_fields if k in ov or ov.get(k)},
                "dtps": round(res["dtps"], 3), "ttl": round(res["ttl"], 3),
                "squish": round(res["squish"], 8), "ehp": round(res["ehp"], 1),
                "health": round(res["health"], 1), "sigma": round(res["sigma"], 6),
                "sigma_dtps": round(res["sigma_dtps"], 2),
            })
        st = states[int(sid[1:]) - 1]
        rows.append((*cols, sid, st["dtps"], st["ttl"], st["squish"], st["ehp"], st["health"], st["sigma_dtps"]))

    csv_path = os.path.join(out_dir, stem + ".csv")
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow([f"L{l}" for l in levels] + ["state", "dtps", "ttl", "squish", "ehp", "health", "sigma_dtps"])
        w.writerows(rows)
    states_path = os.path.join(out_dir, stem + "_states.json")
    with open(states_path, "w", encoding="utf-8") as fh:
        json.dump({"spec": spec_key, "levels": levels, "model_params": MODEL_PARAMS.get(spec_key, {}),
                   "n_combos": len(rows), "n_states": len(states), "states": states}, fh, indent=1)
    by_dtps = sorted(states, key=lambda s: s["dtps"])
    by_ttl = sorted(states, key=lambda s: -s["ttl"])
    summary = {"file": stem + ".csv", "states_file": stem + "_states.json",
               "n_combos": len(rows), "n_states": len(states),
               "best_dtps": {"state": by_dtps[0]["id"], "dtps": by_dtps[0]["dtps"], "ttl": by_dtps[0]["ttl"],
                             "choices": by_dtps[0]["choices"], "overrides": by_dtps[0]["overrides"]},
               "worst_dtps": {"state": by_dtps[-1]["id"], "dtps": by_dtps[-1]["dtps"], "ttl": by_dtps[-1]["ttl"],
                              "choices": by_dtps[-1]["choices"]},
               "best_ttl": {"state": by_ttl[0]["id"], "dtps": by_ttl[0]["dtps"], "ttl": by_ttl[0]["ttl"],
                            "choices": by_ttl[0]["choices"]},
               "states": states}
    if verbose:
        print(f"{spec_key}: {len(rows)} combos -> {len(states)} states | best DTPS {by_dtps[0]['dtps']:,.1f} "
              f"(TTL {by_dtps[0]['ttl']:.1f}) | worst {by_dtps[-1]['dtps']:,.1f}")
    return summary

def build_all(out_dir=OUT):
    os.makedirs(out_dir, exist_ok=True)
    index = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "build": "8.0 TANK_BUILD (LV 85)",
             "fight_profile": "default: 60k boss, 75% melee (kw_bland 0.75, kf 0.15, ef 0.10)",
             "model_params": MODEL_PARAMS, "specs": {}}
    for key in TANK_SPECS:
        res = build_catalog(key, out_dir=out_dir)
        res.pop("states", None)
        index["specs"][key] = res
    with open(os.path.join(out_dir, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1)
    lines = ["# 8.0 tank build catalog", "",
             f"{index['generated']} · build: {index['build']} · fight: {index['fight_profile']}", "",
             "| spec | combos | states | best DTPS | TTL | worst DTPS | best choices |", "|---|---|---|---|---|---|---|"]
    for k, v in index["specs"].items():
        ch = " ".join(f"L{l}:{c}" for l, c in sorted(v["best_dtps"]["choices"].items(), key=lambda x: int(x[0][1:])))
        lines.append(f"| {k} | {v['n_combos']:,} | {v['n_states']} | {v['best_dtps']['dtps']:,.1f} | {v['best_dtps']['ttl']:.1f} s | {v['worst_dtps']['dtps']:,.1f} | {ch} |")
    with open(os.path.join(out_dir, "INDEX.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return index

def scan(spec_key, metric="dtps", top=10, worst=False, out_dir=OUT):
    """Ranks the catalog states of one spec by metric ('dtps' | 'ttl' | 'ehp' | 'squish')."""
    folder = spec_key.split("/")[0].lower()
    stem = f"{folder}_{spec_key.split('/')[1].lower().replace(' ', '_')}_states.json"
    with open(os.path.join(out_dir, stem), encoding="utf-8") as fh:
        data = json.load(fh)
    key = metric
    rows = sorted(data["states"], key=lambda s: (-s[key] if metric in ("ttl", "ehp") else s[key]),
                  reverse=worst)
    return rows[:top]

def preset_comparison(out_dir=OUT):
    """Compares catalog best/worst and the build-derived column-1 state with the old tank presets."""
    keys = {"Assassin/Darkness": "Assassin / Darkness (Shadow / Kinetic Combat)",
            "Juggernaut/Immortal": "Juggernaut / Immortal (Guardian / Defense)",
            "Powertech/Shield Tech": "Powertech / Shield Tech (Vanguard / Shield Specialist)"}
    out = {}
    for sk, pres in keys.items():
        folder = sk.split("/")[0].lower()
        stem = f"{folder}_{sk.split('/')[1].lower().replace(' ', '_')}_states.json"
        with open(os.path.join(out_dir, stem), encoding="utf-8") as fh:
            data = json.load(fh)
        st = sorted(data["states"], key=lambda s: s["dtps"])
        prof_old = {**tank.DEFAULT_PROFILE, **tank.TANK_PRESETS[pres]}
        old = tank.dtps(_builds.TANK_BUILD, prof_old)
        # build-derived column-1 state
        c1 = next((s for s in st if all(int(v) == 1 for v in s["choices"].values())), None)
        out[sk] = {"preset_dtps": round(old["dtps"], 1), "preset_ttl": round(old["ttl"], 1),
                   "preset_hp": round(old["health"], 0),
                   "best_dtps": st[0]["dtps"], "best_ttl": st[0]["ttl"], "best_label": st[0]["label"],
                   "worst_dtps": st[-1]["dtps"], "worst_ttl": st[-1]["ttl"],
                   "c1_dtps": c1["dtps"] if c1 else None, "c1_ttl": c1["ttl"] if c1 else None,
                   "n_states": len(st)}
    return out


# ---- optimization scan / preset comparison -------------------------------------------

PRESET_KEYS = {
    "Assassin/Darkness": "Assassin / Darkness (Shadow / Kinetic Combat)",
    "Juggernaut/Immortal": "Juggernaut / Immortal (Guardian / Defense)",
    "Powertech/Shield Tech": "Powertech / Shield Tech (Vanguard / Shield Specialist)",
}

def _stem(spec_key):
    return f"{spec_key.split('/')[0].lower()}_{spec_key.split('/')[1].lower().replace(' ', '_')}"

def load_states(spec_key, out_dir=OUT):
    with open(os.path.join(out_dir, _stem(spec_key) + "_states.json"), encoding="utf-8") as fh:
        return json.load(fh)

def _eval_state(spec_key, state, fight_profile=None):
    prof = dict(tank.DEFAULT_PROFILE)
    prof.update(MODEL_PARAMS.get(spec_key, {}))
    if fight_profile:
        prof.update(fight_profile)
    prof.update(state["overrides"])
    return tank.dtps(_builds.TANK_BUILD, prof)

def pareto_frontier(states):
    """States not dominated on (min DTPS, max TTL)."""
    out = []
    for s in states:
        dominated = any((t["dtps"] <= s["dtps"] and t["ttl"] >= s["ttl"] and
                         (t["dtps"] < s["dtps"] or t["ttl"] > s["ttl"])) for t in states if t is not s)
        if not dominated:
            out.append(s)
    return sorted(out, key=lambda s: s["dtps"])

def marginal_values(spec_key, out_dir=OUT):
    """Per tier/column: best state among catalog states with that choice, vs the global best."""
    data = load_states(spec_key, out_dir)
    states = data["states"]
    best = min(states, key=lambda s: s["dtps"])
    levels = data["levels"]
    out = {}
    for lvl in levels:
        lkey = f"L{lvl}"
        cols = sorted({int(s["choices"].get(lkey, 1)) for s in states})
        if len(cols) <= 1:
            continue
        per = {}
        for col in cols:
            sub = [s for s in states if int(s["choices"].get(lkey, 1)) == col]
            b = min(sub, key=lambda s: s["dtps"])
            per[col] = {"best_state": b["id"], "dtps": b["dtps"], "ttl": b["ttl"],
                        "delta_dtps": round(b["dtps"] - best["dtps"], 3),
                        "delta_ttl": round(b["ttl"] - best["ttl"], 3), "n_states": len(sub)}
        out[lkey] = per
    return {"spec": spec_key, "best_state": best["id"], "best_dtps": best["dtps"], "by_tier": out}

def preset_attribution(spec_key, out_dir=OUT):
    """Preset -> build-state field diffs with one-at-a-time and cumulative DTPS/TTL attribution."""
    data = load_states(spec_key, out_dir)
    best = min(data["states"], key=lambda s: s["dtps"])
    pres = PRESET_KEYS[spec_key]
    old_prof = {**tank.DEFAULT_PROFILE, **tank.TANK_PRESETS[pres]}
    old = tank.dtps(_builds.TANK_BUILD, old_prof)
    new_prof = dict(tank.DEFAULT_PROFILE)
    new_prof.update(MODEL_PARAMS.get(spec_key, {}))
    new_prof.update(best["overrides"])
    new = tank.dtps(_builds.TANK_BUILD, new_prof)
    fields = []
    for key, label, _default in tank.PROFILE_FIELDS:
        a = float(old_prof.get(key, 0.0) or 0.0)
        b = float(new_prof.get(key, 0.0) or 0.0)
        if abs(a - b) > 1e-12:
            p1 = dict(old_prof); p1[key] = b
            r1 = tank.dtps(_builds.TANK_BUILD, p1)
            fields.append({"field": key, "label": label, "preset": round(a, 6), "build": round(b, 6),
                           "one_dtps": r1["dtps"], "one_delta_dtps": round(r1["dtps"] - old["dtps"], 2),
                           "one_delta_ttl": round(r1["ttl"] - old["ttl"], 2)})
    # cumulative in PROFILE_FIELDS order
    cur = dict(old_prof)
    for f in fields:
        cur[f["field"]] = f["build"]
    cum = tank.dtps(_builds.TANK_BUILD, cur)
    return {"spec": spec_key, "preset": pres, "old_dtps": old["dtps"], "old_ttl": old["ttl"],
            "old_hp": old["health"], "build_dtps": new["dtps"], "build_ttl": new["ttl"],
            "build_hp": new["health"], "delta_dtps": round(new["dtps"] - old["dtps"], 2),
            "delta_ttl": round(new["ttl"] - old["ttl"], 2), "fields": fields,
            "cumulative_dtps": cum["dtps"], "cumulative_ttl": cum["ttl"], "build_state": best["id"],
            "build_label": best["label"]}

FIGHT_VARIANTS = {
    "default 75% melee": {},
    "all melee (m=1.0)": {"melee_model": 1.0, "melee_fraction": 1.0, "bland_fraction": 0.75},
    "low melee (m=0.1)": {"melee_model": 1.0, "melee_fraction": 0.1, "bland_fraction": 0.75},
    "F/T mixed K/E+I/E (m=0.1)": {"melee_model": 1.0, "melee_fraction": 0.1, "bland_fraction": 0.75, "ft_ke_share": 0.5},
}

def sensitivity(spec_key, out_dir=OUT):
    """Best state under several fight profiles (does the optimum change with damage mix?)."""
    states = load_states(spec_key, out_dir)["states"]
    out = {}
    for name, fp in FIGHT_VARIANTS.items():
        rows = []
        for st in states:
            r = _eval_state(spec_key, st, fp)
            rows.append((r["dtps"], r["ttl"], st["id"], st["label"]))
        rows.sort()
        out[name] = {"best_state": rows[0][2], "best_dtps": round(rows[0][0], 1),
                     "best_ttl": round(rows[0][1], 1), "best_label": rows[0][3],
                     "rank": [r[2] for r in rows]}
    return out

def optimization_report(out_dir=OUT):
    """Builds & writes docs/build_catalog/OPTIMIZATION.md; returns the collected data."""
    all_res = {"pareto": {}, "marginal": {}, "attribution": {}, "sensitivity": {}}
    lines = ["# 8.0 tank build catalog — optimization scan & preset comparison", ""]
    for key in TANK_SPECS:
        data = load_states(key, out_dir)
        states = data["states"]
        pf = pareto_frontier(states)
        all_res["pareto"][key] = [s["id"] for s in pf]
        mv = marginal_values(key, out_dir); all_res["marginal"][key] = mv
        at = preset_attribution(key, out_dir); all_res["attribution"][key] = at
        se = sensitivity(key, out_dir); all_res["sensitivity"][key] = se
        lines += [f"## {key}", "",
                  f"- states: {len(states)} (from {data['n_combos']:,} tree combos); Pareto frontier (min DTPS, max TTL): "
                  f"{', '.join(s['id'] for s in pf)}"]
        best = min(states, key=lambda s: s["dtps"]); worst = max(states, key=lambda s: s["dtps"])
        lines.append(f"- best DTPS: **{best['dtps']:,.1f}** / TTL {best['ttl']:.1f} s ({best['id']} {best['label']})")
        lines.append(f"- worst DTPS: {worst['dtps']:,.1f} / TTL {worst['ttl']:.1f} s ({worst['id']} {worst['label']})")
        if mv["by_tier"]:
            lines.append("- marginal values by tier choice:")
            for lvl, cols in mv["by_tier"].items():
                parts = [f"c{c} {v['dtps']:,.0f} DTPS / {v['ttl']:.1f} s (Δ {v['delta_dtps']:+,.0f} DTPS, {v['delta_ttl']:+.1f} s)"
                         for c, v in cols.items()]
                lines.append(f"  - {lvl}: " + "; ".join(parts))
        lines.append(f"- preset vs build: preset {at['old_dtps']:,.1f} DTPS / {at['old_ttl']:.1f} s / HP {at['old_hp']:,.0f} -> "
                     f"build {at['build_dtps']:,.1f} / {at['build_ttl']:.1f} s / HP {at['build_hp']:,.0f} "
                     f"(Δ {at['delta_dtps']:+,.1f} DTPS, {at['delta_ttl']:+.1f} s)")
        lines.append("- field attribution (preset -> build, one field at a time):")
        lines.append("")
        lines.append("| field | preset | build | one-field ΔDTPS | one-field ΔTTL |")
        lines.append("|---|---|---|---|---|")
        for f in at["fields"]:
            lines.append(f"| {f['field']} | {f['preset']:g} | {f['build']:g} | {f['one_delta_dtps']:+,.1f} | {f['one_delta_ttl']:+.1f} |")
        lines.append("")
        lines.append(f"  (cumulative check: {at['cumulative_dtps']:,.1f} DTPS / {at['cumulative_ttl']:.1f} s)")
        lines.append("- fight-profile sensitivity (best state):")
        for name, v in se.items():
            lines.append(f"  - {name}: {v['best_state']} {v['best_dtps']:,.1f} DTPS / {v['best_ttl']:.1f} s — {v['best_label']}")
        lines.append("")
    path = os.path.join(out_dir, "OPTIMIZATION.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    all_res["report"] = path
    return all_res
