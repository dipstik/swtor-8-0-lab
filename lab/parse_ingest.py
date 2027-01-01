"""Parsely parse-page ingestion (domain layer, tkinter-free).

Extracts from a saved Parsely parse-view HTML (or an already-fetched HTML string):
  * overview meta (point of view, class/discipline, gear rating, duration, APM)
  * the Damage Received table (total + per ability: hits, damage, DTPS, avoidance %, ...)
  * the Log View rows involving the viewed player -> per-ability hit cadence from bosses
    (activations, hits per activation, interval stats, dodge/shield/resist outcomes)

and turns the fight into a closed-form tank profile (weights by school + swing geometry for
Dark Ward) that the Tank model / the Parse Compare tab can evaluate candidate builds against.

Damage-type buckets follow the lab's incoming-profile convention:
    kw  M/R kinetic/energy  -> kw_named (110% accuracy boss abilities) / kw_bland (basic swings)
    kf  F/T kinetic/energy
    ef  F/T internal/elemental
    ew  M/R internal/elemental
Parsely's "God" untyped rows (e.g. Nightmare Twin Attack, Turret Shot) are counted as kw_named
when they were avoided/shielded like melee hits (they are not a lab bucket).
"""

import re
import statistics as st
from collections import Counter, defaultdict, OrderedDict

WEIGHT_KEYS = ["kw_named", "kw_bland", "kf", "ef", "ew"]

# Parsely class / discipline -> lab tank preset key (lab/tank.py TANK_PRESETS)
PRESET_DARKNESS = "Assassin / Darkness (Shadow / Kinetic Combat)"
PRESET_IMMORTAL = "Juggernaut / Immortal (Guardian / Defense)"
PRESET_SHIELDTECH = "Powertech / Shield Tech (Vanguard / Shield Specialist)"
PRESET_CUSTOM = "Custom (generic)"
PRESET_SHORT = {
    PRESET_DARKNESS: "Sin/Shadow Darkness",
    PRESET_IMMORTAL: "Jugg/Guardian Immortal",
    PRESET_SHIELDTECH: "PT/Vanguard Shield Tech",
    PRESET_CUSTOM: "Custom (generic)",
}
_CLASS_TO_PRESET = {
    "assassin": PRESET_DARKNESS, "shadow": PRESET_DARKNESS,
    "juggernaut": PRESET_IMMORTAL, "guardian": PRESET_IMMORTAL,
    "powertech": PRESET_SHIELDTECH, "vanguard": PRESET_SHIELDTECH,
}
TANK_DISCIPLINES = {
    "darkness", "kinetic combat", "immortal", "defense", "shield tech", "shield specialist",
}
_BASIC_ATTACK_RE = re.compile(r"^(melee|ranged) attack\b", re.I)


def _cell(c):
    import html as H
    return H.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c))).strip()


