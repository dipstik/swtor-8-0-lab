"""Closed-form DPS manifold (level 85, SWTOR 8.0 stat formulas).

Model
-----
    DPS(stats) = [ G(stats) / G(ref) ] * ( A * X(stats) + B )

    X(stats) = 0.20 * Mastery_buffed + 0.23 * Power              (bonus-damage term)
    G(stats) = (1 + crit_chance * crit_modifier) * hit(accuracy) / T(alacrity)
    hit(acc) = clamp(acc_total - 0.10, 0, 1)                     (dummy has 10% defense)
    T(alac)  = w * GCD(alac) + (1 - w) * round(1.5 / (1 + alacrity), 2)
      GCD(alac) = ceil_0.1(1.5 / (1 + alacrity))  (instant GCD rounds up to 0.1 s)
      the (1-w) term is the cast/channel clock: 0.01 s quanta (casts/channels round to 0.01 s)

T blends the 0.1 s-quantised GCD time (most of a rotation is GCD-gated) with the
continuous alacrity scaling of cooldowns/DoTs.  The three unknowns are fitted from
three fast reference fights at the reference build:
    fight 1: reference                         -> DPS_ref, X_ref, g_ref
    fight 2: reference + 1000 Power             -> A = dDPS / dX, B = DPS_ref - A * X_ref
    fight 3: reference at an alacrity that crosses a GCD tier -> w from the time ratio
After that the entire grid is evaluated with the percentage formulas only.
"""

import math

from lab.formulas import sheet_from_build, rating_for, alacrity_pct, gcd_seconds, CURVES, LEVEL

ENGINE_STATS = [
    "Mastery",
    "Power",
    "Force-Tech Power",
    "Critical Rating",
    "Alacrity Rating",
    "Accuracy Rating",
]

MANIFOLD_STATS = [
    "Mastery",
    "Power",
    "Critical Rating",
    "Alacrity Rating",
    "Accuracy Rating",
    "Force-Tech Power",
]


def _x_term(sheet):
    return 0.20 * sheet["mastery_eff"] + 0.23 * sheet["power"]


def _hit_factor(sheet):
    acc = float(sheet["accuracy_total"]) - 0.10
    return max(0.0, min(1.0, acc))


def _cast_clock(alacrity):
    """Cast/channel clock: 1.5 s scaled by alacrity and quantised to 0.01 s (cast/channel quanta)."""
    return round(1.5 / (1.0 + max(0.0, float(alacrity))), 2)


def _time_factor(sheet, w):
    """Blend of the two alacrity clocks: w * GCD (0.1 s quanta, rounded up) + (1-w) * cast clock.

    The cast/channel clock scales 1.5/(1+alac) but is quantised to 0.01 s (cast/channel quanta) rather
    than the GCD's 0.1 s round-up.  w comes out ~1 for instant-heavy rotations (GCD-quanta dominated)
    and ~0 for cast/channel-heavy rotations (0.01 s quanta dominated) in the 3-fight fit.
    """
    gcd = float(sheet["gcd"])
    cont = _cast_clock(sheet["alacrity"])
    return w * gcd + (1.0 - w) * cont


def _g(sheet, w):
    crit_factor = 1.0 + float(sheet["crit_chance"]) * float(sheet["crit_modifier"])
    return crit_factor * _hit_factor(sheet) / _time_factor(sheet, w)


def _alac_crossing_rating(ref_sheet):
    """Alacrity rating that lands just below the next GCD tier boundary (crosses a tier)."""
    gcd_ref = float(ref_sheet["gcd"])
    cap, k = CURVES["alacrity"]
    if gcd_ref < 1.5:
        lower_boundary_pct = 1.5 / (gcd_ref + 0.1) - 1.0
        pct = max(0.0, lower_boundary_pct - 0.015)
        return rating_for(pct, cap, k)
    # GCD already 1.5 s: cross upwards into 1.4 s
    pct = (1.5 / 1.4 - 1.0) + 0.015
    return rating_for(pct, cap, k)


def alacrity_quanta(level=LEVEL):
    """GCD quanta: the integer Alacrity Rating where the 0.1 s-quantised GCD drops.

    Returns one dict per tier (1.4, 1.3, 1.2, 1.1, 1.0 s): gcd, alacrity_pct at the onset
    rating, rating (None when above the 30% alacrity cap, i.e. unreachable at level 85).
    """
    cap, k = CURVES["alacrity"]
    out = []
    for gcd_target in (1.4, 1.3, 1.2, 1.1, 1.0):
        need = 1.5 / gcd_target - 1.0
        if need > cap + 1e-12:
            out.append({"gcd": gcd_target, "alacrity_pct": need, "rating": None, "reachable": False})
            continue
        r0 = int(math.floor(rating_for(need, cap, k, level=level)))
        r = max(0, r0 - 2)
        while r < 1_000_000 and gcd_seconds(alacrity_pct(r)) > gcd_target:
            r += 1
        while r > 0 and gcd_seconds(alacrity_pct(r - 1)) <= gcd_target:
            r -= 1
        out.append({"gcd": gcd_target, "alacrity_pct": alacrity_pct(r), "rating": float(r), "reachable": True})
    return out


