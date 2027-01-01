"""Gear target suggestions that account for guild buffs (Zeal +5% alacrity, Fortune +5% crit).

Guild set bonuses (4-perk sets) are NOT active in PvP or Master Mode Operations; they are off by
default everywhere, with checkboxes in the Tank and Parse Compare tabs.  This module shows the
targets with and without Zeal / Fortune so people building for HM ops (or PvP with its own
assumptions) can see the rating breakpoints.
"""
from lab import formulas


def _alac_cap():
    return formulas.CURVES["alacrity"][0]


def alacrity_gcd_targets(level=85):
    """Rating needed for each 0.1 s GCD tier (1.5 s base), without and with guild Zeal (+5%)."""
    rows = []
    curve = formulas._curve("alacrity")
    cap = _alac_cap()
    for gcd_target in (1.4, 1.3, 1.2, 1.1, 1.0):
        need = 1.5 / gcd_target - 1.0
        need_zeal = max(0.0, need - 0.05)
        feasible = need < cap * 0.999999
        feasible_zeal = need_zeal < cap * 0.999999
        r_no = formulas.rating_for(need, *curve, level=level) if feasible else None
        r_zeal = formulas.rating_for(need_zeal, *curve, level=level) if feasible_zeal else None
        if r_no is not None and r_zeal is None:
            r_zeal = 0.0
        saved = (r_no - r_zeal) if (r_no is not None and r_zeal is not None) else None
        rows.append({"gcd": gcd_target, "alac_pct": need, "alac_pct_zeal": need_zeal,
                     "rating_no_guild": r_no, "rating_zeal": r_zeal, "saved_rating": saved,
                     "feasible": feasible, "feasible_zeal": feasible_zeal})
    return rows


def guild_effect(sheet, guild=True):
    """Sheet numbers with/without guild Zeal (+5% alacrity) and Fortune (+5% crit)."""
    alac = float(sheet.get("alacrity", 0.0)) + (0.05 if guild else 0.0)
    crit = float(sheet.get("crit_chance", 0.0)) + (0.05 if guild else 0.0)
    return {"alacrity": alac, "gcd": formulas.gcd_seconds(alac),
            "crit_chance": crit, "guild": bool(guild)}


def guild_suggestion_text(build, level=85):
    """Text block for the Build tab: current values + GCD targets with/without guild Zeal."""
    sheet = formulas.sheet_from_build(build)
    base = guild_effect(sheet, False)
    g = guild_effect(sheet, True)
    lines = ["", "GUILD BUFF OPTIONS (Zeal +5% alacrity, Fortune +5% crit; off by default, not in MM ops/PvP)",
             f"  Build now: alacrity {base['alacrity']*100:5.2f}% -> GCD {base['gcd']:.1f}s | "
             f"with Zeal {g['alacrity']*100:5.2f}% -> GCD {g['gcd']:.1f}s",
             f"  Build crit: {base['crit_chance']*100:5.2f}% -> with Fortune {g['crit_chance']*100:5.2f}%",
             "  Alacrity GCD targets (rating needed, level %d):" % level]
    for row in alacrity_gcd_targets(level):
        no = f"{row['rating_no_guild']:,.0f}" if row["rating_no_guild"] is not None else "above cap"
        ze = f"{row['rating_zeal']:,.0f}" if row["rating_zeal"] is not None else "above cap"
        sv = f" (-{row['saved_rating']:,.0f})" if row.get("saved_rating") else ""
        lines.append(f"    {row['gcd']:.1f}s  no guild {no:>10}  |  with Zeal {ze:>10}{sv}"
                     + ("" if row["feasible"] else "   [impossible without Zeal]"))
    r = float(sheet.get("alacrity_rating", 0.0))
    cur = formulas.alacrity_pct(r)
    nxt_no = next((row for row in alacrity_gcd_targets(level)
                   if row["rating_no_guild"] is not None and row["rating_no_guild"] > r),
                  None)
    nxt_g = next((row for row in alacrity_gcd_targets(level)
                  if row["rating_zeal"] is not None and row["rating_zeal"] > r), None)
    if nxt_no:
        lines.append(f"  Next GCD without guild: {nxt_no['gcd']:.1f}s needs {nxt_no['rating_no_guild']:,.0f} rating (+{nxt_no['rating_no_guild'] - r:,.0f})")
    if nxt_g:
        lines.append(f"  Next GCD with Zeal:      {nxt_g['gcd']:.1f}s needs {nxt_g['rating_zeal']:,.0f} rating (+{max(0.0, nxt_g['rating_zeal'] - r):,.0f})")
    return "\n".join(lines)
