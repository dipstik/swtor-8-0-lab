"""Build-tab analysis reports (tkinter-free).

Combines the build work produced by the build tools into text the desktop Build tab can show:
  * tank build variants (reference + saved Tank_*.json builds) scored with the closed-form tank model
  * the 8.0 defense -> crit trade and alacrity/GCD gear constraints
  * tank tree catalog / optimizer summaries (docs/build_catalog)
  * DPS/heal stat catalog + engine Monte Carlo scan for the current discipline
    (docs/build_catalog_dps_heal)
"""
from functools import lru_cache
import json
from pathlib import Path

from lab import builds, formulas, manifold, spec_builds, tank

ROOT = Path(__file__).resolve().parents[1]
TANK_CAT = ROOT / "docs" / "build_catalog"
DPS_CAT = ROOT / "docs" / "build_catalog_dps_heal"

VARIANT_NOTES = {
    "Tank_NoAlacrity": "TANK_BUILD with Alacrity 0 (Crit 1000 kept) -> GCD 1.5 s",
    "Tank_14GCD": "minimal 1.4 s GCD: Alacrity 2,182 (legacy/engine alac pool; 14 augments max 2,058)",
    "Tank_14GCD_Zeal": "guild-Zeal 1.4 s GCD: 5 alac augments (735) + 9 def augments; 1.4 s only with Zeal (+5%)",
    "Tank_NoAlac_CritAugs": "14 Defense augments -> Crit: Def 9,870 floor, Crit 3,058, GCD 1.5 s",
    "Tank_Balanced_NoAlac": "balanced Def 9,870 / Shield 5,079 / Absorb 5,079, no crit/alac",
}
ASSUMPTION_NOTE = ("8.0 fixed-stat tank gear: 10 tank pieces x (Defense 987 + Shield/Absorb 810) + 14 augments x 147; "
                   "Defense floor 9,870; tank pieces cannot roll crit/alac - only the 14 augments can hold a DPS "
                   "tertiary (or Endurance 193).")
MC_CORRECTION = ("Independent-seed confirmation: only Assassin/Deception & Shadow/Infiltration L43 swap survives "
                 "(+1.65%); Scrapper/Concealment/Balance/Madness gains were noise, and the Scrapper/Concealment "
                 "L68 swaps remove rotation abilities. Coupled tiers need rotation variants "
                 "(docs/rotations/ROTATION_CHOICE_COUPLING.md).")


def norm_spec(spec_key):
    s = str(spec_key or "").replace(" / ", "/").replace("  ", " ").strip()
    return s


def _short_tank(key):
    if " / " in key:
        return key.split(" / ")[1].split(" (")[0]
    return key


@lru_cache(maxsize=1)
def _tank_profiles():
    base = tank.profile_from_melee(0.75, 0.75, 1.0, tank.DEFAULT_BOSS_DPS)
    out = []
    for key in tank.TANK_PRESETS:
        if key == "Custom (generic)":
            continue
        out.append((key, {**base, **tank.TANK_PRESETS[key]}))
    return tuple(out)


@lru_cache(maxsize=1)
def tank_variant_builds():
    """[(label, build, note)] reference first, then saved builds/Tank_*.json sorted."""
    rows = [("TANK_BUILD (reference)",
             builds.normalize_build(builds.TANK_BUILD),
             "reference: Def 11,928 / Sh 4,050 / Ab 4,050, Crit 1,000, Alac 2,322 (source of crit/alac is the engine preset)")]
    bdir = ROOT / "builds"
    if bdir.is_dir():
        for p in sorted(bdir.glob("Tank_*.json")):
            try:
                b = builds.load_build(p)
            except Exception:
                continue
            rows.append((p.stem, b, VARIANT_NOTES.get(p.stem, "user/saved tank build")))
    return tuple(rows)