def _num(x, default=0.0):
    try:
        return float(str(x).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def _dur_seconds(txt):
    m = re.match(r"\s*(?:(\d+)m\s*)?([\d.]+)s", str(txt or ""))
    if not m:
        return 0.0
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def bucket_of(type_str):
    """Damage-type bucket for a Parsely 'Type' cell ('Energy (Melee)', 'Internal (Force)', ...)."""
    t = str(type_str or "").lower()
    if "god" in t:
        return "god"
    if "melee" in t or "ranged" in t:
        return "kw" if ("kinetic" in t or "energy" in t) else "ew"
    if "force" in t or "tech" in t:
        return "kf" if ("kinetic" in t or "energy" in t) else "ef"
    # un-suffixed rows (e.g. "Kinetic", "Elemental"): internal/elemental -> ef, K/E -> kf
    return "ef" if ("internal" in t or "elemental" in t) else "kf"


def parse_view_parts(url):
    """Extracts (log_id, entry, pov) from a Parsely /parser/view/... URL, or None."""
    m = re.search(r"parsely\.io/parser/view/(\d+)/(\d+)/(\d+)", str(url or ""))
    if not m:
        m = re.search(r"/parser/view/(\d+)/(\d+)/(\d+)", str(url or ""))
    return m.groups() if m else None


def _tables(seg):
    out = []
    for tb in re.findall(r"<table[^>]*>(.*?)</table>", seg, re.S):
        trs = re.findall(r"<tr[^>]*>(.*?)</tr>", tb, re.S)
        if not trs:
            continue
        header = [_cell(c).lower() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", trs[0], re.S)]
        rows = []
        for rw in trs[1:]:
            cs = [_cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", rw, re.S)]
            if len(cs) >= len(header):
                rows.append(dict(zip(header, cs[:len(header)])))
        out.append({"header": header, "rows": rows})
    return out


def _pane(html, pane_id):
    i = html.find('id="%s"' % pane_id)
    if i == -1:
        return ""
    j = html.find('class="tab-pane', i + 8)
    return html[i:j] if j != -1 else html[i:]


def _parse_log_events(seg):
    events = []
    for rw in re.findall(r"<tr[^>]*>(.*?)</tr>", seg, re.S):
        cs = [_cell(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", rw, re.S)]
        if len(cs) == 6:
            events.append(cs)
    return events


_EFF_DMG_RE = re.compile(r"Damage \((.*)\)\s*<([\d.]+)>")
_EFF_HEAL_RE = re.compile(r"Heal \(([\d.]+)\*?\)")


def _tsec(ts):
    try:
        hh, mm, ss = str(ts).split(":")
        return int(hh) * 3600 + int(mm) * 60 + float(ss)
    except (ValueError, AttributeError):
        return None


def _name_of(cell):
    """'Player Name 689086195590844' -> 'Player Name'."""
    return re.sub(r"\s*\d+$", "", str(cell or "")).strip()


def _outcome(inner):
    low = inner.lower()
    for flag in ("dodge", "miss", "parry", "resist", "deflect", "immune", "shield"):
        if ("-" + flag) in low:
            return "shielded" if flag == "shield" else flag
    return "hit"


def _cadence(events, player):
    """Per boss ability: hit rolls aimed at the player (avoid/shield outcomes, burst intervals)."""
    by = defaultdict(list)
    for ts, el, src, tgt, act, eff in events:
        if _name_of(tgt) != player or _name_of(src) == player:
            continue
        if "Damage (" not in eff:
            continue
        m = _EFF_DMG_RE.search(eff)
        if not m:
            continue
        inner, raw = m.group(1), _num(m.group(2))
        toks = inner.split()
        taken = _num(toks[0].rstrip("*")) if toks else 0.0
        ab = re.search(r"\(([\d.]+) absorbed\)", inner)
        absorbed = _num(ab.group(1)) if ab else 0.0
        ability = _name_of(act) or "?"
        by[ability].append({"t": _tsec(ts), "taken": taken, "raw": raw, "absorbed": absorbed,
                            "outcome": _outcome(inner)})
    rows = []
    for ability, evs in by.items():
        ts = sorted(x["t"] for x in evs if x["t"] is not None)
        acts = []
        for t in ts:
            if acts and t - acts[-1][-1] <= 0.05:
                acts[-1].append(t)
            else:
                acts.append([t])
        at = [a[0] for a in acts]
        iv = [round(at[k + 1] - at[k], 3) for k in range(len(at) - 1)]
        iv_sorted = sorted(iv)
        med = st.median(iv) if iv else None
        regular = [x for x in iv if med is None or x <= med * 1.25]
        oc = Counter(x["outcome"] for x in evs)
        tot = len(evs) or 1
        avoided = sum(oc.get(k, 0) for k in ("dodge", "miss", "parry", "resist", "deflect", "immune"))
        rows.append({
            "ability": ability,
            "hits": len(evs),
            "activations": len(acts),
            "hits_per_activation": round(len(evs) / max(1, len(acts)), 2),
            "interval_median": round(med, 3) if med is not None else None,
            "interval_regular": round(st.mean(regular), 3) if regular else None,
            "interval_min": iv_sorted[0] if iv_sorted else None,
            "interval_max": iv_sorted[-1] if iv_sorted else None,
            "n_intervals": len(iv),
            "outcomes": dict(oc),
            "avoided_pct": round(100.0 * avoided / tot, 1),
            "shielded_pct": round(100.0 * oc.get("shielded", 0) / tot, 1),
            "absorbed": round(sum(x["absorbed"] for x in evs), 0),
            "damage_taken": round(sum(x["taken"] for x in evs), 0),
        })
    rows.sort(key=lambda r: -r["hits"])
    return rows


def parse_html(html_text):
    """Parses a Parsely parse-view page into a structured fight report dict."""
    html = str(html_text or "")
    if 'id="damage-received"' not in html or 'id="logview"' not in html:
        raise ValueError("Not a Parsely parse view page (missing damage-received / log view).")

    rec = {"source": "parsely"}

    # ---- overview: meta table (Point of View | Type | Gear Rating | Start | End | Duration | APM)
    ov_tables = _tables(_pane(html, "overview"))
    meta = ov_tables[0]["rows"][0] if ov_tables and ov_tables[0]["rows"] else {}
    pov = meta.get("point of view", "")
    typ = meta.get("type", "")
    rec["player"] = _name_of(pov)
    rec["type"] = typ
    if "/" in typ:
        cls, disc = [x.strip() for x in typ.split("/", 1)]
    else:
        cls, disc = typ.strip(), ""
    rec["cls"] = cls
    rec["discipline"] = disc
    rec["gear"] = meta.get("gear rating", "")
    rec["start"] = meta.get("start", "")
    rec["end"] = meta.get("end", "")
    rec["duration_txt"] = meta.get("duration", "")
    rec["duration_s"] = _dur_seconds(rec["duration_txt"])
    rec["apm"] = meta.get("apm", "")

    # ---- damage received pane: total row + per-ability rows + boss name heading
    pane = _pane(html, "damage-received")
    heads = [_cell(x) for x in re.findall(r"<h\d[^>]*>(.*?)</h\d>", pane, re.S)]
    rec["boss_heading"] = heads[1] if len(heads) > 1 else ""
    rec["sources_title"] = rec["boss_heading"]
    # the boss heading sometimes carries a "(N)" add count; keep raw + stripped name
    rec["boss"] = re.sub(r"\s*\(\d+\)\s*$", "", rec["boss_heading"]).strip()
    dr_tables = _tables(pane)
    total_row = None
    src_rows = []
    windows = []
    for tb in dr_tables:
        hdr = tb["header"]
        if "action" in hdr and "type" in hdr:
            # per-ability table (a second table repeats the rows with an "all" row: skip empty action)
            cand = [rw for rw in tb["rows"] if str(rw.get("action", "")).strip()]
            if len(cand) > len([x for x in src_rows if str(x.get("action", "")).strip()]):
                src_rows = cand
        elif "duration" in hdr and "dtps" in hdr and tb["rows"]:
            # 30-second window table: duration, damage, dtps, hits, crits, crit %, defense %, shield %, absorbed
            windows = tb["rows"]
        elif total_row is None and "hits" in hdr and "dtps" in hdr and "action" not in hdr:
            total_row = tb["rows"][0]
    if total_row is None:
        raise ValueError("Parsely parse has no damage-received total row (not a tank/damage-taken POV?).")

    def _int_row(d):
        return {
            "hits": int(_num(d.get("hits"))),
            "damage": _num(d.get("damage")),
            "dtps": _num(d.get("dtps")),
            "defense_pct": _num(d.get("defense %")),
            "shield_pct": _num(d.get("shield %")),
            "absorbed": _num(d.get("absorbed")),
            "normal_hits": int(_num(d.get("normal hits"))),
            "crit_hits": int(_num(d.get("crit hits"))),
            "crit_pct": _num(d.get("crit %")),
        }

    rec["dtps"] = _num(total_row.get("dtps"))
    rec["damage_taken"] = _num(total_row.get("damage"))
    rec["hits_taken"] = int(_num(total_row.get("hits")))
    rec["defense_pct"] = _num(total_row.get("defense %"))
    rec["shield_pct"] = _num(total_row.get("shield %"))
    rec["absorbed"] = _num(total_row.get("absorbed"))
    rec["dr_total"] = _int_row(total_row)
    rows = []
    for d in src_rows:
        act = d.get("action", "")
        typ_s = d.get("type", "")
        rows.append({
            "action": act,
            "type": typ_s,
            "bucket": bucket_of(typ_s),
            "hits": int(_num(d.get("hits"))),
            "damage": _num(d.get("damage")),
            "dtps": _num(d.get("dtps")),
            "avg_hit": _num(d.get("avg hit")),
            "min_hit": _num(d.get("min hit")),
            "max_hit": _num(d.get("max hit")),
            "defense_pct": _num(d.get("defense %")),
            "shield_pct": _num(d.get("shield %")),
            "absorbed": _num(d.get("absorbed")),
        })
    rows.sort(key=lambda r: -r["damage"])
    rec["rows"] = rows
    rec["windows"] = [{
        "duration": _num(w.get("duration")), "damage": _num(w.get("damage")),
        "dtps": _num(w.get("dtps")), "hits": int(_num(w.get("hits"))),
        "defense_pct": _num(w.get("defense %")), "shield_pct": _num(w.get("shield %")),
    } for w in windows]

    # ---- log view: events, cadence, heal/damage traces
    seg = _pane(html, "logview")
    events = _parse_log_events(seg)
    rec["events"] = len(events)
    rec["cadence"] = _cadence(events, rec["player"]) if events and rec["player"] else []
    rec["heal_events"] = sum(1 for e in events if "Heal (" in e[5] and _name_of(e[3]) == rec["player"])
    return rec


# --------------------------------------------------------------------------- fight weights / profile
def infer_bland_share(parsed):
    """Share of M/R K/E (kw) hits that come from basic auto-attacks ('Melee Attack'/'Ranged Attack')."""
    kw_hits = 0
    bland_hits = 0
    for r in parsed.get("rows", []):
        if r["bucket"] not in ("kw", "god"):
            continue
        kw_hits += r["hits"]
        if _BASIC_ATTACK_RE.match(r["action"]):
            bland_hits += r["hits"]
    return (bland_hits / kw_hits) if kw_hits else 0.0


def fight_weights(parsed, mode="damage", bland_share=None):
    """Fight damage-type weights for the tank profile (kw_named, kw_bland, kf, ef, ew).

    mode: 'damage' (share of damage taken, default) or 'hits' (share of hit rolls).
    bland_share: fraction of kw assigned to kw_bland (basic swings with 100% boss accuracy);
        None -> inferred from rows named 'Melee Attack'/'Ranged Attack'.
    """
    if bland_share is None:
        bland_share = infer_bland_share(parsed)
    bland_share = max(0.0, min(1.0, _num(bland_share, 0.0)))
    key = "damage" if str(mode).lower().startswith("dmg") or str(mode).lower().startswith("dam") else "hits"
    agg = {k: 0.0 for k in ("kw", "kf", "ef", "ew")}
    for r in parsed.get("rows", []):
        b = r["bucket"]
        if b == "god":
            b = "kw"
        if b not in agg:
            continue
        agg[b] += _num(r.get(key))
    tot = sum(agg.values())
    if tot <= 0:
        return {"kw_named": 0.0, "kw_bland": 0.75, "kf": 0.15, "ef": 0.10, "ew": 0.0}
    kw = agg["kw"] / tot
    return {
        "kw_named": kw * (1.0 - bland_share),
        "kw_bland": kw * bland_share,
        "kf": agg["kf"] / tot,
        "ef": agg["ef"] / tot,
        "ew": agg["ew"] / tot,
    }


def pick_swing(parsed):
    """Swing geometry for Dark Ward from the parse: main M/R K/E ability's burst cadence.

    Returns (swing_seconds, hits_per_swing, ability_name).  Chooses the kw ability with the most
    hit rolls that has a measured cadence; multi-hit bursts use their median activation interval
    and hits/activation, single-hit swings use the median hit interval.  Falls back to (3.08, 3.0).
    """
    rows_by_name = defaultdict(list)
    for r in parsed.get("rows", []):
        if r["bucket"] in ("kw", "god"):
            rows_by_name[r["action"]].append(r)
    cad = [c for c in parsed.get("cadence", []) if c["ability"] in rows_by_name]
    if not cad:
        return 3.08, 3.0, ""
    cad.sort(key=lambda c: (-c["hits"], -c.get("hits_per_activation", 1)))
    c = cad[0]
    hpa = max(1, int(round(c.get("hits_per_activation") or 1)))
    iv = c.get("interval_median") or c.get("interval_regular")
    dur = _num(parsed.get("duration_s"))
    if not iv and dur > 0:
        iv = dur / max(1, c["hits"])
    if not iv or iv <= 0.05:
        iv = 3.08
    return round(float(iv), 3), float(hpa), c["ability"]


def preset_for_parse(parsed):
    """Tank preset key for the parsed player's class (None if not a tank class)."""
    cls = str(parsed.get("cls", "")).strip().lower()
    return _CLASS_TO_PRESET.get(cls)


def preset_for_class(cls):
    return _CLASS_TO_PRESET.get(str(cls or "").strip().lower())


def is_tank_parse(parsed):
    return str(parsed.get("discipline", "")).strip().lower() in TANK_DISCIPLINES and preset_for_parse(parsed) is not None


def fight_profile(parsed, preset_key=None, weight_mode="damage", bland_share=None, boss_dps=None):
    """Closed-form tank profile (tank.PROFILE_FIELDS) for the parsed fight.

    Class preset fields (armor multiplier, passive/active bonuses, Dark Ward constants) come from
    tank.TANK_PRESETS[preset_key]; weights from fight_weights; dw_swing/dw_hits from pick_swing.
    boss_dps is the pre-mitigation boss DPS; pass None here and use anchor_profile() to calibrate.
    """
    from lab import tank
    preset_key = preset_key or preset_for_parse(parsed) or PRESET_CUSTOM
    prof = dict(tank.DEFAULT_PROFILE)
    prof.update(tank.TANK_PRESETS.get(preset_key, {}))
    prof["melee_model"] = 0.0
    prof.update(fight_weights(parsed, weight_mode, bland_share))
    swing, hits, _ability = pick_swing(parsed)
    prof["dw_swing"] = swing
    prof["dw_hits"] = hits
    prof["boss_dps"] = float(boss_dps) if boss_dps else 1.0
    return prof


def anchor_profile(parsed, profile, ref_build):
    """Calibrates profile['boss_dps'] so ref_build takes the parsed tank's DTPS under this profile.

    Returns (profile_copy, anchor_info) where anchor_info = {boss_dps, squish_ref, ref_dtps}.
    """
    from lab import tank
    p = {**tank.DEFAULT_PROFILE, **dict(profile or {})}
    p["boss_dps"] = 1.0
    squish_ref = tank.dtps(ref_build, p)["squish"]
    parsed_dtps = _num(parsed.get("dtps"))
    if squish_ref <= 0 or parsed_dtps <= 0:
        raise ValueError("Cannot anchor: parse has no DTPS or the reference build has zero squish.")
    boss_dps = parsed_dtps / squish_ref
    p["boss_dps"] = boss_dps
    return p, {"boss_dps": boss_dps, "squish_ref": squish_ref, "ref_dtps": parsed_dtps}


def summary_text(parsed):
    """Human-readable parse summary + damage-received table for the UI / reports."""
    lines = [
        f"PARSE  {parsed.get('player', '?')}  -  {parsed.get('type', '?')}  (gear rating {parsed.get('gear', '?')})",
        f"Boss   {parsed.get('boss_heading') or parsed.get('boss', '?')}",
        f"Fight  {parsed.get('duration_txt', '?')}  ({parsed.get('duration_s', 0):.1f} s)   APM {parsed.get('apm', '?')}",
        f"Taken  {parsed.get('damage_taken', 0):,.0f} damage over {parsed.get('hits_taken', 0)} rolls  ->  {parsed.get('dtps', 0):,.0f} DTPS",
        f"Rolls  avoided {parsed.get('defense_pct', 0):.1f}%  shielded {parsed.get('shield_pct', 0):.1f}%  absorbed {parsed.get('absorbed', 0):,.0f}",
        "-" * 78,
        f"{'Ability':<32}{'Type':<18}{'Hits':>5}{'DTPS':>9}{'Def%':>7}{'Sh%':>6}",
    ]
    for r in parsed.get("rows", [])[:18]:
        lines.append(f"{r['action'][:32]:<32}{r['type'][:18]:<18}{r['hits']:>5}{r['dtps']:>9,.0f}"
                     f"{r['defense_pct']:>7.1f}{r['shield_pct']:>6.1f}")
    return "\n".join(lines)


def cadence_text(parsed, min_hits=8):
    """Hit cadence table from the log view (boss abilities targeting the player)."""
    lines = [f"{'Ability':<28}{'Hits':>5}{'Acts':>5}{'H/a':>5}{'iv med':>7}{'avoid%':>7}{'shld%':>6}"]
    for c in parsed.get("cadence", []):
        if c["hits"] < min_hits:
            continue
        lines.append(f"{c['ability'][:28]:<28}{c['hits']:>5}{c['activations']:>5}{c['hits_per_activation']:>5.2f}"
                     f"{(c['interval_median'] if c['interval_median'] is not None else 0):>7.2f}"
                     f"{c['avoided_pct']:>7.1f}{c['shielded_pct']:>6.1f}")
    return "\n".join(lines)


def profile_text(profile, anchor=None, label=None):
    """Fight-profile summary text for the UI."""
    w = {k: _num(profile.get(k)) for k in WEIGHT_KEYS}
    tot = sum(w.values()) or 1.0
    lines = []
    if label:
        lines.append(label)
    lines.append("FIGHT PROFILE (closed-form tank weights)")
    lines.append("  " + " / ".join(f"{k} {w[k] / tot:.3f}" for k in WEIGHT_KEYS))
    lines.append(f"  boss_dps (pre-mitigation) {_num(profile.get('boss_dps')):,.0f}   "
                 f"swing {_num(profile.get('dw_swing')):.2f} s x {_num(profile.get('dw_hits')):.0f} hit(s)")
    if anchor:
        lines.append(f"  anchor: squish {anchor['squish_ref'] * 100:.2f}% -> parsed {anchor['ref_dtps']:,.0f} DTPS")
    return "\n".join(lines)
