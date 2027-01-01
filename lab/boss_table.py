"""Boss parse aggregation: swing timers, damage types and amounts from the 8.0 MM tank survey.

Reads docs/parses/8_0_mm_tank_survey.jsonl (21 tank-POV parses across 7 8.0 Master Mode bosses) and
aggregates per-boss / per-ability:
  * damage types (Parsely Type cells, normalized Kinetisch -> Kinetic) and lab school buckets
    (kw M/R K/E, kf F/T K/E, ef F/T I/E, ew M/R I/E, god untyped)
  * swing timers: activation interval median/regular mean, hits per activation, activations & rolls
  * amounts: total damage, damage share, average hit (landed), min/max hit, DTPS, absorbed/avoided/shielded
  * boss fractions by hits and by damage: kw/kf/ef/ew/god and melee/ranged/force/tech/untyped

Caveats:
  - Parsely "hits" are attack rolls (including dodged/parried/missed/resisted); damage is recorded
    damage taken from the Damage Received table.
  - Parsely Type labels occasionally disagree with ability names (e.g. Aivela & Esne "Ranged Attack" /
    "Polarized Ranged Attack" rows are typed Energy (Melee); "Pulse Fire" has both Melee and Ranged rows;
    "Crush the Weak" has Kinetic (Tech) and Elemental (Tech) rows; "Multi-Phase Shield" is untyped
    Kinetic/Kinetisch). Raw types are kept; delivery fractions follow the raw Type cell.
  - Timer values are activation-level cadence from the log (multi-hit bursts: hits per activation > 1);
    combined cadence is used when one action has multiple type rows.
"""
from collections import Counter, defaultdict
from functools import lru_cache
import json
import re
import statistics as st
import textwrap
from pathlib import Path

from lab.parse_ingest import bucket_of
from lab import builds, tank
from lab import parse_ingest as PI

ROOT = Path(__file__).resolve().parents[1]
SURVEY_PATH = ROOT / "docs" / "parses" / "8_0_mm_tank_survey.jsonl"
OUT_JSON = ROOT / "docs" / "parses" / "8_0_mm_boss_timers.json"
OUT_CSV = ROOT / "docs" / "parses" / "8_0_mm_boss_timers.csv"
OUT_MD = ROOT / "docs" / "parse_8_0_mm_boss_timers.md"

BUCKET_LABELS = {
    "kw": "M/R K/E",
    "kf": "F/T K/E",
    "ef": "F/T I/E",
    "ew": "M/R I/E",
    "god": "God/untyped",
}
DELIVERY_ORDER = ["melee", "ranged", "force", "tech", "god", "untyped"]
AVOID_OUTCOMES = ("dodge", "parry", "miss", "resist")
BASIC_ACTION_RE = re.compile(r"^(melee|ranged) attack\b", re.I)
REFERENCE_BUILD_LABEL = "8.0 tank build (380)"
PRE_METHOD = (
    "Estimated pre-mitigation = recorded Damage Received damage / reference tank model squish multiplier for its "
    "bucket (avoidance x shield/absorb x armor/passive DR), using builds.TANK_BUILD (gear 380) with the parsed "
    "tank's class preset, that parse's damage-bucket mix, basic-swing share and main swing geometry. God rows are "
    "treated as named M/R K/E and basic-named swings use the bland kw multiplier. Avoided rolls are grossed up via "
    "model avoidance. This is a model estimate, not a logged tooltip. Pre DPS = pre damage / fight duration "
    "(pooled); pre avg hit = pre damage / all hit rolls (average raw per roll, multi-hit bursts split per hit)."
)


def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v or "").replace(",", "").replace("%", "").strip()
    try:
        return float(s)
    except Exception:
        return 0.0


def norm_type(t):
    t = str(t or "").strip()
    if t.lower() == "kinetisch":
        return "Kinetic"
    return t or "Unknown"


def delivery_of(t):
    """Melee / ranged / force / tech / god / untyped from the Parsely Type cell's parenthetical."""
    tl = str(t or "").lower()
    if "(melee)" in tl:
        return "melee"
    if "(ranged)" in tl:
        return "ranged"
    if "(force)" in tl:
        return "force"
    if "(tech)" in tl:
        return "tech"
    if "god" in tl:
        return "god"
    return "untyped"


def duration_s(txt):
    m = re.match(r"(?:(\d+)m\s*)?([\d.]+)s", str(txt or ""))
    if not m:
        return 0.0
    return int(m.group(1) or 0) * 60 + float(m.group(2))


def load_survey(path=None):
    p = Path(path) if path else SURVEY_PATH
    out = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                out.append(json.loads(line))
    return out


def _frac(counter, total):
    return {k: (counter.get(k, 0.0) / total if total else 0.0) for k in counter}


