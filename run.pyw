import multiprocessing
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _selftest(path):
    import json
    from lab import dist_info, builds, codex, descriptions, boss_table, simcore
    from lab.ui import LabApp
    out = {"public": bool(dist_info.IS_PUBLIC_BUILD)}
    app = LabApp()
    try:
        app.withdraw()
        for _ in range(5):
            app.update()
        out["link_state"] = str(app.parse_link_btn.cget("state"))
        out["sample_state"] = str(app.parse_sample_btn.cget("state"))
        out["boss_table_chars"] = len(app.boss_table_text.get("1.0", "end"))
        app.spec_var.set("Powertech / Advanced Prototype")
        app._on_spec_change()
        app.update()
        out["choice_desc"] = app.choice_desc_var.get()[:160]
        out["preset_desc"] = (app._apply_tank_default() or app.preset_desc_var.get())[:160]
        spec = next(x for x in codex.list_specs() if x["key"] == "Powertech / Advanced Prototype")
        preset = codex.ensure_preset(spec)
        res = simcore.run_single(preset, builds.DEFAULT_BUILD, rotation_path=preset.get("rotation_path"), seed=42, duration=10)
        out["sim_dps"] = res.get("dps")
        mc = simcore.run_batch(preset, builds.DEFAULT_BUILD, rotation_path=preset.get("rotation_path"), iterations=2, seed=42, duration=5, workers=2)
        out["mc_dps"] = mc.get("mean")
        out["mc_errors"] = mc.get("errors")
        out["boss_has_nefra"] = "Nefra" in boss_table.to_markdown()
        out["blazing"] = descriptions.describe_loadout_item(
            "abl.itm.tactical.sow.bou_tro.merc_com.ars_gun.dmg_burst_01", "Burning Bright", "tactical")[:80]
    except Exception:
        out["error"] = traceback.format_exc()
    finally:
        try:
            app.destroy()
        except Exception:
            pass
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(out, fh, indent=2)
    return 0 if "error" not in out else 1


def main():
    multiprocessing.freeze_support()
    selftest = os.environ.get("SWTOR_LAB_SELFTEST")
    if selftest:
        sys.exit(_selftest(selftest))
    try:
        from lab.ui import launch
        launch()
    except Exception:
        try:
            with open(os.path.join(ROOT, "lab_error.log"), "w", encoding="utf-8") as fh:
                fh.write(traceback.format_exc())
        except Exception:
            pass
        try:
            import tkinter.messagebox as mb
            mb.showerror("SWTOR 8.0 Lab", traceback.format_exc())
        except Exception:
            pass


if __name__ == "__main__":
    main()
