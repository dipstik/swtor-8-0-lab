"""Ground-up build explorer: permute the 8.0 talent tree (8 tiers x 3 options) per spec.

Uses lab.spec_builds.tank_profile_from_build to map each choice combination to tank profile
fields, then evaluates tank.dtps on the given gear build + fight profile.  Combinations that
resolve to the same profile signature are collapsed (utility options with no modelled stats),
so 6,561 permutations collapse to a handful of distinct performance states.

Usage (CLI): python tools/explore_builds.py "Assassin/Darkness" [--choices-exit]
"""
import itertools

from lab import builds as _builds, spec_builds, tank, tree_options


def _choice_combos(spec_key, tiers=None):
    rows = spec_builds.choice_rows(spec_key)
    levels = sorted(rows) if tiers is None else list(tiers)
    cols = [[o["column"] for o in rows[l]] for l in levels]
    for combo in itertools.product(*cols):
        yield dict(zip(levels, combo))


def _prof_sig(overrides):
    return tuple(sorted((k, round(float(v), 6)) for k, v in overrides.items()))


def explore(spec_key, build=None, fight_profile=None, presets=None, tiers=None, max_rows=12):
    """Permutes the tree by additive option deltas (fast).

    For each tier option, its override delta vs the all-column-1 baseline is computed once with
    spec_builds.tank_profile_from_build; tiers whose options all match the baseline are fixed.
    Combination states = baseline + sum of chosen option deltas (flat sums and the explicit
    active fields are additive in the mapping).  states carry full choices (non-branch tiers = 1).
    """
    build = build or _builds.TANK_BUILD
    rows = spec_builds.choice_rows(spec_key)
    levels = sorted(rows) if tiers is None else list(tiers)
    default = {l: 1 for l in levels}
    base_ov = spec_builds.tank_profile_from_build(spec_key, default)

    def delta(a, b):
        d = {}
        for k in set(a) | set(b):
            v = float(b.get(k, 0.0)) - float(a.get(k, 0.0))
            if abs(v) > 1e-12:
                d[k] = v
        return d

    branches = []
    # every tree option must be classified in lab/tree_options.py
    missing, n_opts = tree_options.all_covered(spec_key, rows)
    unmapped = [{"level": lvl, "column": o["column"], "name": o["name"]}
                for lvl in levels for o in rows[lvl] if o["name"] in missing]
    for lvl in levels:
        opts = []
        for opt in rows[lvl]:
            col = opt["column"]
            if col == 1:
                opts.append((col, {}))
                # still check whether col 1 has an unmodelled stat effect
            ov = spec_builds.tank_profile_from_build(spec_key, {**default, lvl: col}) if col != 1 else base_ov
            dl = delta(base_ov, ov)
            if dl:
                opts.append((col, dl))
        if len(opts) > 1:
            branches.append((lvl, opts))
    # combos over branch tiers only; fixed tiers stay at column 1
    seen = {}
    n = 0
    grids = [[(lvl, col, dl) for col, dl in opts] for lvl, opts in branches]
    if not branches:
        combos = [()]
    else:
        combos = itertools.product(*grids)
    for combo in combos:
        n += 1
        choices = dict(default)
        ov = dict(base_ov)
        for lvl, col, dl in combo:
            choices[lvl] = col
            for k, v in dl.items():
                ov[k] = round(ov.get(k, 0.0) + v, 6)
        sig = _prof_sig(ov)
        if sig in seen:
            continue
        prof = dict(tank.DEFAULT_PROFILE)
        prof.update(spec_builds.TANK_MODEL_PARAMS.get(spec_key, {}))
        if presets:
            prof.update(presets)
        if fight_profile:
            prof.update(fight_profile)
        prof.update(ov)
        res = tank.dtps(build, prof)
        seen[sig] = {
            "choices": choices,
            "label": " ".join(f"L{l}:{c}" for l, c in sorted(choices.items())),
            "overrides": ov,
            "dtps": res["dtps"], "squish": res["squish"], "ttl": res["ttl"], "ehp": res["ehp"],
            "health": res["health"],
        }
    states = list(seen.values())
    states.sort(key=lambda s: s["dtps"])
    total_combos = 1
    for lvl in levels:
        total_combos *= len(rows[lvl])
    return {"spec": spec_key, "n_combos": total_combos, "n_branch_tiers": len(branches),
            "n_states": len(states), "states": states, "unmapped": unmapped,
            "n_options": n_opts, "categories": tree_options.categories(spec_key),
            "top_dtps": states[:max_rows],
            "top_ttl": sorted(states, key=lambda s: -s["ttl"])[:max_rows]}


def _has_raw_effect(spec_key, opt):
    """True when the tree option's entries carry stat rows that the tank mapping does not use."""
    d = spec_builds.load_spec(spec_key)
    for fq in opt.get("fqns") or [opt.get("fqn")]:
        e = d["entries"].get(fq) or {}
        if e.get("stats") or e.get("meta_stats") or e.get("stack_charges"):
            return True
    return False


def states_text(res, top=6):
    lines = [f"{res['spec']}: {res['n_combos']} tree combinations -> {res['n_states']} distinct tank states"]
    for tag, rows in (("best DTPS", sorted(res["states"], key=lambda s: s["dtps"])[:top]),
                      ("best TTL", sorted(res["states"], key=lambda s: -s["ttl"])[:top])):
        lines.append(f"  {tag}:")
        for s in rows:
            lines.append(f"    DTPS {s['dtps']:>8,.1f}  TTL {s['ttl']:>6.1f} s  HP {s['health']:>9,.0f}  [{s['label']}]")
    cats = res.get("categories") or {}
    lines.append("  options classified: " + ", ".join(f"{k} {v}" for k, v in sorted(cats.items())))
    if res.get("unmapped"):
        lines.append("  UNCLASSIFIED options: " +
                     ", ".join(f"L{u['level']}c{u['column']} {u['name']}" for u in res["unmapped"]))
    return "\n".join(lines)
