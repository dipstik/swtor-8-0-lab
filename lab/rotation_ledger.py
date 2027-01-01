"""Analytic/resource ledger for rotations (tkinter-free).

Two layers:
- summarize_ledger(): takes CastTimelineRecorder rows from a simulation run and reports
  resource headroom (Force/Energy/Rage/Focus low = bad; Heat high = bad), low-resource casts,
  cast/APM/GCD utilization, channels/clipping and per-ability resource profiles.
- analyze_rotation() / compare_targets() / compare_st_vs_aoe(): convenience runners around
  simcore.run_single(..., ledger=True) for rotation and AOE-rotation analysis.

The ledger is measured from the engine's own resource pool at each successful cast, so it
includes actual costs, regen ticks, resource-restoring abilities and passive modifiers.
"""
from __future__ import annotations

import re
from collections import defaultdict

_HEAT_POOLS = {"heat"}


def _is_heat(pool_type):
    return str(pool_type or "").strip().lower() in _HEAT_POOLS


def summarize_ledger(rows, pool_type="?", max_value=0.0, duration=0.0, final_value=None,
                     base_regen=None, low_pct=0.20):
    """Summarizes CastTimelineRecorder rows into a resource/GCD ledger."""
    rows = [r for r in (rows or []) if isinstance(r, dict)]
    maxv = float(max_value or 0.0)
    for r in rows:
        try:
            maxv = max(maxv, float(r.get("max_value") or 0.0))
        except Exception:
            pass
    heat = _is_heat(pool_type)
    if maxv <= 0:
        maxv = 100.0

    def _available(v):
        if v is None:
            return None
        v = float(v)
        return (maxv - v) if heat else v

    low_vals = []
    for r in rows:
        try:
            av = _available(r.get("resource"))
        except Exception:
            av = None
        if av is None:
            continue
        low_vals.append(av)
    if low_vals:
        min_av = min(low_vals)
        avg_av = sum(low_vals) / len(low_vals)
        max_av = max(low_vals)
    else:
        min_av = avg_av = max_av = 0.0
    if final_value is None:
        try:
            final_value = rows[-1].get("resource") if rows else None
        except Exception:
            final_value = None
    end_av = _available(final_value) if final_value is not None else avg_av
    if end_av is None:
        end_av = avg_av

    low_rows = []
    for r in rows:
        av = _available(r.get("resource"))
        if av is None:
            continue
        if av <= maxv * float(low_pct):
            low_rows.append({
                "time": r.get("combat_time", r.get("time")),
                "ability": r.get("ability"),
                "available": round(av, 1),
                "pct": round(av / maxv * 100.0, 1),
            })

    dur = float(duration or 0.0)
    if dur <= 0 and rows:
        try:
            dur = max(float(r.get("time", 0.0)) for r in rows)
        except Exception:
            dur = 0.0
    total_busy = 0.0
    gcd_busy = 0.0
    off_gcd = 0
    channels = 0
    clipped = 0
    for r in rows:
        g = float(r.get("gcd") or 0.0)
        b = float(r.get("busy") or 0.0)
        if r.get("activation") == "channel":
            channels += 1
        if r.get("clipped"):
            clipped += 1
        if float(r.get("triggers_gcd") if r.get("triggers_gcd") is not None else 1):
            gcd_busy += g
        else:
            off_gcd += 1
        total_busy += max(g, b)
    util = (gcd_busy / dur * 100.0) if dur > 0 else 0.0
    occ = (total_busy / dur * 100.0) if dur > 0 else 0.0
    casts = len(rows)
    apm = casts / (dur / 60.0) if dur > 0 else 0.0

    per_ability = {}
    acc = {}
    for r in rows:
        name = str(r.get("ability") or r.get("slug") or "?")
        av = _available(r.get("resource"))
        if av is None:
            continue
        d = acc.setdefault(name, {"casts": 0, "min": av, "sum": 0.0, "low": 0})
        d["casts"] += 1
        d["min"] = min(d["min"], av)
        d["sum"] += av
        if av <= maxv * float(low_pct):
            d["low"] += 1
    for name, d in acc.items():
        per_ability[name] = {
            "casts": d["casts"],
            "min_available": round(d["min"], 1),
            "min_pct": round(d["min"] / maxv * 100.0, 1),
            "avg_available": round(d["sum"] / d["casts"], 1),
            "avg_pct": round(d["sum"] / d["casts"] / maxv * 100.0, 1),
            "low_casts": d["low"],
        }

    return {
        "pool_type": str(pool_type or "?"),
        "max_value": round(maxv, 1),
        "base_regen": base_regen,
        "duration": round(dur, 2),
        "casts": casts,
        "apm": round(apm, 2),
        "gcd_casts": casts - off_gcd,
        "off_gcd_casts": off_gcd,
        "channels": channels,
        "clipped_casts": clipped,
        "gcd_utilization_pct": round(min(100.0, util), 1),
        "occupied_pct": round(min(100.0, occ), 1),
        "min_available": round(min_av, 1),
        "avg_available": round(avg_av, 1),
        "max_available": round(max_av, 1),
        "min_pct": round(min_av / maxv * 100.0, 1),
        "avg_pct": round(avg_av / maxv * 100.0, 1),
        "end_available": round(end_av, 1),
        "end_pct": round(end_av / maxv * 100.0, 1),
        "low_pct_threshold": round(float(low_pct) * 100.0, 1),
        "low_casts": len(low_rows),
        "low_cast_pct": round(len(low_rows) / casts * 100.0, 1) if casts else 0.0,
        "low_events": low_rows[:30],
        "per_ability": per_ability,
    }


