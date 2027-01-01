"""Rotation logic from abilities, procs and cooldowns + build-difference rotation variants.

Data sources:
  * 8.0.0c harvest / parsed abl blueprints (cooldown, activation, cost, damage actions)
  * rotation DSL (fixed / optional / priority_block / weave / pre_combat / loop) + its rule predicates
  * parse evidence (docs/parses/dummy_top_*.html via lab.parse_evidence) -> observed ability usage,
    option-ability presence (infers build columns), share/cadence targets
  * build <-> rotation coupling (lab.rotation_coupling)

Variant generator: for a coupled tier/column where the shipped rotation references an ability the
column does not grant, replace that ability with a damaging active granted by the chosen column
(same-cooldown replacement) or remove the step/pool entry when the alternative is utility only.
"""
import glob, json, os, re, sys
from collections import Counter, defaultdict

from lab import parse_evidence, rotation_coupling as RC, spec_builds

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "SwtorSim")
ABL_DIR = os.path.join(ENGINE, "data", "extractor", "live", "parsed", "abl")
VARIANTS_DIR = os.path.join(ROOT, "research", "rotation_variants")

_BP = None
def blueprints():
    global _BP
    if _BP is None:
        idx = {}
        for f in glob.glob(os.path.join(ABL_DIR, "**", "*.json"), recursive=True):
            idx[os.path.basename(f)[:-5]] = f
        _BP = idx
    return _BP

def blueprint(ability_id):
    p = blueprints().get(ability_id)
    if not p:
        return None
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return None

def _has_damage(obj):
    if isinstance(obj, dict):
        if obj.get("action_type") == "damage":
            return True
        return any(_has_damage(v) for v in obj.values())
    if isinstance(obj, list):
        return any(_has_damage(v) for v in obj)
    return False

def ability_role(bp):
    """Cooldown / resource / activation bucket used by the logic rules."""
    if not bp:
        return "unknown"
    cd = float(bp.get("cooldown") or 0.0)
    act = (bp.get("activation") or {}).get("type")
    if bp.get("type") == "passive":
        return "passive"
    if cd <= 0:
        return "filler/rotational"
    if cd <= 6.0:
        return "short-CD rotational (<=6s)"
    if cd <= 30.0:
        return "medium-CD (<=30s)"
    return "long-CD (>30s, excluded from steady logic)"

# ---------------------------------------------------------------------------- option actives
def option_active_info(spec, level, col):
    """Active abilities granted by one tree column -> list of dicts (ability_id, name, cooldown,
    activation, damaging, exclusive)."""
    d = spec_builds.load_spec(spec)
    rows = spec_builds.choice_rows(spec)
    if not rows:
        return []
    lvl = int(level)
    cols = {int(o["column"]): o for o in rows[lvl]}
    def act_ids(o):
        out = {}
        for fq in o["fqns"]:
            e = d["entries"].get(fq) or {}
            if e.get("type") == "active":
                aid = fq.split(".")[-1]
                out[aid] = e
        return out
    all_ids = {c: act_ids(o) for c, o in cols.items()}
    common = set.intersection(*[set(v) for v in all_ids.values()]) if all_ids else set()
    info = []
    for aid, e in all_ids.get(int(col), {}).items():
        bp = blueprint(aid)
        if bp is not None:
            damaging = _has_damage(bp.get("effects"))
            cd = float(bp.get("cooldown") or 0.0)
            act = (bp.get("activation") or {}).get("type")
            nm = bp.get("name") or e.get("name")
        else:
            cd = float(e.get("cooldown") or 0.0)
            act = (e.get("activation") or {}).get("type")
            nm = e.get("name") or aid
            damaging = (0 < cd <= 30.0)
        # engine ability_db registers the display name slug; rotation ability_ids use that slug
        rid = re.sub(r"[^a-z0-9]+", "_", (nm or aid).lower().strip()).strip("_") or aid
        info.append({"ability_id": rid, "fqn_ability": aid, "name": nm, "cooldown": cd, "activation": act,
                     "damaging": bool(damaging), "exclusive": aid not in common})
    info.sort(key=lambda x: (not x["exclusive"], not x["damaging"], x["cooldown"]))
    return info

# ---------------------------------------------------------------------------- rotation doc helpers
def load_rotation(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)

def rotation_steps(doc):
    if isinstance(doc, list):
        return doc
    if isinstance(doc, dict):
        return doc.get("sequence") or doc.get("steps") or []
    return []

def flatten_steps(steps, out=None):
    out = out if out is not None else []
    for s in steps or []:
        if not isinstance(s, dict):
            continue
        out.append(s)
        if s.get("steps"):
            flatten_steps(s["steps"], out)
    return out

