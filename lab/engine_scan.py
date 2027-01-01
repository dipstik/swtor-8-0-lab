"""Engine-level tree-choice scan for DPS and heal specs (SwtorSim engine, 8.0 live data).

SwtorSim presets carry `choices` = the 8 tree tiers (23..73) -> column 1..3, and the engine
evaluates the full discipline/effects graph with those choices.  For each spec:
  * baseline = the preset's shipped choices (DPS metric = dps, heal metric = hps with the
    spec's heal rotation)
  * single-tier scan: for each tier, set that tier to col 1/2/3 (others at baseline) -> value
  * coordinate ascent from the baseline (repeat until no tier improves) -> optimized choices
Results are stored per spec in docs/build_catalog_dps_heal/engine_scan.json and summarised in
INDEX_engine.md.  Reference build = builds.DEFAULT_BUILD (engine stats), duration 30 s,
seed 42, 1 iteration (fast deterministic screening; re-run promising states longer later).
"""
import json, os, time

from lab import builds, codex, simcore
from lab import spec_stat_catalog as SSC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "build_catalog_dps_heal")
SCAN_PATH = os.path.join(OUT, "engine_scan.json")

def codex_spec_by_key():
    return {s["key"].replace(" / ", "/"): s for s in codex.list_specs()}

def heal_rotation_path(spec):
    cls_folder = spec["path"].split("/")[-2]
    spec_folder = os.path.splitext(os.path.basename(spec["path"]))[0]
    rots = [(l, r) for l, r in codex.rotation_files_for(spec["path"], cls_folder, spec_folder) if "Heal" in l]
    return rots[0][1] if rots else None

def _run(pre, stats, rot, role, duration, seed):
    r = simcore.run_single(pre, stats, rot, seed=seed, duration=duration)
    val = float(r.get("dps" if role == "dps" else "hps") or 0.0)
    return val, bool(r.get("permanent_stall")), r

def scan_spec(spec_key, duration=30, seed=42):
    role = SSC.role_of(spec_key)
    cspec = codex_spec_by_key().get(spec_key)
    if cspec is None:
        raise KeyError("no codex spec for " + spec_key)
    preset = codex.ensure_preset(cspec)
    rot = preset.get("rotation_path")
    if role == "heal":
        rot = heal_rotation_path(cspec) or rot
    stats = builds.engine_stats(builds.DEFAULT_BUILD)
    base_ch = {str(k): int(v) for k, v in (preset.get("choices") or {}).items()}
    if not base_ch:
        raise ValueError("preset has no choices: " + spec_key)
    levels = sorted(base_ch, key=lambda x: int(x))
    cache = {}
    def val(ch):
        t = tuple((l, int(ch[l])) for l in levels)
        if t not in cache:
            pre = dict(preset)
            pre["choices"] = {l: int(ch[l]) for l in levels}
            cache[t] = _run(pre, stats, rot, role, duration, seed)
        return cache[t]
    base_val, base_stall, _ = val(base_ch)
    tiers = {}
    for L in levels:
        row = {}
        for col in (1, 2, 3):
            ch = dict(base_ch); ch[L] = col
            v, st, _ = val(ch)
            row[str(col)] = {"value": round(v, 1), "stall": st,
                             "delta_pct": round((v - base_val) / base_val * 100.0, 2) if base_val else None}
        tiers[L] = row
    # coordinate ascent from baseline
    cur = dict(base_ch)
    cur_val = base_val
    rounds = 0
    while rounds < 4:
        rounds += 1
        improved = False
        for L in levels:
            best_col, best_v = cur[L], cur_val
            for col in (1, 2, 3):
                if col == cur[L]:
                    continue
                ch = dict(cur); ch[L] = col
                v, st, _ = val(ch)
                if v > best_v + 1e-9:
                    best_col, best_v = col, v
            if best_col != cur[L]:
                cur[L] = best_col; cur_val = best_v; improved = True
        if not improved:
            break
    return {"spec": spec_key, "role": role, "rotation": rot, "engine_build": "DEFAULT_BUILD",
            "duration": duration, "seed": seed,
            "base_choices": base_ch, "base_value": round(base_val, 1), "base_stall": base_stall,
            "tiers": tiers,
            "best_single": {L: max((1, 2, 3), key=lambda c: tiers[L][str(c)]["value"]) for L in levels},
            "optimized": {"choices": cur, "value": round(cur_val, 1),
                          "delta_pct": round((cur_val - base_val) / base_val * 100.0, 2) if base_val else None},
            "n_runs": len(cache)}

def scan_all(duration=30, seed=42, out_dir=OUT, progress=None, filename="engine_scan.json",
             force=False, spec_keys=None):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, filename)
    specs = [k for k in sorted(SSC.spec_builds.spec_keys()) if SSC.role_of(k) in ("dps", "heal")]
    if spec_keys:
        specs = [k for k in specs if k in set(spec_keys)]
    results = {}
    if os.path.exists(path) and not force:
        try:
            with open(path, encoding="utf-8") as fh:
                results = json.load(fh).get("specs", {})
        except Exception:
            results = {}
    for i, k in enumerate(specs):
        if k in results and results[k].get("optimized") and not force:
            continue
        try:
            res = scan_spec(k, duration=duration, seed=seed)
        except Exception as exc:
            res = {"spec": k, "role": SSC.role_of(k), "error": repr(exc)}
        results[k] = res
        with open(path, "w", encoding="utf-8") as fh:
            json.dump({"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "duration": duration,
                       "seed": seed, "specs": results}, fh, indent=1)
        if progress:
            progress(f"[{i+1}/{len(specs)}] {k}: {res.get('error') or (res['base_value'], res['optimized']['value'])}")
    idx_name = filename.replace("engine_scan", "INDEX_engine").replace(".json", ".md")
    _write_index(results, out_dir, idx_name=idx_name, duration=duration, seed=seed)
    return results

def _write_index(results, out_dir=OUT, idx_name='INDEX_engine.md', duration=30, seed=42):
    lines = ["# Engine tree-choice scan (DPS & heal, 8.0 live engine)", "",
             f"Reference build: `DEFAULT_BUILD` (L85); {duration} s fight, seed {seed}; metric = DPS (dps specs) /",
             "HPS (heal specs, heal rotation).  `optimized` = coordinate ascent from the preset's",
             "shipped choices; `Δ%` vs the shipped baseline.", "",
             "| spec | role | baseline | optimized | Δ% | best single-tier changes (tier: col Δ%) |",
             "|---|---|---|---|---|---|"]
    for k in sorted(results):
        r = results[k]
        if r.get("error"):
            lines.append(f"| {k} | {r.get('role')} | ERROR {r['error']} | | | |")
            continue
        base = r["base_choices"]
        changes = []
        for L in sorted(r["tiers"], key=lambda x: int(x)):
            bcol = int(base[L])
            bv = r["tiers"][L][str(bcol)]["value"]
            for col in (1, 2, 3):
                tv = r["tiers"][L][str(col)]["value"]
                if col != bcol and tv > bv + 1e-9:
                    changes.append(f"L{L} c{col} {r['tiers'][L][str(col)]['delta_pct']:+.2f}%")
        dp = r["optimized"].get("delta_pct")
        dp_txt = f"{dp:+.2f}%" if dp is not None else "n/a (baseline 0)"
        lines.append(f"| {k} | {r['role']} | {r['base_value']:,.0f} | {r['optimized']['value']:,.0f} | "
                     f"{dp_txt} | {'; '.join(changes) or '—'} |")
    with open(os.path.join(out_dir, idx_name), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
