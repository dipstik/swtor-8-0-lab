"""Closed-form HPS model (level 85), fitted from three heal reference fights.

Model
-----
    HPS(stats) = [ Gh(stats) / Gh(ref) ] * ( A * Xh(stats) + B )

    Xh(stats) = bonus healing = 0.14 * Mastery_buffed + 0.17 * (Power + Force-Tech Power)
    Gh(stats) = (1 + crit_chance * crit_modifier) / T(alacrity)
    T(alac)   = w * GCD(alac) + (1 - w) * round(1.5 / (1 + alacrity), 2)

Heals cannot miss, so there is no accuracy term.  A and B absorb the rotation's
coefficients (cast frequencies, standard-healing terms, stat coefficients) and are fitted
from a reference fight and a reference + 1000 Power fight; w from a least-squares fit over
the same 5-point alacrity panel as the DPS manifold (both clocks: GCD 0.1 s / cast 0.01 s).
"""

from lab.formulas import sheet_from_build, LEVEL
from lab.manifold import _time_factor, _cast_clock, _alac_panel, fit_time_blend

ENGINE_STATS = ["Mastery", "Power", "Force-Tech Power", "Critical Rating", "Alacrity Rating", "Accuracy Rating"]


def _xh(sheet):
    return 0.14 * sheet["mastery_eff"] + 0.17 * (sheet["power"] + sheet["ft_power"])


def _gh(sheet, w):
    crit = 1.0 + float(sheet["crit_chance"]) * float(sheet["crit_modifier"])
    return crit / _time_factor(sheet, w)


def build_profile(preset, stats, rotation_path, run_fn=None, duration=None, power_step=1000):
    """Fits A, B and w from three reference heal fights at the reference build."""
    if run_fn is None:
        from lab.simcore import run_single as run_fn

    # analytical fights must span the requested duration: a 10M parse dummy dies at ~180-230 s
    preset = dict(preset or {})
    preset["dummy_hp"] = int(max(float(preset.get("dummy_hp") or 0.0), 10**12))

    ref = {k: float(stats.get(k, 0) or 0) for k in ENGINE_STATS}
    s1 = sheet_from_build(ref)
    r1 = run_fn(preset, ref, rotation_path, seed=42, duration=duration)
    h1 = float(r1.get("hps", 0.0))

    st2 = dict(ref)
    st2["Power"] = ref["Power"] + power_step
    s2 = sheet_from_build(st2)
    r2 = run_fn(preset, st2, rotation_path, seed=42, duration=duration)
    h2 = float(r2.get("hps", 0.0))
    x1, x2 = _xh(s1), _xh(s2)
    A = (h2 - h1) / (x2 - x1) if x2 != x1 else 0.0
    B = h1 - A * x1

    g_ref, c_ref = float(s1["gcd"]), _cast_clock(s1["alacrity"])
    panel = []
    samples = []
    for target in _alac_panel(s1):
        st_k = dict(ref)
        st_k["Alacrity Rating"] = float(target)
        s_k = sheet_from_build(st_k)
        r_k = run_fn(preset, st_k, rotation_path, seed=42, duration=duration)
        h_k = float(r_k.get("hps", 0.0))
        if r_k.get("permanent_stall") or h_k <= 0.0:
            continue
        ratio = h_k / h1 if h1 else 1.0
        g_k, c_k = float(s_k["gcd"]), _cast_clock(s_k["alacrity"])
        panel.append({"rating": float(target), "gcd": g_k, "cast_clock": c_k, "hps": h_k,
                      "ratio": ratio, "alacrity_pct": float(s_k["alacrity"])})
        samples.append((ratio, g_k, c_k))
    w, w_rms, pred = fit_time_blend(samples, g_ref, c_ref)
    for row, pr in zip(panel, pred):
        row["pred_ratio"] = pr
        row["err_pct"] = (pr / row["ratio"] - 1.0) * 100.0 if row["ratio"] else 0.0
    first = panel[0] if panel else None
    return {
        "A": A, "B": B, "w": w, "w_rms_pct": w_rms * 100.0, "alac_panel": panel,
        "g_ref": _gh(s1, w), "x_ref": x1,
        "hps_ref": h1, "hps_plus": h2, "hps_alac": first["hps"] if first else h1,
        "alac_cal_rating": first["rating"] if first else 0.0,
        "ref_stats": dict(ref), "n_ref_fights": 2 + len(panel), "level": LEVEL,
    }


def predict(profile, stats):
    sheet = sheet_from_build(stats)
    x = _xh(sheet)
    g = _gh(sheet, profile["w"])
    ratio = g / profile["g_ref"] if profile["g_ref"] else 1.0
    return ratio * (profile["A"] * x + profile["B"])