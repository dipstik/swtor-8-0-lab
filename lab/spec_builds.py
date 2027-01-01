"""Build-state resolver over the 8.0.0c harvested spec data (domain, tkinter-free).

Reads docs/spec_data_8_0_0c/<folder>_<spec>.json (from tools/spec_harvest.py).
resolve_build(spec_key, choices) sums the always-on (flat) passives of the discipline plus the
flat parts of the chosen talent rows, and lists the remaining triggered buffs/procs separately
(duration / stacks / trigger / gates / call_chain) so uptime models can be applied by the caller.

spec_key is "Class/Spec" as in docs/spec_data_8_0_0c/index.json, e.g. "Assassin/Darkness".
choices maps tree tier level (23, 27, 39, 43, 51, 64, 68, 73) -> column (1..3) or option fqn/name;
default is column 1 for every tier.
"""
import json, os, glob

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "docs", "spec_data_8_0_0c")

_CACHE = {}

_INDEX = {}

def _index():
    if not _INDEX:
        fp = os.path.join(DATA, "index.json")
        with open(fp, encoding="utf-8") as fh:
            _INDEX.update(json.load(fh))
    return _INDEX

def spec_keys():
    return sorted(_index())

def spec_file(spec_key):
    idx = _index()
    if spec_key not in idx:
        raise KeyError(spec_key)
    return os.path.join(DATA, idx[spec_key]["file"])

def load_spec(spec_key):
    if spec_key not in _CACHE:
        with open(spec_file(spec_key), encoding="utf-8") as fh:
            _CACHE[spec_key] = json.load(fh)
    return _CACHE[spec_key]

def _trigs(stat):
    out = list(stat.get("trigger_detail") or [])
    for step in (stat.get("call_chain") or []):
        out.extend(step.get("trigger") or [])
    return out

def _gates(stat):
    out = list(stat.get("gates") or [])
    for step in (stat.get("call_chain") or []):
        out.extend(step.get("gates") or [])
    return out

def stat_kind(stat):
    """flat = always-on; buff = duration/stack/trigger gate; see tools/spec_audit.py."""
    if stat.get("op") == "stat_change":
        return "flat"
    trigs = _trigs(stat); gates = _gates(stat)
    names = {t.get("trigger") for t in trigs if t.get("trigger")}
    specs = [t["ints"]["ability_spec"] for t in trigs if isinstance(t.get("ints"), dict) and t["ints"].get("ability_spec")]
    st = stat.get("stacks") or {}
    maxst = st.get("max") or st.get("max_stack")
    if not stat.get("call_chain") and not gates and names <= {"on_apply"} and not stat.get("duration") and not maxst:
        return "flat"
    if specs:
        return "ability_triggered"
    if gates:
        return "talent_gated" if any(g.get("type") == "has_ability" for g in gates) else "conditional_gate"
    return "buff"

def add_stat(dst, name, value):
    dst[name] = round(dst.get(name, 0.0) + float(value or 0.0), 6)

def _rows_of(entry):
    rows = []
    for st in entry.get("stats") or []:
        if st.get("value") is None:
            continue
        rows.append(st)
    return rows

def _describe_effect(entry, stat, kind):
    d = {
        "entry": entry.get("name"), "fqn": entry.get("fqn"), "stat": stat.get("stat"),
        "value": stat.get("value"), "kind": kind,
        "trigger": sorted({t.get("trigger") for t in _trigs(stat) if t.get("trigger")}),
        "duration": stat.get("duration"),
        "max_stack": (stat.get("stacks") or {}).get("max"),
        "initial_stack": (stat.get("stacks") or {}).get("initial"),
    }
    specs = [t["ints"]["ability_spec"] for t in _trigs(stat)
             if isinstance(t.get("ints"), dict) and t["ints"].get("ability_spec")]
    if specs:
        d["ability_spec"] = specs[0]
    gates = _gates(stat)
    if gates:
        d["gates"] = gates
    if stat.get("call_chain"):
        d["call_chain"] = stat["call_chain"]
    return d