@lru_cache(maxsize=1)
def tank_variants_report():
    lines = ["=== TANK BUILD VARIANTS ===",
             "Profile: 60,000 boss DPS, 75% bland melee/ranged K/E (m=0.75, bland=0.75, ftk=1.0), no cooldowns.",
             "Crit% is the Build-sheet crit (no class buff); the Tank tab adds +5% class-buff crit.",
             ""]
    rows = tank_variant_builds()
    lines.append(f"{'Build':<28} {'Def':>6} {'Shield':>6} {'Absorb':>6} {'Crit':>5} {'Alac':>5} {'GCD':>4} {'Crit%':>6}")
    lines.append("-" * 78)
    sheets = {}
    for label, b, _note in rows:
        s = formulas.sheet_from_build(b)
        sheets[label] = s
        lines.append(f"{label:<28} {b.get('Defense Rating',0):>6} {b.get('Shield Rating',0):>6} {b.get('Absorb Rating',0):>6} "
                     f"{b.get('Critical Rating',0):>5} {b.get('Alacrity Rating',0):>5} {s['gcd']:>4.1f} {s['crit_chance']*100:>5.2f}%")
    lines.append("")
    lines.append(f"{'Build':<28} {'Preset':<12} {'DTPS':>8} {'dDTPS%':>7} {'TTL':>7} {'EHP':>10}")
    lines.append("-" * 79)
    ref_label = rows[0][0]
    ref_b = rows[0][1]
    ref_by_preset = {}
    for pkey, prof in _tank_profiles():
        ref_by_preset[pkey] = tank.dtps(ref_b, prof)
    for label, b, _note in rows:
        for pkey, prof in _tank_profiles():
            r = tank.dtps(b, prof)
            ref = ref_by_preset[pkey]
            d = (r["dtps"] / ref["dtps"] - 1.0) * 100.0 if ref["dtps"] else 0.0
            lines.append(f"{label:<28} {_short_tank(pkey):<12} {r['dtps']:>8.1f} {d:>+6.2f}% {r['ttl']:>6.1f}s {r['ehp']:>10,.0f}")
        lines.append("")
    lines.append("Notes:")
    for label, _b, note in rows:
        lines.append(f"  {label:<24} {note}")
    lines.append("  " + ASSUMPTION_NOTE)
    return "\n".join(lines)


def _crit_trade_rows():
    rows = []
    base = builds.normalize_build(builds.TANK_BUILD)
    base["Alacrity Rating"] = 0  # isolate the defense <-> crit trade (GCD 1.5 s)
    profiles = _tank_profiles()
    ref = None
    for k in (0, 2, 4, 6, 8, 10, 12, 14):
        b = dict(base)
        b["Defense Rating"] = 11928 - 147 * k
        b["Critical Rating"] = 1000 + 147 * k
        s = formulas.sheet_from_build(b)
        metrics = {}
        for pkey, prof in profiles:
            metrics[_short_tank(pkey)] = tank.dtps(b, prof)
        if ref is None:
            ref = metrics
        rows.append((k, b["Defense Rating"], b["Critical Rating"], s["crit_chance"] * 100, metrics, ref))
    return rows


