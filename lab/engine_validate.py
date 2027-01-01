"""Phase 3 validation: multi-seed/longer engine runs of optimized vs shipped choices,
additivity check of single-tier option effects, and additive full-combo ranking.

See docs/dps_heal_build_procedure.md (Phase 3).
"""
import itertools, json, os, random, time

from lab import builds, codex, simcore
from lab import engine_scan as ES
from lab import spec_stat_catalog as SSC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "build_catalog_dps_heal")
SCAN = os.path.join(OUT, "engine_scan.json")
VAL = os.path.join(OUT, "engine_validation.json")

def _preset_and_rot(spec_key, cspec_map=None):
    role = SSC.role_of(spec_key)
    cspec = (cspec_map or ES.codex_spec_by_key())[spec_key]
    preset = codex.ensure_preset(cspec)
    rot = preset.get("rotation_path")
    if role == "heal":
        rot = ES.heal_rotation_path(cspec) or rot
    stats = builds.engine_stats(builds.DEFAULT_BUILD)
    return cspec, preset, rot, stats, role

def run_choices(spec_key, choices, duration=60, seeds=(42,), cspec_map=None):
    cspec, preset, rot, stats, role = _preset_and_rot(spec_key, cspec_map)
    vals = []
    for sd in seeds:
        pre = dict(preset); pre["choices"] = {str(k): int(v) for k, v in choices.items()}
        r = simcore.run_single(pre, stats, rot, seed=sd, duration=duration)
        vals.append(float(r.get("dps" if role == "dps" else "hps") or 0.0))
    return sum(vals) / len(vals), vals

def validate_dps(scan_path=SCAN, duration=180, seeds=(42, 7), spec_filter=None, progress=None):
    with open(scan_path, encoding="utf-8") as fh:
        scan = json.load(fh)["specs"]
    cmap = ES.codex_spec_by_key()
    out = {}
    keys = [k for k in scan if scan[k].get("role") == "dps" and not scan[k].get("error")]
    if spec_filter:
        keys = [k for k in keys if k in spec_filter]
    for i, k in enumerate(keys):
        r = scan[k]
        bm, bvals = run_choices(k, r["base_choices"], duration=duration, seeds=seeds, cspec_map=cmap)
        om, ovals = run_choices(k, r["optimized"]["choices"], duration=duration, seeds=seeds, cspec_map=cmap)
        out[k] = {"role": "dps", "duration": duration, "seeds": list(seeds),
                  "base_choices": r["base_choices"], "base_mean": round(bm, 1), "base_runs": [round(x, 1) for x in bvals],
                  "opt_choices": r["optimized"]["choices"], "opt_mean": round(om, 1), "opt_runs": [round(x, 1) for x in ovals],
                  "delta_pct": round((om - bm) / bm * 100.0, 3) if bm else None,
                  "screen_delta_pct": r["optimized"].get("delta_pct")}
        if progress:
            progress(f"[{i+1}/{len(keys)}] {k}: base {bm:,.0f} opt {om:,.0f} ({out[k]['delta_pct']:+.2f}% vs screen {r['optimized'].get('delta_pct')})")
    return out

def _predict_additive(base, tiers, choices):
    val = base
    for L, col in choices.items():
        val += tiers[str(L)][str(col)]["value"] - base
    return val

def additivity_check(specs=("Marauder/Fury", "Assassin/Deception", "Sniper/Marksmanship", "Juggernaut/Vengeance"),
                     duration=60, seed=42, n_random=12, scan_path=SCAN, progress=None):
    with open(scan_path, encoding="utf-8") as fh:
        scan = json.load(fh)["specs"]
    cmap = ES.codex_spec_by_key()
    rng = random.Random(1234)
    res = {}
    for k in specs:
        r = scan[k]
        base_ch = r["base_choices"]
        levels = sorted(base_ch, key=lambda x: int(x))
        base_val = r["base_value"]
        rows = []
        for i in range(n_random):
            ch = dict(base_ch)
            n_pick = 2 if i < n_random // 2 else 3
            for L in rng.sample(levels, n_pick):
                ch[L] = rng.choice([c for c in (1, 2, 3) if c != int(base_ch[L])])
            v, runs = run_choices(k, ch, duration=duration, seeds=(seed,), cspec_map=cmap)
            pred = _predict_additive(base_val, r["tiers"], ch)
            rows.append({"choices": ch, "engine": round(v, 1), "additive_pred": round(pred, 1),
                         "err_pct": round((v - pred) / pred * 100.0, 3) if pred else None})
        errs = [abs(x["err_pct"]) for x in rows if x["err_pct"] is not None]
        res[k] = {"n": len(rows), "mean_abs_err_pct": round(sum(errs) / len(errs), 3) if errs else None,
                  "max_abs_err_pct": round(max(errs), 3) if errs else None, "rows": rows}
        if progress:
            progress(f"additivity {k}: mean|err| {res[k]['mean_abs_err_pct']}% max {res[k]['max_abs_err_pct']}%")
    return res

