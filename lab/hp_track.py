"""Tank HP-over-time reconstruction from a Parsely parse (domain layer, tkinter-free).

Source data (all inside the saved parse-view HTML):
  * Replay pane ("display" containers, one <div class="item" data-time=... data-value=...> per event):
      - damage-received-container -> every hit the tank took (356 items on the Nefra sample;
        `value` includes the part absorbed by Static Barrier — the barrier absorption is credited
        separately in healing-received as a Static Barrier entry with data-effective == absorbed)
      - healing-received-container -> every heal on the tank (data-value raw, data-effective the
        effective heal after overheal; 532 items on the sample)
  * Log view rows -> Event : Death / Event : Revived timestamps for the tank and the `~` amount on
    damage rows (the killing blow is logged as `N ~M`, M = remaining HP -> overkill trim).

Model
-----
    HP(t) = max_hp + sum(effective heals up to t) - sum(damage received up to t), clamped to [0, max_hp]
    start HP = max_hp (pulled at full), heals clamp at max_hp, damage floors at 0;
    Event : Death forces HP to 0 until Event : Revived (heals while dead are ignored).

Validation on an anonymized Nefra 8M MM tank sample (Powertech / Shield Tech):
  damage 7,368,755, effective heals 6,820,022, net -548,733; the tank died at 314.125 s on a
  Twin Attack burst (184,608 + 103,168 + 184,608, killing hit logged `184608 ~127838` -> overkill
  56,770).  max_hp = raw drawdown at the death - overkill = 721,761, and the heal/damage timeline
  never rises above max_hp before the death (cumulative heals <= cumulative damage at every point,
  min margin 9 HP at 13.2 s where an overheal tick lands).

`max_hp` resolution:
    1. explicit max_hp argument (user entry), else
    2. from the first death event: cumulative (damage - heals) at the death minus the killing-hit
       overkill (`~remaining HP` row at the death timestamp) -> "death", else
    3. ceil(max cumulative drawdown / 1000) * 1000 -> "estimate" (tank may not have been near 0 HP).

Statistics are time-weighted over the fight [0, duration] (HP is a step function between events):
    min / max (+ timestamps), mean, sd, all also as % of max_hp.
Largest drops: per event timestamp, the net HP fall (damage processed before heals at the same
timestamp, so a Static Barrier absorption logged as healing cancels the hit it absorbed), with the
damage abilities that caused it (hits, total, raw amounts) and any healing at the same timestamp.
"""

import math
import re
from collections import defaultdict

from lab import parse_ingest as _pi

_DMG_RE = re.compile(r"Damage \((.*)\)\s*<([\d.]+)>")
_TILDE_RE = re.compile(r"~\s*([\d.]+)")
_CONTAINER_RE = re.compile(r'<div class="display-container" id="([a-z\-]+)">')
_KIND_ORDER = {"damage": 0, "heal": 1, "death": 2, "revive": 3}

SAMPLE_HP_DEATH = 721761.0


def _containers(html):
    seg = _pi._pane(html, "replay")
    ms = list(_CONTAINER_RE.finditer(seg))
    out = {}
    for k, m in enumerate(ms):
        end = ms[k + 1].start() if k + 1 < len(ms) else len(seg)
        out[m.group(1)] = seg[m.start():end]
    return out


def _container_items(chunk):
    items = []
    for part in chunk.split('<div class="item"')[1:]:
        attrs = part.split(">", 1)[0]
        d = dict(re.findall(r'data-([a-z\-]+)="([^"]*)"', attrs))
        if "time" not in d:
            continue
        ab = re.search(r'<div class="ability">(.*?)</div>', part, re.S)
        nm = re.search(r'<div class="name">(.*?)</div>', part, re.S)
        items.append({
            "t": _pi._num(d.get("time"), 0.0),
            "value": _pi._num(d.get("value"), 0.0),
            "effective": _pi._num(d.get("effective"), None) if d.get("effective") not in (None, "") else None,
            "ability": _pi._cell(ab.group(1)) if ab else "",
            "name": _pi._cell(nm.group(1)) if nm else "",
        })
    return items


