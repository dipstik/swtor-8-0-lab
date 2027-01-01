"""Spec/rotation/preset discovery for the 48 level-85 disciplines in the SwtorSim data."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "SwtorSim"

if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

ROLE_BY_SPEC = {
    "Defense": "tank",
    "Immortal": "tank",
    "Darkness": "tank",
    "Shield Tech": "tank",
    "Kinetic Combat": "tank",
    "Combat": "tank",
    "Shield Specialist": "tank",
    "Seer": "heal",
    "Corruption": "heal",
    "Bodyguard": "heal",
    "Combat Medic": "heal",
    "Medicine": "heal",
    "Sawbones": "heal",
}

_preset_cache = {}


def list_specs():
    """All disciplines under the live 8.0 data, sorted by class/spec."""
    specs = []
    disc_root = ENGINE / "data" / "extractor" / "live" / "disciplines"
    for path in sorted(disc_root.glob("*/*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        cls = data.get("tab_name") or path.parent.name.title()
        spec = data.get("package_name") or path.stem.replace("_", " ").title()
        rel = path.relative_to(ENGINE).as_posix()
        specs.append({
            "key": f"{cls} / {spec}",
            "class": cls,
            "spec": spec,
            "path": rel,
            "role": ROLE_BY_SPEC.get(spec, "dps"),
        })
    specs.sort(key=lambda s: s["key"])
    return specs


def _run_config_files():
    d = ENGINE / "data" / "run_config"
    return sorted(d.glob("*.json"))


def _read_config(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _direct_config_for(spec_path):
    for f in _run_config_files():
        try:
            cfg = _read_config(f)
        except Exception:
            continue
        if str(cfg.get("spec_path", "")).replace("\\", "/") == spec_path:
            return f, cfg
    return None, None


def rotation_files_for(spec_path, cls_folder, spec_folder):
    """Rotation JSON files available for the spec (label, rel path from engine root).

    Checks the shipped class folder first, then the custom/ mirror tree where Republic-mirror
    and hand-written rotations live; duplicate filenames keep the shipped entry.
    """
    rot_root = ENGINE / "data" / "rotations"
    spec_variants = [spec_folder]
    if "_" in spec_folder:
        spec_variants.append(spec_folder.replace("_", ""))
    dirs = []
    for sf in spec_variants:
        dirs.extend((rot_root / cls_folder / sf, rot_root / "custom" / cls_folder / sf))
    out = []
    seen = set()
    for d in dirs:
        if not d.is_dir():
            continue
        for f in sorted(d.glob("*.json")):
            if f.name in seen:
                continue
            seen.add(f.name)
            out.append((f.name, f.relative_to(ENGINE).as_posix()))
    return out


def _mirror_preset(spec_path, cls_folder, spec_folder):
    """Builds a preset for a Republic-mirror discipline by mirroring the Imperial config + rotation."""
    from src.swtorsim.mirror import (
        build_mirror_spec_path,
        load_mirror_index,
        mirror_rotation_data,
        mirror_run_config_data,
    )
    from src.swtorsim.run_config import resolve_env_extractor_path

    prev_cwd = os.getcwd()
    os.chdir(ENGINE)
    try:
        mirror_index = load_mirror_index(env="live", root=ENGINE)
        src_cfg_path = None
        src_cfg = None
        for f in _run_config_files():
            cfg = _read_config(f)
            sp = str(cfg.get("spec_path", "")).replace("\\", "/")
            if not sp:
                continue
            try:
                mirror_target, _ = build_mirror_spec_path(resolve_env_extractor_path(sp, "live"), env="live")
            except Exception:
                continue
            if mirror_target == spec_path:
                src_cfg_path, src_cfg = f, cfg
                break
        if src_cfg is None:
            return None
        cfg_copy = dict(src_cfg)
        cfg_copy["environment"] = "live"
        cfg_result, ctx = mirror_run_config_data(cfg_copy, mirror_index, root=ENGINE, source_label=src_cfg_path.name)
        mirrored = cfg_result.data
        warnings = list(cfg_result.warnings)
        src_rot_rel = str(src_cfg.get("rotation_path") or "")
        src_rot_file = None
        if src_rot_rel:
            cand = ENGINE / src_rot_rel
            if cand.is_file():
                src_rot_file = cand
        if src_rot_file is None:
            # Some shipped configs omit rotation_path (e.g. Shieldtech.json) even though the
            # rotation file exists next to the class folder. Locate it so Republic mirrors get one.
            src_sp = str(src_cfg.get("spec_path") or "").replace("\\", "/")
            src_cls = Path(src_sp).parent.name
            src_stem = Path(src_sp).stem.replace("_", "").lower()
            base = ENGINE / "data" / "rotations" / src_cls
            if base.is_dir():
                for c in sorted(base.glob("*/*.json")):
                    if c.parent.name.replace("_", "").lower() == src_stem:
                        src_rot_file = c
                        break
        if src_rot_file is not None and src_rot_file.is_file():
            rel_label = src_rot_file.relative_to(ENGINE).as_posix()
            rot_data = json.loads(src_rot_file.read_text(encoding="utf-8"))
            rot_res = mirror_rotation_data(
                rot_data,
                ctx["maps"],
                mirror_index,
                target_faction=ctx["target_faction"],
                source_label=rel_label,
            )
            warnings.extend(rot_res.warnings)
            tgt_cls = ctx["target_class_folder"]
            tgt_spec = ctx["target_spec_folder"]
            rot_dir = ENGINE / "data" / "rotations" / "custom" / tgt_cls / tgt_spec
            rot_dir.mkdir(parents=True, exist_ok=True)
            rot_name = Path(mirrored.get("rotation_path") or "").name
            if not rot_name:
                rot_name = spec_folder.replace("_", " ").title() + "_Rotation.json"
            out_file = rot_dir / rot_name
            out_file.write_text(json.dumps(rot_res.data, indent=2), encoding="utf-8")
            mirrored["rotation_path"] = out_file.relative_to(ENGINE).as_posix()
        cfg_dir = ENGINE / "data" / "run_config" / "custom"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        cfg_file = cfg_dir / ("lab_" + spec_folder + ".json")
        cfg_file.write_text(json.dumps(mirrored, indent=2), encoding="utf-8")
        result = dict(mirrored)
        result["_lab_mirrored"] = True
        result["_lab_warnings"] = warnings
        return result
    finally:
        os.chdir(prev_cwd)


def ensure_preset(spec):
    """Returns a run-config dict (with usable rotation_path) for a spec dict from list_specs()."""
    key = spec["path"]
    if key in _preset_cache:
        return dict(_preset_cache[key])
    spec_path = spec["path"]
    cls_folder = spec["path"].split("/")[-2]
    spec_folder = Path(spec["path"]).stem
    f, cfg = _direct_config_for(spec_path)
    warnings = []
    if cfg is not None:
        cfg = dict(cfg)
        cfg["_lab_source"] = f.name
    else:
        cfg = _mirror_preset(spec_path, cls_folder, spec_folder)
        if cfg is None:
            cfg = {
                "class": spec["class"],
                "spec": spec["spec"],
                "spec_path": spec_path,
                "rotation_path": "",
                "_lab_source": "no preset (manual)",
            }
        warnings = list(cfg.get("_lab_warnings", []))
    # Make sure the rotation path exists; otherwise fall back to any rotation file for the spec
    rot = str(cfg.get("rotation_path") or "")
    if rot and not (ENGINE / rot.replace("\\", "/")).is_file():
        warnings.append(f"rotation file missing: {rot}")
        rot = ""
    if not rot:
        candidates = [p for _, p in rotation_files_for(spec_path, cls_folder, spec_folder)]
        if candidates:
            rot = candidates[0]
            warnings.append(f"fallback rotation: {Path(rot).name}")
    cfg["rotation_path"] = rot
    cfg["_lab_warnings"] = warnings
    cfg["environment"] = "live"
    cfg["level"] = 85
    cfg.setdefault("mode", "TEST")
    cfg.setdefault("duration", 300)
    cfg.setdefault("dummy_hp", 10000000)
    cfg.setdefault("seed", 42)
    _preset_cache[key] = cfg
    return dict(cfg)