def _norm_spec_key(spec_key):
    return str(spec_key or "").strip().replace(" / ", "/")


def _spec_entry(spec_key):
    from lab import codex
    key = _norm_spec_key(spec_key)
    for s in codex.list_specs():
        if s["key"].replace(" / ", "/") == key or s["key"] == spec_key:
            return s
    raise KeyError(f"unknown discipline: {spec_key}")


def analyze_rotation(spec_key, rotation_rel=None, choices=None, duration=120, seed=42,
                     targets=1, stats=None):
    """Runs one fight with the engine ledger recorder and returns the summary incl. `ledger`."""
    from lab import builds, codex, simcore
    spec = _spec_entry(spec_key)
    preset = simcore.endless_preset(codex.ensure_preset(spec))
    if choices:
        preset = dict(preset)
        preset["choices"] = choices
    if stats is None:
        stats = builds.engine_stats(builds.DEFAULT_BUILD)
    rel = rotation_rel or preset.get("rotation_path") or ""
    if not rel:
        try:
            from lab import rotation_guide as RG
            rp, _spec = RG.rotation_path_for(spec_key)
            rel = str(rp) if rp else ""
        except Exception:
            rel = ""
    if not rel:
        raise ValueError(f"no rotation file found for {spec_key}")
    return simcore.run_single(preset, stats, rel, seed=seed, duration=duration,
                              targets=targets, ledger=True)


def compare_targets(spec_key, targets=(1, 2, 3, 4, 5), duration=60, seed=42, choices=None, stats=None):
    """Runs shipped ST (1 target) and generated AOE rotations (2-5 targets) and returns ledger rows."""
    from lab import aoe_rotations, codex
    spec = _spec_entry(spec_key)
    preset_rot = codex.ensure_preset(spec).get("rotation_path") or ""
    if not preset_rot:
        try:
            from lab import rotation_guide as RG
            rp, _spec = RG.rotation_path_for(spec_key)
            preset_rot = str(rp) if rp else ""
        except Exception:
            preset_rot = ""
    out = []
    for n in targets:
        n = int(n)
        if n <= 1:
            rel = preset_rot
            label = "ST rotation"
        else:
            ap = aoe_rotations.aoe_path(spec_key, n)
            if ap.is_file():
                rel = ap.relative_to(aoe_rotations.ENGINE).as_posix()
            else:
                rel, _info = aoe_rotations.ensure_rotation(spec_key, n, choices=choices)
            if not rel:
                rel = preset_rot
                label = "ST rotation (no AOE file)"
            else:
                label = f"AOE {n}T"
        try:
            res = analyze_rotation(spec_key, rel, choices=choices, duration=duration, seed=seed,
                                   targets=n, stats=stats)
            led = res.get("ledger") or {}
            out.append({
                "targets": n, "rotation": label, "rel": rel, "dps": res.get("dps", 0.0),
                "dps_per_target": res.get("dps_per_target", 0.0),
                "permanent_stall": bool(res.get("permanent_stall")),
                "stalls": res.get("stalls", 0),
                "aoe_scaled": res.get("aoe_scaled", False),
                "aoe_abilities": res.get("aoe_abilities_scaled") or [],
                "ledger": led,
            })
        except Exception as exc:
            out.append({"targets": n, "rotation": label, "rel": rel, "error": f"{type(exc).__name__}: {exc}"})
    return out


