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

from lab import builds, formulas, manifold, tank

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


def build_analysis_text(build, spec_key=None):
    """Full text for the Build tab's 'Build analysis' sub-tab."""
    b = builds.normalize_build(build or {})
    s = formulas.sheet_from_build(b)
    cur = norm_spec(spec_key)
    lines = [
        "BUILD ANALYSIS",
        f"Current build: Def {b.get('Defense Rating',0):,} / Shield {b.get('Shield Rating',0):,} / Absorb {b.get('Absorb Rating',0):,} | "
        f"Crit {b.get('Critical Rating',0):,} ({s['crit_chance']*100:.2f}%) | Alac {b.get('Alacrity Rating',0):,} ({s['alacrity']*100:.2f}% -> GCD {s['gcd']:.1f} s)",
        f"Current discipline: {cur or '(none selected - pick one in the Discipline box)'}",
        "",
        tank_variants_report(),
        "",
        crit_trade_report(),
        "",
        alacrity_report(),
        "",
        tank_catalog_report(spec_key),
        "",
        dps_heal_catalog_report(spec_key),
    ]
    return "\n".join(lines)