def _aggregate_abilities(boss_rows):
    agg = {}
    for r in boss_rows:
        cad_map = r.get("abilities", {}) or {}
        dur = duration_s(r.get("duration_txt"))
        per_action = defaultdict(lambda: {"hits": 0.0, "damage": 0.0, "absorbed": 0.0, "dtps": 0.0,
                                         "min_hit": None, "max_hit": None, "types": Counter(), "rows": 0})
        for d in r.get("dr_rows", []):
            a = str(d.get("action", "") or "").strip()
            if not a:
                continue
            x = per_action[a]
            h = _num(d.get("hits")); dm = _num(d.get("damage")); ab = _num(d.get("absorbed"))
            x["hits"] += h; x["damage"] += dm; x["absorbed"] += ab; x["dtps"] += _num(d.get("dtps"))
            x["types"][norm_type(d.get("type"))] += h
            x["rows"] += 1
            mn = _num(d.get("min hit")); mx = _num(d.get("max hit"))
            if x["min_hit"] is None or mn < x["min_hit"]:
                x["min_hit"] = mn
            if x["max_hit"] is None or mx > x["max_hit"]:
                x["max_hit"] = mx
        for a, x in per_action.items():
            e = agg.setdefault(a, {
                "action": a, "parses": 0, "hits": 0.0, "damage": 0.0, "absorbed": 0.0, "dtps_values": [],
                "min_hit": None, "max_hit": None, "types": Counter(), "rows": 0,
                "cad_hits": 0.0, "activations": 0.0, "interval_medians": [], "interval_regular": [],
                "interval_min": [], "interval_max": [], "outcomes": Counter(), "cad_parses": 0,
            })
            e["parses"] += 1
            e["hits"] += x["hits"]; e["damage"] += x["damage"]; e["absorbed"] += x["absorbed"]
            e["dtps_values"].append(x["dtps"])
            e["types"].update(x["types"])
            e["rows"] += x["rows"]
            if x["min_hit"] is not None and (e["min_hit"] is None or x["min_hit"] < e["min_hit"]):
                e["min_hit"] = x["min_hit"]
            if x["max_hit"] is not None and (e["max_hit"] is None or x["max_hit"] > e["max_hit"]):
                e["max_hit"] = x["max_hit"]
            cad = cad_map.get(a)
            if cad:
                e["cad_parses"] += 1
                e["cad_hits"] += _num(cad.get("hits"))
                e["activations"] += _num(cad.get("activations"))
                for key, dst in (("interval_median", "interval_medians"), ("interval_regular_mean", "interval_regular"),
                                 ("interval_min", "interval_min"), ("interval_max", "interval_max")):
                    v = cad.get(key)
                    if v is not None:
                        e[dst].append(_num(v))
                e["outcomes"].update({k: int(_num(v)) for k, v in (cad.get("outcomes") or {}).items()})
    return agg


def _ability_record(e, boss_hits, boss_damage):
    outcomes = e["outcomes"]
    rolls = sum(outcomes.values())
    avoided = sum(outcomes.get(k, 0) for k in AVOID_OUTCOMES)
    avoided_pct = 100.0 * avoided / rolls if rolls else 0.0
    shielded_pct = 100.0 * outcomes.get("shielded", 0) / rolls if rolls else 0.0
    absorbed_pct = 100.0 * outcomes.get("absorbed", 0) / rolls if rolls else 0.0
    hits = e["hits"]; dmg = e["damage"]
    landed = hits * (1.0 - avoided_pct / 100.0) if rolls else hits
    avg_hit = dmg / landed if landed > 0 else 0.0
    acts = e["activations"] if e["activations"] > 0 else None
    hpa = (e["cad_hits"] / acts) if acts else (e["hits"] / max(1.0, e["parses"]))
    types = e["types"]
    type_list = [{"type": t, "hits": h, "share_hits": (h / hits if hits else 0.0)}
                 for t, h in sorted(types.items(), key=lambda kv: (-kv[1], kv[0]))]
    # damage-weighted bucket mix is computed from type rows? keep type->bucket hints; actual per-row damage
    # bucket mix is in the boss fraction; here derive from types by hits share (amounts per type not kept per row)
    bucket_votes = Counter()
    for t, h in types.items():
        bucket_votes[bucket_of(t)] += h
    primary_bucket = bucket_votes.most_common(1)[0][0] if bucket_votes else ""
    # Same convention as docs/parses/8_0_mm_boss_profiles.json: mean across parses of the
    # per-parse median interval / regular-interval mean (a single parse with phase gaps does not
    # dominate, while the per-parse median already ignores inner outliers).
    timer_med = st.mean(e["interval_medians"]) if e["interval_medians"] else None
    timer_reg = st.mean(e["interval_regular"]) if e["interval_regular"] else None
    dtps_vals = e["dtps_values"]
    return {
        "action": e["action"],
        "types": type_list,
        "type_text": " / ".join(t["type"] for t in type_list),
        "bucket": primary_bucket,
        "bucket_mix": {k: (v / sum(bucket_votes.values()) if bucket_votes else 0.0) for k, v in bucket_votes.items()},
        "parses": e["parses"],
        "rows": e["rows"],
        "hits": hits,
        "hits_share": hits / boss_hits if boss_hits else 0.0,
        "activations": acts,
        "hits_per_activation": hpa,
        "timer_median_s": timer_med,
        "timer_regular_s": timer_reg,
        "timer_min_s": min(e["interval_min"]) if e["interval_min"] else None,
        "timer_max_s": max(e["interval_max"]) if e["interval_max"] else None,
        "timer_parses": e["cad_parses"],
        "damage": dmg,
        "damage_share": dmg / boss_damage if boss_damage else 0.0,
        "dtps": (sum(dtps_vals) / len(dtps_vals)) if dtps_vals else 0.0,
        "avg_hit": avg_hit,
        "min_hit": e["min_hit"] or 0.0,
        "max_hit": e["max_hit"] or 0.0,
        "absorbed": e["absorbed"],
        "avoided_pct": avoided_pct,
        "shielded_pct": shielded_pct,
        "absorbed_pct": absorbed_pct,
    }



def _is_basic_action(action):
    return bool(BASIC_ACTION_RE.match(str(action or "")))


def _mitigation_factor(comp, bucket, action):
    """Reference-build squish factor for one Damage Received row's bucket."""
    basic = _is_basic_action(action)
    if bucket == "kw":
        return comp["s_kw_bland"] if basic else comp["s_kw_named"]
    if bucket == "kf":
        return comp["s_kf"]
    if bucket == "ef":
        return comp["s_ef"]
    if bucket == "ew":
        return comp["s_ew"]
    # god/untyped: parse_ingest folds it into kw_named for fight weights
    return comp["s_kw_bland"] if basic else comp["s_kw_named"]