@lru_cache(maxsize=1)
def crit_trade_report():
    lines = ["=== DEFENSE -> CRIT TRADE (8.0 fixed-stat tank gear) ===", ASSUMPTION_NOTE,
             "Tank pieces always carry Defense (floor 9,870) and Shield/Absorb only; Defense cannot be swapped",
             "to crit on the 10 tank pieces. In TANK_BUILD all 14 augments are Defense (14 x 147 = 2,058), so the",
             "only Defense->Crit trade is re-augmenting k of those 14 augments to Crit (147 crit each).",
             "Rows below also set Alacrity 0 (GCD 1.5 s) to isolate the trade; crit% is Build-sheet crit.",
             ""]
    header = (f"{'augs':>4} {'Def':>6} {'Crit':>5} {'Crit%':>6}  "
              + "  ".join(f"{_short_tank(pk):>8} {'d%':>6} {'TTL':>6}" for pk, _ in _tank_profiles()))
    lines.append(header)
    lines.append("-" * len(header))
    rows = _crit_trade_rows()
    for k, d, c, cp, metrics, ref in rows:
        cells = []
        for pkey, _ in _tank_profiles():
            m = metrics[_short_tank(pkey)]
            rm = ref[_short_tank(pkey)]
            dp = (m["dtps"] / rm["dtps"] - 1.0) * 100.0 if rm["dtps"] else 0.0
            cells.append(f"{m['dtps']:>8.1f} {dp:>+5.1f}% {m['ttl']:>5.1f}s")
        lines.append(f"{k:>4} {d:>6} {c:>5} {cp:>5.2f}%  " + "  ".join(cells))
    lines.append("")
    last = rows[-1]
    cells_last = []
    for pkey, _ in _tank_profiles():
        n = _short_tank(pkey)
        m = last[4][n]; rm = last[5][n]
        cells_last.append(f"{n} {(m['dtps']/rm['dtps']-1)*100:+.2f}% DTPS / {(m['ttl']/rm['ttl']-1)*100:+.2f}% TTL")
    lines.append("Result: 14 augments -> crit raises sheet crit by +7.34 pp (1,000 -> 3,058 rating; +2,058 crit) for "
                 "Def 9,870 / Crit 3,058; survival cost: " + "; ".join(cells_last) + ".")
    lines.append("Crit does not enter the tank DTPS/EHP/TTL formulas at all (it is threat/damage/solo value, not modeled here).")
    lines.append("Partial trades (4, 6, 8, 10 augments) keep some Defense; TTL/EHP scale with the same direction.")
    return "\n".join(lines)


@lru_cache(maxsize=1)
def alacrity_report():
    quanta = manifold.alacrity_quanta()
    q14 = next((q for q in quanta if abs(q["gcd"] - 1.4) < 1e-9), None)
    need14 = q14["rating"] if q14 else None
    max_aug = 14 * 147
    max_pct = formulas.alacrity_pct(max_aug)
    max_gcd = formulas.gcd_seconds(max_pct)
    zeal_aug = 5 * 147
    zeal_pct = formulas.alacrity_pct(zeal_aug) + 0.05
    zeal_gcd = formulas.gcd_seconds(zeal_pct)
    lines = ["=== ALACRITY / GCD (level 85) ===",
             f"GCD tiers: " + ", ".join(f"{q['gcd']:.1f}s={int(q['rating']) if q['rating'] else '>cap'}" for q in quanta),
             f"1.4 s GCD needs {int(need14)} Alacrity Rating (7.143%).",
             f"14 augments x 147 = {max_aug:,} max Alacrity Rating -> {max_pct*100:.2f}% -> GCD {max_gcd:.1f} s: "
             "the 10-tank-piece + 14-augment fixed-stat pool CANNOT reach 1.4 s without guild Zeal.",
             f"Tank_14GCD uses Alacrity 2,182 from the same engine-preset alac source as TANK_BUILD's 2,322 (GCD 1.4 s).",
             f"Legal 1.4 s with guild Zeal (+5% alacrity): 5 augments = {zeal_aug} rating -> {zeal_pct*100:.2f}% -> GCD {zeal_gcd:.1f} s "
             "(Tank_14GCD_Zeal: 735 alac / 11,193 Def; Zeal is off in MM ops/PvP; without Zeal GCD 1.5 s).",
             "Other 1.4 s route (not in the 10-tank-piece pool): swap a tank piece for a DPS piece (848 DPS tertiary + Power), "
             "losing 987 Defense + 810 Shield/Absorb and dropping below the 9,870 floor."]
    return "\n".join(lines)


def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@lru_cache(maxsize=1)
def _tank_catalog():
    p = TANK_CAT / "index.json"
    return _load_json(p) if p.is_file() else None


