"""Headless bridge to the vendored SwtorSim engine (8.0 live data, level 85).

Runs one fight or a Monte Carlo batch and returns plain dicts. Importable from
spawned worker processes (no tkinter here).
"""

import contextlib
import io
import json
import os
import statistics
import sys
import uuid
import re
from functools import lru_cache
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "SwtorSim"
WORK = ROOT / "work"

if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))


def _rel_from_engine(path):
    return Path(os.path.relpath(str(path), str(ENGINE))).as_posix()


def _write_json(path, data):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")


# Operation Training Dummy raid-debuff bundle (must match SwtorSim run_config.TRAINING_DUMMY_DEBUFFS).
# Default behaviour (unmodified run configs) is all seven enabled.
TRAINING_DUMMY_DEBUFFS = (
    ("sundered", "Sundered (-20% armor)"),
    ("beat_down", "Beat Down (+5% melee)"),
    ("marked", "Marked (+5% ranged)"),
    ("vulnerable", "Vulnerable (+5% Force)"),
    ("susceptible", "Susceptible (+5% Tech)"),
    ("assailable", "Assailable (+7% I/E)"),
    ("overwhelmed", "Overwhelmed (+10% AoE)"),
)
TRAINING_DUMMY_DEBUFF_IDS = tuple(i for i, _ in TRAINING_DUMMY_DEBUFFS)


def apply_target_debuffs(preset, enabled_ids=None):
    """Copy preset with the target's raid-debuff bundle restricted to enabled_ids.

    enabled_ids=None -> all seven (Parsely/Operation Training Dummy standard);
    [] -> no target debuffs; a subset -> only those IDs (e.g. ["sundered"]).
    """
    p = dict(preset or {})
    if enabled_ids is None:
        ids = list(TRAINING_DUMMY_DEBUFF_IDS)
    else:
        wanted = set(str(x) for x in enabled_ids)
        ids = [i for i in TRAINING_DUMMY_DEBUFF_IDS if i in wanted]
    p["training_dummy_armor_debuff"] = bool(ids)
    p["training_dummy_debuffs"] = ids
    return p


ENDLESS_DUMMY_HP = 10**12


def endless_preset(preset):
    """Copy of a run preset with the target dummy HP raised to endless (sustained fights)."""
    p = dict(preset or {})
    p["dummy_hp"] = int(max(float(p.get("dummy_hp") or 0.0), ENDLESS_DUMMY_HP))
    return p


def _norm_ab_name(name):
    return re.sub(r"[^a-z0-9]+", " ", str(name or "").lower()).strip()


def _resolve_rotation_path(rot):
    if not rot:
        return None
    p = Path(rot)
    if not p.is_absolute():
        p = ENGINE / rot
    return p if p.exists() else None