def _swing_geometry_for_parse(r):
    """Main non-basic M/R K/E ability cadence in one parse -> (swing_s, hits_per_activation)."""
    act_dmg = defaultdict(float)
    act_is_kw = {}
    for d in r.get("dr_rows", []):
        a = str(d.get("action", "") or "").strip()
        if not a:
            continue
        b = bucket_of(norm_type(d.get("type")))
        act_dmg[a] += _num(d.get("damage"))
        if b in ("kw", "god"):
            act_is_kw[a] = True
    cands = [a for a in act_dmg if act_is_kw.get(a) and not _is_basic_action(a)]
    if cands:
        a = max(cands, key=lambda x: act_dmg[x])
        cad = (r.get("abilities") or {}).get(a) or {}
        swing = cad.get("interval_median")
        hpa = cad.get("hits_per_activation")
        if swing and hpa:
            return float(swing), float(hpa), a
    return 3.08, 3.0, None


def pre_mitigation_for_parse(r):
    """Model estimate of pre-mitigation boss output for one parse (see PRE_METHOD).

    Returns per-parse totals plus per-action / per-type / per-bucket pre-mitigation damage.
    """
    dur = duration_s(r.get("duration_txt"))
    dmg_bucket = Counter()
    hits_bucket = Counter()
    basic_hits = 0.0
    kw_hits = 0.0
    post_damage = 0.0
    for d in r.get("dr_rows", []):
        h = _num(d.get("hits")); dm = _num(d.get("damage"))
        b = bucket_of(norm_type(d.get("type")))
        act = str(d.get("action", "") or "")
        dmg_bucket[b] += dm; hits_bucket[b] += h; post_damage += dm
        if b in ("kw", "god"):
            kw_hits += h
            if _is_basic_action(act):
                basic_hits += h
    total_dmg = sum(dmg_bucket.values()) or 1.0
    kw_dmg = dmg_bucket.get("kw", 0.0) + dmg_bucket.get("god", 0.0)
    bland_share = (basic_hits / kw_hits) if kw_hits else 0.0
    swing, swing_hits, swing_action = _swing_geometry_for_parse(r)
    preset = PI.preset_for_class(r.get("cls")) or PI.PRESET_CUSTOM
    prof = dict(tank.DEFAULT_PROFILE)
    prof.update(tank.TANK_PRESETS.get(preset, {}))
    prof.update({
        "melee_model": 0.0,
        "kw_named": kw_dmg * (1.0 - bland_share) / total_dmg,
        "kw_bland": kw_dmg * bland_share / total_dmg,
        "kf": dmg_bucket.get("kf", 0.0) / total_dmg,
        "ef": dmg_bucket.get("ef", 0.0) / total_dmg,
        "ew": dmg_bucket.get("ew", 0.0) / total_dmg,
        "dw_swing": swing, "dw_hits": swing_hits,
    })
    eff = tank.effective_stats(builds.TANK_BUILD, prof)
    comp = tank.squish_components(eff)
    pre_total = 0.0
    pre_by_action = defaultdict(float)
    pre_by_type_action = defaultdict(Counter)
    pre_by_bucket = Counter()
    for d in r.get("dr_rows", []):
        act = str(d.get("action", "") or "").strip()
        dm = _num(d.get("damage"))
        t = norm_type(d.get("type"))
        b = bucket_of(t)
        f = _mitigation_factor(comp, b, act)
        pre = (dm / f) if f > 0 else 0.0
        pre_total += pre
        pre_by_action[act] += pre
        pre_by_type_action[act][t] += pre
        pre_by_bucket[b] += pre
    dtps = _num((r.get("dr_total") or [{}])[0].get("dtps"))
    return {
        "class": r.get("cls"), "discipline": r.get("discipline"), "gear": r.get("gear"),
        "preset": preset, "preset_short": PI.PRESET_SHORT.get(preset, preset),
        "duration_s": dur, "post_dtps": dtps, "post_damage": post_damage,
        "pre_total": pre_total, "pre_dps": (pre_total / dur) if dur else 0.0,
        "effective_mitigation_pct": (100.0 * (1.0 - post_damage / pre_total)) if pre_total > 0 else 0.0,
        "squish": tank.dtps(builds.TANK_BUILD, prof)["squish"],
        "swing_s": swing, "swing_hits": swing_hits, "swing_action": swing_action,
        "pre_by_action": pre_by_action, "pre_by_type_action": pre_by_type_action,
        "pre_by_bucket": pre_by_bucket,
    }