def choice_rows(spec_key):
    """{level: [ {column, fqn, name, fqns, names}, ... ]} (one option per column, sorted)."""
    d = load_spec(spec_key)
    grouped = {}
    for t in d.get("tree") or []:
        grouped.setdefault(int(t["level"]), {}).setdefault(int(t["column"]), []).append(t)
    rows = {}
    for lvl, cols in grouped.items():
        opts = []
        for col in sorted(cols):
            items = cols[col]
            fqns = [it["fqn"] for it in items]
            names = [it.get("name") or it["fqn"].split(".")[-1] for it in items]
            opts.append({"column": col, "fqn": fqns[0], "name": names[0],
                         "fqns": fqns, "names": names})
        rows[lvl] = opts
    return rows

def resolve_choices(spec_key, choices=None):
    """Normalises choices (level -> column int | option fqn | option name) to option dicts."""
    rows = choice_rows(spec_key)
    out = {}
    choices = choices or {}
    for lvl, opts in rows.items():
        sel = choices.get(lvl, choices.get(str(lvl), 1))
        pick = None
        for o in opts:
            if sel in (o["column"], str(o["column"])) or sel == o["fqn"] or sel == o["name"] \
               or sel in o.get("fqns", []) or sel in o.get("names", []):
                pick = o
                break
        if pick is None and opts:
            pick = opts[0]
        if pick:
            out[lvl] = pick
    return out

def resolve_build(spec_key, choices=None):
    """Sums flat always-on stats for the discipline + chosen talent rows.

    Returns:
      flat: {stat: total}  (always-on passives + flat parts of chosen rows + flat parts of actives
             that are passive-type; actives with durations land in `buffs`)
      sources: list of {entry, fqn, stat, value, origin}
      buffs: list of triggered/buff stat descriptors (duration/stacks/trigger/ability_spec/gates)
      meta: list of modify_meta_stat descriptors
      actives: baseline active abilities with their stat rows (for rotation-maintained buffs)
      choices: resolved {level: {column, fqn, name}}
    """
    d = load_spec(spec_key)
    entries = d["entries"]
    picked = resolve_choices(spec_key, choices)
    picked_fqns = {fq for v in picked.values() for fq in (v.get("fqns") or [v["fqn"]])}
    flat, sources, buffs, meta, actives = {}, [], [], [], []
    for fq, e in entries.items():
        if e.get("missing"):
            continue
        in_baseline = "baseline" in (e.get("sources") or [])
        in_pick = fq in picked_fqns
        if not (in_baseline or in_pick):
            continue
        origin = "talent L" + str(next((l for l, v in picked.items() if v["fqn"] == fq), "?")) if in_pick else "passive"
        if in_pick:
            origin = "talent"
        etype = e.get("type")
        for st in _rows_of(e):
            kind = stat_kind(st)
            val = st.get("value")
            if kind == "flat":
                # active abilities' on_apply stats are usually buffs/utility, not always-on:
                if etype == "active" and not in_pick:
                    actives.append(_describe_effect(e, st, "active"))
                else:
                    add_stat(flat, st["stat"], val)
                    sources.append({"entry": e.get("name"), "fqn": fq, "stat": st["stat"],
                                    "value": val, "origin": origin})
            else:
                desc = _describe_effect(e, st, kind)
                if etype == "active" and not in_pick:
                    actives.append(desc)
                else:
                    buffs.append(desc)
        for m in (e.get("meta_stats") or []):
            if "baseline" in (e.get("sources") or []) or in_pick:
                meta.append({"entry": e.get("name"), "fqn": fq, "tags": m.get("tags"),
                             "amount": m.get("amount"), "stat_id": m.get("stat_id")})
    return {"spec": spec_key, "choices": picked, "flat": flat, "sources": sources,
            "buffs": buffs, "meta": meta, "actives": actives}

# ---- readable grouping for dossiers/tables -----------------------------------------------

def fmt_pct(v):
    return f"{v * 100:+.2f}%" if abs(v) < 10 else f"{v:+.3g}"