ALAC_PANEL_TARGETS = (3000.0, 6000.0, 9000.0, 12000.0, 14500.0)


def _alac_panel(sheet_ref):
    """Alacrity Rating targets used to fit the clock blend w: spans all GCD quanta.

    Fixed ratings on both sides of each reachable GCD quantum (2,182 / 5,770 / 14,376) plus the
    reference rating when it is not already one of them.
    """
    ref_r = float(sheet_ref.get("alacrity_rating", 0.0) or 0.0)
    pts = []
    near_target = False
    for x in ALAC_PANEL_TARGETS:
        if abs(x - ref_r) > 150.0:
            pts.append(x)
        else:
            near_target = True
    if not near_target:
        pts.append(ref_r)
    return sorted(pts)


def fit_time_blend(samples, ref_gcd, ref_cast):
    """Least-squares blend weight w in [0, 1] between the GCD clock and the cast clock.

    samples: iterable of (ratio, gcd, cast_clock) where ratio = observed dps_k / dps_ref_k.
    Model: ratio_pred(w) = T_ref(w) / T_k(w), T(w) = w * gcd + (1 - w) * cast_clock.
    Minimises sum(log(ratio_pred / ratio)^2) over a coarse scan followed by a golden-section
    refine.  Returns (w, rms_relative_error, predicted_ratios).
    """
    pts = [(float(r), float(g), float(c)) for r, g, c in samples if (g or c) and r > 0]
    if not pts:
        return 0.5, float("inf"), []

    def ratios_at(w):
        tr = w * float(ref_gcd) + (1.0 - w) * float(ref_cast)
        out = []
        for r, g, c in pts:
            tk = w * g + (1.0 - w) * c
            out.append(tr / tk if tk > 1e-12 else 0.0)
        return out

    def cost(w):
        s = 0.0
        for (r, _, _), pred in zip(pts, ratios_at(w)):
            if pred <= 0:
                s += 1e6
            else:
                s += math.log(pred / r) ** 2
        return s

    n = 400
    best_w, best_c = 0.5, cost(0.5)
    for i in range(n + 1):
        w = i / n
        c = cost(w)
        if c < best_c:
            best_w, best_c = w, c
    lo, hi = max(0.0, best_w - 1.0 / n), min(1.0, best_w + 1.0 / n)
    for _ in range(60):
        m1 = lo + (hi - lo) * 0.382
        m2 = lo + (hi - lo) * 0.618
        if cost(m1) < cost(m2):
            hi = m2
        else:
            lo = m1
    w = max(0.0, min(1.0, 0.5 * (lo + hi)))
    pred = ratios_at(w)
    rms = math.sqrt(sum((pr / r - 1.0) ** 2 for (r, _, _), pr in zip(pts, pred)) / len(pts))
    return w, rms, pred


def build_profile(preset, stats, rotation_path=None, run_fn=None, duration=None, power_step=1000, targets=1):
    """Fits A, B and the clock blend w from reference fights at the reference build.

    Fights: reference; reference + power_step Power (gives A, B); then one fight per Alacrity
    Rating in `_alac_panel` (5 points spanning every GCD quantum), and w comes from a
    least-squares fit of the predicted/observed DPS ratios over that panel.
    """
    if run_fn is None:
        from lab.simcore import run_single as run_fn
    try:
        targets = max(1, int(targets))
    except (TypeError, ValueError):
        targets = 1

    def _run(pr, st, rot, seed=42, duration=None):
        if targets > 1:
            try:
                return run_fn(pr, st, rot, seed=seed, duration=duration, targets=targets)
            except TypeError:
                return run_fn(pr, st, rot, seed=seed, duration=duration)
        return run_fn(pr, st, rot, seed=seed, duration=duration)

    # analytical fights must span the requested duration: a 10M parse dummy dies at ~180-230 s
    preset = dict(preset or {})
    preset["dummy_hp"] = int(max(float(preset.get("dummy_hp") or 0.0), 10**12))

    ref_stats = {k: float(stats.get(k, 0) or 0) for k in ENGINE_STATS}
    sheet_ref = sheet_from_build(ref_stats)
    res1 = _run(preset, ref_stats, rotation_path, seed=42, duration=duration)
    dps1 = res1["dps"]

    # Power step -> bonus damage slope
    stats2 = dict(ref_stats)
    stats2["Power"] = ref_stats["Power"] + power_step
    sheet2 = sheet_from_build(stats2)
    res2 = _run(preset, stats2, rotation_path, seed=42, duration=duration)
    dps2 = res2["dps"]
    x1, x2 = _x_term(sheet_ref), _x_term(sheet2)
    A = (dps2 - dps1) / (x2 - x1) if x2 != x1 else 0.0
    B = dps1 - A * x1

    # Alacrity panel across the GCD quanta -> least-squares clock blend w
    g_ref, c_ref = float(sheet_ref["gcd"]), _cast_clock(sheet_ref["alacrity"])
    panel = []
    samples = []
    for target in _alac_panel(sheet_ref):
        stats_k = dict(ref_stats)
        stats_k["Alacrity Rating"] = float(target)
        sheet_k = sheet_from_build(stats_k)
        res_k = _run(preset, stats_k, rotation_path, seed=42, duration=duration)
        dps_k = float(res_k["dps"])
        if res_k.get("permanent_stall") or dps_k <= 0.0:
            # rotation deadlocks at this alacrity (e.g. Marksmanship stalls from ~7,000 rating):
            # the fight is not measuring the time clocks, so keep it out of the w fit
            continue
        ratio = dps_k / dps1 if dps1 else 1.0
        g_k, c_k = float(sheet_k["gcd"]), _cast_clock(sheet_k["alacrity"])
        panel.append({
            "rating": float(target), "gcd": g_k, "cast_clock": c_k, "dps": dps_k,
            "ratio": ratio, "alacrity_pct": float(sheet_k["alacrity"]),
        })
        samples.append((ratio, g_k, c_k))
    w, w_rms, pred = fit_time_blend(samples, g_ref, c_ref)
    for row, pr in zip(panel, pred):
        row["pred_ratio"] = pr
        row["err_pct"] = (pr / row["ratio"] - 1.0) * 100.0 if row["ratio"] else 0.0
    first = panel[0] if panel else None
    return {
        "A": A,
        "B": B,
        "w": w,
        "w_rms_pct": w_rms * 100.0 if w_rms != float("inf") else float("nan"),
        "w_reliable": len(panel) >= 2,
        "alac_panel": panel,
        "g_ref": _g(sheet_ref, w),
        "x_ref": x1,
        "dps_ref": dps1,
        "hps_ref": res1.get("hps", 0.0),
        "dps_ref_plus": dps2,
        "dps_ref_alac": first["dps"] if first else dps1,
        "alac_cal_rating": first["rating"] if first else 0.0,
        "ref_stats": dict(ref_stats),
        "reference_result": res1,
        "n_ref_fights": 2 + len(panel),
        "level": LEVEL,
        "targets": targets,
    }