def build_boss_table(path=None):
    rows = load_survey(path)
    by_boss = defaultdict(list)
    for r in rows:
        by_boss[str(r.get("boss", "?")).strip()].append(r)
    bosses = {}
    overall = {
        "n_parses": len(rows), "n_bosses": len(by_boss),
        "duration_s": [duration_s(r.get("duration_txt")) for r in rows],
        "dtps_values": [_num((r.get("dr_total") or [{}])[0].get("dtps")) for r in rows],
        "hits_by_bucket": Counter(), "damage_by_bucket": Counter(),
        "hits_by_delivery": Counter(), "damage_by_delivery": Counter(),
        "total_hits": 0.0, "total_damage": 0.0, "basic_hits": 0.0, "kw_hits": 0.0,
        "per_parse": [], "sum_duration": 0.0, "pre_total": 0.0, "pre_by_bucket": Counter(),
        "pre_dps_values": [],
    }
    for boss_key in sorted(by_boss):
        br = by_boss[boss_key]
        name = str((br[0].get("sources_title") or boss_key)).strip()
        boss_hits = 0.0; boss_damage = 0.0
        hits_bucket = Counter(); dmg_bucket = Counter()
        hits_deliv = Counter(); dmg_deliv = Counter()
        basic_hits = 0.0; kw_hits = 0.0
        per_parse_weights = []
        pre_runs = []
        boss_pre_total = 0.0
        sum_dur = 0.0
        pre_by_action = defaultdict(float)
        pre_by_type_action = defaultdict(Counter)
        pre_bucket = Counter()
        per_parse_pre = []
        for r in br:
            ph = Counter(); pd = Counter(); hd = Counter(); dd = Counter()
            for d in r.get("dr_rows", []):
                h = _num(d.get("hits")); dm = _num(d.get("damage"))
                t = norm_type(d.get("type")); b = bucket_of(t); dl = delivery_of(t)
                boss_hits += h; boss_damage += dm
                hits_bucket[b] += h; dmg_bucket[b] += dm
                hits_deliv[dl] += h; dmg_deliv[dl] += dm
                ph[b] += h; pd[b] += dm; hd[dl] += h; dd[dl] += dm
                act = str(d.get("action", ""))
                if b in ("kw", "god"):
                    kw_hits += h
                    if BASIC_ACTION_RE.match(act):
                        basic_hits += h
            per_parse_weights.append({
                "hits": {k: (v / sum(ph.values()) if sum(ph.values()) else 0.0) for k, v in ph.items()},
                "damage": {k: (v / sum(pd.values()) if sum(pd.values()) else 0.0) for k, v in pd.items()},
            })
            pre = pre_mitigation_for_parse(r)
            pre_runs.append(pre)
            boss_pre_total += pre["pre_total"]
            sum_dur += pre["duration_s"]
            pre_bucket.update(pre["pre_by_bucket"])
            for a, v in pre["pre_by_action"].items():
                pre_by_action[a] += v
            for a, tc in pre["pre_by_type_action"].items():
                pre_by_type_action[a].update(tc)
            per_parse_pre.append({
                "class": pre["class"], "discipline": pre["discipline"], "gear": pre["gear"],
                "preset": pre["preset_short"], "duration_s": pre["duration_s"],
                "post_damage": pre["post_damage"], "post_dtps": pre["post_dtps"],
                "pre_damage": pre["pre_total"], "pre_dps": pre["pre_dps"],
                "effective_mitigation_pct": pre["effective_mitigation_pct"],
                "model_squish": pre["squish"], "swing_action": pre["swing_action"],
                "swing_s": pre["swing_s"], "swing_hits": pre["swing_hits"],
            })
        abilities = _aggregate_abilities(br)
        ab_recs = []
        for a, e in abilities.items():
            if e["damage"] <= 0 and e["hits"] <= 0:
                continue
            rec = _ability_record(e, boss_hits, boss_damage)
            pre_d = pre_by_action.get(a, 0.0)
            rec["pre_damage"] = pre_d
            rec["pre_damage_share"] = (pre_d / boss_pre_total) if boss_pre_total else 0.0
            rec["pre_dps"] = (pre_d / sum_dur) if sum_dur else 0.0
            rec["pre_avg_hit"] = (pre_d / rec["hits"]) if rec["hits"] else 0.0
            rec["pre_gross_factor"] = (pre_d / rec["damage"]) if rec["damage"] > 0 else None
            types = pre_by_type_action.get(a, Counter())
            rec["pre_types"] = [{"type": t, "pre_damage": v}
                                for t, v in sorted(types.items(), key=lambda kv: (-kv[1], kv[0]))]
            ab_recs.append(rec)
        ab_recs.sort(key=lambda x: (-x["damage"], -x["hits"], x["action"]))
        durations = [duration_s(r.get("duration_txt")) for r in br]
        dtps_vals = [_num((r.get("dr_total") or [{}])[0].get("dtps")) for r in br]
        def fr(counter, total):
            return {k: (counter.get(k, 0.0) / total if total else 0.0) for k in sorted(set(counter) | {"kw", "kf", "ef", "ew", "god"})}
        boss = {
            "boss": boss_key,
            "name": name,
            "n_parses": len(br),
            "mean_duration_s": st.mean(durations) if durations else 0.0,
            "sum_duration_s": sum_dur,
            "mean_dtps": st.mean(dtps_vals) if dtps_vals else 0.0,
            "post_dps_pooled": (boss_damage / sum_dur) if sum_dur else 0.0,
            "total_hits": boss_hits,
            "total_damage": boss_damage,
            "pre_damage": boss_pre_total,
            "pre_dps": (boss_pre_total / sum_dur) if sum_dur else 0.0,
            "pre_dps_mean": st.mean([p["pre_dps"] for p in pre_runs]) if pre_runs else 0.0,
            "effective_mitigation_pct": (100.0 * (1.0 - boss_damage / boss_pre_total)) if boss_pre_total > 0 else 0.0,
            "basic_kw_share": (basic_hits / kw_hits) if kw_hits else 0.0,
            "pre_fractions": {
                "damage_bucket": fr(pre_bucket, boss_pre_total),
            },
            "pre_mitigation": {
                "reference_build": REFERENCE_BUILD_LABEL,
                "method": PRE_METHOD,
                "per_parse": per_parse_pre,
            },
            "fractions": {
                "hits_bucket": fr(hits_bucket, boss_hits),
                "damage_bucket": fr(dmg_bucket, boss_damage),
                "hits_delivery": {k: (hits_deliv.get(k, 0.0) / boss_hits if boss_hits else 0.0) for k in DELIVERY_ORDER},
                "damage_delivery": {k: (dmg_deliv.get(k, 0.0) / boss_damage if boss_damage else 0.0) for k in DELIVERY_ORDER},
                "melee_plus_ranged_hits": (hits_deliv.get("melee", 0.0) + hits_deliv.get("ranged", 0.0)) / boss_hits if boss_hits else 0.0,
                "melee_plus_ranged_damage": (dmg_deliv.get("melee", 0.0) + dmg_deliv.get("ranged", 0.0)) / boss_damage if boss_damage else 0.0,
                "melee_share_of_mr_hits": (hits_deliv.get("melee", 0.0) / (hits_deliv.get("melee", 0.0) + hits_deliv.get("ranged", 0.0))
                                             if (hits_deliv.get("melee", 0.0) + hits_deliv.get("ranged", 0.0)) else 0.0),
                "ranged_share_of_mr_hits": (hits_deliv.get("ranged", 0.0) / (hits_deliv.get("melee", 0.0) + hits_deliv.get("ranged", 0.0))
                                             if (hits_deliv.get("melee", 0.0) + hits_deliv.get("ranged", 0.0)) else 0.0),
            },
            "per_parse_weights": per_parse_weights,
            # Anonymous spec-level output only (no player names).
            "tanks": [{"class": r.get("cls"), "discipline": r.get("discipline"), "gear": r.get("gear"),
                       "duration_s": duration_s(r.get("duration_txt")),
                       "dtps": _num((r.get("dr_total") or [{}])[0].get("dtps"))} for r in br],
            "abilities": ab_recs,
        }
        bosses[boss_key] = boss
        overall["hits_by_bucket"].update(hits_bucket); overall["damage_by_bucket"].update(dmg_bucket)
        overall["hits_by_delivery"].update(hits_deliv); overall["damage_by_delivery"].update(dmg_deliv)
        overall["total_hits"] += boss_hits; overall["total_damage"] += boss_damage
        overall["basic_hits"] += basic_hits; overall["kw_hits"] += kw_hits
        overall["per_parse"].extend(per_parse_weights)
        overall["sum_duration"] += sum_dur
        overall["pre_total"] += boss_pre_total
        overall["pre_by_bucket"].update(pre_bucket)
        overall["pre_dps_values"].extend([p["pre_dps"] for p in pre_runs])
    th = overall["total_hits"]; td = overall["total_damage"]
    pre_total = overall["pre_total"]; sum_dur = overall["sum_duration"]
    overall_out = {
        "n_parses": overall["n_parses"], "n_bosses": overall["n_bosses"],
        "mean_duration_s": st.mean(overall["duration_s"]) if overall["duration_s"] else 0.0,
        "sum_duration_s": sum_dur,
        "mean_dtps": st.mean(overall["dtps_values"]) if overall["dtps_values"] else 0.0,
        "post_dps_pooled": (td / sum_dur) if sum_dur else 0.0,
        "total_hits": th, "total_damage": td,
        "pre_damage": pre_total,
        "pre_dps": (pre_total / sum_dur) if sum_dur else 0.0,
        "pre_dps_mean": st.mean(overall["pre_dps_values"]) if overall["pre_dps_values"] else 0.0,
        "effective_mitigation_pct": (100.0 * (1.0 - td / pre_total)) if pre_total > 0 else 0.0,
        "basic_kw_share": (overall["basic_hits"] / overall["kw_hits"]) if overall["kw_hits"] else 0.0,
        "pre_fractions": {
            "damage_bucket": {k: (overall["pre_by_bucket"].get(k, 0.0) / pre_total if pre_total else 0.0)
                              for k in ("kw", "kf", "ef", "ew", "god")},
        },
        "pre_mitigation": {"reference_build": REFERENCE_BUILD_LABEL, "method": PRE_METHOD},
        "fractions": {
            "hits_bucket": {k: (overall["hits_by_bucket"].get(k, 0.0) / th if th else 0.0) for k in ("kw", "kf", "ef", "ew", "god")},
            "damage_bucket": {k: (overall["damage_by_bucket"].get(k, 0.0) / td if td else 0.0) for k in ("kw", "kf", "ef", "ew", "god")},
            "hits_delivery": {k: (overall["hits_by_delivery"].get(k, 0.0) / th if th else 0.0) for k in DELIVERY_ORDER},
            "damage_delivery": {k: (overall["damage_by_delivery"].get(k, 0.0) / td if td else 0.0) for k in DELIVERY_ORDER},
            "melee_plus_ranged_hits": ((overall["hits_by_delivery"].get("melee", 0.0) + overall["hits_by_delivery"].get("ranged", 0.0)) / th) if th else 0.0,
            "melee_plus_ranged_damage": ((overall["damage_by_delivery"].get("melee", 0.0) + overall["damage_by_delivery"].get("ranged", 0.0)) / td) if td else 0.0,
            "melee_share_of_mr_hits": (overall["hits_by_delivery"].get("melee", 0.0) / (overall["hits_by_delivery"].get("melee", 0.0) + overall["hits_by_delivery"].get("ranged", 0.0))) if (overall["hits_by_delivery"].get("melee", 0.0) + overall["hits_by_delivery"].get("ranged", 0.0)) else 0.0,
            "ranged_share_of_mr_hits": (overall["hits_by_delivery"].get("ranged", 0.0) / (overall["hits_by_delivery"].get("melee", 0.0) + overall["hits_by_delivery"].get("ranged", 0.0))) if (overall["hits_by_delivery"].get("melee", 0.0) + overall["hits_by_delivery"].get("ranged", 0.0)) else 0.0,
        },
    }
    return {
        "source": str(SURVEY_PATH.relative_to(ROOT)).replace("\\", "/"),
        "patch": "8.0.0c", "n_parses": len(rows), "n_bosses": len(bosses),
        "reference_build": REFERENCE_BUILD_LABEL,
        "pre_mitigation_method": PRE_METHOD,
        "method": "Pooled sums of Parsely Damage Received rows; timers are means of per-parse activation cadence; "
                  "amounts are recorded damage taken (post-mitigation); avg hit = damage / landed rolls "
                  "(rolls minus avoided outcomes from log cadence); pre-mitigation columns are model estimates (see "
                  "pre_mitigation_method).",
        "overall": overall_out,
        "bosses": bosses,
    }