def tank_catalog_report(spec_key=None):
    j = _tank_catalog()
    lines = ["=== TANK TREE CATALOG (docs/build_catalog) ==="]
    if not j:
        lines.append("Missing docs/build_catalog/index.json - run tools/scan_builds.py optimize.")
        return "\n".join(lines)
    cur = norm_spec(spec_key)
    lines.append(f"Source build: {j.get('build','?')} | fight: {j.get('fight_profile','?')}")
    lines.append("All 72 tank tree options modelled: steady mitigation applied; conditional/long-CD/utility options excluded.")
    lines.append("")
    for name, e in j.get("specs", {}).items():
        best = e.get("best_dtps", {})
        worst = e.get("worst_dtps", {})
        mark = "  <-- current spec" if name == cur else ""
        ch = " ".join(f"{k}:{v}" for k, v in (best.get("choices") or {}).items())
        lines.append(f"{name:<22} states {e.get('n_states')}/{e.get('n_combos')}  best {best.get('state')} "
                     f"DTPS {best.get('dtps',0):.1f} / TTL {best.get('ttl',0):.1f}s  [{ch}]{mark}")
        if best.get("state") != worst.get("state"):
            lines.append(f"    worst {worst.get('state')} DTPS {worst.get('dtps',0):.1f} / TTL {worst.get('ttl',0):.1f}s")
        if name == cur:
            sf = TANK_CAT / e.get("states_file", "")
            if sf.is_file():
                sj = _load_json(sf)
                for st in sj.get("states", []):
                    lines.append(f"    {st.get('id')} {st.get('label')} -> DTPS {st.get('dtps',0):.1f} / TTL {st.get('ttl',0):.1f}s")
            lines.append("    best tree state = column 1 in every tier; all columns 1 is Pareto-best (DTPS & TTL).")
    return "\n".join(lines)


@lru_cache(maxsize=1)
def _dps_index():
    p = DPS_CAT / "index.json"
    return _load_json(p) if p.is_file() else None


@lru_cache(maxsize=1)
def _mc_scan():
    p = DPS_CAT / "engine_mc_scan.json"
    return _load_json(p) if p.is_file() else None


def _delta_pct(base_mean, alt_mean):
    return (alt_mean / base_mean - 1.0) * 100.0 if base_mean else 0.0


