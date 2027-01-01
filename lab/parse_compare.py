"""Tank build comparison for a parsed fight (Parse Compare tab domain layer, tkinter-free).

FightContext turns a parsed fight (lab.parse_ingest) into closed-form tank profiles:
  * weights by school from the Damage Received table (damage or hit share)
  * Dark Ward swing geometry from the logged auto-attack cadence of the main M/R K/E ability
  * boss pre-mitigation DPS calibrated so the 8.0 reference tank build (builds.TANK_BUILD with the
    parsed tank's class preset) takes exactly the parsed tank's measured DTPS - candidate builds
    are then ranked against a real fight instead of a generic 75/25 profile.
"""

from lab import builds, gear_pool, tank, spec_builds
from lab import parse_ingest as PI

ALL_TANK_PRESETS = [PI.PRESET_DARKNESS, PI.PRESET_IMMORTAL, PI.PRESET_SHIELDTECH]


class FightContext:
    """Closed-form fight profile anchored to a parsed tank's measured DTPS."""

    def __init__(self, parsed, weight_mode="damage", bland_share=None, ref_build=None):
        self.parsed = parsed
        self.weight_mode = weight_mode
        self.bland_share = bland_share
        self.preset = PI.preset_for_parse(parsed) or PI.PRESET_CUSTOM
        self.ref_build = builds.normalize_build(ref_build or builds.TANK_BUILD)
        self.weights = PI.fight_weights(parsed, weight_mode, bland_share)
        swing, hits, ab = PI.pick_swing(parsed)
        self.swing, self.hits, self.swing_ability = swing, hits, ab
        p1 = PI.fight_profile(parsed, self.preset, weight_mode, bland_share, boss_dps=1.0)
        _anchored, self.anchor = PI.anchor_profile(parsed, p1, self.ref_build)
        self.boss_dps = self.anchor["boss_dps"]

    def profile_for(self, preset_key=None, build_state=False, choices=None, guild_sets=False):
        preset_key = preset_key or self.preset
        prof = PI.fight_profile(self.parsed, preset_key, self.weight_mode, self.bland_share,
                                boss_dps=self.boss_dps)
        if build_state:
            sk = spec_builds.spec_key_for_preset(preset_key)
            if sk:
                prof.update(spec_builds.tank_profile_from_build(sk, choices))
        if guild_sets:
            prof["guild_zeal"] = 0.05
            prof["guild_fortune"] = 0.05
        return prof

    def reference_row(self):
        prof = self.profile_for(self.preset)
        return build_row(f"Parsed reference - {PI.PRESET_SHORT.get(self.preset, self.preset)}",
                         self.ref_build, prof, self.preset,
                         note=f"8.0 tank build (380) anchored to parsed {self.parsed.get('dtps', 0):,.0f} DTPS")


def build_row(label, build, profile, preset_key=None, note=""):
    """Evaluates one candidate build against a fight profile with the closed-form tank model."""
    res = tank.dtps(build, profile)
    eff = res["effective"]
    dw = eff.get("dark_ward")
    return {
        "label": label,
        "preset": preset_key or "",
        "build": dict(build),
        "dtps": res["dtps"],
        "squish": res["squish"],
        "ttl": res["ttl"],
        "ehp": res["ehp"],
        "health": res["health"],
        "sigma_pct": res["sigma"] * 100.0,
        "defense_pct": eff["defense"] * 100.0,
        "shield_pct": eff["shield"] * 100.0,
        "absorb_pct": eff["absorb"] * 100.0,
        "defense_rating": int(build.get("Defense Rating", 0) or 0),
        "shield_rating": int(build.get("Shield Rating", 0) or 0),
        "absorb_rating": int(build.get("Absorb Rating", 0) or 0),
        "endurance": int(build.get("Endurance", 0) or 0),
        "dark_ward_absorb": (dw["avg_absorb"] * 100.0) if dw else 0.0,
        "note": note,
    }


