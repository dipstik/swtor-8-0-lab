"""Monte Carlo engine scan of DPS tree choices (all 36 DPS specs).

The SwtorSim engine is stochastic: single-run DPS stdev is ~2.5-3% (crits/procs/damage ranges),
so single-run option comparisons are noise.  This module runs every config with N seeds in one
ProcessPool (24 workers), reports mean / stdev / stderr, picks the best column per tier (mean >
base mean + 2*se), and runs the combined optimized choice set for confirmation.

Configs per spec: baseline + for each of the 8 tiers the 2 alternative columns (17 configs),
each with `iterations` seeds at `duration` s; reference build DEFAULT_BUILD.  Output:
docs/build_catalog_dps_heal/engine_mc_scan.json + OPTIMIZATION_engine.md.
"""
import json, math, os, time
from concurrent.futures import ProcessPoolExecutor, as_completed

from lab import builds, codex, simcore
from lab import engine_scan as ES
from lab import spec_stat_catalog as SSC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "build_catalog_dps_heal")
SCAN_PATH = os.path.join(OUT, "engine_mc_scan.json")

def _worker(payload):
    return payload[0], simcore._task(payload[1])

def build_jobs(specs=None, iterations=24, duration=120, seed0=1000):
    cmap = ES.codex_spec_by_key()
    keys = [k for k in sorted(SSC.spec_builds.spec_keys()) if SSC.role_of(k) == "dps"]
    if specs:
        keys = [k for k in keys if k in set(specs)]
    meta = {}
    jobs = []
    for k in keys:
        cspec = cmap[k]
        preset = codex.ensure_preset(cspec)
        rot = preset.get("rotation_path")
        stats = builds.engine_stats(builds.DEFAULT_BUILD)
        base = {str(t): int(c) for t, c in (preset.get("choices") or {}).items()}
        levels = sorted(base, key=lambda x: int(x))
        configs = [("base", dict(base))]
        for L in levels:
            for col in (1, 2, 3):
                if col != base[L]:
                    ch = dict(base); ch[L] = col
                    configs.append((f"L{L}:{col}", ch))
        meta[k] = {"preset": preset, "rot": rot, "stats": stats, "base": base,
                   "levels": levels, "configs": [c[0] for c in configs]}
        for label, ch in configs:
            pre = dict(preset)
            pre["choices"] = {t: int(c) for t, c in ch.items()}
            for i in range(iterations):
                jobs.append(((k, label), (pre, stats, rot, seed0 + i, duration)))
    return meta, jobs

def scan(specs=None, iterations=24, duration=120, seed0=1000, workers=None, progress=None):
    t0 = time.time()
    meta, jobs = build_jobs(specs, iterations, duration, seed0)
    workers = workers or min(24, os.cpu_count() or 8)
    samples = {}
    done = 0
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_worker, j) for j in jobs]
        for fut in as_completed(futs):
            key, res = fut.result()
            done += 1
            if res.get("ok"):
                samples.setdefault(key, []).append(float(res.get("dps") or 0.0))
            if progress and done % max(1, len(jobs) // 12) == 0:
                progress(f"  {done}/{len(jobs)} runs, {time.time()-t0:.0f}s")
    out = {}
    for k, m in meta.items():
        stats = {}
        for label in m["configs"]:
            vals = samples.get((k, label)) or []
            n = len(vals)
            mean = sum(vals) / n if n else 0.0
            sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / n) if n > 1 else 0.0
            se = sd / math.sqrt(n) if n else 0.0
            stats[label] = {"n": n, "mean": round(mean, 1), "sd": round(sd, 1), "se": round(se, 1)}
        out[k] = {"base_choices": m["base"], "levels": m["levels"], "duration": duration,
                  "iterations": iterations, "seed0": seed0, "configs": stats}
        if progress:
            progress(f"{k}: base {stats['base']['mean']:,.0f} ±{stats['base']['se']:,.0f}")
    return out