def dps_heal_catalog_report(spec_key=None):
    idx = _dps_index()
    lines = ["=== DPS / HEAL BUILD CATALOG (docs/build_catalog_dps_heal) ==="]
    if not idx:
        lines.append("Missing docs/build_catalog_dps_heal/index.json - run tools/build_dps_heal_catalog.py.")
        return "\n".join(lines)
    specs = idx.get("specs", {})
    scan = _mc_scan() or {}
    scan_specs = scan.get("specs", {})
    cur = norm_spec(spec_key)
    if not cur or cur not in specs:
        lines.append(f"Catalog covers {len(specs)} specs; engine MC scan covers {len(scan_specs)} DPS specs "
                     f"(24 seeds x 120 s, all tier alternatives, DEFAULT_BUILD).")
        lines.append("Only Assassin/Deception and Shadow/Infiltration L43 swap survives independent-seed confirmation (+1.65%).")
        lines.append(MC_CORRECTION)
        lines.append("Healer note: engine tree passives are not applied for heal specs; the heal catalog is stat-level only.")
        return "\n".join(lines)
    e = specs[cur]
    role = e.get("role", "?")
    lines.append(f"Current discipline: {cur}  (role {role})")
    lines.append(f"Stat catalog: {e.get('n_combos')} tree combos -> {e.get('n_states')} stat states; "
                 f"flat-stat options modelled: {e.get('n_perf_options',0)} "
                 f"({', '.join(e.get('perf_options') or []) or 'none'}); non-flat options: {e.get('n_nonflat_options',0)}")
    f = DPS_CAT / e.get("file", "")
    if f.is_file():
        d = _load_json(f)
        groups = d.get("base_groups") or {}
        if groups:
            lines.append("  baseline stat groups: " + "; ".join(f"{k}: {', '.join(f'{v:g}' for v in vals)}" for k, vals in list(groups.items())[:6]))
        if role == "heal":
            lines.append("  Heal specs: engine does not apply tree passives (e.g. critical scanning); catalog is stat-level only.")
    s = scan_specs.get(cur)
    if s:
        cfg = s.get("configs", {})
        base = cfg.get("base", {})
        opt = s.get("optimized", {})
        bmean = base.get("mean", 0.0)
        changes = []
        bc = s.get("base_choices", {})
        oc = opt.get("choices", {})
        for lv in s.get("levels", []):
            if str(bc.get(lv)) != str(oc.get(lv)):
                changes.append(f"L{lv}: {bc.get(lv)}->{oc.get(lv)}")
        lines.append("")
        lines.append(f"Engine MC scan: {s.get('iterations')} seeds x {s.get('duration')} s (seed0 {s.get('seed0')}), stock rotation; DPS mean ± SE")
        lines.append(f"  base: {bmean:,.1f} ± {base.get('se',0):.1f} | combined 'optimized': {opt.get('mean',0):,.1f} ± {opt.get('se',0):.1f} "
                     f"({opt.get('delta_pct',0):+.2f}% ± {opt.get('se_diff_pct',0):.2f}) | significant: {'yes' if opt.get('significant') else 'no'} | "
                     f"changes: {', '.join(changes) or 'none'}")
        lines.append("  Per-tier alternatives (mean DPS, delta% vs base; baseline column omitted):")
        levels = s.get("levels", [])
        for lv in levels:
            key_base = str(bc.get(lv))
            alts = []
            for col in (1, 2, 3):
                if str(col) == key_base:
                    continue
                k = f"L{lv}:{col}"
                if k in cfg:
                    m = cfg[k]
                    alts.append(f"c{col} {m.get('mean',0):,.0f} ({_delta_pct(bmean, m.get('mean',0)):+.2f}% ±{m.get('se',0)/bmean*100:.2f})")
            if alts:
                lines.append(f"    L{lv} (base c{key_base}): " + "; ".join(alts))
        lines.append("  " + MC_CORRECTION)
    else:
        lines.append("No engine MC scan entry for this discipline (healer or unscanned); stat catalog only.")
    return "\n".join(lines)


_BONUS_LABELS = {
    "mastery": "Mastery", "endurance": "Endurance", "power": "Power",
    "force_damage_bonus": "Force damage", "tech_damage_bonus": "Tech damage",
    "melee_damage_bonus": "M/R damage", "ranged_damage_bonus": "Ranged damage",
    "force_critical_chance": "Force crit chance", "tech_critical_chance": "Tech crit chance",
    "melee_critical_chance": "M/R crit chance", "ranged_critical_chance": "Ranged crit chance",
    "force_critical_damage": "Force crit damage", "tech_critical_damage": "Tech crit damage",
    "melee_critical_damage": "M/R crit damage", "ranged_critical_damage": "Ranged crit damage",
    "damage_reduction_kinetic": "K/E DR", "damage_reduction_energy": "K/E DR",
    "damage_reduction_internal": "I/E DR", "damage_reduction_elemental": "I/E DR",
    "melee_defense": "M/R defense", "ranged_defense": "M/R defense",
    "force_defense": "F/T resist", "tech_defense": "F/T resist",
    "melee_glance_chance": "Shield chance (M/R)", "ranged_glance_chance": "Shield chance (M/R)",
    "force_glance_chance": "Shield chance (F/T)", "tech_glance_chance": "Shield chance (F/T)",
    "melee_glance_absorb": "Absorb (M/R)", "ranged_glance_absorb": "Absorb (M/R)",
    "force_glance_absorb": "Absorb (F/T)", "tech_glance_absorb": "Absorb (F/T)",
    "rtg_armor": "Armor rating", "damage_done_modifier_percentage": "Damage done",
    "healing_done_modifier_percentage": "Healing done",
    "healing_power_force": "Healing power", "healing_power_tech": "Healing power",
    "accuracy": "Accuracy", "melee_accuracy": "M/R accuracy", "ranged_accuracy": "Ranged accuracy",
    "force_accuracy": "Force accuracy", "tech_accuracy": "Tech accuracy",
    "force_force_max": "Force max", "force_force_regen_rate": "Force regen",
    "force_force_regen_rate_modifier_percentage": "Force regen rate",
    "abl_time_cooldown": "Ability cooldown", "abl_cost_force": "Force cost",
    "abl_cast_while_moving": "Cast while moving", "abl_time_casting": "Cast time",
    "abl_range_max": "Ability range", "eff_time_duration": "Effect duration",
    "eff_time_tick": "Effect tick interval", "instant_reduction_percentage": "Alacrity (instant)",
    "spell_casting_reduction_percentage": "Alacrity (cast)",
    "spell_channeling_reduction_percentage": "Alacrity (channel)",
}


