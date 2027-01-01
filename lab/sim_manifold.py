"""On-demand simulation-backed DPS manifold grid (tkinter-free).

Evaluates an n x n stat grid by running the real engine at each cell (mean of `seeds`
simulations per cell, endless dummy) in one shared process pool. Mirrors manifold.grid_2d's
return shape so the UI can plot/pick with the same code.
"""
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

from lab import manifold, simcore


def _run_cell_task(args):
    if len(args) >= 6:
        preset, stats, rot, seed, duration, targets = args[:6]
    else:
        preset, stats, rot, seed, duration = args[:5]
        targets = 1
    try:
        r = simcore.run_single(preset, stats, rot, seed=seed, duration=duration, targets=targets)
        return {"ok": True, "dps": float(r.get("dps", 0.0)), "hps": float(r.get("hps", 0.0)),
                "stall": bool(r.get("permanent_stall"))}
    except Exception as e:
        return {"ok": False, "error": "%s: %s" % (type(e).__name__, e), "dps": 0.0, "hps": 0.0, "stall": True}


def _cell_stats(base, stat_x, x, stat_y, y, pool_key, pool_total, fixed_value):
    stats = {k: float(base.get(k, 0) or 0) for k in manifold.ENGINE_STATS}
    stats[stat_x] = float(round(x))
    stats[stat_y] = float(round(y))
    if pool_key and pool_total is not None:
        if fixed_value is None:
            rem = float(pool_total) - round(x) - round(y)
            if rem < -1e-6:
                return None
            stats[pool_key] = max(0.0, rem)
        else:
            fixed = max(0.0, float(fixed_value))
            if round(x) + round(y) > float(pool_total) - fixed + 1e-6:
                return None
            stats[pool_key] = fixed
    return stats


def grid_2d_sim(preset, base_stats, rotation_path, stat_x, stat_y, x_min, x_max, y_min, y_max,
                n=21, seeds=3, duration=300, seed0=42, workers=None, progress_cb=None,
                pool_key=None, pool_total=None, fixed_value=None, targets=1):
    """Direct simulation grid: mean DPS over `seeds` fights per valid cell."""
    n = max(2, int(n))
    seeds = max(1, int(seeds))
    duration = int(duration or 300)
    try:
        targets = max(1, int(targets))
    except (TypeError, ValueError):
        targets = 1
    # analytical grid: keep target alive for the whole duration
    preset = dict(preset or {})
    preset["dummy_hp"] = int(max(float(preset.get("dummy_hp") or 0.0), 10**12))
    xs = [x_min + (x_max - x_min) * i / (n - 1) for i in range(n)]
    ys = [y_min + (y_max - y_min) * j / (n - 1) for j in range(n)]
    cell_stats = {}
    tasks = []
    task_meta = []
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            st = _cell_stats(base_stats, stat_x, x, stat_y, y, pool_key, pool_total, fixed_value)
            if st is None:
                continue
            cell_stats[(i, j)] = st
            for k in range(seeds):
                task_meta.append((i, j))
                tasks.append((preset, st, rotation_path, int(seed0) + k, duration, targets))
    total = len(tasks)
    sums = {}
    counts = {}
    stalls = {}
    failures = []
    done = 0
    t0 = time.time()
    last_cb = 0.0
    if progress_cb:
        progress_cb(0, total)
    workers = workers or min(total or 1, max(1, os.cpu_count() or 4))
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(_run_cell_task, t): idx for idx, t in enumerate(tasks)}
        for fut in as_completed(futs):
            idx = futs[fut]
            i, j = task_meta[idx]
            r = fut.result()
            done += 1
            if r.get("ok") and not r.get("stall"):
                sums[(i, j)] = sums.get((i, j), 0.0) + r["dps"]
                counts[(i, j)] = counts.get((i, j), 0) + 1
            else:
                if r.get("stall"):
                    stalls[(i, j)] = stalls.get((i, j), 0) + 1
                elif r.get("error"):
                    failures.append(r["error"])
            now = time.time()
            if progress_cb and (now - last_cb >= 1.0 or done == total):
                last_cb = now
                progress_cb(done, total)
    z = [[None for _ in range(n)] for _ in range(n)]
    z_se = [[None for _ in range(n)] for _ in range(n)]
    best = None
    for (i, j), s in sums.items():
        c = counts[(i, j)]
        val = s / c if c else None
        z[j][i] = val
        if val is not None and (best is None or val > best["dps"]):
            best = {"dps": val, "x": xs[i], "y": ys[j], "stats": dict(cell_stats[(i, j)])}
    return {"xs": xs, "ys": ys, "z": z, "z_se": z_se, "best": best, "stat_x": stat_x, "stat_y": stat_y,
            "pool_key": pool_key, "pool_total": pool_total, "pool_fixed": fixed_value,
            "kind": "dps_sim", "seeds": seeds, "duration": duration, "targets": targets,
            "cells": len(cell_stats), "runs": total, "stalls": sum(stalls.values()),
            "failed": len(failures), "errors": failures[:3], "elapsed_s": round(time.time() - t0, 1)}
