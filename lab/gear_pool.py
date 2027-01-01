"""Gear slot pool models (8.0 "Masters of the Force" gearing) for tank, DPS and healer roles.

TANK (8.0 fixed-stat template, item rating 380 = ilvl 178):
  - Gear is fixed-stat in 8.0: no armoring/mod/enhancement slots. 10 pieces carry a tertiary
    (2 weapons + 5 armor + earpiece + 2 implants); waist/wrists have none.
  - Tank pieces carry Defense + Shield-or-Absorb; at IR 380 each full-budget tank piece gives
    **1,064 Defense** (replaces Power) + **876 tertiary**; the tertiary can be swapped
    Shield <-> Absorb per piece.  Values come from the 8.0 item-page anchors
    (352 Def 793 / tert 661; 412 Def 1,476 / tert 1,199; interpolated 380).
  - 14 augments (7.7/8.0 tier): 147 points into Defense / Shield / Absorb, a DPS tertiary
    (via the "Aug DPS" count) or 193 Endurance (the old "B mod" style endurance trade).

DPS / HEAL tertiary pools (8.0):
  - pool = build Critical + Alacrity + Accuracy rating total.
  - 10 tertiary pieces at 918 each + 14 augments at 147 each at IR 380 (11,238 units).
    Options per piece: DPS = Critical / Alacrity / Accuracy; Heal = Critical / Alacrity
    (healer gear cannot roll Accuracy).
    Augments: DPS = Critical / Alacrity / Accuracy; Heal = Critical / Alacrity / Power.

Values come from the 8.0 per-slot budget table (itm.gen.motf, ilvl 177-190 / rating 370-412)
and can be edited in gear_pool.json; keep group/option order.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POOL_PATH = ROOT / "gear_pool.json"
EDITION = "8.0.2"

DPS_STATS = ["Critical Rating", "Alacrity Rating", "Power"]
DUTY_KEYS = ["augment_dps"]

DEFAULT_POOL = {
    "_edition": EDITION,
    "_note": ("8.0 gearing (item rating 380): fixed-stat pieces, no mods/enhancements. Tank: 10 pieces "
              "x (Defense 1,064 + Shield/Absorb 876) + 14 augments x 147. DPS/heal: 10 tertiary pieces x 918 "
              "+ 14 augments x 147 = 11,238. Edit values for another item rating / patch; keep option order. "
              "'@DPS' resolves to the selected DPS tertiary stat."),
    "groups": [
        {"key": "piece", "label": "Tank pieces (10 tert)", "count": 10, "options": {
            "Shielder (Def+Shield)": {"Defense Rating": 1064, "Shield Rating": 876},
            "Abs (Def+Absorb)": {"Defense Rating": 1064, "Absorb Rating": 876}}},
        {"key": "augment", "label": "Augments", "count": 14, "options": {
            "Defense": {"Defense Rating": 147},
            "Shield": {"Shield Rating": 147},
            "Absorb": {"Absorb Rating": 147},
            "DPS (@DPS)": {"@DPS": 147},
            "Endurance": {"Endurance": 193}}},
    ],
}


def load_pool(path=None):
    p = Path(path) if path else POOL_PATH
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("_edition") == EDITION and data.get("groups"):
                return data
            # migrate a 6.0-format pool: keep a backup, write the 8.0 defaults
            backup = p.with_name(p.stem + "_6.0.json")
            if not backup.exists():
                backup.write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
        except Exception:
            pass
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(DEFAULT_POOL, indent=2), encoding="utf-8")
    return json.loads(json.dumps(DEFAULT_POOL))


def _resolve(stats, dps_stat):
    out = {}
    for k, v in stats.items():
        key = dps_stat if k == "@DPS" else k
        out[key] = out.get(key, 0.0) + float(v)
    return out


def _groups(pool):
    return {g["key"]: g for g in pool["groups"]}


def normalize_duty(duty=None):
    d = {k: 0 for k in DUTY_KEYS}
    for k, v in dict(duty or {}).items():
        if k in d:
            d[k] = max(0, int(v))
    return d


def totals_from_choices(pool, choices, dps_stat):
    """choices: {group_key: [count per option]} -> rating dict (defense/shield/absorb/power/dps)."""
    gmap = _groups(pool)
    totals = {}
    for key, counts in choices.items():
        g = gmap[key]
        opts = list(g["options"].values())
        for idx, cnt in enumerate(counts):
            if not cnt:
                continue
            for stat, val in _resolve(opts[idx], dps_stat).items():
                totals[stat] = totals.get(stat, 0.0) + val * cnt
    return totals


def config_to_ratings(pool, duty, k_shield, aug_counts, dps_stat):
    """Builds per-option choice counts for one point and its resolved rating totals.

    k_shield: how many of the tank pieces use the Shield option (rest Absorb).
    aug_counts: (defense, shield, absorb, dps) augment counts, summing to the augment count.
    """
    gmap = _groups(pool)
    duty = normalize_duty(duty)
    n_piece = gmap["piece"]["count"]
    n_aug = gmap["augment"]["count"]
    k = max(0, min(n_piece, int(k_shield)))
    vals = list(aug_counts) + [0] * max(0, 5 - len(aug_counts))
    a_d, a_s, a_a, a_dps = [max(0, int(x)) for x in vals[:4]]
    if a_d + a_s + a_a > n_aug:
        # clamp: take from absorb first, then shield, then defense
        over = a_d + a_s + a_a - n_aug
        take = min(a_a, over); a_a -= take; over -= take
        take = min(a_s, over); a_s -= take; over -= take
        take = min(a_d, over); a_d -= take
    rest = n_aug - (a_d + a_s + a_a)
    dps_used = max(0, min(int(duty["augment_dps"]), rest)) if duty["augment_dps"] else 0
    a_end = rest - dps_used
    choices = {"piece": [k, n_piece - k], "augment": [a_d, a_s, a_a, dps_used, a_end]}
    return choices, totals_from_choices(pool, choices, dps_stat)


def dps_additions(totals):
    return {"Power": int(round(totals.get("Power", 0.0))),
            "Critical Rating": int(round(totals.get("Critical Rating", 0.0))),
            "Alacrity Rating": int(round(totals.get("Alacrity Rating", 0.0)))}


def enumerate_configs(pool, duty=None, dps_stat="Critical Rating"):
    """All slot combinations for a duty config, deduplicated by (Defense, Shield, Absorb)."""
    gmap = _groups(pool)
    duty = normalize_duty(duty)
    n_piece = gmap["piece"]["count"]
    n_aug = gmap["augment"]["count"]
    aug_dps = min(n_aug, duty["augment_dps"])
    seen = {}
    out = []
    for k in range(n_piece + 1):
        for aug_d in range(n_aug - aug_dps + 1):
            for aug_s in range(n_aug - aug_dps - aug_d + 1):
                for aug_a in range(n_aug - aug_dps - aug_d - aug_s + 1):
                    aug_end = n_aug - aug_dps - aug_d - aug_s - aug_a
                    choices, totals = config_to_ratings(pool, duty, k, (aug_d, aug_s, aug_a, aug_dps, aug_end), dps_stat)
                    d = int(round(totals.get("Defense Rating", 0.0)))
                    s = int(round(totals.get("Shield Rating", 0.0)))
                    a = int(round(totals.get("Absorb Rating", 0.0)))
                    key = (d, s, a)
                    if key in seen:
                        continue
                    seen[key] = True
                    out.append({
                        "defense": d, "shield": s, "absorb": a, "pool": d + s + a,
                        "endurance": int(round(totals.get("Endurance", 0.0))),
                        "k_shield": k,
                        "augments": {"Defense": aug_d, "Shield": aug_s, "Absorb": aug_a, "DPS": aug_dps,
                                     "Endurance": aug_end},
                        "choices": choices,
                        "totals": totals,
                        "dps_add": dps_additions(totals),
                    })
    return out


def evaluate_points(build, profile, pool=None, duty=None, dps_stat="Critical Rating", score_mode="dtps"):
    """Attainable gear points scored with the closed-form tank model.

    score_mode "dtps": best = lowest damage taken;  "ttl": best = longest time to live
    (health / DTPS, so Endurance augments can be traded against mitigation).
    """
    from lab import tank
    pool = pool or load_pool()
    configs = enumerate_configs(pool, duty, dps_stat)
    base_build = dict(build)
    points = []
    for cfg in configs:
        b = dict(base_build)
        b["Defense Rating"] = cfg["defense"]
        b["Shield Rating"] = cfg["shield"]
        b["Absorb Rating"] = cfg["absorb"]
        b["Endurance"] = max(0, int(b.get("Endurance", 0) or 0) + cfg.get("endurance", 0))
        res = tank.dtps(b, profile)
        pt = dict(cfg)
        pt["dtps"] = res["dtps"]
        pt["squish"] = res["squish"]
        pt["sigma"] = res["sigma"]
        pt["ttl"] = res["ttl"]
        pt["ehp"] = res["ehp"]
        points.append(pt)
    if points:
        if score_mode == "ttl":
            best = max(points, key=lambda p: p["ttl"])
        else:
            best = min(points, key=lambda p: p["dtps"])
    else:
        best = None
    return {
        "points": points,
        "best": best,
        "duty": normalize_duty(duty),
        "dps_stat": dps_stat,
        "pool": pool,
        "score_mode": "ttl" if score_mode == "ttl" else "dtps",
    }


def nearest_point(points, x, y, x_key="defense", y_key="shield"):
    """Index of the attainable point nearest to (x, y). Defaults to the tank Defense/Shield keys."""
    best_i, best_d = None, None
    for i, p in enumerate(points):
        px = p.get(x_key, p.get("defense", p.get("x", 0)))
        py = p.get(y_key, p.get("shield", p.get("y", 0)))
        dd = (px - x) ** 2 + (py - y) ** 2
        if best_d is None or dd < best_d:
            best_i, best_d = i, dd
    return best_i


SHORT_NAMES = {"Defense Rating": "Def", "Shield Rating": "Shield", "Absorb Rating": "Absorb",
               "Critical Rating": "Crit", "Alacrity Rating": "Alac", "Accuracy Rating": "Acc",
               "Mastery": "Mastery", "Endurance": "Endurance", "Power": "Power",
               "Force-Tech Power": "F/T Power"}


def rating_pct(stat, rating):
    """Percentage that a rating alone produces at level 85 (character-sheet conventions)."""
    from lab import formulas
    r = float(rating or 0.0)
    if stat == "Defense Rating":
        return formulas.defense_pct(r) * 100.0
    if stat == "Shield Rating":
        return formulas.shield_pct(r) * 100.0
    if stat == "Absorb Rating":
        return formulas.absorb_pct(r) * 100.0
    if stat == "Critical Rating":
        return formulas.crit_rating_cc(r) * 100.0
    if stat == "Alacrity Rating":
        return formulas.alacrity_pct(r) * 100.0
    if stat == "Accuracy Rating":
        # accuracy total as on the sheet: 100% base + rating bonus + 1% hidden bonus
        return (1.0 + formulas.accuracy_pct(r) + formulas.HIDDEN_ACCURACY) * 100.0
    return None


def rating_text(stat, rating, digits=2, short=False):
    """'Defense 10,640 (16.35%)' style text; plain number for stats without a rating curve."""
    r = float(rating or 0.0)
    name = SHORT_NAMES.get(stat, stat.replace(" Rating", "")) if short else stat.replace(" Rating", "")
    pct = rating_pct(stat, r)
    if pct is None:
        return f"{name} {int(round(r)):,}"
    return f"{name} {int(round(r)):,} ({pct:.{digits}f}%)"


def breakdown_lines(pool, point, dps_stat="Critical Rating"):
    """Human-readable slot breakdown for a picked point."""
    choices = point["choices"]
    lines = []
    for g in pool["groups"]:
        key = g["key"]
        opts = list(g["options"].keys())
        counts = choices.get(key, [])
        parts = [f"{counts[i]} {opts[i]}" for i in range(len(opts)) if i < len(counts) and counts[i]]
        lines.append(f"{(g['label'] + ' x' + str(g['count'])):<30} " + ", ".join(parts))
    lines.append("Ratings: " + "  ".join([
        rating_text("Defense Rating", point["defense"]),
        rating_text("Shield Rating", point["shield"]),
        rating_text("Absorb Rating", point["absorb"])]) + f"  (pool {point['pool']:,})")
    totals = point.get("totals", {})
    extra = []
    if point.get("endurance"):
        extra.append(f"Endurance +{int(point['endurance']):,}")
    for k, v in totals.items():
        if k in ("Defense Rating", "Shield Rating", "Absorb Rating", "Endurance") or not v:
            continue
        pct = rating_pct(k, v)
        extra.append(f"{k.replace(' Rating', '')} +{int(round(v)):,}" + (f" ({pct:.2f}%)" if pct is not None else ""))
    lines.append("Other stats from augments: " + (", ".join(extra) if extra else "none"))
    return lines


# --------------------------------------------------------------------------- DPS / Heal
TERTIARY_ROLES = {
    "dps": {
        "stats": ["Critical Rating", "Alacrity Rating", "Accuracy Rating"],
        "groups": [
            {"key": "piece", "label": "Gear pieces (10 tert)", "count": 10, "units": 918,
             "options": ["Critical Rating", "Alacrity Rating", "Accuracy Rating"]},
            {"key": "augment", "label": "Augments", "count": 14, "units": 147,
             "options": ["Critical Rating", "Alacrity Rating", "Accuracy Rating"]},
        ],
    },
    "heal": {
        "stats": ["Critical Rating", "Alacrity Rating", "Power"],
        "groups": [
            {"key": "piece", "label": "Gear pieces (10 tert)", "count": 10, "units": 918,
             "options": ["Critical Rating", "Alacrity Rating"]},
            {"key": "augment", "label": "Augments", "count": 14, "units": 147,
             "options": ["Critical Rating", "Alacrity Rating", "Power"]},
        ],
    },
}

TERTIARY_POOL_STATS = ("Critical Rating", "Alacrity Rating", "Accuracy Rating")


def tertiary_total_units(role):
    return sum(g["count"] * g["units"] for g in TERTIARY_ROLES[role]["groups"])


def tertiary_pool(build, role="dps"):
    return int(round(sum(float(build.get(k, 0) or 0) for k in TERTIARY_POOL_STATS)))


def _allocations(options, count):
    if len(options) == 1:
        yield {options[0]: count}
        return
    head, rest = options[0], options[1:]
    for i in range(count + 1):
        for tail in _allocations(rest, count - i):
            d = {head: i}
            d.update(tail)
            yield d


def enumerate_tertiary(role="dps", pool=None):
    """All slot allocations of the build's tertiary pool, deduped by resulting ratings."""
    role = role.lower()
    spec = TERTIARY_ROLES[role]
    pool = float(pool if pool is not None else 0)
    total_units = float(tertiary_total_units(role))
    stats = spec["stats"]
    per_group = []
    for g in spec["groups"]:
        chunk = pool * g["units"] / total_units if total_units else 0.0
        allocs = []
        for alloc in _allocations(g["options"], g["count"]):
            vals = {s: int(round(alloc.get(s, 0) * chunk)) for s in stats}
            allocs.append((alloc, vals))
        per_group.append((g, chunk, allocs))

    seen = set()
    points = []

    def rec(gi, ratings, choices):
        if gi == len(per_group):
            key = tuple(ratings[s] for s in stats)
            if key in seen:
                return
            seen.add(key)
            points.append({"ratings": dict(ratings), "choices": {k: dict(v) for k, v in choices.items()},
                           "pool": int(sum(ratings[s] for s in stats))})
            return
        g, _chunk, allocs = per_group[gi]
        for alloc, vals in allocs:
            nr = {s: ratings.get(s, 0) + vals.get(s, 0) for s in stats}
            choices[g["key"]] = alloc
            rec(gi + 1, nr, choices)
        choices.pop(g["key"], None)

    rec(0, {s: 0 for s in stats}, {})
    return {"role": role, "pool": pool, "stats": stats,
            "chunks": {g["key"]: (pool * g["units"] / total_units if total_units else 0.0)
                       for g in spec["groups"]},
            "points": points}