def parse_hp_events(html, parsed=None):
    """Extracts the tank HP ingredients from a Parsely parse-view HTML string.

    Returns {"player", "boss", "class", "discipline", "gear", "duration", "events", "deaths",
             "revives", "log_damage", "counts"}.
    events: list of {"t", "kind": "damage"|"heal"|"death"|"revive", "amount", "ability", "source",
                     "raw"} sorted by (t, damage < heal < death < revive).
    log_damage: log-view damage rows for the tank {"t", "ability", "first", "tilde", "absorbed"}.
    """
    parsed = parsed or _pi.parse_html(html)
    player = parsed.get("player", "")
    duration = float(parsed.get("duration_s") or 0.0)
    blocks = _containers(html)
    if "damage-received-container" not in blocks or "healing-received-container" not in blocks:
        raise ValueError("Parse has no replay damage-received / healing-received data.")

    events = []
    counts = defaultdict(int)
    for it in _container_items(blocks.get("damage-received-container", "")):
        counts["damage_rows"] += 1
        if it["value"] > 0:
            events.append({"t": it["t"], "kind": "damage", "amount": float(it["value"]),
                           "ability": it["ability"] or "?", "source": it["name"], "raw": float(it["value"])})
            counts["damage_events"] += 1
    for it in _container_items(blocks.get("healing-received-container", "")):
        counts["heal_rows"] += 1
        eff = it["effective"] if it["effective"] is not None else it["value"]
        if eff and eff > 0:
            events.append({"t": it["t"], "kind": "heal", "amount": float(eff), "ability": it["ability"] or "?",
                           "source": it["name"], "raw": float(it["value"] or eff)})
            counts["heal_events"] += 1
    deaths, revives, log_damage = [], [], []
    if _pi._pane(html, "logview"):
        for row in _pi._parse_log_events(_pi._pane(html, "logview")):
            if len(row) != 6:
                continue
            ts, el, src, tgt, act, eff = row
            if _pi._tsec(ts) is None:
                continue
            elv = _pi._num(el, None)
            if elv is None:
                continue
            target = _pi._name_of(tgt)
            if target == player:
                if "Event : Death" in eff:
                    deaths.append(elv)
                    events.append({"t": elv, "kind": "death", "amount": 0.0, "ability": "Death",
                                   "source": _pi._name_of(src), "raw": 0.0})
                elif ("Event : Revived" in eff or "Event : Revive" in eff or "Event : Resurrect" in eff):
                    revives.append(elv)
                    events.append({"t": elv, "kind": "revive", "amount": 0.0, "ability": "Revived",
                                   "source": _pi._name_of(src), "raw": 0.0})
                elif "Damage (" in eff:
                    m = _DMG_RE.search(eff)
                    if m:
                        inner = m.group(1)
                        toks = inner.split()
                        first = _pi._num(toks[0].rstrip("*"), 0.0) if toks else 0.0
                        mt = _TILDE_RE.search(inner)
                        tilde = _pi._num(mt.group(1), None) if mt else None
                        log_damage.append({
                            "t": elv, "ability": _pi._name_of(act) or "?", "first": first,
                            "tilde": tilde, "absorbed": "absorbed" in inner.lower(),
                        })
    deaths.sort(); revives.sort()
    events.sort(key=lambda e: (round(e["t"], 3), _KIND_ORDER.get(e["kind"], 9)))
    return {
        "player": player, "boss": parsed.get("boss", ""), "class": parsed.get("cls", ""),
        "discipline": parsed.get("discipline", ""), "gear": parsed.get("gear", ""),
        "duration": duration, "events": events, "deaths": deaths, "revives": revives,
        "log_damage": log_damage, "counts": dict(counts),
    }


def overkill_at_death(log_damage, death_t):
    """Overkill trimmed from the killing blow: log rows at the death time logged as `first ~tilde`
    with no absorbed field (tilde = remaining HP on the killing hit)."""
    dt = round(float(death_t), 3)
    trim = 0.0
    for row in log_damage:
        if round(row["t"], 3) != dt or row["tilde"] is None or row["absorbed"]:
            continue
        if row["first"] > row["tilde"]:
            trim += row["first"] - row["tilde"]
    return trim


def _drawdown_at_death(events, death_t):
    """Cumulative (damage - effective heals) right after the first death event."""
    dt = round(float(death_t), 3)
    s = 0.0
    for e in events:
        k = e["kind"]
        if k == "damage":
            s += e["amount"]
        elif k == "heal":
            s -= e["amount"]
        elif k == "death" and round(e["t"], 3) == dt:
            return s
    return s


def _max_drawdown(events):
    s = 0.0
    mx = 0.0
    t_at = 0.0
    for e in events:
        k = e["kind"]
        if k == "damage":
            s += e["amount"]
        elif k == "heal":
            s -= e["amount"]
        if s > mx:
            mx, t_at = s, e["t"]
    return mx, t_at