def _bonus_label(stat):
    key = str(stat or "")
    if key in _BONUS_LABELS:
        return _BONUS_LABELS[key]
    if key.startswith("tag."):
        return key
    return key.replace("_", " ").strip().capitalize()


def _bonus_value(stat, value):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    key = str(stat or "").lower()
    pct_words = ("mastery", "endurance", "power", "damage", "crit", "dr", "defense", "resist",
                 "shield chance", "absorb", "healing power", "accuracy", "alacrity", "armor", "regen")
    pct = any(w in key for w in pct_words)
    if pct:
        return f"{v * 100:+.2f}%"
    return f"{v:+g}"


def _trigger_label(trig):
    s = str(trig or "").replace("_", " ")
    return s.strip()


def spec_bonus_report(spec_key, choices=None):
    """Readable always-on bonuses and triggered buff sources for the selected discipline."""
    cur = norm_spec(spec_key)
    lines = ["=== SELECTED DISCIPLINE: STAT BONUSES & BUFF SOURCES ===",
             f"Discipline: {cur}"]
    try:
        keys = spec_builds.spec_keys()
    except Exception as exc:
        lines.append(f"(discipline data files are missing from this build: {exc})")
        return "\n".join(lines)
    if not cur or cur not in keys:
        lines.append("(no discipline data for this selection)")
        return "\n".join(lines)
    try:
        r = spec_builds.resolve_build(cur, choices)
    except Exception as exc:
        lines.append(f"(could not resolve discipline data: {exc})")
        return "\n".join(lines)
    picked = r.get("choices") or {}
    if picked:
        parts = []
        for lv in sorted(picked, key=lambda x: int(x)):
            o = picked[lv]
            parts.append(f"L{lv}: {o.get('name') or o.get('fqn')}")
        lines.append("Tree choices: " + "; ".join(parts))
    lines.append("")
    lines.append("Always-on bonuses (class passives + selected tree talents):")
    grouped = {}
    for src in r.get("sources") or []:
        entry = src.get("entry") or "?"
        origin = src.get("origin") or "passive"
        stat = src.get("stat")
        try:
            val = float(src.get("value") or 0.0)
        except (TypeError, ValueError):
            continue
        key = (entry, origin)
        bucket = grouped.setdefault(key, {})
        label = _bonus_label(stat)
        # collapse categories that share a display label (e.g. kinetic+energy DR) without double-counting
        if label not in bucket or abs(val) > abs(bucket[label]):
            bucket[label] = val
    if not grouped:
        lines.append("  (none resolved)")
    for (entry, origin), stats in sorted(grouped.items(), key=lambda kv: (kv[0][0].lower(), kv[0][1])):
        parts = [f"{label} {_bonus_value(label, val)}"
                 for label, val in sorted(stats.items(), key=lambda kv: kv[0].lower())
                 if abs(val) > 1e-12]
        if parts:
            lines.append(f"  {entry} ({origin}): " + "; ".join(parts))
    lines.append("")
    lines.append("Triggered / maintained buffs (not counted in always-on totals above):")
    bg = {}
    for b in r.get("buffs") or []:
        entry = b.get("entry") or "?"
        stat = b.get("stat")
        try:
            val = float(b.get("value") or 0.0)
        except (TypeError, ValueError):
            continue
        info = bg.setdefault(entry, {"stats": {}, "dur": set(), "stacks": set(),
                                     "triggers": set(), "kinds": set(), "ability": set()})
        label = _bonus_label(stat)
        if label not in info["stats"] or abs(val) > abs(info["stats"][label]):
            info["stats"][label] = val
        if b.get("duration"):
            info["dur"].add(float(b["duration"]))
        if b.get("max_stack"):
            info["stacks"].add(int(b["max_stack"]))
        if b.get("kind"):
            info["kinds"].add(str(b["kind"]))
        for t in b.get("trigger") or []:
            info["triggers"].add(_trigger_label(t))
        ab = b.get("ability_spec")
        if ab:
            info["ability"].add(str(ab).split(".")[-1].replace("_", " "))
    if not bg:
        lines.append("  (none resolved)")
    for entry in sorted(bg, key=lambda x: x.lower()):
        info = bg[entry]
        parts = [f"{label} {_bonus_value(label, val)}"
                 for label, val in sorted(info["stats"].items(), key=lambda kv: kv[0].lower())
                 if abs(val) > 1e-12]
        extras = []
        if info["dur"]:
            extras.append("duration " + "/".join(f"{d:g}s" for d in sorted(info["dur"])))
        if info["stacks"]:
            extras.append("max " + "/".join(f"{n}" for n in sorted(info["stacks"])) + " stacks")
        if info["kinds"]:
            extras.append("kind " + "/".join(sorted(info["kinds"])))
        if info["ability"]:
            extras.append("from " + ", ".join(sorted(info["ability"])[:3]))
        if info["triggers"]:
            extras.append("trigger: " + ", ".join(sorted(info["triggers"])[:4]))
        lines.append(f"  {entry}: " + "; ".join(parts) + (" — " + ", ".join(extras) if extras else ""))
    act = len(r.get("actives") or [])
    if act:
        lines.append(f"  ({act} active/cooldown/utility entries also resolved and listed in the tree descriptions; not all are always-on.)")
    return "\n".join(lines)


