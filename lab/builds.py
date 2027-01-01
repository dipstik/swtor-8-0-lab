"""Build/gear model: rating budgets, presets, save/load, engine-stat mapping."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "SwtorSim"
BUILDS_DIR = ROOT / "builds"

# Rating fields shown in the Build tab (label -> build key)
RATING_FIELDS = [
    ("Mastery", "Mastery"),
    ("Endurance", "Endurance"),
    ("Power", "Power"),
    ("Force-Tech Power", "Force-Tech Power"),
    ("Critical Rating", "Critical Rating"),
    ("Alacrity Rating", "Alacrity Rating"),
    ("Accuracy Rating", "Accuracy Rating"),
    ("Defense Rating", "Defense Rating"),
    ("Shield Rating", "Shield Rating"),
    ("Absorb Rating", "Absorb Rating"),
    ("Armor Rating", "Armor Rating"),
]

ENGINE_STAT_KEYS = [
    "Mastery",
    "Power",
    "Force-Tech Power",
    "Critical Rating",
    "Alacrity Rating",
    "Accuracy Rating",
]

DEFAULT_BUILD = {
    "Mastery": 23098,
    "Endurance": 23868,
    "Power": 18498,
    "Force-Tech Power": 11740,
    "Critical Rating": 2945,
    "Alacrity Rating": 6048,
    "Accuracy Rating": 2910,
    "Defense Rating": 0,
    "Shield Rating": 0,
    "Absorb Rating": 0,
    "Armor Rating": 0,
    "Base HP": 109482,
    "Base Defense": 0.05,
    "Budget": 0,  # optional: total pool used by pool-constrained manifold modes
}

# A tank-flavoured default (level 85 8.0 style totals)
TANK_BUILD = {
    "Mastery": 24976,
    "Endurance": 35860,
    "Power": 0,
    "Force-Tech Power": 9783,
    "Critical Rating": 1000,
    "Alacrity Rating": 2322,
    "Accuracy Rating": 0,
    "Defense Rating": 11928,   # 8.0 IR 380: 10 tank pieces x 987 Def + 14 x 147 Def augments
    "Shield Rating": 4050,     # 5 Shielder pieces x 810
    "Absorb Rating": 4050,
    "Armor Rating": 12728,
    "Base HP": 109482,
    "Base Defense": 0.05,
    "Budget": 0,
}


# Healer gear template (8.0 IR 380): no Accuracy Rating (heals cannot miss and healer pieces
# cannot roll Accuracy); the tertiary budget is the default build's Crit+Alac+Accuracy pool
# (11,903) split at the Heal gear-picker optimum: Crit 5,824 / Alacrity 6,079 / Power 0.
# HPS +5.9% vs DEFAULT_BUILD's wasted-Accuracy layout (crit 31.12% -> 38.11%, GCD stays 1.3 s).
HEAL_BUILD = {
    **DEFAULT_BUILD,
    "Critical Rating": 5824,
    "Alacrity Rating": 6079,
    "Accuracy Rating": 0,
}


def normalize_build(data):
    """Returns a build dict with every known key present and ints coerced."""
    out = dict(DEFAULT_BUILD)
    for key, value in (data or {}).items():
        if key in ("Base HP", "Base Defense", "Budget"):
            out[key] = value
        else:
            try:
                out[key] = int(round(float(value)))
            except (TypeError, ValueError):
                out[key] = 0
    return out


def load_build(path):
    p = Path(path)
    raw = json.loads(p.read_text(encoding="utf-8"))
    return normalize_build(raw)


def save_build(build, path):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(normalize_build(build), indent=2), encoding="utf-8")
    return p


def engine_stats(build):
    """Subset of build keys the SwtorSim engine reads (stats JSON)."""
    b = normalize_build(build)
    return {k: int(b.get(k, 0)) for k in ENGINE_STAT_KEYS}


def list_presets():
    """Preset builds: SwtorSim data/builds files + lab built-ins."""
    presets = []
    builds_dir = ENGINE / "data" / "builds"
    if builds_dir.is_dir():
        for f in sorted(builds_dir.glob("*.json")):
            presets.append(("Engine: " + f.stem, str(f)))
    BUILDS_DIR.mkdir(exist_ok=True)
    for f in sorted(BUILDS_DIR.glob("*.json")):
        presets.append(("Lab: " + f.stem, str(f)))
    presets.append(("Lab: default 1.3s DPS (L85)", "__default__"))
    presets.append(("Lab: tank (L85)", "__tank__"))
    return presets


def preset_build(path):
    if path == "__default__":
        return normalize_build(DEFAULT_BUILD)
    if path == "__tank__":
        return normalize_build(TANK_BUILD)
    return load_build(path)