def _stats(series, duration):
    """Time-weighted min / max / mean / sd of a step series [(t, hp), ...] over [0, duration]."""
    if not series:
        return {"min": 0.0, "min_t": 0.0, "max": 0.0, "max_t": 0.0, "mean": 0.0, "sd": 0.0}
    dur = max(float(duration), float(series[-1][0]), 1e-9)
    hmin = hmax = series[0][1]
    tmin = tmax = series[0][0]
    area = 0.0
    area2 = 0.0
    for i, (t, hp) in enumerate(series):
        if hp < hmin:
            hmin, tmin = hp, t
        if hp > hmax:
            hmax, tmax = hp, t
        t_next = series[i + 1][0] if i + 1 < len(series) else dur
        dt = max(0.0, t_next - t)
        area += hp * dt
        area2 += hp * hp * dt
    mean = area / dur
    var = max(0.0, area2 / dur - mean * mean)
    return {"min": hmin, "min_t": tmin, "max": hmax, "max_t": tmax, "mean": mean,
            "sd": math.sqrt(var)}


def _simulate(events, duration, max_hp):
    """Walks the sorted events, clamping HP to [0, max_hp]; returns (series, drops, deaths_seen)."""
    series = [(0.0, float(max_hp))]
    if not events:
        return series, [], []
    drops = []
    deaths_seen = []
    hp = float(max_hp)
    dead = False
    i = 0
    n = len(events)
    while i < n:
        ts = round(events[i]["t"], 3)
        j = i
        grp = []
        while j < n and round(events[j]["t"], 3) == ts:
            grp.append(events[j])
            j += 1
        hp_before = hp
        dmg = defaultdict(lambda: [0, 0.0, []])
        heal = defaultdict(lambda: [0, 0.0])
        died = False
        revived = False
        for e in grp:
            k = e["kind"]
            if k == "damage":
                dmg[e["ability"]][0] += 1
                dmg[e["ability"]][1] += e["amount"]
                dmg[e["ability"]][2].append(e["amount"])
                if not dead:
                    hp = max(0.0, hp - e["amount"])
            elif k == "heal":
                heal[e["ability"]][0] += 1
                heal[e["ability"]][1] += e["amount"]
                if not dead:
                    hp = min(float(max_hp), hp + e["amount"])
            elif k == "death":
                hp = 0.0
                dead = True
                died = True
                deaths_seen.append(e["t"])
            elif k == "revive":
                dead = False
                revived = True
        drop = hp_before - hp
        if dmg and drop > 0.5:
            causes = [{"ability": a, "hits": c, "amount": amt, "amounts": list(amts)} for a, (c, amt, amts) in dmg.items()]
            causes.sort(key=lambda c: -c["amount"])
            heals = [{"ability": a, "hits": c, "amount": amt} for a, (c, amt) in heal.items()]
            heals.sort(key=lambda c: -c["amount"])
            drops.append({
                "t": ts, "drop": drop, "hp_before": hp_before, "hp_after": hp, "death": died,
                "revive": revived, "causes": causes, "heals": heals,
                "damage_total": sum(c["amount"] for c in causes),
            })
        series.append((ts, hp))
        i = j
    dur = float(duration or 0.0)
    if dur > series[-1][0]:
        series.append((dur, hp))
    return series, drops, deaths_seen


def build_timeline(html, parsed=None, max_hp=None, top_n=10):
    """Reconstructs the tank HP curve + statistics + largest HP drops for a parse.

    html: parse-view HTML string. parsed: optional dict from parse_ingest.parse_html(html).
    max_hp: explicit max HP (None -> from the death event, else estimated from the deepest drawdown).
    """
    info = parse_hp_events(html, parsed)
    events = info["events"]
    duration = float(info["duration"] or 0.0)
    deaths = info["deaths"]
    source = "user"
    hp_max = None if max_hp in (None, "", 0) else float(max_hp)
    trim = 0.0
    drawdown = 0.0
    if hp_max is None:
        if deaths:
            drawdown = _drawdown_at_death(events, deaths[0])
            trim = overkill_at_death(info["log_damage"], deaths[0])
            hp_max = max(0.0, drawdown - trim)
            source = "death"
        else:
            mx, _ = _max_drawdown(events)
            hp_max = math.ceil(max(mx, 1.0) / 1000.0) * 1000.0
            source = "estimate"
    hp_max = float(hp_max)
    series, drops, deaths_seen = _simulate(events, duration, hp_max)
    st = _stats(series, duration)
    hp_max_safe = hp_max if hp_max > 0 else 1.0
    pct = lambda v: 100.0 * v / hp_max_safe
    for d in drops:
        d["pct_max"] = pct(d["drop"])
    drops.sort(key=lambda d: (-d["drop"], d["t"]))
    dmg_total = sum(e["amount"] for e in events if e["kind"] == "damage")
    heal_total = sum(e["amount"] for e in events if e["kind"] == "heal")
    for k in ("min", "max", "mean", "sd"):
        st[k + "_pct"] = pct(st[k])
    return {
        "player": info["player"], "boss": info["boss"], "class": info["class"],
        "discipline": info["discipline"], "gear": info["gear"], "duration": duration,
        "max_hp": hp_max, "max_hp_source": source, "overkill_trim": trim,
        "drawdown_at_death": drawdown, "deaths": deaths_seen, "revives": list(info["revives"]),
        "stats": st, "series": series, "drops": drops[:max(1, int(top_n))],
        "damage_total": dmg_total, "heal_total": heal_total, "net_loss": dmg_total - heal_total,
        "counts": info["counts"], "events": events,
    }