def class_compare_rows(base_build, ctx, presets=None, build_state=False, choices=None, guild_sets=False):
    """Build tab stats evaluated with each tank class preset (or 8.0 build state) on the fight profile."""
    base = builds.normalize_build(base_build)
    rows = []
    note = "Build tab stats + 8.0 build state" if build_state else "Build tab stats + this class preset"
    for key in (presets or ALL_TANK_PRESETS):
        prof = ctx.profile_for(key, build_state=build_state, choices=choices, guild_sets=guild_sets)
        row = build_row(PI.PRESET_SHORT.get(key, key), base, prof, key, note=note)
        rows.append(row)
    return rows


def build_from_gear_point(base_build, pt):
    """Build dict at an attainable gear-pool point (ratings + augment endurance + augment DPS stats)."""
    b = dict(builds.normalize_build(base_build))
    b["Defense Rating"] = int(pt.get("defense", 0))
    b["Shield Rating"] = int(pt.get("shield", 0))
    b["Absorb Rating"] = int(pt.get("absorb", 0))
    b["Endurance"] = int(b.get("Endurance", 0) or 0) + int(pt.get("endurance", 0) or 0)
    for k, v in (pt.get("dps_add") or {}).items():
        b[k] = max(0, int(b.get(k, 0) or 0) + int(v or 0))
    return b


def gear_pool_rows(base_build, ctx, preset_key=None, pool=None, duty=None, dps_stat="Critical Rating"):
    """Scores every attainable 8.0 tank gear split for the fight; returns best-DTPS & best-TTL rows.

    Returns {"n_points": int, "rows": [row, ...], "result": evaluate_points dict}.
    """
    preset_key = preset_key or ctx.preset
    prof = ctx.profile_for(preset_key)
    res = gear_pool.evaluate_points(base_build, prof, pool or gear_pool.load_pool(), duty, dps_stat,
                                    score_mode="dtps")
    pts = res.get("points") or []
    if not pts:
        return {"n_points": 0, "rows": [], "result": res}
    short = PI.PRESET_SHORT.get(preset_key, preset_key)
    best_d = min(pts, key=lambda p: p["dtps"])
    best_t = max(pts, key=lambda p: p["ttl"])
    out = []
    seen = set()
    for tag, pt in (("best DTPS", best_d), ("best TTL", best_t)):
        key = (pt["defense"], pt["shield"], pt["absorb"], pt.get("endurance", 0))
        if key in seen:
            continue
        seen.add(key)
        b = build_from_gear_point(base_build, pt)
        out.append(build_row(f"Gear pool {tag} - {short}", b, prof, preset_key,
                             note=f"End +{pt.get('endurance', 0):,}  /  {len(pts):,} points scored"))
    return {"n_points": len(pts), "rows": out, "result": res}


def rows_text(rows):
    """Comparison table (sorted by DTPS) for the UI."""
    rows_sorted = sorted(rows, key=lambda r: r["dtps"])
    lines = [f"{'Build':<46}{'DTPS':>9}{'TTL':>8}{'Def%':>7}{'Sh%':>6}{'Abs%':>7}{'End':>7}"]
    ref = None
    for r in rows_sorted:
        lines.append(f"{r['label'][:46]:<46}{r['dtps']:>9,.0f}{r['ttl']:>8.1f}"
                     f"{r['defense_pct']:>7.1f}{r['shield_pct']:>6.1f}{r['absorb_pct']:>7.1f}{r['endurance']:>7,}")
    if len(rows_sorted) >= 2:
        best = rows_sorted[0]
        worst = rows_sorted[-1]
        if worst["dtps"] > 0:
            lines.append("-" * 90)
            lines.append(f"lowest DTPS  {best['dtps']:>8,.0f}  ({best['label']})")
            lines.append(f"highest DTPS {worst['dtps']:>8,.0f}  ({worst['label']})")
            lines.append(f"  -> {100.0 * (worst['dtps'] - best['dtps']) / worst['dtps']:.1f}% less damage taken for the lowest-DTPS build")
    return "\n".join(lines)