def point_engine_stats(role, base_stats, point):
    """Engine stats dict for a gear point (DPS: replace tertiaries; Heal: Acc=0, Power += aug power)."""
    stats = {k: float(base_stats.get(k, 0) or 0) for k in
             ("Mastery", "Power", "Force-Tech Power", "Critical Rating", "Alacrity Rating", "Accuracy Rating")}
    role = role.lower()
    r = point["ratings"]
    if role == "dps":
        stats["Critical Rating"] = r.get("Critical Rating", 0)
        stats["Alacrity Rating"] = r.get("Alacrity Rating", 0)
        stats["Accuracy Rating"] = r.get("Accuracy Rating", 0)
    else:
        stats["Critical Rating"] = r.get("Critical Rating", 0)
        stats["Alacrity Rating"] = r.get("Alacrity Rating", 0)
        stats["Accuracy Rating"] = 0
        stats["Power"] = stats.get("Power", 0.0) + float(r.get("Power", 0))
    return stats


def breakdown_tertiary_lines(role, pool, point):
    """Human-readable slot breakdown for a DPS/heal gear point."""
    role = role.lower()
    spec = TERTIARY_ROLES[role]
    total_units = float(tertiary_total_units(role))
    lines = []
    for g in spec["groups"]:
        chunk = pool * g["units"] / total_units if total_units else 0.0
        alloc = point["choices"].get(g["key"], {})
        parts = [f"{alloc[s]} {s.replace(' Rating', '')}" for s in g["options"] if alloc.get(s)]
        lines.append(f"{(g['label'] + ' x' + str(g['count'])):<22} (chunk {chunk:,.0f}): " + ", ".join(parts))
    r = point["ratings"]
    lines.append("Ratings: " + "  ".join(rating_text(s, r.get(s, 0)) for s in spec["stats"]))
    return lines