@lru_cache(maxsize=1)
def cached_table():
    return build_boss_table()


# --------------------------------------------------------------------------- renderers
def _pct(v):
    return f"{v * 100:.1f}"


def _pair(h, d):
    return f"{h * 100:.1f} / {d * 100:.1f}"


def _tank_mix(boss):
    c = Counter(f"{t.get('class')}/{t.get('discipline')}" for t in boss.get("tanks", []))
    return ", ".join(f"{n}x {k}" for k, n in sorted(c.items()))


def summary_rows(table):
    out = []
    for key, b in table["bosses"].items():
        f = b["fractions"]
        out.append({"key": key, "name": b["name"], "n_parses": b["n_parses"], "duration_s": b["mean_duration_s"],
                    "dtps": b["mean_dtps"], "hits": b["total_hits"], "damage": b["total_damage"],
                    "basic_kw_share": b["basic_kw_share"], **f})
    o = table["overall"]; f = o["fractions"]
    out.append({"key": "ALL", "name": "ALL BOSSES (pooled)", "n_parses": o["n_parses"], "duration_s": o["mean_duration_s"],
                "dtps": o["mean_dtps"], "hits": o["total_hits"], "damage": o["total_damage"],
                "basic_kw_share": o["basic_kw_share"], **f})
    return out