CATEGORY_STATS = {
    "Defense (M/R)": ("melee_defense", "ranged_defense"),
    "Resist (F/T)": ("force_defense", "tech_defense"),
    "Shield chance": ("melee_glance_chance", "ranged_glance_chance", "force_glance_chance", "tech_glance_chance"),
    "Absorb": ("melee_glance_absorb", "ranged_glance_absorb", "force_glance_absorb", "tech_glance_absorb"),
    "DR K/E": ("damage_reduction_kinetic", "damage_reduction_energy"),
    "DR I/E": ("damage_reduction_internal", "damage_reduction_elemental"),
    "Armor rating %": ("rtg_armor",),
    "Endurance %": ("endurance",),
    "Mastery %": ("mastery",),
    "Crit chance": ("melee_critical_chance", "ranged_critical_chance", "force_critical_chance", "tech_critical_chance"),
    "Accuracy": ("melee_accuracy", "ranged_accuracy", "force_accuracy", "tech_accuracy"),
    "Alacrity": ("instant_reduction_percentage", "spell_casting_reduction_percentage", "spell_channeling_reduction_percentage"),
    "Damage done": ("damage_done_modifier_percentage",),
}

def grouped(flat):
    """Aggregates per-school raw stats into display rows (distinct value(s) per category)."""
    out = {}
    for cat, keys in CATEGORY_STATS.items():
        vals = sorted({round(flat.get(k, 0.0), 5) for k in keys if k in flat})
        if vals:
            out[cat] = vals[0] if len(vals) == 1 else vals
    return out

def flat_text(flat, max_items=14):
    parts = []
    for k, v in sorted(flat.items(), key=lambda kv: (-abs(kv[1]), kv[0])):
        if abs(v) < 1e-9:
            continue
        parts.append(f"{k} {'{:+g}'.format(round(v, 5))}")
        if len(parts) >= max_items:
            break
    return ", ".join(parts)


# ---- build state -> tank profile fields ------------------------------------------------

def _bfirst(rows, entry_name, stat):
    for r in rows or []:
        if r.get("entry") == entry_name and r.get("stat") == stat:
            return r
    return None

def _entry_named(entries, name):
    for e in entries.values():
        if e.get("name") == name:
            return e
    return None