def choose_and_confirm(results, iterations=24, duration=120, seed0=1000, progress=None):
    """Best column per tier (mean > base + 2*se); then run the combined choice set for confirmation."""
    cmap = ES.codex_spec_by_key()
    jobs = []
    picks = {}
    for k, r in results.items():
        base = r["base_choices"]
        picks[k] = dict(base)
        for L in r["levels"]:
            best_col, best_val = int(base[L]), r["configs"]["base"]["mean"]
            for col in (1, 2, 3):
                label = f"L{L}:{col}"
                if label in r["configs"]:
                    cfg = r["configs"][label]
                    if cfg["mean"] > best_val + 2.0 * math.hypot(cfg["se"], r["configs"]["base"]["se"]):
                        best_col, best_val = col, cfg["mean"]
            picks[k][L] = best_col
        cspec = cmap[k]
        preset = codex.ensure_preset(cspec)
        rot = preset.get("rotation_path")
        stats = builds.engine_stats(builds.DEFAULT_BUILD)
        pre = dict(preset); pre["choices"] = {str(t): int(c) for t, c in picks[k].items()}
        for i in range(iterations):
            jobs.append(((k, "opt"), (pre, stats, rot, seed0 + i, duration)))
    samples = {}
    with ProcessPoolExecutor(max_workers=min(24, os.cpu_count() or 8)) as ex:
        futs = [ex.submit(_worker, j) for j in jobs]
        for fut in as_completed(futs):
            key, res = fut.result()
            if res.get("ok"):
                samples.setdefault(key, []).append(float(res.get("dps") or 0.0))
    for k, r in results.items():
        vals = samples.get((k, "opt")) or []
        n = len(vals)
        mean = sum(vals) / n if n else 0.0
        sd = math.sqrt(sum((v - mean) ** 2 for v in vals) / n) if n > 1 else 0.0
        se = sd / math.sqrt(n) if n else 0.0
        base_mean = r["configs"]["base"]["mean"]
        base_se = r["configs"]["base"]["se"]
        se_diff = math.hypot(se, base_se)
        delta = mean - base_mean
        r["optimized"] = {"choices": picks[k], "n": n, "mean": round(mean, 1), "sd": round(sd, 1),
                          "se": round(se, 1), "delta": round(delta, 1),
                          "delta_pct": round(delta / base_mean * 100.0, 3) if base_mean else None,
                          "se_diff_pct": round(se_diff / base_mean * 100.0, 3) if base_mean else None,
                          "significant": bool(delta > 2.0 * se_diff)}
        if progress:
            progress(f"{k}: opt {mean:,.0f} vs base {base_mean:,.0f} ({r['optimized']['delta_pct']:+.2f}% ±{r['optimized']['se_diff_pct']:.2f}) sig={r['optimized']['significant']}")
    return results

def report(results, out_dir=OUT):
    lines = ["# Engine Monte Carlo choice scan — DPS (validated)", "",
             "Each config: 24 seeds x 120 s (reference build DEFAULT_BUILD); mean DPS ± stderr.",
             "A tier option is selected only when its mean beats the baseline mean by > 2 combined SE;",
             "`optimized` is the combined set of selected options, re-run with the same seeds.", "",
             "| spec | baseline ±SE | optimized ±SE | Δ% ±SE | significant | changes |",
             "|---|---|---|---|---|---|"]
    for k in sorted(results, key=lambda x: -(results[x].get("optimized", {}).get("delta_pct") or -1)):
        r = results[k]
        o = r.get("optimized") or {}
        b = r["configs"]["base"]
        changes = [f"L{L}:{r['base_choices'].get(L)}->{c}" for L, c in (o.get("choices") or {}).items()
                   if int(r["base_choices"].get(L, 0)) != int(c)]
        lines.append(f"| {k} | {b['mean']:,.0f} ±{b['se']:,.0f} | {o.get('mean',0):,.0f} ±{o.get('se',0):,.0f} | "
                     f"{(o.get('delta_pct') or 0):+.2f}% ±{o.get('se_diff_pct',0):.2f} | "
                     f"{'yes' if o.get('significant') else 'no'} | {', '.join(changes) or '—'} |")
    lines += ["", "## Per-tier alternative columns (mean DPS, Δ% vs baseline ±SE)", ""]
    for k in sorted(results):
        r = results[k]
        base = r["configs"]["base"]
        lines.append(f"### {k}  (baseline {base['mean']:,.0f} ±{base['se']:,.0f})")
        for L in r["levels"]:
            parts = []
            for col in (1, 2, 3):
                lab = f"L{L}:{col}"
                if lab in r["configs"]:
                    c = r["configs"][lab]
                    dp = (c["mean"] - base["mean"]) / base["mean"] * 100.0
                    parts.append(f"c{col}: {c['mean']:,.0f} ({dp:+.2f}% ±{c['se']/base['mean']*100:.2f})")
                else:
                    parts.append(f"c{col}: (baseline)")
            lines.append(f"- L{L}: " + "; ".join(parts))
        lines.append("")
    lines += ["## Heal specs (not covered by the engine scan)", "",
              "Heal specs show NO HPS or player_stats sensitivity to tree choices in the current",
              "engine presets (verified: Mercenary/Bodyguard L23 columns 1/2/3 all give identical",
              "Critical Chance 0.3112 and HPS 6599.1, although Critical Scanning grants +10% tech",
              "crit in the 8.0.0c client data) -> the engine is not applying heal-spec tree passives.",
              "Commando/Combat Medic only has a custom 'Heal' rotation that is a DPS-style rotation",
              "(0 HPS).  Healer build states need Phase 4: fix/extend engine tree handling for heal",
              "specs or evaluate heal options through heal_model coefficients + harvest-derived",
              "option effects (42 nonflat heal options, only 5 flat-stat options)."]
    path = os.path.join(out_dir, "OPTIMIZATION_engine.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path

def main(progress=print, iterations=24, duration=120):
    t0 = time.time()
    progress(f"Phase A: single-tier MC scan ({iterations} seeds x {duration}s, 36 DPS specs)...")
    results = scan(iterations=iterations, duration=duration, progress=progress)
    progress("Phase B: confirm combined optimized choices...")
    results = choose_and_confirm(results, iterations=iterations, duration=duration, progress=progress)
    with open(SCAN_PATH, "w", encoding="utf-8") as fh:
        json.dump({"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "duration": duration,
                   "iterations": iterations, "specs": results}, fh, indent=1)
    p = report(results)
    progress(f"done in {time.time()-t0:.0f}s -> {p}")
    return results