def pre_summary_rows(table):
    out = []
    overall_top = defaultdict(float)
    for key, b in table["bosses"].items():
        top = sorted(b["abilities"], key=lambda a: -a.get("pre_damage", 0.0))[:3]
        for a in b["abilities"]:
            overall_top[a["action"]] += a.get("pre_damage", 0.0)
        out.append({
            "key": key, "name": b["name"], "n_parses": b["n_parses"], "mean_dtps": b["mean_dtps"],
            "pre_dps": b["pre_dps"], "pre_damage": b["pre_damage"],
            "effective_mitigation_pct": b["effective_mitigation_pct"],
            "pre_fractions": b["pre_fractions"]["damage_bucket"],
            "top": "; ".join(f"{a['action']} ({a['pre_damage_share']*100:.1f}%)" for a in top),
        })
    o = table["overall"]
    tot = sum(overall_top.values()) or 1.0
    top_o = sorted(overall_top.items(), key=lambda kv: -kv[1])[:3]
    out.append({
        "key": "ALL", "name": "ALL BOSSES (pooled)", "n_parses": o["n_parses"], "mean_dtps": o["mean_dtps"],
        "pre_dps": o["pre_dps"], "pre_damage": o["pre_damage"],
        "effective_mitigation_pct": o["effective_mitigation_pct"],
        "pre_fractions": o["pre_fractions"]["damage_bucket"],
        "top": "; ".join(f"{k} ({v / tot * 100:.1f}%)" for k, v in top_o),
    })
    return out