def tank_profile_from_build(spec_key, choices=None):
    """Maps a resolved discipline build onto tank profile fields (see lab.tank.PROFILE_FIELDS).

    Passive fields come from the always-on flat sums (class/stance passives + flat chosen talents);
    active fields are the maintained/proc buffs with no long cooldowns, at single-target stacks
    (Dark Bulwark 10, Harnessed Darkness 4, Redirected Wrath 1, Defensive Slashes 3, Leviathan's
    Hide 1, Heat Screen 6 incl. Thermal Screen, Shield Enhancers 3 + L39 choice, Aegis Assault,
    Firestorm, Through Strength if chosen).  Guild/class buff toggles are NOT set here.
    Returns a dict of overrides only.
    """
    r = resolve_build(spec_key, choices)
    flat = r["flat"]
    entries = load_spec(spec_key)["entries"]
    cls = spec_key.split("/")[0]

    def fv(*keys):
        for k in keys:
            if flat.get(k):
                return flat[k]
        return 0.0

    prof = {}
    prof["armor_mult"] = flat.get("rtg_armor", 0.0)
    prof["armor_weight_mult"] = 0.52967 if cls == "Assassin" else 1.0
    prof["defense_passive"] = fv("melee_defense", "ranged_defense")
    prof["resist_passive"] = fv("force_defense", "tech_defense")
    prof["shield_passive"] = fv("melee_glance_chance", "ranged_glance_chance")
    prof["absorb_passive"] = fv("melee_glance_absorb", "ranged_glance_absorb")
    dr_ke = fv("damage_reduction_kinetic", "damage_reduction_energy")
    dr_ie = fv("damage_reduction_internal", "damage_reduction_elemental")
    prof["dr_passive"] = round(dr_ke, 6)
    prof["dr_e"] = round(max(0.0, dr_ie - dr_ke), 6)
    prof["endurance_pct"] = flat.get("endurance", 0.0)
    crit4 = [flat.get(sfx + "_critical_chance", 0.0) for sfx in ("melee", "ranged", "force", "tech")]
    prof["crit_passive"] = min(crit4) if crit4 else 0.0
    prof["accuracy_passive"] = max(flat.get(sfx + "_accuracy", 0.0) for sfx in ("melee", "ranged", "force", "tech"))

    from lab import cycle_math as CM

    from lab import cycle_math as CM, tree_options as TO

    if cls == "Assassin":
        hd = _bfirst(r["buffs"], "Harnessed Darkness", "damage_reduction_kinetic")
        dr_act = (hd["value"] * (hd["max_stack"] or 1)) if hd else 0.0   # maintained 4 stacks (perfect exec)
        dr_act += CM.redirected_wrath()                                    # Wither 5 s / 10 s cd, 1 stack ST
        prof["dr_active"] = round(dr_act, 6)
        dw_sh = _bfirst(r["actives"], "Dark Ward", "melee_glance_chance")
        shield_act = dw_sh["value"] if dw_sh else 0.0
        if _entry_named(entries, "Dark Bastion") is not None:
            shield_act += 0.03  # Dark Bastion: +3% shield chance (and +2 charges)
        prof["shield_active"] = round(shield_act, 6)
        dw_ab = _bfirst(r["actives"], "Dark Ward", "melee_glance_absorb")
        bulwark_max = ((dw_ab.get("max_stack") if dw_ab else None) or 8) + 2  # +2 charges Dark Bastion
        # absorb_active = Dark Bulwark static placeholder (10 x 1%, replaced by the dynamic ward
        # cycle in tank.dark_ward_model via dw_bulwark_flat=0.10) + Redirected Wrath time-average
        prof["absorb_active"] = round(bulwark_max * (dw_ab["value"] if dw_ab else 0.01)
                                      + CM.redirected_wrath(), 6)

    elif cls == "Juggernaut":
        bb = _bfirst(r["buffs"], "Blade Barricade", "melee_defense")
        def_act = bb["value"] if bb else 0.0                    # Retaliation 10 s buff, cd 6 s -> maintained
        def_act += CM.defensive_slashes()                        # Ravage 3x2% x 6/18 (6.0 formula)
        prof["defense_active"] = round(def_act, 6)
        prof["resist_active"] = round(def_act, 6)
        aa = _bfirst(r["actives"], "Aegis Assault", "damage_reduction_kinetic")
        dr_act = (aa["value"] if aa else 0.0)                    # Aegis 20 s buff on 15 s cd -> maintained
        dr_act += CM.leviathans_hide()                           # Crushing Blow 2.5% x 10/12 (1 stack ST)
        prof["dr_active"] = round(dr_act, 6)
        aa_abs = _bfirst(r["actives"], "Aegis Assault", "melee_glance_absorb")
        prof["absorb_active"] = round(aa_abs["value"], 6) if aa_abs else 0.0

    elif cls == "Powertech":
        se = _bfirst(r["buffs"], "Shield Enhancers", "melee_glance_chance")
        # Rocket Punch 9 s cd keeps the 15 s / 3-stack buff refreshed -> always 3 stacks
        prof["shield_active"] = round((se["value"] * (se["max_stack"] or 1)) if se else 0.0, 6)
        heat = CM.heat_screen_cycle()   # Thermal Screen (max 6) + Heated Absorbers (30%) + Heat Release 1%
        prof["absorb_active"] = round(heat["total_absorb"], 6)   # Heat Screen stacks + Heat Blast 30% buff
        prof["dr_active"] = round(CM.firestorm_avg(), 6)         # Firestorm 3% DR, 10 s of 18 s cd

    # constant accuracy debuffs from baseline abilities/passives: a -5% melee/ranged accuracy
    # debuff maintained by the rotation (Discharge, Quake) is +5% defense chance for M/R attacks
    # (kw_named / kw_bland, and ew if present); force/tech accuracy debuffs map to resist.
    # Rows not maintainable by the rotation (e.g. Oil Slick 60 s cd, duration 1 s) are skipped.
    acc_def = 0.0
    acc_res = 0.0
    for _fq, e in entries.items():
        if "baseline" not in (e.get("sources") or []):
            continue
        cd = float(e.get("cooldown") or 0.0)
        for st in (e.get("stats") or []):
            v = st.get("value")
            if v is None or v >= 0 or not str(st.get("stat", "")).endswith("_accuracy"):
                continue
            dur = float(st.get("duration") or 0.0)
            if cd > 0.0 and dur and cd > dur:
                continue  # not maintainable (long-CD debuff)
            if st["stat"] in ("melee_accuracy", "ranged_accuracy"):
                acc_def = max(acc_def, abs(float(v)))
            elif st["stat"] in ("force_accuracy", "tech_accuracy"):
                acc_res = max(acc_res, abs(float(v)))
    if acc_def:
        prof["defense_active"] = round(prof.get("defense_active", 0.0) + acc_def, 6)
    if acc_res:
        prof["resist_active"] = round(prof.get("resist_active", 0.0) + acc_res, 6)

    # tree options: steady mitigation fields from lab/tree_options.py (all 72 options classified)
    for k, v in TO.steady_fields(spec_key, r["choices"]).items():
        prof[k] = round(prof.get(k, 0.0) + v, 6)
    return prof