def summary_text(res):
    """Human-readable stats + largest drops block for the Parse Compare HP panel."""
    dur = res.get("duration", 0.0)
    st = res["stats"]
    lines = []
    head = f"HP TIMELINE - {res.get('player','?')}"
    if res.get("class"):
        head += f" ({res['class']}" + (f" / {res['discipline']}" if res.get("discipline") else "") + ")"
    if res.get("boss"):
        head += f" vs {res['boss']}"
    lines.append(head)
    deaths = res.get("deaths") or []
    revives = res.get("revives") or []
    d_txt = "none"
    if deaths:
        d_txt = ", ".join(f"{t:.1f}s" for t in deaths[:4])
        if revives:
            d_txt += " (revived " + ", ".join(f"{t:.1f}s" for t in revives[:4]) + ")"
    src = res.get("max_hp_source", "")
    src_txt = {"death": "from the death event", "user": "entered", "estimate": "estimated from deepest drawdown"}.get(src, src)
    lines.append(f"Fight {dur:.1f}s | deaths: {d_txt} | damage {res['damage_total']:,.0f} | effective heals {res['heal_total']:,.0f} | net {res['net_loss']:+,.0f}")
    lines.append(f"Max HP {res['max_hp']:,.0f} ({src_txt})" +
                 (f" - drawdown at death {res['drawdown_at_death']:,.0f} minus killing-hit overkill {res['overkill_trim']:,.0f}"
                  if res.get("max_hp_source") == "death" and res.get("overkill_trim") else ""))
    lines.append(
        "HP  min {:,.0f} ({:.1f}%) @ {:.1f}s | max {:,.0f} ({:.1f}%) @ {:.1f}s | mean {:,.0f} ({:.1f}%) | sd {:,.0f} ({:.1f}%)  [time-weighted]".format(
            st["min"], st["min_pct"], st["min_t"], st["max"], st["max_pct"], st["max_t"],
            st["mean"], st["mean_pct"], st["sd"], st["sd_pct"]))
    lines.append("LARGEST HP DROPS")
    if not res["drops"]:
        lines.append("  (no HP drops recorded)")
    for k, d in enumerate(res["drops"], 1):
        death = "  DEATH" if d.get("death") else ""
        heal = ""
        if d.get("heals"):
            heal = " | +{} healed at same time ({})".format(
                f"{sum(h['amount'] for h in d['heals']):,.0f}",
                ", ".join(f"{h['ability']} {h['amount']:,.0f}" for h in d["heals"][:2]))
        lines.append(" #{:<2d} {:>6.1f}s  -{:,.0f}  ({:.1f}% max)   {:,.0f} -> {:,.0f}{}{}".format(
            k, d["t"], d["drop"], d["pct_max"], d["hp_before"], d["hp_after"], death, heal))
        parts = []
        for c in d["causes"]:
            per = ""
            if 1 < c["hits"] <= 4:
                per = " (" + " + ".join(f"{a:,.0f}" for a in c["amounts"]) + ")"
            head = f"{c['ability']} x{c['hits']}: {c['amount']:,.0f}" if c["hits"] > 1 else f"{c['ability']}: {c['amount']:,.0f}"
            parts.append(head + per)
        over = ""
        if d.get("death") and res.get("overkill_trim"):
            over = f" (killing hit overkill {res['overkill_trim']:,.0f} trimmed)"
        lines.append("      " + " + ".join(parts) + over)
    return "\n".join(lines)