def to_markdown(table=None):
    table = table or build_boss_table()
    L = []
    A = L.append
    A("# 8.0 Master-Mode boss parse table — swing timers, damage types & fractions")
    A("")
    A(f"Derived from `{table['source']}`: **{table['n_parses']} tank-POV parses across {table['n_bosses']} 8.0 Master-Mode bosses** "
      "(8M; tank classes Assassin/Darkness, Shadow/Kinetic Combat, Powertech/Shield Tech; gear 352–380).")
    A("All amounts are recorded damage taken (post-mitigation) from Parsely's Damage Received table, plus an estimated "
      "pre-mitigation view (reference 8.0 tank build 380 with each parse's class preset). "
      "`Hits` are attack rolls (including dodged/parried/missed/absorbed outcomes). `Avg hit` is recorded damage per landed roll "
      "(rolls minus avoided outcomes from log cadence). DTPS is the mean of per-parse ability DTPS.")
    A("")
    A("## Boss summary — school buckets (hits% / damage%)")
    A("")
    A("`kw` = M/R K/E (melee or ranged physical), `kf` = F/T K/E, `ef` = F/T I/E, `ew` = M/R I/E, `god` = untyped/God. "
      "Buckets follow the lab's `parse_ingest.bucket_of` mapping; `Kinetisch` is normalized to `Kinetic`.")
    A("")
    A("| Boss | Parses | Fight s | DTPS | Hits | Damage | kw M/R K/E | kf F/T K/E | ef F/T I/E | ew M/R I/E | God |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in summary_rows(table):
        hb = r["hits_bucket"]; db = r["damage_bucket"]
        A(f"| {r['name']} (`{r['key']}`) | {r['n_parses']} | {r['duration_s']:.0f} | {r['dtps']:,.0f} | {r['hits']:,.0f} | {r['damage']:,.0f} | "
          + " | ".join(_pair(hb.get(k, 0), db.get(k, 0)) for k in ("kw", "kf", "ef", "ew", "god")) + " |")
    A("")
    A("## Boss summary — delivery & melee/ranged split (hits% / damage%)")
    A("")
    A("Delivery follows the Parsely Type cell parenthetical (`Melee`, `Ranged`, `Force`, `Tech`, `God`, or untyped). "
      "`M/R total` = Melee + Ranged; `Melee of M/R` is the melee share of M/R hits. `Basic kw` = share of kw/god hits whose "
      "ability name starts with `Melee Attack` / `Ranged Attack` (bland swings for the tank profile).")
    A("")
    A("| Boss | Melee | Ranged | Force | Tech | God/untyped | M/R total | Melee of M/R | Basic kw |")
    A("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in summary_rows(table):
        hd = r["hits_delivery"]; dd = r["damage_delivery"]
        gu = _pair(hd.get("god", 0) + hd.get("untyped", 0), dd.get("god", 0) + dd.get("untyped", 0))
        mr = _pair(r["melee_plus_ranged_hits"], r["melee_plus_ranged_damage"])
        A(f"| {r['name']} (`{r['key']}`) | {_pair(hd.get('melee', 0), dd.get('melee', 0))} | {_pair(hd.get('ranged', 0), dd.get('ranged', 0))} | "
          f"{_pair(hd.get('force', 0), dd.get('force', 0))} | {_pair(hd.get('tech', 0), dd.get('tech', 0))} | {gu} | {mr} | "
          f"{r['melee_share_of_mr_hits'] * 100:.1f}% | {r['basic_kw_share'] * 100:.1f}% |")
    A("")
    A("## Boss pre-mitigation estimates — reference tank build (380)")
    A("")
    A("**Model estimate, not a logged tooltip.** " + table.get("pre_mitigation_method", PRE_METHOD))
    A("")
    A("| Boss | Parses | Post DTPS | Est. pre DPS | Est. pre total dmg | Mitigation removed | Top pre-mitigation abilities |")
    A("|---|---:|---:|---:|---:|---:|---|")
    for r in pre_summary_rows(table):
        A(f"| {r['name']} (`{r['key']}`) | {r['n_parses']} | {r['mean_dtps']:,.0f} | {r['pre_dps']:,.0f} | "
          f"{r['pre_damage']:,.0f} | {r['effective_mitigation_pct']:.1f}% | {r['top']} |")
    A("")
    A("Estimated pre-mitigation damage share by bucket (damage%):")
    A("")
    A("| Boss | kw M/R K/E | kf F/T K/E | ef F/T I/E | ew M/R I/E | God |")
    A("|---|---:|---:|---:|---:|---:|")
    for r in pre_summary_rows(table):
        pf = r["pre_fractions"]
        A(f"| {r['name']} (`{r['key']}`) | " + " | ".join(f"{pf.get(k, 0) * 100:.1f}%" for k in ("kw", "kf", "ef", "ew", "god")) + " |")
    A("")
    A("## Per-boss ability tables — swing timers, types & amounts")
    A("")
    A("`Type [bucket]` keeps the raw Parsely Type (multi-type actions show all types). `Timer med` = activation interval median "
      "(mean across parses of each parse's median interval); `Timer reg` = mean of per-parse regular-interval means. "
      "`h/a` = hits per activation (multi-hit bursts show > 1; the timer is between activations, not between individual hits). "
      "`—` = no interval available (single activation per parse, e.g. Turret Shot). "
      "`Pre dmg`, `Pre %`, `Pre avg hit` and `Pre DPS` are the model pre-mitigation estimates: `Pre avg hit` = pre damage / all hit rolls.")
    A("")
    for key, b in table["bosses"].items():
        A("")
        A(f"### {b['name']} (`{key}`) — {b['n_parses']} parses · mean fight {b['mean_duration_s']:.0f} s · mean DTPS {b['mean_dtps']:,.0f} · "
          f"est. pre DPS {b['pre_dps']:,.0f} ({b['effective_mitigation_pct']:.1f}% removed)")
        A(f"Tanks: {_tank_mix(b)}. Hits {b['total_hits']:,.0f}, recorded damage {b['total_damage']:,.0f}, "
          f"est. pre-mitigation damage {b['pre_damage']:,.0f}. Basic share of kw {b['basic_kw_share']*100:.1f}%.")
        A("")
        A("| Ability | Type [bucket] | Hits | Acts | h/a | Timer med (s) | Timer reg (s) | Damage | Dmg % | Pre dmg | Pre % | Avg hit | Pre avg hit | Min–max hit | DTPS | Pre DPS | Avoid % | Shield % |")
        A("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
        for a in b["abilities"]:
            acts = f"{a['activations']:.0f}" if a["activations"] else "—"
            hpa = f"{a['hits_per_activation']:.2f}" if a["hits_per_activation"] else "—"
            tmed = f"{a['timer_median_s']:.2f}" if a["timer_median_s"] is not None else "—"
            treg = f"{a['timer_regular_s']:.2f}" if a["timer_regular_s"] is not None else "—"
            A(f"| {a['action']} | {a['type_text']} [{a['bucket']}] | {a['hits']:,.0f} | {acts} | {hpa} | {tmed} | {treg} | "
              f"{a['damage']:,.0f} | {a['damage_share']*100:.1f}% | {a.get('pre_damage', 0):,.0f} | "
              f"{a.get('pre_damage_share', 0)*100:.1f}% | {a['avg_hit']:,.0f} | {a.get('pre_avg_hit', 0):,.0f} | "
              f"{a['min_hit']:,.0f}–{a['max_hit']:,.0f} | {a['dtps']:,.0f} | {a.get('pre_dps', 0):,.0f} | "
              f"{a['avoided_pct']:.1f}% | {a['shielded_pct']:.1f}% |")
    A("")
    A("## Notes & caveats")
    A("")
    A("- **Timer meaning:** multi-hit bursts (h/a > 1) have one activation timer but several hit rolls inside the burst; "
      "for single-hit streams (h/a ≈ 1, e.g. Voice of the Masters 1.00 s, Sanitizing Fire 1.01 s, Radiation Burns 1.00 s) the "
      "timer is the stream cadence. Dark Ward/Bulwark uses the burst swing interval and hits/activation.")
    A("- **Parsely Type inconsistencies retained:** Aivela & Esne `Ranged Attack` and both `Polarized Ranged Attack` rows are "
      "typed `Energy (Melee)` (names say Ranged); `Pulse Fire` has both `Energy (Melee)` and `Energy (Ranged)` rows; "
      "`Crush the Weak` appears as `Kinetic (Tech)` and `Elemental (Tech)`; `Multi-Phase Shield` is untyped `Kinetic`/`Kinetisch` "
      "(lab bucket `kf`, delivery `untyped`); `God` rows (e.g. Nightmare Twin Attack, Turret Shot, Rampant Mutation) are untyped. "
      "Delivery fractions follow the raw Type cell, so Aivela & Esne looks melee-heavy despite the Ranged Attack names.")
    A("- **Weights for the tank model:** use the school buckets by damage share as `kw` (M/R K/E, includes melee and ranged), "
      "`kf`, `ef`, `ew`, `god`; `basic kw` gives the bland share of kw/god hits (`Melee Attack` / `Ranged Attack`). "
      "No boss has M/R I/E (`ew`) rows. `god` is kept separate here; `parse_ingest.bucket_of` maps it to kw when building a profile.")
    A("- **Pre-mitigation estimates (how to read them):** recorded damage is divided by the reference tank model's squish for "
      "that row's bucket using `builds.TANK_BUILD` (8.0 tank build, gear 380) plus the parsed tank's class preset, the parse's "
      "bucket damage mix, basic-swing share and main swing geometry (Darkness gets its dynamic Dark Ward/Bulwark cycle). "
      "Avoidance, shield/absorb and armor/passive DR are all removed, so pre values answer 'what would this boss do to an "
      "unmitigated target?'. Parsed tanks were gear 352–380 and may have played different stat splits, so treat pre numbers as "
      "± model estimates, strongest for relative per-ability/per-boss comparisons; per-parse inputs/outputs are in "
      "`8_0_mm_boss_timers.json` under `bosses[*].pre_mitigation.per_parse`. `Pre avg hit` divides by all hit rolls (avoided "
      "rolls grossed up as full raw hits via the model). God/untyped rows use the named kw multiplier; basic-named swings use "
      "the bland kw multiplier.")
    A("- **Sample limits:** 8M Master-Mode tank POVs only (2–4 parses per boss, 21 total; Assassin/Darkness, Shadow/Kinetic Combat, "
      "Powertech/Shield Tech; gear 352–380). Amounts scale with tank mitigation/gear and fight length; cadence and type fractions "
      "are the stable parts. `Power Surge` has 2 hits and 0 recorded damage (listed for completeness).")
    A("- **Swing geometry summary:** Nefra Twin Attack 3.11 s × 2.99 hits (plus Voice of the Masters at 1.00 s, 38.8% of damage); "
      "Tyth Melee Attack 3.02 s × 3.0 + Sweep 6.28 s × 3.0, Guardian Blast 0.78 s stream; Aivela & Esne Ranged/Polarized "
      "volleys 2.15–2.61 s × 5 hits + Pulse Fire 1.38 s stream; Pack Leader Eviscerate 3.10 s + Envenomed Bite 0.89 s; "
      "Encounter One High-Energy Cleaning Solution 0.62 s × 3, Maul 1.50 s × 3.05, Containment Taser 3.10 s × 4; "
      "Encounter Two Maul 1.41 s × 3.1, Containment Taser 3.08 s × 4 + Sanitizing Fire 1.01 s; Mutant squad Frigid Claws 2.10 s × 3 "
      "and Pummel 2.11 s × 3 + Radiation Burns 1.00 s stream.")
    return _wrap_markdown("\n".join(L))


def _wrap_markdown(md, width=150):
    """Soft-wrap prose lines for monospace viewers; leave tables/headings intact."""
    out = []
    for line in md.splitlines():
        if not line.strip() or line.startswith("|") or line.startswith("#") or line.startswith("Tanks:"):
            out.append(line)
        else:
            indent = "  " if line.startswith("- ") else ""
            out.extend(textwrap.wrap(line, width=width, subsequent_indent=indent) or [""])
    return "\n".join(out) + "\n"


def to_csv_text(table=None):
    import csv
    import io
    table = table or build_boss_table()
    buf = io.StringIO()
    cols = ["boss", "boss_name", "action", "types", "bucket", "parses", "hits", "activations", "hits_per_activation",
            "timer_median_s", "timer_regular_s", "damage", "damage_share", "hits_share", "dtps", "avg_hit",
            "min_hit", "max_hit", "avoided_pct", "shielded_pct", "absorbed_pct",
            "pre_damage", "pre_damage_share", "pre_dps", "pre_avg_hit", "pre_gross_factor"]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for key, b in table["bosses"].items():
        for a in b["abilities"]:
            row = {c: a.get(c) for c in cols}
            row["boss"] = key; row["boss_name"] = b["name"]; row["types"] = a["type_text"]
            for c in ("hits", "activations", "hits_per_activation", "timer_median_s", "timer_regular_s", "damage",
                      "damage_share", "hits_share", "dtps", "avg_hit", "min_hit", "max_hit", "avoided_pct",
                      "shielded_pct", "absorbed_pct", "pre_damage", "pre_damage_share", "pre_dps", "pre_avg_hit",
                      "pre_gross_factor"):
                if isinstance(row.get(c), float):
                    row[c] = round(row[c], 4)
            w.writerow(row)
    return buf.getvalue()


def write_outputs(table=None):
    table = table or build_boss_table()
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(table, f, indent=1)
    with open(OUT_CSV, "w", encoding="utf-8", newline="") as f:
        f.write(to_csv_text(table))
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write(to_markdown(table))
    return OUT_JSON, OUT_CSV, OUT_MD
