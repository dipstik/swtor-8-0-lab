"""Parsely Dummy DPS leaderboard parsing + comparison with our engine simulations.

The leaderboard page (https://parsely.io/parser/leaderboard, fetched with the user's profile)
is one HTML table: Player, TTK, DPS, Date, Class, Discipline, Gear Rating, Server, Guild, view.
All rows in the snapshot are Operations Training Dummy 10M-HP parses (DPS * TTK ~ 10.0M).
"""
import csv, json, os, re, statistics
from collections import defaultdict
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PARSES = os.path.join(ROOT, "docs", "parses")

class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.cur = None
        self.cell = None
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
            self.rows.append(self.cur)
            self.cur = None
    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)

def _ttk_seconds(txt):
    nums = [float(x) for x in re.findall(r"[0-9.]+", txt or "")]
    if not nums:
        return 0.0
    v = nums[-1]
    mins = nums[-2] if len(nums) > 1 else 0.0
    return mins * 60.0 + v

def parse_leaderboard_html(html_text):
    t = re.search(r"<table[\s\S]*?</table>", html_text or "", re.I)
    if not t:
        raise ValueError("no leaderboard table found")
    tbl = t.group(0)
    trs = re.findall(r"<tr[\s\S]*?</tr>", tbl, re.I)
    rows = []
    for tr in trs[1:]:
        p = _TableParser()
        p.feed(tr)
        cells = p.rows[0] if p.rows else []
        if len(cells) < 9:
            continue
        ids = re.search(r'data-id="(\d+)"\s+data-entry="(\d+)"\s+data-pov="(\d+)"', tr)
        view = re.search(r'href="(/parser/view/[^"]+)"', tr)
        char = re.search(r'href="(/parser/character/[^"]+)"', tr)
        apm = re.search(r'APM:\s*([0-9.]+)', tr)
        rows.append({
            "player": cells[0], "ttk": cells[1], "dps": float(cells[2]),
            "apm": float(apm.group(1)) if apm else None, "date": cells[3],
            "cls": cells[4], "discipline": cells[5],
            "gear": int(cells[6]) if cells[6].isdigit() else None,
            "server": cells[7], "guild": cells[8],
            "log_id": ids.group(1) if ids else None,
            "entry": ids.group(2) if ids else None,
            "pov": ids.group(3) if ids else None,
            "view": view.group(1) if view else None,
            "character": char.group(1) if char else None,
            "ttk_s": round(_ttk_seconds(cells[1]), 2),
        })
    return rows

def top_by_discipline(rows):
    by = defaultdict(list)
    for r in rows:
        by[f"{r['cls']}/{r['discipline']}"].append(r)
    out = {}
    for k, xs in by.items():
        xs = sorted(xs, key=lambda z: -z["dps"])
        out[k] = {"n": len(xs), "top": xs[0], "top_gear380": max((z["dps"] for z in xs if z["gear"] == 380), default=None)}
    return out

def sim_map():
    """Our simulated DPS per spec: engine_mc_scan base (shipped preset choices/rotation); tank
    specs from rotation_scan shipped rotation."""
    sim = {}
    mc_path = os.path.join(ROOT, "docs", "build_catalog_dps_heal", "engine_mc_scan.json")
    if os.path.exists(mc_path):
        with open(mc_path, encoding="utf-8") as fh:
            mc = json.load(fh)["specs"]
        for k, v in mc.items():
            if v.get("configs", {}).get("base"):
                sim[k] = v["configs"]["base"]["mean"]
    rot_path = os.path.join(ROOT, "docs", "rotations", "rotation_scan.json")
    if os.path.exists(rot_path):
        with open(rot_path, encoding="utf-8") as fh:
            rot = json.load(fh)["rotations"]
        for k, v in rot.items():
            if v.get("is_shipped") and v.get("primary_metric") == "dps":
                sim.setdefault(v["spec"], v["primary_mean"])
    return sim

def compare(rows, sim):
    out = []
    for spec, info in top_by_discipline(rows).items():
        s = sim.get(spec)
        top = info["top"]
        out.append({"spec": spec, "n": info["n"], "top_dps": top["dps"], "top_gear": top["gear"],
                    "top_player": top["player"], "top_ttk": top["ttk"], "top_apm": top["apm"],
                    "sim_dps": s, "parse_over_sim_pct": round(top["dps"] / s * 100.0, 1) if s else None})
    out.sort(key=lambda x: -(x["parse_over_sim_pct"] or -1))
    return out

def report_md(rows, sim, deep_dive=""):
    comp = compare(rows, sim)
    lines = ["# Parsely dummy DPS leaderboard vs our simulations", "",
             f"Snapshot: {len(rows)} leaderboard rows, {len({r['player'] for r in rows})} players, "
             f"{len({r['cls']+'/'+r['discipline'] for r in rows})} disciplines, dates "
             f"{min(r['date'] for r in rows)} → {max(r['date'] for r in rows)}.",
             "All rows are Operations Training Dummy **10M HP** parses (DPS x TTK ~ 10.0M); gear "
             "rating mostly 380.  Our sim column = SwtorSim engine Monte Carlo baseline (shipped "
             "preset choices & rotation, `DEFAULT_BUILD`, 24 seeds x 120 s); tank specs use their "
             "shipped rotation run.", "",
             "## Top 15 parses", "",
             "| # | Player | DPS | APM | TTK | Class / Discipline | Gear | Server |",
             "|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(sorted(rows, key=lambda z: -z["dps"])[:15], 1):
        lines.append(f"| {i} | {r['player']} | {r['dps']:,.0f} | {r['apm'] or '—'} | {r['ttk']} | "
                     f"{r['cls']} / {r['discipline']} | {r['gear']} | {r['server']} |")
    lines += ["", "## Top parse per discipline vs our simulation", "",
              "| Discipline | n | Top parse DPS | Gear | Our sim DPS | Parse/sim |",
              "|---|---|---|---|---|---|"]
    for c in comp:
        lines.append(f"| {c['spec']} | {c['n']} | {c['top_dps']:,.0f} | {c['top_gear']} | "
                     f"{c['sim_dps']:,.0f} | {c['parse_over_sim_pct']:+.1f}% |" if c["sim_dps"]
                     else f"| {c['spec']} | {c['n']} | {c['top_dps']:,.0f} | {c['top_gear']} | n/a | n/a |")
    ratios = [c["parse_over_sim_pct"] for c in comp if c["parse_over_sim_pct"]]
    if ratios:
        lines += ["", f"Median parse/sim ratio: **{statistics.median(ratios):.1f}%** "
                      f"(mean {statistics.mean(ratios):.1f}%, range {min(ratios):.1f}%–{max(ratios):.1f}%); "
                      f"{sum(1 for r in ratios if r >= 100)}/{len(ratios)} disciplines above 100%."]
    if deep_dive:
        lines += ["", deep_dive]
    return "\n".join(lines) + "\n"

def write_outputs(html_path=None, out_dir=PARSES):
    html_path = html_path or os.path.join(out_dir, "dummy_leaderboard.html")
    with open(html_path, encoding="utf-8") as fh:
        rows = parse_leaderboard_html(fh.read())
    with open(os.path.join(out_dir, "dummy_leaderboard.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=1)
    with open(os.path.join(out_dir, "dummy_leaderboard.csv"), "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    return rows