def predict(profile, stats):
    sheet = sheet_from_build(stats)
    x = _x_term(sheet)
    g = _g(sheet, profile["w"])
    ratio = g / profile["g_ref"] if profile["g_ref"] else 1.0
    return ratio * (profile["A"] * x + profile["B"])


def _stat_set(base, key, value):
    stats = {k: float(base.get(k, 0) or 0) for k in ENGINE_STATS}
    stats[key] = float(value)
    return stats


def grid_2d(profile, base_stats, stat_x, stat_y, x_min, x_max, y_min, y_max, n=21, pool_key=None, pool_total=None,
            fixed_value=None):
    """Evaluates closed-form DPS on an n x n grid; optional pool constraint on a third stat.

    Pool constraint on `pool_key` (pool_total = the full X + Y + pool_key pool):
      fixed_value None  -> pool_key = pool_total - X - Y (the remainder); cells with X + Y > pool_total are None.
      fixed_value given -> pool_key is pinned at fixed_value for every cell and X + Y must stay within
                           pool_total - fixed_value (cells beyond are None), so the remaining pool trades
                           between X and Y only.
    """
    n = max(2, int(n))
    xs = [x_min + (x_max - x_min) * i / (n - 1) for i in range(n)]
    ys = [y_min + (y_max - y_min) * j / (n - 1) for j in range(n)]
    z = [[None for _ in range(n)] for _ in range(n)]
    best = None
    for j, y in enumerate(ys):
        for i, x in enumerate(xs):
            stats = _stat_set(base_stats, stat_x, round(x))
            stats[stat_y] = round(y)
            if pool_key and pool_total is not None:
                if fixed_value is None:
                    rem = float(pool_total) - round(x) - round(y)
                    if rem < -1e-6:
                        continue
                    stats[pool_key] = max(0.0, rem)
                else:
                    fixed = max(0.0, float(fixed_value))
                    if round(x) + round(y) > float(pool_total) - fixed + 1e-6:
                        continue
                    stats[pool_key] = fixed
            try:
                val = predict(profile, stats)
            except Exception:
                val = None
            z[j][i] = val
            if val is not None and (best is None or val > best["dps"]):
                best = {"dps": val, "x": x, "y": y, "stats": dict(stats)}
    return {"xs": xs, "ys": ys, "z": z, "best": best, "stat_x": stat_x, "stat_y": stat_y,
            "pool_key": pool_key, "pool_total": pool_total, "pool_fixed": fixed_value, "kind": "dps"}


def sweep_1d(profile, base_stats, stat, v_min, v_max, n=41):
    xs = [v_min + (v_max - v_min) * i / (n - 1) for i in range(n)]
    ys = []
    for x in xs:
        stats = _stat_set(base_stats, stat, round(x))
        ys.append(predict(profile, stats))
    best_i = max(range(len(ys)), key=lambda i: ys[i])
    return {"xs": xs, "ys": ys, "best": {"x": xs[best_i], "dps": ys[best_i]}, "stat": stat}