def rotation_summary(doc):
    """Step counts, rule predicate counts and abilities referenced."""
    steps = flatten_steps(rotation_steps(doc))
    types = Counter(s.get("type") for s in steps)
    rules = Counter()
    abilities = set()
    def add_rules(r):
        for k in (r or {}):
            rules[k] += 1
    for s in steps:
        if s.get("ability_id"): abilities.add(s["ability_id"])
        add_rules(s.get("rules"))
        for o in (s.get("pool") or []):
            if isinstance(o, dict):
                if o.get("ability_id"): abilities.add(o["ability_id"])
                add_rules(o.get("rules"))
    return {"n_steps": len(steps), "types": dict(types), "rule_predicates": dict(rules), "abilities": sorted(abilities)}

def spec_ability_logic(spec, choices=None):
    """Ability table for the spec's chosen loadout with cooldown-based roles + rotation summary."""
    from lab import codex
    cspec = next((s for s in codex.list_specs() if s["key"].replace(" / ", "/") == spec), None)
    if not cspec:
        return {}
    preset = codex.ensure_preset(cspec)
    ch = dict(preset.get("choices") or {}) if choices is None else choices
    spec_path = os.path.join(ENGINE, cspec["path"]) if not os.path.isabs(cspec["path"]) else cspec["path"]
    if not os.path.exists(spec_path):
        spec_path = os.path.join(ROOT, cspec["path"])
    with open(spec_path, encoding="utf-8") as fh:
        disc = json.load(fh)
    fqns = list(disc.get("active_abilities") or [])
    for lvl, col in ch.items():
        slots = (disc.get("skill_tree") or {}).get(str(lvl)) or {}
        fqns.extend(slots.get(str(col)) or [])
    acts = []
    for fq in fqns:
        aid = fq.split(".")[-1]
        bp = blueprint(aid)
        if bp is not None and bp.get("type") != "active":
            continue
        acts.append({"ability_id": aid, "fqn": fq, "name": (bp or {}).get("name") or aid,
                     "cooldown": float((bp or {}).get("cooldown") or 0.0),
                     "activation": ((bp or {}).get("activation") or {}).get("type"),
                     "role": ability_role(bp), "damaging": _has_damage((bp or {}).get("effects"))})
    rot_path = spec_rotation_rel(spec, preset)
    rsum = rotation_summary(load_rotation(os.path.join(ENGINE, rot_path))) if rot_path else {}
    return {"spec": spec, "choices": ch, "rotation_path": rot_path, "abilities": acts, "rotation": rsum}

# ---------------------------------------------------------------------------- variants

def spec_rotation_rel(spec, preset=None):
    """Rotation path (relative to SwtorSim root): preset rotation_path, else first library file."""
    if preset and preset.get("rotation_path"):
        return preset["rotation_path"]
    from lab import rotation_scan
    for it in rotation_scan.inventory():
        if it["spec"] == spec:
            return it["rel"]
    return None

def _walk_patch(node, missing_set, replacement, notes):
    """Recursively patch dict steps; returns (new_node, changed)."""
    if isinstance(node, list):
        out = []
        changed = False
        for item in node:
            if isinstance(item, dict) and item.get("ability_id") in missing_set and item.get("type") in ("fixed", "optional"):
                changed = True
                if replacement:
                    item = dict(item); item["ability_id"] = replacement
                    notes.append(f"replace {item['type']} -> {replacement}")
                    out.append(item)
                else:
                    notes.append(f"drop {item.get('type')} step ({item.get('ability_id')})")
            elif isinstance(item, dict) and item.get("type") == "priority_block":
                pool = []
                pc = False
                for o in (item.get("pool") or []):
                    if isinstance(o, dict) and o.get("ability_id") in missing_set:
                        pc = True; changed = True
                        if replacement:
                            o2 = dict(o); o2["ability_id"] = replacement; pool.append(o2)
                            notes.append(f"replace priority option -> {replacement}")
                        else:
                            notes.append(f"drop priority option ({o.get('ability_id')})")
                    else:
                        pool.append(o)
                if pc:
                    if pool:
                        item = dict(item); item["pool"] = pool; out.append(item)
                    else:
                        notes.append("drop empty priority block")
                else:
                    out.append(item)
            elif isinstance(item, dict) and item.get("steps"):
                new_sub, ch = _walk_patch(item["steps"], missing_set, replacement, notes)
                if ch:
                    item = dict(item); item["steps"] = new_sub; changed = True
                out.append(item)
            else:
                out.append(item)
        return out, changed
    if isinstance(node, dict):
        changed = False
        out = dict(node)
        for k, v in node.items():
            if k in ("sequence", "steps", "weave", "pre_combat") and isinstance(v, list):
                nv, ch = _walk_patch(v, missing_set, replacement, notes)
                if ch:
                    out[k] = nv; changed = True
        return out, changed
    return node, False