def tank_profile(spec_key, choices=None, base=None, presets=None):
    """Full tank profile: DEFAULT_PROFILE < preset (if given) < base < build-state overrides."""
    from lab import tank
    prof = dict(tank.DEFAULT_PROFILE)
    if presets:
        prof.update(presets)
    if base:
        prof.update(base)
    prof.update(tank_profile_from_build(spec_key, choices))
    return prof


# Class model constants that are NOT build choices (Dark Ward / Bulwark dynamic cycle for Sin).
TANK_MODEL_PARAMS = {
    "Assassin/Darkness": {"dw_dynamic": 1.0, "dw_bulwark_flat": 0.10},
}

TANK_PRESET_SPEC = {
    "Assassin / Darkness (Shadow / Kinetic Combat)": "Assassin/Darkness",
    "Juggernaut / Immortal (Guardian / Defense)": "Juggernaut/Immortal",
    "Powertech / Shield Tech (Vanguard / Shield Specialist)": "Powertech/Shield Tech",
}

def spec_key_for_preset(preset_name):
    """Maps a lab.tank.TANK_PRESETS label to a spec key (None for Custom / unknown)."""
    return TANK_PRESET_SPEC.get(preset_name)


# Reverse map for the Character sheet: every tank discipline (including Republic mirrors)
# gets its class preset's always-on stance accuracy. Sentinel/Combat is deliberately absent
# even though its shipped run-config role is mislabelled tank in codex.list_specs().
TANK_SPEC_PRESET = {
    "Assassin/Darkness": "Assassin / Darkness (Shadow / Kinetic Combat)",
    "Shadow/Kinetic Combat": "Assassin / Darkness (Shadow / Kinetic Combat)",
    "Juggernaut/Immortal": "Juggernaut / Immortal (Guardian / Defense)",
    "Guardian/Defense": "Juggernaut / Immortal (Guardian / Defense)",
    "Powertech/Shield Tech": "Powertech / Shield Tech (Vanguard / Shield Specialist)",
    "Vanguard/Shield Specialist": "Powertech / Shield Tech (Vanguard / Shield Specialist)",
}


def tank_preset_for_spec(spec_key):
    """Returns the TANK_PRESETS label for a tank discipline key ('Assassin / Darkness' or 'Assassin/Darkness')."""
    k = str(spec_key or "").replace(" / ", "/").strip()
    return TANK_SPEC_PRESET.get(k)

def parse_choices_text(text):
    """'23:2, 39:Heat Release' -> {23: 2, 39: 'Heat Release'} (tier:column or tier:option name)."""
    out = {}
    for part in (text or "").replace(";", ",").split(","):
        part = part.strip()
        if not part or ":" not in part:
            continue
        lvl, sel = part.split(":", 1)
        sel = sel.strip()
        try:
            lvl = int(lvl.strip())
        except ValueError:
            continue
        out[lvl] = int(sel) if sel.isdigit() else sel
    return out