def compare_st_vs_aoe(spec_key, targets=3, duration=60, seed=42, choices=None, stats=None):
    """Direct comparison: shipped rotation (with target scaling) vs generated AOE rotation."""
    from lab import aoe_rotations, codex
    spec = _spec_entry(spec_key)
    st_rel = codex.ensure_preset(spec).get("rotation_path") or ""
    ap = aoe_rotations.aoe_path(spec_key, int(targets))
    if ap.is_file():
        aoe_rel, info = ap.relative_to(aoe_rotations.ENGINE).as_posix(), {"existing": True}
    else:
        aoe_rel, info = aoe_rotations.ensure_rotation(spec_key, int(targets), choices=choices)
    res_st = analyze_rotation(spec_key, st_rel, choices=choices, duration=duration, seed=seed,
                              targets=int(targets), stats=stats)
    res_aoe = analyze_rotation(spec_key, aoe_rel, choices=choices, duration=duration, seed=seed,
                               targets=int(targets), stats=stats) if aoe_rel else None
    return {"st": res_st, "aoe": res_aoe, "info": info, "st_rel": st_rel, "aoe_rel": aoe_rel}


def format_ledger(ledger, label=""):
    if not ledger:
        return f"{label}(no ledger)"
    if ledger.get("error"):
        return f"{label}(ledger error: {ledger['error']})"
    lines = []
    head = f"{label}pool={ledger.get('pool_type')} max={ledger.get('max_value')} casts={ledger.get('casts')} " \
           f"APM={ledger.get('apm')} GCD-util={ledger.get('gcd_utilization_pct')}%"
    lines.append(head)
    lines.append(
        f"  resource available: min {ledger.get('min_available')} ({ledger.get('min_pct')}%) "
        f"avg {ledger.get('avg_available')} ({ledger.get('avg_pct')}%) end {ledger.get('end_available')} "
        f"({ledger.get('end_pct')}%) low-casts {ledger.get('low_casts')}/{ledger.get('casts')} "
        f"({ledger.get('low_cast_pct')}% <= {ledger.get('low_pct_threshold')}%)")
    if ledger.get("low_events"):
        ev = ", ".join(f"{e.get('time')}s {e.get('ability')} ({e.get('pct')}%)" for e in ledger["low_events"][:6])
        lines.append("  low events: " + ev)
    return "\n".join(lines)


def format_target_table(rows, spec_key=""):
    lines = [f"ROTATION RESOURCE LEDGER — {spec_key}",
             "N  rotation          DPS(total)   DPS/tgt   casts APM  pool   min%  avg%  end%  low/casts  stall  AOE abilities"]
    for r in rows:
        if r.get("error"):
            lines.append(f"{r.get('targets'):>2} {r.get('rotation')}: ERROR {r['error']}")
            continue
        l = r.get("ledger") or {}
        lines.append(
            f"{r.get('targets'):>2} {str(r.get('rotation')):<16} {r.get('dps', 0):>10,.0f} "
            f"{r.get('dps_per_target', 0):>9,.0f} {l.get('casts', '?'):>5} {str(l.get('apm', '?')):>4} "
            f"{str(l.get('pool_type', '?')):>6} {l.get('min_pct', '?'):>5} {l.get('avg_pct', '?'):>5} "
            f"{l.get('end_pct', '?'):>5} {str(l.get('low_casts', '?')) + '/' + str(l.get('casts', '?')):>9} "
            f"{str(bool(r.get('permanent_stall'))):>6} {','.join(r.get('aoe_abilities') or []) or '-'}")
    return "\n".join(lines)
