"""Generate AOE-target rotation JSONs (2-5 targets) from an existing rotation + AOE kit.

The base rotation is preserved and only missing AOE tools are inserted:
- priority-block rotations: AOE DoT/setup and AOE cooldown tools at the top; AOE spam
  just before the existing fallback entry.
- fixed-sequence rotations: optional injected steps at the top of the loop body after
  loop_anchor (so they never block the fixed sequence).
AOE tools are selected with the same estimated value rule as the AOE guide.
"""
from copy import deepcopy
import functools
import json
import os
import re
from pathlib import Path

from lab import aoe_guide, rotation_logic as RL, rotation_guide as RG

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "SwtorSim"
OUT_DIR = ENGINE / "data" / "rotations_aoe"


def _slug(spec_key):
    return re.sub(r"[^a-zA-Z0-9]+", "_", str(spec_key or "")).strip("_")


def aoe_rotation_label(targets):
    return f"AOE {int(targets)} targets"


def _rotation_ids(doc):
    """Ability ids present in the repeatable loop part (exclude pre_combat/weave/opener)."""
    out = set()
    def walk(o):
        if isinstance(o, dict):
            for k in ("ability_id", "ability"):
                v = o.get(k)
                if isinstance(v, str) and v:
                    out.add(v)
            for k, v in o.items():
                if k not in ("pre_combat", "weave"):
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    if isinstance(doc, dict):
        seq = doc.get("sequence") or doc.get("steps") or []
        anchor = next((i for i, st in enumerate(seq)
                       if isinstance(st, dict) and st.get("type") == "loop_anchor"), None)
        loop = seq[anchor + 1:] if anchor is not None else seq
        # if no anchor and there are priority blocks, walk all sequence; fixed pre-loop steps
        # are included too (they repeat when there is no anchor).
        walk(loop)
        if doc.get("loop") and not seq:
            walk(doc)
        return out
    walk(doc)
    return out


def _used_aoe(spec_key, choices, targets):
    aoes, cur = aoe_guide._aoe_abilities(spec_key, choices)
    fallback = aoe_guide._st_fallback(spec_key)
    filler_c = fallback["coeff_sum"] if fallback else 0.0
    used, held = [], []
    for m0 in aoes:
        m = dict(m0)
        m["id"], m["name"] = engine_ability_ids(spec_key, m0)
        hits = min(int(targets), int(m.get("cap") or 8))
        est = float(m.get("coeff_sum") or 0.0) * hits
        if filler_c <= 0.0 or est >= filler_c:
            used.append((m, est))
        else:
            held.append((m, est))
    return used, held, fallback, filler_c


_REP_CLASSES = {"Sage", "Shadow", "Guardian", "Sentinel", "Commando", "Vanguard", "Scoundrel", "Gunslinger"}


@functools.lru_cache(maxsize=1)
def _mirror_name_maps():
    p = ENGINE / "data" / "mirrors_live.json"
    try:
        with open(p, encoding="utf-8") as fh:
            rows = json.load(fh)
    except Exception:
        return {}, {}
    rep_to_imp, imp_to_rep = {}, {}
    def slug(n):
        return re.sub(r"[^a-z0-9]+", "_", str(n or "").lower()).strip("_")
    for rec in rows if isinstance(rows, list) else []:
        rn, inn = rec.get("rep_name"), rec.get("imp_name")
        if rn and inn:
            rep_to_imp[slug(rn)] = (slug(inn), inn)
            imp_to_rep[slug(inn)] = (slug(rn), rn)
    return rep_to_imp, imp_to_rep


def engine_ability_ids(spec_key, m):
    """Return (engine display slug, engine display name) for an AOE meta entry on this spec."""
    cls = str(spec_key or "").split("/")[0].strip()
    rep_to_imp, imp_to_rep = _mirror_name_maps()
    name = str(m.get("name") or m.get("id") or "").strip()
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    if cls in _REP_CLASSES:
        if slug in imp_to_rep:
            return imp_to_rep[slug]
    else:
        if slug in rep_to_imp:
            return rep_to_imp[slug]
    return slug, name


def _role(m):
    if m.get("is_dot"):
        return "setup"
    if float(m.get("cooldown") or 0.0) >= 4.0:
        return "cooldown"
    return "spam"