def make_variant(spec, level, col, out_dir=VARIANTS_DIR):
    """Build a rotation variant for choosing `col` at `level` where the shipped rotation needs an
    ability that column does not grant.  Returns dict with path, missing, replacement, notes."""
    from lab import codex
    cspec = next(s for s in codex.list_specs() if s["key"].replace(" / ", "/") == spec)
    preset = codex.ensure_preset(cspec)
    rel_rot = spec_rotation_rel(spec, preset)
    if not rel_rot:
        return {"spec": spec, "level": int(level), "col": int(col), "status": "no-rotation"}
    rot_path = os.path.join(ENGINE, rel_rot)
    doc = load_rotation(rot_path)
    cs = [c for c in RC.couplings([spec]) if c["level"] == int(level) and int(col) in c["missing_cols"]]
    missing_set = {c["ability"] for c in cs}
    if not missing_set:
        return {"spec": spec, "level": level, "col": col, "status": "no-coupling"}
    infos = [i for i in option_active_info(spec, level, col) if i["exclusive"] and i["ability_id"] not in missing_set]
    dmg = [i for i in infos if i["damaging"]]
    # prefer same/nearest cooldown to the missing ability
    miss_bp = blueprint(next(iter(missing_set)))
    miss_cd = float((miss_bp or {}).get("cooldown") or 0.0)
    if dmg:
        dmg.sort(key=lambda i: abs(i["cooldown"] - miss_cd))
        replacement = dmg[0]["ability_id"]
        repl_info = dmg[0]
    else:
        replacement = None
        repl_info = None
    notes = []
    new_doc, changed = _walk_patch(doc, missing_set, replacement, notes)
    if not changed:
        return {"spec": spec, "level": level, "col": col, "status": "no-change"}
    os.makedirs(out_dir, exist_ok=True)
    name = "%s_L%dc%d.json" % (spec.replace("/", "_").replace(" ", "_"), int(level), int(col))
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(new_doc, fh, indent=1)
    return {"spec": spec, "level": int(level), "col": int(col), "status": "variant",
            "missing": sorted(missing_set), "replacement": replacement,
            "replacement_name": (repl_info or {}).get("name"), "notes": notes, "path": path}


# ---------------------------------------------------------------------------- long-CD toggle
RESOURCE_ACTION_TYPES = {"energy_recovery", "restore_action_points", "regen_energy", "regen_force",
                         "resource_gain"}
PROTECTED_LONG_CDS = {"power_yield"}  # rotation-critical (skipping Power Yield deadlocks AP heat loop)

FILLER_NAMES = ["saber_strike", "strike", "assault", "rifle_shot", "flurry_of_bolts", "double_strike",
                "force_lightning", "disturbance", "lightning_bolt", "charged_bolts", "rapid_shots",
                "flame_burst", "hammer_shot", "rocket_punch", "blaster_whip", "snipe", "quick_shot"]

_BP_BY_SLUG = None
def blueprints_by_slug():
    global _BP_BY_SLUG
    if _BP_BY_SLUG is None:
        idx = {}
        for k, p in blueprints().items():
            try:
                with open(p, encoding="utf-8") as fh:
                    b = json.load(fh)
            except Exception:
                continue
            slug = re.sub(r"[^a-z0-9]+", "_", (b.get("name") or "").lower()).strip("_")
            idx.setdefault(k, b)
            if slug:
                idx.setdefault(slug, b)
        _BP_BY_SLUG = idx
    return _BP_BY_SLUG

def blueprint_any(aid):
    return blueprints_by_slug().get(aid) or blueprint(aid)