def _collect_rotation_ids(obj, out):
    if isinstance(obj, dict):
        for k in ("ability_id", "ability"):
            v = obj.get(k)
            if isinstance(v, str) and v:
                out.add(v)
        for v in obj.values():
            _collect_rotation_ids(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _collect_rotation_ids(v, out)


@lru_cache(maxsize=1)
def _mirror_slug_aliases():
    """both-direction slug alias map from SwtorSim/data/mirrors_live.json."""
    p = ENGINE / "data" / "mirrors_live.json"
    if not p.exists():
        return {}
    try:
        with open(p, encoding="utf-8") as fh:
            rows = json.load(fh)
    except Exception:
        return {}
    out = {}
    def slug(n):
        return re.sub(r"[^a-z0-9]+", "_", str(n or "").lower()).strip("_")
    for rec in rows if isinstance(rows, list) else []:
        rn = slug(rec.get("rep_name")); inn = slug(rec.get("imp_name"))
        if rn and inn and rn != inn:
            out.setdefault(rn, inn)
            out.setdefault(inn, rn)
    return out


@lru_cache(maxsize=4096)
def _mirror_alias_slug(slug):
    if not slug:
        return slug
    return _mirror_slug_aliases().get(slug, slug)


@lru_cache(maxsize=64)
def _aoe_scaling_map_cached(path_str, mtime_ns, size):
    """normalized ability name -> (cap, display_name) for primary-AOE rotation abilities."""
    try:
        with open(path_str, encoding="utf-8") as fh:
            doc = json.load(fh)
    except Exception:
        return {}
    ids = set()
    _collect_rotation_ids(doc, ids)
    if not ids:
        return {}
    try:
        from lab import aoe_guide
    except Exception:
        return {}
    out = {}
    try:
        from lab import aoe_guide, rotation_logic as _RL
    except Exception:
        return {}
    for aid in ids:
        aid_key = str(aid)
        slug = _norm_ab_name(aid_key).replace(" ", "_")
        cand = [aid_key]
        alias = _mirror_alias_slug(slug)
        if alias and alias != slug:
            cand.append(alias)
        m = None
        for c in cand:
            if _RL.blueprint_any(c) is None:
                continue
            m = aoe_guide._abil_meta(c)
            if m and m.get("is_aoe") and m.get("damaging"):
                break
            m = None
        if m is None:
            continue
        cap = int(m.get("cap") or 8)
        keys = {_norm_ab_name(m.get("name")), _norm_ab_name(aid_key.replace("_", " "))}
        for key in keys:
            if key:
                out[key] = (cap, m.get("name") or aid)
    return out


def _aoe_scaling_map(rot):
    p = _resolve_rotation_path(rot)
    if p is None:
        return {}
    try:
        st = p.stat()
    except OSError:
        return {}
    return _aoe_scaling_map_cached(str(p), st.st_mtime_ns, st.st_size)


def _build_config_dict(preset, stats_path_rel, rotation_path, seed, duration):
    cfg = {k: v for k, v in dict(preset).items() if not str(k).startswith("_")}
    # some vendored run configs (Arsenal, Lightning, Carnage) pin stats via stats_override, which the
    # loader merges on top of stats_path and would ignore the Build-tab stats passed in here
    cfg.pop("stats_override", None)
    cfg["stats_path"] = stats_path_rel
    if rotation_path:
        cfg["rotation_path"] = rotation_path
    cfg["environment"] = "live"
    cfg["level"] = 85
    cfg["mode"] = "TEST"
    cfg["seed"] = int(seed)
    if duration:
        cfg["duration"] = int(round(float(duration)))
    cfg.setdefault("dummy_hp", 10000000)
    cfg.setdefault("iterations", 1)
    return cfg


def run_single(preset, stats, rotation_path=None, seed=42, duration=None, verbose=False, targets=1, ledger=False):
    """Runs one level-85 fight through the engine and returns a metrics summary.

    targets > 1 scales primary-AOE ability damage by min(targets, blueprint max_targets) in the
    summary (single-target rotation/proc/resource execution, total damage across targets).
    """
    try:
        targets = max(1, int(targets))
    except (TypeError, ValueError):
        targets = 1
    prev_cwd = os.getcwd()
    os.chdir(ENGINE)
    tmp_dir = WORK / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    tag = uuid.uuid4().hex[:10]
    stats_file = tmp_dir / f"stats_{tag}.json"
    cfg_file = tmp_dir / f"cfg_{tag}.json"
    try:
        _write_json(stats_file, {k: v for k, v in dict(stats).items() if not str(k).startswith("_")})
        rot_src = rotation_path or preset.get("rotation_path") or ""
        aoe_map = _aoe_scaling_map(rot_src) if targets > 1 else {}
        rot = rot_src
        if rot and Path(rot).is_absolute():
            rot = _rel_from_engine(rot)
        cfg_dict = _build_config_dict(preset, _rel_from_engine(stats_file), rot, seed, duration)
        _write_json(cfg_file, cfg_dict)

        from src.swtorsim.config_load import load_from_run_config
        from src.swtorsim.run_config import load_run_config
        from src.swtorsim.setup import prepare_simulation

        cfg = load_run_config(str(cfg_file))
        inputs = load_from_run_config(cfg)
        sim, player, target = prepare_simulation(
            inputs.rotation_config,
            inputs.stats_config,
            inputs.loadout_blueprints,
            cfg.dummy_hp,
            inputs.debuff_module,
            seed=seed,
            config=cfg,
            gcd_stall=getattr(cfg, "gcd_stall", 0.0),
            incoming_attack_interval=getattr(cfg, "incoming_attack_interval", 0.0),
            incoming_avoid_chance=getattr(cfg, "incoming_avoid_chance", 0.0),
            incoming_shield_chance=getattr(cfg, "incoming_shield_chance", 0.0),
            target_start_hp_pct=getattr(cfg, "target_start_hp_pct", 100.0),
            target_end_hp_pct=getattr(cfg, "target_end_hp_pct", 0.0),
            starting_buffs=getattr(cfg, "starting_buffs", None) or {},
        )
        if verbose:
            try:
                sim.verbose = True
            except Exception:
                pass
        recorder = None
        if ledger:
            try:
                from src.swtorsim.cast_timeline import CastTimelineRecorder
                recorder = CastTimelineRecorder(player).install()
            except Exception:
                recorder = None
        sink = io.StringIO()
        if verbose:
            sim.run_timed(duration=float(cfg.duration), target=target)
        else:
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                sim.run_timed(duration=float(cfg.duration), target=target)
        res = _summarize(sim, player, targets=targets, aoe_map=aoe_map)
        if ledger:
            rows = []
            if recorder is not None:
                try:
                    origin = sim.time_origin() if hasattr(sim, "time_origin") else 0.0
                    rows = recorder.finalize(origin)
                except Exception:
                    rows = getattr(recorder, "rows", []) or []
            try:
                from lab import rotation_ledger
                resource = getattr(player, "resource", None)
                res["ledger"] = rotation_ledger.summarize_ledger(
                    rows,
                    pool_type=getattr(resource, "pool_type", "?"),
                    max_value=float(getattr(resource, "max_value", 0.0) or 0.0),
                    duration=float(res.get("duration") or 0.0),
                    final_value=float(getattr(resource, "current_value", 0.0) or 0.0),
                    base_regen=float(getattr(resource, "base_regen", 0.0) or 0.0),
                )
            except Exception as exc:
                res["ledger"] = {"error": f"{type(exc).__name__}: {exc}", "casts": 0}
        return res
    finally:
        os.chdir(prev_cwd)
        for f in (stats_file, cfg_file):
            try:
                f.unlink()
            except OSError:
                pass


def _summarize(sim, player=None, targets=1, aoe_map=None):
    tracker = sim.tracker
    now = float(getattr(sim, "current_time", 0.0) or 0.0)
    try:
        duration = tracker.get_combat_duration(now)
    except Exception:
        duration = 0.0
    if not duration or duration <= 0:
        duration = max(now, 1e-9)
    total_damage = float(getattr(tracker, "total_damage", 0.0) or 0.0)
    total_healing = float(getattr(tracker, "total_healing", 0.0) or 0.0)
    try:
        targets = max(1, int(targets))
    except (TypeError, ValueError):
        targets = 1
    rows = []
    total_scaled = 0.0
    for name, row in (getattr(tracker, "breakdown", {}) or {}).items():
        hits = row.get("hit_count", 0) or 0
        dmg = float(row.get("total_damage", 0.0) or 0.0)
        factor = 1
        if targets > 1 and aoe_map:
            info = aoe_map.get(_norm_ab_name(name))
            if info is None and "(" in str(name):
                info = aoe_map.get(_norm_ab_name(str(name).split("(", 1)[0]))
            if info is not None:
                cap, _nm = info
                factor = max(1, min(targets, int(cap or 8)))
        scaled = dmg * factor
        total_scaled += scaled
        rows.append((name, row, hits, dmg, factor, scaled))
    if not rows:
        total_scaled = total_damage
    abilities = []
    for name, row, hits, dmg, factor, scaled in rows:
        abilities.append({
            "name": name,
            "damage": scaled,
            "single_target_damage": dmg,
            "target_factor": factor,
            "dps": scaled / duration if duration > 0 else 0.0,
            "share": scaled / total_scaled if total_scaled > 0 else 0.0,
            "hits": hits,
            "crit_pct": (row.get("crit_count", 0) / hits * 100.0) if hits else 0.0,
        })
    abilities.sort(key=lambda a: -a["damage"])
    heals = []
    for name, row in (getattr(tracker, "heal_breakdown", {}) or {}).items():
        hits = row.get("hit_count", 0) or 0
        val = float(row.get("total_healing", 0.0) or 0.0)
        heals.append({
            "name": name,
            "healing": val,
            "hps": val / duration if duration > 0 else 0.0,
            "share": val / total_healing if total_healing > 0 else 0.0,
            "hits": hits,
            "crit_pct": (row.get("crit_count", 0) / hits * 100.0) if hits else 0.0,
        })
    heals.sort(key=lambda a: -a["healing"])
    player_stats = {}
    if player is not None:
        for key in ("Mastery", "Power", "Critical Chance", "Critical Modifier", "Alacrity", "Main Accuracy"):
            try:
                player_stats[key] = float(player.stats.get(key, 0.0))
            except Exception:
                pass
    dps_scaled = total_scaled / duration if duration > 0 else 0.0
    dps_single = total_damage / duration if duration > 0 else 0.0
    aoe_names = sorted({name for name, _row, _hits, _dmg, factor, _scaled in rows if factor > 1})
    return {
        "dps": dps_scaled,
        "aoe_scaled": bool(aoe_names),
        "aoe_abilities_scaled": aoe_names,
        "dps_single_target": dps_single,
        "dps_per_target": dps_scaled / targets if targets > 0 else 0.0,
        "targets": targets,
        "hps": total_healing / duration if duration > 0 else 0.0,
        "duration": duration,
        "total_damage": total_scaled,
        "single_target_total_damage": total_damage,
        "total_healing": total_healing,
        "abilities": abilities,
        "heals": heals,
        "casts": dict(getattr(tracker, "cast_counts", {}) or {}),
        "stalls": len(getattr(tracker, "stall_events", []) or []),
        "permanent_stall": bool(getattr(tracker, "permanent_stall", False)),
        "player_stats": player_stats,
    }


def _task(payload):
    if len(payload) >= 6:
        preset, stats, rotation_path, seed, duration, targets = payload[:6]
    else:
        preset, stats, rotation_path, seed, duration = payload[:5]
        targets = 1
    try:
        res = run_single(preset, stats, rotation_path, seed=seed, duration=duration, targets=targets)
        return {"ok": True, **{k: res[k] for k in ("dps", "hps", "duration", "total_damage", "total_healing", "permanent_stall")}}
    except Exception as exc:  # pragma: no cover - surfaced to the UI
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def run_batch(preset, stats, rotation_path=None, iterations=20, seed=42, duration=None, workers=None, progress_cb=None, targets=1):
    """Monte Carlo: seeds seed..seed+N-1, parallel over processes with a sequential fallback."""
    iterations = max(1, int(iterations))
    try:
        targets = max(1, int(targets))
    except (TypeError, ValueError):
        targets = 1
    tasks = [(preset, stats, rotation_path, int(seed) + i, duration, targets) for i in range(iterations)]
    results = []
    errors = []
    workers = workers or min(len(tasks), max(1, (os.cpu_count() or 4)))
    try:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(_task, t) for t in tasks]
            done = 0
            for fut in as_completed(futures):
                r = fut.result()
                done += 1
                if r.get("ok"):
                    results.append(r)
                else:
                    errors.append(r.get("error", "unknown"))
                if progress_cb:
                    progress_cb(done, iterations)
    except Exception:
        results, errors = [], []
        for i, t in enumerate(tasks):
            r = _task(t)
            if r.get("ok"):
                results.append(r)
            else:
                errors.append(r.get("error", "unknown"))
            if progress_cb:
                progress_cb(i + 1, iterations)
    if not results:
        raise RuntimeError("All simulation iterations failed: " + (errors[0] if errors else "no result"))
    dps_vals = [r["dps"] for r in results]
    hps_vals = [r["hps"] for r in results]
    return {
        "iterations": len(results),
        "targets": targets,
        "failed": len(errors),
        "dps_mean": statistics.mean(dps_vals),
        "dps_median": statistics.median(dps_vals),
        "dps_min": min(dps_vals),
        "dps_max": max(dps_vals),
        "dps_stdev": statistics.stdev(dps_vals) if len(dps_vals) > 1 else 0.0,
        "hps_mean": statistics.mean(hps_vals),
        "hps_median": statistics.median(hps_vals),
        "hps_stdev": statistics.stdev(hps_vals) if len(hps_vals) > 1 else 0.0,
        "duration_mean": statistics.mean([r["duration"] for r in results]),
        "stalls": sum(1 for r in results if r.get("permanent_stall")),
        "errors": errors[:3],
        "dps_samples": dps_vals,
    }