def _make_entry(m):
    r = {}
    if m.get("is_dot") and float(m.get("cooldown") or 0.0) < 4.0:
        r["target_doesnt_have_debuff"] = m["name"]
    e = {"ability_id": m["id"], "rules": r}
    return e


_spec_hint_for_inject = [None]


def _inject(doc, missing, targets, policy="current"):
    """Return a copy of doc with missing AOE entries inserted.

    policy: current | no_spam | spam_only | top_all | only:<ability_id>
    """
    new = deepcopy(doc)
    if policy.startswith("only:"):
        want = policy.split(":", 1)[1]
        missing = [m for m in missing if m.get("id") == want]
    setup = [m for m in missing if _role(m) == "setup"]
    cooldown = [m for m in missing if _role(m) == "cooldown"]
    spam = [m for m in missing if _role(m) == "spam"]
    if policy == "no_spam":
        spam = []
    elif policy == "spam_only":
        setup, cooldown = [], []
    elif policy == "top_all":
        pass  # handled below: all entries go to the top

    if isinstance(new, dict) and isinstance(new.get("sequence"), list):
        seq = new["sequence"]

        def find_priority(steps):
            for idx, st in enumerate(steps or []):
                if not isinstance(st, dict):
                    continue
                if st.get("type") == "priority_block":
                    return st, None
                if isinstance(st.get("steps"), list):
                    r = find_priority(st["steps"])
                    if r[0] is not None:
                        return r
            return None, None

        pblock, _ = find_priority(seq)
        if pblock is not None:
            pool = list(pblock.get("pool") or [])
            if policy == "top_all":
                pblock["pool"] = [_make_entry(m) for m in setup + cooldown + spam] + pool
                return new
            insert_top = [_make_entry(m) for m in setup + cooldown]
            spam_entries = [_make_entry(m) for m in spam]
            if spam_entries:
                # Find the ST fallback filler so spam AOE replaces/comes right before it.
                fb = aoe_guide._st_fallback(_spec_hint_for_inject[0]) if _spec_hint_for_inject else None
                fid = fb.get("id") if fb else None
                idxs = [i for i, e in enumerate(pool) if isinstance(e, dict) and e.get("ability_id") == fid]
                first_fb = idxs[0] if idxs else None
                # Replace conditional-only fallback copies (e.g. caster_has_buff) with spam AOE,
                # but keep builder copies whose rules are buff_remaining/energy/stacks.
                for i in idxs[:-1] if idxs else []:
                    r = pool[i].get("rules") or {}
                    if r and set(r.keys()) <= {"caster_has_buff"}:
                        e = dict(pool[i]); e["ability_id"] = spam_entries[0]["ability_id"]
                        pool[i] = e
                # Find the effective unconditional zero-cooldown filler after the first fallback copy.
                ins = None
                for i, e in enumerate(pool):
                    if not isinstance(e, dict):
                        continue
                    if first_fb is not None and i <= first_fb:
                        continue
                    if e.get("rules"):
                        continue
                    aid = e.get("ability_id")
                    if any(aid == sp.get("ability_id") for sp in spam_entries):
                        continue
                    try:
                        m2 = aoe_guide._abil_meta(aid)
                        cd2 = float(m2.get("cooldown") or 0.0)
                        dmg2 = bool(m2.get("damaging"))
                    except Exception:
                        cd2, dmg2 = 1.0, False
                    if dmg2 and cd2 < 4.0:
                        ins = i
                        break
                if ins is None and idxs:
                    ins = idxs[-1]
                if ins is not None:
                    if ins < len(pool) and isinstance(pool[ins], dict) and pool[ins].get("rules") == {}:
                        # replace the filler slot with spam AOE, keeping any remaining entry after it
                        pool = pool[:ins] + spam_entries + pool[ins + 1:]
                    else:
                        pool = pool[:ins] + spam_entries + pool[ins:]
                elif pool:
                    pool = pool[:-1] + spam_entries + [pool[-1]]
                else:
                    pool = spam_entries
            pblock["pool"] = insert_top + pool
            return new

        # Fixed-sequence rotation: inject optional AOE steps after loop_anchor (or at end)
        entries = [{"type": "optional", **_make_entry(m)} for m in setup + cooldown + spam]
        if not entries:
            return new
        anchor_idx = next((i for i, st in enumerate(seq)
                           if isinstance(st, dict) and st.get("type") == "loop_anchor"), None)
        if anchor_idx is None:
            new["sequence"] = seq + entries
        else:
            new["sequence"] = seq[:anchor_idx + 1] + entries + seq[anchor_idx + 1:]
        return new

    if isinstance(new, list):
        entries = [{"type": "optional", **_make_entry(m)} for m in setup + cooldown + spam]
        return new + entries
    return new