def additive_top(scan_path=SCAN, top=10):
    """Top-K combos per DPS spec under the additive model of the single-tier scan (best col per
    tier independently when additive; ties/order by summed delta)."""
    with open(scan_path, encoding="utf-8") as fh:
        scan = json.load(fh)["specs"]
    out = {}
    for k, r in scan.items():
        if r.get("role") != "dps" or r.get("error"):
            continue
        base_ch = r["base_choices"]
        levels = sorted(base_ch, key=lambda x: int(x))
        base_val = r["base_value"]
        per = {}
        for L in levels:
            opts = [(c, r["tiers"][L][str(c)]["value"] - base_val) for c in (1, 2, 3)]
            opts.sort(key=lambda x: -x[1])
            per[L] = opts
        # top-K additive combos via heap of combinations (only options near the top matter)
        cand = []
        for combo in itertools.product(*[[o[0] for o in per[L]] for L in levels]):
            score = base_val + sum(next(d for c, d in per[L] if c == col) for L, col in zip(levels, combo))
            cand.append((score, combo))
        cand.sort(reverse=True)
        out[k] = [{"choices": dict(zip(levels, [str(c) for c in combo])), "additive_score": round(score, 1)}
                  for score, combo in cand[:top]]
    return out

def report(val, addit, out_dir=OUT):
    lines = ["# DPS & heal choice scan — Phase 3 validation report", "",
             "## DPS optimized vs shipped preset choices (validated: 180 s, seeds 42+7, mean DPS)", "",
             "| spec | baseline | optimized | Δ% validated | Δ% screening (30 s) | choices changed |",
             "|---|---|---|---|---|---|"]
    for k in sorted(val, key=lambda x: -(val[x]["delta_pct"] or 0)):
        v = val[k]
        changed = [f"L{L}:{v['base_choices'].get(L)}->{c}" for L, c in v["opt_choices"].items()
                   if int(v["base_choices"].get(L, 0)) != int(c)]
        lines.append(f"| {k} | {v['base_mean']:,.0f} | {v['opt_mean']:,.0f} | {v['delta_pct']:+.2f}% | "
                     f"{(v['screen_delta_pct'] or 0):+.2f}% | {', '.join(changed) or '—'} |")
    lines += ["", "## Additivity check of single-tier option effects (engine vs additive prediction)", "",
              "| spec | n | mean abs err % | max abs err % |", "|---|---|---|---|"]
    for k, v in addit.items():
        lines.append(f"| {k} | {v['n']} | {v['mean_abs_err_pct']} | {v['max_abs_err_pct']} |")
    lines += ["", "## Heal specs (limitation)", "",
              "Heal rotations show no HPS sensitivity to tree choices in the current engine presets, and",
              "Commando/Combat Medic's only 'Heal' rotation under data/rotations/custom is a DPS-style",
              "rotation (0 HPS). Healer build states need Phase 4: validate/fix heal rotations and map",
              "nonflat heal options (42 across 6 heal specs) to rotation coefficients or heal_model."]
    path = os.path.join(out_dir, "OPTIMIZATION_engine.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path

def main(progress=print, validate=True):
    t0 = time.time()
    val = {}
    addit = {}
    if validate:
        val = validate_dps(progress=progress)
        addit = additivity_check(progress=progress)
    data = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "validation": val, "additivity": addit}
    with open(VAL, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1)
    p = report(val, addit)
    progress(f"done in {time.time()-t0:.1f}s -> {p}")
    return data