def build_analysis_text(build, spec_key=None, choices=None):
    """Spec-aware text for the Build tab's 'Build analysis' sub-tab."""
    b = builds.normalize_build(build or {})
    s = formulas.sheet_from_build(b)
    cur = norm_spec(spec_key)
    lines = [
        "BUILD ANALYSIS",
        f"Current build: Mastery {s.get('mastery_eff',0):,.0f} / Power {s.get('power',0):,.0f} / F-T {s.get('ft_power',0):,.0f} | "
        f"Crit {b.get('Critical Rating',0):,} ({s['crit_chance']*100:.2f}%) | Alac {b.get('Alacrity Rating',0):,} ({s['alacrity']*100:.2f}% -> GCD {s['gcd']:.1f} s) | "
        f"Acc {s.get('accuracy_total',1.0)*100:.2f}% | Def {b.get('Defense Rating',0):,} / Shield {b.get('Shield Rating',0):,} / Absorb {b.get('Absorb Rating',0):,}",
        f"Current discipline: {cur or '(none selected - pick one in the Discipline box)'}",
        "",
    ]
    if cur:
        lines.append(spec_bonus_report(cur, choices))
        lines.append("")
        if spec_builds.tank_preset_for_spec(cur):
            lines.append(tank_catalog_report(cur))
        else:
            lines.append(dps_heal_catalog_report(cur))
    else:
        lines.append("Pick a discipline above to see its stat bonuses and buff sources.")
    return "\n".join(lines)