def _action_types(obj, out):
    if isinstance(obj, dict):
        if "action_type" in obj:
            out.add(obj["action_type"])
        for v in obj.values():
            _action_types(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _action_types(v, out)
    return out

def ability_cooldown(aid):
    b = blueprint_any(aid) or {}
    return float(b.get("cooldown") or 0.0)

RESOURCE_STAT_HINTS = ("energy_regen", "regen_rate", "resource", "force_regen", "heat_dissipation",
                       "action_points")

def _resource_stat_names(obj, out):
    if isinstance(obj, dict):
        st = obj.get("stat")
        if isinstance(st, str):
            low = st.lower()
            if any(h in low for h in RESOURCE_STAT_HINTS):
                out.add(st)
        for v in obj.values():
            _resource_stat_names(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _resource_stat_names(v, out)
    return out

def is_resource_cd(aid):
    """True when the ability restores energy/heat/force/rage/focus (resource action or regen stat)."""
    b = blueprint_any(aid)
    if not b:
        return False
    at = _action_types(b.get("effects"), set())
    if at & RESOURCE_ACTION_TYPES:
        return True
    return bool(_resource_stat_names(b.get("effects"), set()))

def classify_long_cd(aid):
    b = blueprint_any(aid)
    if not b:
        return "unknown"
    at = _action_types(b.get("effects"), set())
    classes = []
    if at & RESOURCE_ACTION_TYPES:
        classes.append("resource")
    if at & {"damage", "invoke_projectile"}:
        classes.append("damage")
    if at & {"modify_stat", "modify_meta_stat", "modify_stack_charge", "modify_ability_stack_charge"}:
        classes.append("buff")
    if at & {"heal", "grant_immunity", "taunt", "taunt_damage_reduce"} or "grant_immunity" in at:
        classes.append("defensive")
    if at & {"teleport_to_target", "ballistic_impulse"}:
        classes.append("mobility")
    if at & {"stun", "stun_break"}:
        classes.append("control")
    if not classes:
        classes.append("utility")
    return "+".join(classes)

def rotation_all_ability_ids(doc):
    return set(re.findall(r'"ability_id"\s*:\s*"([^"]+)"', json.dumps(doc)))

def pick_filler(doc):
    ids = rotation_all_ability_ids(doc)
    zero = []
    for aid in ids:
        b = blueprint_any(aid)
        if not b or b.get("type") != "active":
            continue
        if float(b.get("cooldown") or 0.0) <= 0.0 and _has_damage(b.get("effects")):
            zero.append(aid)
    for nm in FILLER_NAMES:
        if nm in zero:
            return nm
    return sorted(zero)[0] if zero else None

RESOURCE_RELAX_RULES = ("caster_has_buff", "caster_does_not_have_buff", "caster_buff_stacks",
                        "caster_buff_remaining", "proc_cooldown", "proc_cooldown_above")

def _relax_resource_rules(step, notes):
    r = step.get("rules")
    if not isinstance(r, dict) or not r:
        return step
    keep = {k: v for k, v in r.items() if k not in RESOURCE_RELAX_RULES}
    if len(keep) != len(r):
        step = dict(step); step["rules"] = keep
        notes.append(f"resource step {step.get('ability_id')}: relaxed buff/proc gate {sorted(set(r) - set(keep))}")
    return step

def _toggle_patch(node, disable_set, filler, notes, kept_resource=None):
    """Remove/neutralise disabled long-CD references; fixed steps become optional filler casts."""
    if isinstance(node, list):
        out = []
        for item in node:
            if isinstance(item, dict):
                aid = item.get("ability_id") or item.get("ability")
                t = item.get("type")
                if item.get("ability") and aid in disable_set:
                    notes.append(f"drop pre_combat {aid}")
                    continue
                if aid in (kept_resource or set()) and t in ("fixed", "optional", None):
                    out.append(_relax_resource_rules(item, notes))
                    continue
                if aid in disable_set and t == "fixed":
                    if filler:
                        out.append({"type": "optional", "ability_id": filler})
                        notes.append(f"fixed {aid} -> optional filler {filler}")
                    else:
                        notes.append(f"drop fixed {aid}")
                    continue
                if aid in disable_set and t in ("optional", None):
                    notes.append(f"drop {t or 'plain'} {aid}")
                    continue
                if t == "priority_block":
                    pool = []
                    dropped = False
                    changed_pool = False
                    for o in (item.get("pool") or []):
                        if isinstance(o, dict) and o.get("ability_id") in disable_set:
                            dropped = True; changed_pool = True
                            continue
                        if isinstance(o, dict) and o.get("ability_id") in (kept_resource or set()):
                            o2 = _relax_resource_rules(o, notes)
                            if o2 is not o:
                                changed_pool = True
                            pool.append(o2)
                        else:
                            pool.append(o)
                    if changed_pool:
                        if dropped:
                            notes.append(f"priority block '{item.get('name')}': dropped disabled options")
                        if pool:
                            it2 = dict(item); it2["pool"] = pool; out.append(it2)
                        else:
                            notes.append(f"drop empty priority block '{item.get('name')}'")
                        continue
                if item.get("steps"):
                    sub, sub_changed = _toggle_patch(item["steps"], disable_set, filler, notes, kept_resource)
                    if sub_changed:
                        item = dict(item); item["steps"] = sub; out.append(item); continue
            out.append(item)
        return out, True
    if isinstance(node, dict):
        changed = False
        out = dict(node)
        for k, v in node.items():
            if k in ("sequence", "steps", "weave", "pre_combat") and isinstance(v, list):
                nv, ch = _toggle_patch(v, disable_set, filler, notes, kept_resource)
                if ch and nv != v:
                    out[k] = nv; changed = True
        return out, changed
    return node, False



_PROTECTED_MAP = None
def protected_long_cds():
    """{spec_key: {rotation_label: [ability_id]}} learned from the rotation-critical audit
    (docs/rotations/long_cd_protected.json: disabling these stalls the rotation or drops DPS >50%)."""
    global _PROTECTED_MAP
    if _PROTECTED_MAP is None:
        p = os.path.join(ROOT, "docs", "rotations", "long_cd_protected.json")
        try:
            with open(p, encoding="utf-8") as fh:
                _PROTECTED_MAP = json.load(fh)
        except Exception:
            _PROTECTED_MAP = {}
    return _PROTECTED_MAP

def _protected_for(spec_key, rotation_label):
    if not spec_key:
        return set()
    m = protected_long_cds()
    norm = str(spec_key).replace(" / ", "/").strip()
    for k, v in m.items():
        if k.replace(" / ", "/").strip() == norm:
            if not rotation_label:
                return set().union(*[set(x) for x in v.values()]) if v else set()
            return set(v.get(rotation_label, []))
    return set()

def toggle_long_cds(doc, policy="mute_non_resource", threshold=30.0, keep_resource=True,
                    protected=None):
    """Return (new_doc, info) with long-CD steps toggled.

    policy:
      "stock"             -> unchanged
      "mute_non_resource" -> disable >threshold s abilities EXCEPT resource-maintenance ones
                             (energy/heat/force/rage/focus restorers; rotations need them)
      "mute_all"          -> disable every >threshold s ability
    Disabled optional / pool / plain steps are dropped; disabled fixed steps become an optional
    filler cast so the loop keeps its structure and never stalls.
    """
    info = {"policy": policy, "threshold": threshold, "disabled": [], "kept_resource": [],
            "kept_protected": [], "disabled_classes": {}, "notes": [], "filler": None}
    protected = set(protected or ()) | set(PROTECTED_LONG_CDS)
    if policy in ("stock", None, "none"):
        return doc, info
    ids = rotation_all_ability_ids(doc)
    long_ids = sorted(a for a in ids if ability_cooldown(a) > threshold)
    disabled, kept = [], []
    kept_protected = []
    for a in long_ids:
        if policy == "mute_all":
            disabled.append(a)
        elif a in protected:
            kept_protected.append(a)
        elif keep_resource and is_resource_cd(a):
            kept.append(a)
        else:
            disabled.append(a)
    filler = pick_filler(doc)
    info.update({"disabled": disabled, "kept_resource": kept, "kept_protected": kept_protected,
                 "filler": filler, "disabled_classes": {a: classify_long_cd(a) for a in disabled}})
    kept = kept + kept_protected
    if not disabled:
        return doc, info
    new_doc, _ = _toggle_patch(doc, set(disabled), filler, info["notes"], set(kept))
    return new_doc, info

def toggled_rotation_file(rotation_path_or_doc, spec_hint=None, policy="mute_non_resource",
                          threshold=30.0, out_dir=VARIANTS_DIR, spec_key=None, rotation_label=None):
    """Write the toggled rotation to a JSON file and return (path, info)."""
    if isinstance(rotation_path_or_doc, str):
        doc = load_rotation(rotation_path_or_doc)
    else:
        doc = rotation_path_or_doc
    if rotation_label is None and isinstance(rotation_path_or_doc, str):
        rotation_label = os.path.basename(rotation_path_or_doc)
    prot = _protected_for(spec_key, rotation_label)
    new_doc, info = toggle_long_cds(doc, policy=policy, threshold=threshold, protected=prot)
    if policy in ("stock", None, "none") or not info.get("disabled"):
        return (rotation_path_or_doc if isinstance(rotation_path_or_doc, str) else None), info
    os.makedirs(out_dir, exist_ok=True)
    base = spec_hint or "rotation"
    name = "%s_%s_toggle.json" % (re.sub(r"[^A-Za-z0-9]+", "_", base), policy)
    path = os.path.join(out_dir, name)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(new_doc, fh, indent=1)
    return path, info