def build_aoe_doc(spec_key, targets, rotation_rel=None, choices=None, policy="current"):
    """Build the AOE rotation document (returns (doc, info) or (None, info))."""
    try:
        targets = max(2, min(5, int(targets)))
    except (TypeError, ValueError):
        targets = 2
    rp, spec = RG.rotation_path_for(spec_key, rotation_rel)
    if not rp or not rp.exists():
        return None, {"error": "no base rotation"}
    doc = RL.load_rotation(str(rp))
    used, held, fallback, filler_c = _used_aoe(spec_key, choices, targets)
    existing = _rotation_ids(doc)
    missing = [m for m, est in used if m["id"] not in existing]
    _spec_hint_for_inject[0] = (spec_key or "").replace(" / ", "/")
    new = _inject(doc, missing, targets, policy=policy)
    # Always keep loop semantics for priority-only docs where the base set loop=true.
    info = {
        "spec": (spec_key or "").replace(" / ", "/"),
        "targets": targets,
        "base_rotation": rp.name,
        "used_aoe": [m["name"] for m, _e in used],
        "injected": [m["name"] for m in missing],
        "already_in_rotation": [m["name"] for m, _e in used if m["id"] in existing],
        "held_aoe": [m["name"] for m, _e in held],
        "fallback": fallback["name"] if fallback else None,
        "policy": policy,
        "used_aoe_ids": [m["id"] for m, _e in used],
    }
    return new, info


def aoe_path(spec_key, targets):
    targets = max(2, min(5, int(targets)))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = _slug((spec_key or "spec").replace(" / ", "_"))
    return OUT_DIR / f"{stem}_AOE_{targets}T.json"


def ensure_rotation(spec_key, targets, rotation_rel=None, choices=None, overwrite=False, policy="current"):
    """Return the AOE rotation JSON path, generating it only if missing (or overwrite=True).

    Optimized rotations written by aoe_optimizer.write_rotation are preserved by default; UI and
    analysis paths must not silently replace them with the default heuristic.
    """
    targets = max(2, min(5, int(targets)))
    path = aoe_path(spec_key, targets)
    if path.is_file() and not overwrite:
        rel = path.relative_to(ENGINE).as_posix()
        return rel, {"spec": spec_key, "targets": targets, "path": str(path), "rel": rel,
                     "existing": True, "policy": "optimized-or-existing"}
    doc, info = build_aoe_doc(spec_key, targets, rotation_rel=rotation_rel, choices=choices, policy=policy)
    if doc is None:
        return None, info
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    rel = path.relative_to(ENGINE).as_posix()
    info["path"] = str(path)
    info["rel"] = rel
    return rel, info


def write_rotation(spec_key, targets, doc):
    """Write an explicit rotation doc as the AOE rotation file for spec/targets."""
    targets = max(2, min(5, int(targets)))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stem = _slug((spec_key or "spec").replace(" / ", "_"))
    path = OUT_DIR / f"{stem}_AOE_{targets}T.json"
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1)
    return path.relative_to(ENGINE).as_posix()


def ensure_all(choices_by_spec=None, overwrite=False):
    """Generate AOE 2-5 rotations for every discipline with a base rotation."""
    from lab import codex
    out = []
    for spec in codex.list_specs():
        ch = (choices_by_spec or {}).get(spec["key"])
        for n in (2, 3, 4, 5):
            rel, info = ensure_rotation(spec["key"], n, choices=ch, overwrite=overwrite)
            out.append((spec["key"], n, rel, info))
    return out
