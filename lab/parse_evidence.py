"""Parse evidence extraction (Parsely parse-view HTML) for rotation logic.

Picks the Damage Done ability table (header contains Action, Hits, Damage, DPS), aggregates rows by
Action (main/off-hand subrows), plus the Overview (player / discipline / gear / duration / APM) and
the Overall damage table.  Used to ground rotation logic and infer build choices from ability usage.
"""
import json, os, re
from html.parser import HTMLParser

class _T(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []; self.cur = None; self.cell = None
    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.cur = []
        elif tag in ("td", "th") and self.cur is not None:
            self.cell = []
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.cur.append(re.sub(r"\s+", " ", "".join(self.cell)).strip())
            self.cell = None
        elif tag == "tr" and self.cur is not None:
            self.rows.append(self.cur); self.cur = None
    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

def _table_rows(tbl_html):
    p = _T(); p.feed(tbl_html); return p.rows

def _dur_seconds(txt):
    nums = [float(x) for x in re.findall(r"[0-9.]+", txt or "")]
    if not nums: return 0.0
    return (nums[-2] * 60.0 if len(nums) > 1 else 0.0) + nums[-1]

def _pct(x):
    try:
        return float(str(x).replace("%", ""))
    except Exception:
        return None

def extract_parse(html_text):
    tables = re.findall(r"<table[\s\S]*?</table>", html_text or "", re.I)
    parsed = [(_table_rows(t), t) for t in tables]
    out = {"player": None, "spec": None, "gear": None, "duration_s": None, "apm": None,
           "dps": None, "hits": None, "crit_pct": None, "abilities": [],
           "usages": [], "timeline": []}
    for rows, _ in parsed:
        if not rows: continue
        hdr = rows[0]
        hl = [h.lower() for h in hdr]
        # overview point of view row
        if "point of view" in hl and "duration" in hl and len(rows) > 1:
            r = rows[1]
            def col(name):
                i = hl.index(name)
                return r[i] if i < len(r) else None
            out["player"] = col("point of view")
            out["spec"] = col("type")
            out["gear"] = int(col("gear rating")) if (col("gear rating") or "").isdigit() else None
            out["duration_s"] = round(_dur_seconds(col("duration")), 3)
            out["apm"] = float(col("apm")) if col("apm") else None
            continue
        # overall hits/damage/dps (header has Normal Hits / Crit Hits)
        if "hits" in hl and "damage" in hl and "dps" in hl and "action" not in hl \
                and ("normal hits" in hl or "crit hits" in hl) and len(rows) > 1:
            r = rows[1]
            try:
                out["hits"] = int(float(r[hl.index("hits")]))
                out["dps"] = float(r[hl.index("dps")])
                out["crit_pct"] = _pct(r[hl.index("crit %")]) if "crit %" in hl else None
            except Exception:
                pass
            continue
        # Parsely Usage table: Action, Usages, First Usage, Last Usage, Avg Time, Min Time, Max Time
        if "action" in hl and "usages" in hl and len(rows) > 1:
            if not out["usages"]:
                i_act = hl.index("action"); i_use = hl.index("usages")
                def _tcol(name):
                    return hl.index(name) if name in hl else None
                cols = {k: _tcol(k) for k in ("first usage", "last usage", "avg time", "min time", "max time")}
                def _num(x):
                    try:
                        return float(str(x).replace(",", "").strip())
                    except Exception:
                        return None
                for r in rows[1:]:
                    if len(r) <= max(i_act, i_use):
                        continue
                    act = r[i_act].strip()
                    if not act:
                        continue
                    uses = _num(r[i_use])
                    if uses is None:
                        continue
                    item = {"name": act, "uses": int(round(uses)), "first": None, "last": None,
                            "avg_gap": None, "min_gap": None, "max_gap": None}
                    for key, field in (("first usage", "first"), ("last usage", "last"),
                                       ("avg time", "avg_gap"), ("min time", "min_gap"), ("max time", "max_gap")):
                        ci = cols[key]
                        if ci is not None and len(r) > ci:
                            item[field] = _num(r[ci])
                    out["usages"].append(item)
            continue
        # Ability action timeline: Timestamp, Elapsed Time, Target, Action
        if ("elapsed time" in hl and "action" in hl and "timestamp" in hl
                and "source" not in hl and "effect" not in hl and len(rows) > 1):
            if not out["timeline"]:
                i_el = hl.index("elapsed time"); i_act = hl.index("action")
                for r in rows[1:]:
                    if len(r) <= max(i_el, i_act):
                        continue
                    raw_t = r[i_el].strip(); act = r[i_act].strip()
                    if not act:
                        continue
                    m = re.search(r"-?\d+(?:\.\d+)?", raw_t)
                    if not m:
                        continue
                    out["timeline"].append({"t": float(m.group(0)), "action": act,
                                            "precast": "pre-cast" in raw_t.lower()})
            continue
        # Damage Done by ability: '%', Hits, Action, Type, Damage, DPS
        if "action" in hl and "damage" in hl and "%" in hl and "hits" in hl:
            if out["abilities"]:  # keep the first such table (Damage Dealt)
                continue
            i_pct = hl.index("%"); i_hits = hl.index("hits"); i_act = hl.index("action")
            i_dmg = hl.index("damage"); i_dps = hl.index("dps") if "dps" in hl else None
            i_crit = hl.index("crit %") if "crit %" in hl else None
            agg = {}
            tot_dmg = 0.0
            for r in rows[1:]:
                if len(r) <= i_dmg: continue
                act = r[i_act].strip()
                if not act: continue
                try: dmg = float(r[i_dmg].replace(",", ""))
                except Exception: continue
                try: hits = int(float(r[i_hits].replace(",", "")))
                except Exception: hits = 0
                a = agg.setdefault(act, {"name": act, "hits": 0, "damage": 0.0, "crit_pct": None})
                a["hits"] += hits; a["damage"] += dmg
                if i_crit is not None and len(r) > i_crit:
                    cp = _pct(r[i_crit])
                    if cp is not None and a["crit_pct"] is None: a["crit_pct"] = cp
                tot_dmg += dmg
            rows_out = sorted(agg.values(), key=lambda x: -x["damage"])
            for a in rows_out:
                a["share_pct"] = round(a["damage"] / tot_dmg * 100.0, 2) if tot_dmg else None
                a["damage"] = round(a["damage"], 0)
            out["abilities"] = rows_out
    if out["dps"] is None and out["abilities"] and out["duration_s"]:
        out["dps"] = round(sum(a["damage"] for a in out["abilities"]) / out["duration_s"], 1)
    return out

def _norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

def option_ability_usage(parse, spec, actives_by_tier):
    """Which option-granted active abilities appear in the parse (infers the build's columns).

    actives_by_tier: {level: {col: set(normalized ability names)}} (see rotation_coupling.option_actives).
    Returns {level: {"present": [(col, name)], "absent_cols": [...]}}.
    """
    used = {_norm(a["name"]) for a in parse.get("abilities") or []}
    used |= {_norm(n) for n in (parse.get("healing_abilities") or [])}
    out = {}
    for lvl, cols in actives_by_tier.items():
        union = set().union(*cols.values()) if cols else set()
        if len(union) <= 1 and all(len(x) <= 1 for x in cols.values()):
            # only one distinct ability (bundled base) -> not informative for build choice
            pass
        present = []
        for col, acts in cols.items():
            for nm in acts:
                if nm and nm in used:
                    present.append((col, nm))
        out[int(lvl)] = {"present": present}
    return out


def infer_option_usage(parse, actives_by_tier):
    """Infer which option-granted active abilities (and therefore columns) a parse used.

    actives_by_tier: {level: {col: set(names)}} (names may be snake_case or display names).
    Matching: all tokens of the ability name appear in a parse ability name (e.g. 'incendiary_missile'
    matches 'Burning (Incendiary Missile)').  Returns {level: {"present": [(col, ability)], "cols": sorted}}.
    """
    used = []
    for a in (parse.get("abilities") or []):
        toks = _norm(a["name"]).split()
        if toks:
            used.append(set(toks))
    out = {}
    for lvl, cols in (actives_by_tier or {}).items():
        all_acts = set().union(*cols.values()) if cols else set()
        common = set.intersection(*cols.values()) if cols else set()
        exclusive = all_acts - common
        present = []
        for ab in sorted(exclusive):
            toks = set(_norm(ab).split())
            if toks and any(toks <= u for u in used):
                for col, acts in cols.items():
                    if ab in acts:
                        present.append((int(col), ab))
        out[int(lvl)] = {"present": present, "cols": sorted({c for c, _ in present})}
    return out
