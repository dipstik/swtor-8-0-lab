"""Tree-choice and loadout option catalogues for the Build tab (tkinter-free).

- Tree choices: per-spec levels (23..73) and columns with display labels from
  docs/spec_data_8_0_0c/<class>_<spec>.json.
- Loadout: Tactical / Legendary items from SwtorSim data/extractor/live/gear_abilities_talents.json
  filtered by class token (or generic), and Relic on-hit/on-use blueprints from parsed abl.
"""
import glob
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENER = ROOT / "SwtorSim" / "data" / "extractor" / "live" / "gear_abilities_talents.json"
SPEC_DIR = ROOT / "docs" / "spec_data_8_0_0c"
ABL_DIR = ROOT / "SwtorSim" / "data" / "extractor" / "live" / "parsed" / "abl"

CLASS_TOKEN = {
    "Assassin": {"tactical": "inq_con", "legendary": "inq_con"},
    "Sorcerer": {"tactical": "inq_con", "legendary": "inq_con"},
    "Shadow": {"tactical": "inq_con", "legendary": "inq_con"},
    "Sage": {"tactical": "inq_con", "legendary": "inq_con"},
    "Juggernaut": {"tactical": "war_kni", "legendary": "war_kni"},
    "Marauder": {"tactical": "war_kni", "legendary": "war_kni"},
    "Guardian": {"tactical": "war_kni", "legendary": "war_kni"},
    "Sentinel": {"tactical": "war_kni", "legendary": "war_kni"},
    "Operative": {"tactical": "age_smu", "legendary": "age_smu"},
    "Sniper": {"tactical": "age_smu", "legendary": "age_smu"},
    "Scoundrel": {"tactical": "age_smu", "legendary": "age_smu"},
    "Gunslinger": {"tactical": "age_smu", "legendary": "age_smu"},
    "Powertech": {"tactical": "bou_tro", "legendary": "bh_tr"},
    "Mercenary": {"tactical": "bou_tro", "legendary": "bh_tr"},
    "Vanguard": {"tactical": "bou_tro", "legendary": "bh_tr"},
    "Commando": {"tactical": "bou_tro", "legendary": "bh_tr"},
}

_SPEC_FILES = None
_GEAR = None


def _spec_files():
    global _SPEC_FILES
    if _SPEC_FILES is None:
        idx = {}
        for f in glob.glob(str(SPEC_DIR / "*.json")):
            b = os.path.basename(f)
            if b in ("index.json", "audit_summary.json"):
                continue
            try:
                with open(f, encoding="utf-8") as fh:
                    j = json.load(fh)
            except Exception:
                continue
            idx[f"{j.get('class')} / {j.get('spec')}"] = (f, j)
        _SPEC_FILES = idx
    return _SPEC_FILES


def tree_options(spec_key):
    """Returns [{level, options:[{column,label,names}]}] for a spec key ('Class / Spec')."""
    ent = _spec_files().get(spec_key)
    if not ent:
        return []
    _f, j = ent
    by = {}
    for row in j.get("tree") or []:
        lv = int(row.get("level") or 0)
        col = int(row.get("column") or 0)
        nm = row.get("name") or ""
        by.setdefault(lv, {}).setdefault(col, [])
        if nm and nm not in by[lv][col]:
            by[lv][col].append(nm)
    out = []
    for lv in sorted(by):
        opts = []
        for col in sorted(by[lv]):
            names = by[lv][col]
            opts.append({"column": col, "label": f"{col}: " + " / ".join(names), "names": names})
        out.append({"level": lv, "options": opts})
    return out


def gear_catalogue():
    global _GEAR
    if _GEAR is None:
        with open(GENER, encoding="utf-8") as fh:
            raw = json.load(fh)
        _GEAR = [{"name": k, "fqn": v} for k, v in raw.items() if isinstance(v, str)]
    return _GEAR


def _item_name_for_fqn(fqn):
    for g in gear_catalogue():
        if g["fqn"] == fqn:
            return g["name"]
    # fallback: parsed blueprint name
    tail = fqn.split(".")
    for pat in ("itm/tactical/**/*.json", "itm/legendary/**/*.json", "itm/relic/**/*.json"):
        for f in glob.glob(str(ABL_DIR / pat), recursive=True):
            try:
                with open(f, encoding="utf-8") as fh:
                    b = json.load(fh)
            except Exception:
                continue
            if b.get("fqn") == fqn and b.get("name"):
                return b["name"]
    return fqn.split(".")[-1].replace("_", " ").title()


def class_items(spec_class, kind):
    """kind in ('tactical','legendary'). Filtered to generic + class token items."""
    tok = CLASS_TOKEN.get(spec_class) or {}
    token = tok.get(kind) if isinstance(tok, dict) else tok
    out = []
    for g in gear_catalogue():
        fqn = g["fqn"]
        if f".{kind}." not in fqn:
            continue
        if ".generic." in fqn or (token and f".{token}." in fqn):
            out.append((g["name"], fqn))
    # de-dup by fqn/name, sorted
    seen = set(); res = []
    for nm, fqn in sorted(out):
        if (nm, fqn) in seen:
            continue
        seen.add((nm, fqn)); res.append((nm, fqn))
    return res


def relic_items():
    out = []
    for f in glob.glob(str(ABL_DIR / "itm" / "relic" / "**" / "*.json"), recursive=True):
        try:
            b = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception:
            continue
        if b.get("fqn"):
            out.append((b.get("name") or b["fqn"].split(".")[-3], b["fqn"]))
    return sorted(set(out))


def options_for_class(spec_class):
    return {
        "tactical": class_items(spec_class, "tactical"),
        "legendary": class_items(spec_class, "legendary"),
        "relic": relic_items(),
    }


def default_loadout(spec_class, preset):
    opts = options_for_class(spec_class)
    def pick(options, fqn):
        for nm, f in options:
            if f == fqn:
                return nm
        return "(custom) " + str(fqn).split(".")[-1]
    tac = pick(opts["tactical"], preset.get("tactical_fqn")) if preset.get("tactical_fqn") else ""
    legs = [pick(opts["legendary"], f) for f in (preset.get("legendary_fqns") or [])][:2]
    while len(legs) < 2:
        legs.append("")
    rels = [pick(opts["relic"], f) for f in (preset.get("relic_fqns") or [])][:2]
    while len(rels) < 2:
        rels.append("")
    return {"tactical": tac, "legendary": legs, "relic": rels}
