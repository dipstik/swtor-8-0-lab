"""TKinter GUI for SWTOR 8.0 Lab (level 85): Build/Sheet, DPS Sim, closed-form DPS Manifold, Tank, Parse Compare, Gear Picker, Heal."""

import json
import math
import queue
import threading
import time
import traceback
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

import numpy as np
import matplotlib.tri as mtri
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.ticker import FuncFormatter

from lab import builds, codex, simcore, manifold, tank, gear_pool, heal_model, parse_ingest, parse_compare, parsely_fetch, hp_track, spec_builds, gear_targets, rotation_logic, loadout, sim_manifold, build_report, boss_table, descriptions, dist_info, ir_builds, rotation_guide, aoe_guide, aoe_rotations
from lab.formulas import sheet_from_build, format_sheet

ROOT = Path(__file__).resolve().parents[1]
MONO = ("Consolas", 10)
BG = "#f0f0f0"
SQ3_2 = math.sqrt(3.0) / 2.0


def tern_xy(fa, fb, fc):
    """Barycentric (A bottom-left, B bottom-right, C top) -> equilateral triangle xy."""
    return fb + 0.5 * fc, fc * SQ3_2


def _zoom_bounds(xs, ys, pad=0.12):
    xmin, xmax = float(min(xs)), float(max(xs))
    ymin, ymax = float(min(ys)), float(max(ys))
    span = max(xmax - xmin, ymax - ymin, 0.01)
    p = span * pad
    return xmin - p, xmax + p, ymin - p, ymax + p


def _ternary_frame(ax, labels, fontsize=9, zoom=None):
    """Draws the triangle outline, 20% gridlines, vertex labels, edge tick labels and axis titles.

    zoom=(x0, x1, y0, y1) limits the viewport; vertex/edge-tick labels outside the view are
    skipped, while the three axis titles (Defense % / Shield % / Absorb %) are always placed on
    the visible part of their edge so a zoomed view stays readable.
    """
    x0, x1, y0, y1 = zoom if zoom is not None else (-0.16, 1.16, -0.14, SQ3_2 + 0.14)
    zoomed = zoom is not None

    def vis(x, y, pad=0.03):
        return (x0 - pad) <= x <= (x1 + pad) and (y0 - pad) <= y <= (y1 + pad)

    ax.plot([0, 1, 0.5, 0], [0, 0, SQ3_2, 0], color="#333", lw=1.2)
    for f in (0.2, 0.4, 0.6, 0.8):
        p1 = tern_xy(1 - f, 0, f); p2 = tern_xy(0, 1 - f, f)
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color="#bbb", lw=0.6)
        p1 = tern_xy(1 - f, f, 0); p2 = tern_xy(0, f, 1 - f)
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color="#bbb", lw=0.6)
        p1 = tern_xy(f, 1 - f, 0); p2 = tern_xy(f, 0, 1 - f)
        ax.plot([p1[0], p2[0]], [p1[1], p2[1]], color="#bbb", lw=0.6)
        bx, by = tern_xy(1 - f, f, 0)
        if vis(bx, by):
            ax.text(bx, by - 0.03, f"{int(round(f * 100))}", ha="center", va="top", fontsize=7, color="#555")
        axp = tern_xy(f, 0, 1 - f)
        if vis(*axp):
            ax.text(axp[0] - 0.025, axp[1], f"{int(round(f * 100))}", ha="right", va="center", fontsize=7, color="#555")
        cx, cy = tern_xy(0, 1 - f, f)
        if vis(cx, cy):
            ax.text(cx + 0.025, cy, f"{int(round(f * 100))}", ha="left", va="center", fontsize=7, color="#555")
    for cx_, cy_, txt, ha, va in (
            (0.0, -0.07, f"{labels[0]} 100%", "center", "top"),
            (1.0, -0.07, f"{labels[1]} 100%", "center", "top"),
            (0.5, SQ3_2 + 0.045, f"{labels[2]} 100%", "center", "bottom")):
        if vis(cx_, cy_, pad=0.05):
            ax.text(cx_, cy_, txt, ha=ha, va=va, fontsize=fontsize)

    # axis titles along the edges (always drawn, clamped to the visible edge segment when zoomed)
    span = max(x1 - x0, y1 - y0)
    m = 0.055 * span if zoomed else 0.09
    A = (0.0, 0.0); B = (1.0, 0.0); C = (0.5, SQ3_2)

    def edge_center(p0, p1):
        if not zoomed:
            return ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0)
        pts = []
        for i in range(101):
            tt = i / 100.0
            x = p0[0] + (p1[0] - p0[0]) * tt
            y = p0[1] + (p1[1] - p0[1]) * tt
            if (x0 - 1e-9) <= x <= (x1 + 1e-9) and (y0 - 1e-9) <= y <= (y1 + 1e-9):
                pts.append((x, y))
        return pts[len(pts) // 2] if pts else None

    missing = []
    for p0, p1, nrm, rot, txt in (
            (A, B, (0.0, -1.0), 0.0, labels[1] + " %"),
            (A, C, (-0.866, 0.5), 60.0, labels[0] + " %"),
            (B, C, (0.866, 0.5), -60.0, labels[2] + " %")):
        c = edge_center(p0, p1)
        if c is None:
            missing.append(txt)
            continue
        ax.text(c[0] + nrm[0] * m, c[1] + nrm[1] * m, txt, ha="center", va="center",
                fontsize=fontsize, rotation=rot, rotation_mode="anchor", color="#222")
    if missing:
        note = (f"Axes:  {labels[0]} % (bottom-left)   |   {labels[1]} % (bottom-right)   |   "
                f"{labels[2]} % (top)")
        ax.text(0.01, 0.99, note, transform=ax.transAxes, ha="left", va="top", fontsize=8,
                color="#222", bbox=dict(facecolor="white", alpha=0.75, edgecolor="none", pad=1.5))
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect("equal")
    ax.set_axis_off()


def _ternary_point(vals):
    tot = sum(vals)
    if tot <= 0:
        return tern_xy(1.0 / 3, 1.0 / 3, 1.0 / 3)
    return tern_xy(vals[0] / tot, vals[1] / tot, vals[2] / tot)


class LabApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SWTOR 8.0 Lab - Level 85")
        self.geometry("1360x880")
        self.minsize(1000, 640)
        self.resizable(True, True)
        try:
            self.configure(bg=ttk.Style(self).lookup("TFrame", "background") or BG)
        except Exception:
            pass

        self.ir = ir_builds.IR_DEFAULT
        self.ir_key = ir_builds.DEFAULT_BUILD_KEY
        self.build = builds.normalize_build(ir_builds.build(self.ir, self.ir_key))
        self.specs = codex.list_specs()
        self.spec_by_key = {s["key"]: s for s in self.specs}
        self.rotation_map = {}
        self.profile = None
        self.profile_key = None
        self.manifold_result = None
        self.man_pick = None
        self._man_info_base = ""
        self._man_ax = None
        self.tank_result = None
        self.last_dps_result = None
        self.queue = queue.Queue()
        self.job_running = False
        self.figures = {}

        self._build_vars()
        self._build_ui()
        self._refresh_sheet()
        self._on_spec_change()
        self._update_debuff_note()
        self._update_preset_desc()
        self.after(80, self._pump)

    # ------------------------------------------------------------------ state
    def _build_vars(self):
        self.build_vars = {}
        for _, key in builds.RATING_FIELDS:
            self.build_vars[key] = tk.StringVar(value=str(int(self.build.get(key, 0))))
        self.build_vars["Base HP"] = tk.StringVar(value=str(int(self.build.get("Base HP", 109482))))

        self.preset_var = tk.StringVar(value="")
        self.ir_var = tk.StringVar(value=str(ir_builds.IR_DEFAULT))
        self.ir_build_var = tk.StringVar(value=ir_builds.DEFAULT_BUILD_KEY)
        self.ir_desc_var = tk.StringVar(value=ir_builds.describe(ir_builds.IR_DEFAULT, ir_builds.DEFAULT_BUILD_KEY))
        self.zeal_var = tk.BooleanVar(value=False)
        self.spec_var = tk.StringVar(value="")
        self.rot_var = tk.StringVar(value="")
        self.preset_info_var = tk.StringVar(value="")
        self.preset_desc_var = tk.StringVar(value="")
        self.choice_desc_var = tk.StringVar(value="Pick a discipline, tree option or loadout item to see its description.")
        self._tree_desc_maps = {}
        self.iter_var = tk.StringVar(value="10")
        self.duration_var = tk.StringVar(value="300")
        self.seed_var = tk.StringVar(value="42")
        self.targets_var = tk.StringVar(value="1")
        self.status_var = tk.StringVar(value="Ready")
        self.debuff_vars = {did: tk.BooleanVar(value=True) for did, _label in simcore.TRAINING_DUMMY_DEBUFFS}
        self.debuff_mode_var = tk.StringVar(value="")

        self.mx_var = tk.StringVar(value="Critical Rating")
        self.my_var = tk.StringVar(value="Alacrity Rating")
        self.mx_min = tk.StringVar(value="0")
        self.mx_max = tk.StringVar(value="8000")
        self.my_min = tk.StringVar(value="0")
        self.my_max = tk.StringVar(value="8000")
        self.mn_var = tk.StringVar(value="21")
        self.pool_on = tk.BooleanVar(value=True)
        self.mute_long_cds_var = tk.BooleanVar(value=True)
        self.man_mode_var = tk.StringVar(value="Closed form")
        self.man_sim_seeds_var = tk.StringVar(value="3")
        self.tree_vars = {}
        self.tree_label_maps = {}
        self._loadout_maps = {"tactical": {}, "legendary": {}, "relic": {}}
        self._choice_spec_key = None
        self.loadout_vars = {
            "tactical": tk.StringVar(value=""),
            "legendary1": tk.StringVar(value=""),
            "legendary2": tk.StringVar(value=""),
            "relic1": tk.StringVar(value=""),
            "relic2": tk.StringVar(value=""),
        }
        self.pool_stat_var = tk.StringVar(value="Accuracy Rating")
        self.pool_total_var = tk.StringVar(value="0")
        self.pool_pin_on = tk.BooleanVar(value=True)
        self.pool_pin_var = tk.StringVar(value="")

        self.tank_vars = {k: tk.StringVar(value=str(v)) for k, _, v in tank.PROFILE_FIELDS}
        self.tank_preset_var = tk.StringVar(value="Custom (generic)")
        self.tank_build_choices_var = tk.StringVar(value="")
        self.tank_guild_sets_var = tk.BooleanVar(value=False)
        self.tank_n_var = tk.StringVar(value="21")
        self.tank_sweep_result = None
        self.gear_pool = gear_pool.load_pool()
        self.gear_points_result = None
        self.gear_duty_vars = {k: tk.StringVar(value="0") for k in ("augment_dps",)}
        self.gear_dps_stat_var = tk.StringVar(value="Critical Rating")
        self.gear_score_var = tk.StringVar(value="DTPS (min)")
        self.gear_end_var = tk.DoubleVar(value=0.0)
        self.gear_end_label_var = tk.StringVar(value="0 / 14")
        self.gear_zoom_var = tk.BooleanVar(value=True)
        self._tank_display = None
        self._gear_applied_endurance = 0
        self.gear_note_var = tk.StringVar(value="Compute attainable points, then click the scatter to pick")
        self.tank_dps_note_var = tk.StringVar(value="DPS sim with picked build: not run yet")
        self.tank_pick = None
        self._gear_applied_dps = {"Power": 0, "Critical Rating": 0, "Alacrity Rating": 0}
        self.gp_role_var = tk.StringVar(value="DPS")
        self.gp_x_var = tk.StringVar(value="Critical Rating")
        self.gp_y_var = tk.StringVar(value="Alacrity Rating")
        self.gp_note_var = tk.StringVar(value="Pick a role, choose X/Y stats, then Compute attainable points")
        self.gp_uses_var = tk.StringVar(value="Gear picker uses: pick a discipline on the Build tab")
        self._syncing_spec = False
        self.gp_plot_var = tk.StringVar(value="Ternary (3 stats)")
        self.gp_sim_note_var = tk.StringVar(value="Sim with picked build: not run yet")
        self.gp_result = None
        self.gp_pick = None
        self.gp_heal_profile = None
        self.gp_heal_profile_key = None
        self._gp_applied_power = 0

        self.heal_spec_var = tk.StringVar(value="")
        self.heal_rot_var = tk.StringVar(value="")
        self.heal_iter_var = tk.StringVar(value="5")
        self.heal_duration_var = tk.StringVar(value="120")
        self.heal_build_note_var = tk.StringVar(value="")

        # Parse Compare tab
        self.parse_link_var = tk.StringVar(value="")
        self.parse_status_var = tk.StringVar(
            value="Paste a Parsely parse link and press Load link, or open a saved parse HTML file (Parsely parse page).")
        self.parse_preset_var = tk.StringVar(value=parse_ingest.PRESET_CUSTOM)
        self.parse_base_var = tk.StringVar(value="8.0 tank build (380)")
        self.parse_weight_var = tk.StringVar(value="damage share")
        self.parse_bland_var = tk.StringVar(value="")
        self.parse_build_state_var = tk.BooleanVar(value=False)
        self.parse_build_choices_var = tk.StringVar(value="")
        self.parse_guild_sets_var = tk.BooleanVar(value=False)
        self.parse_note_var = tk.StringVar(value="Load a parse to compare tank builds for that fight.")
        self.parse_result = None
        self.parse_ctx = None
        self.parse_rows = []
        self._parse_html = ""
        self.hp_result = None
        self.hp_maxhp_var = tk.StringVar(value="")
        self.hp_note_var = tk.StringVar(value="Load a parse: the tank HP timeline is rebuilt from the Replay damage/healing-received events.")

    # ------------------------------------------------------------------ layout
    def _build_ui(self):
        style = ttk.Style(self)
        try:
            style.theme_use("vista")
        except Exception:
            pass
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=(6, 2))
        self.nb = nb
        self.tab_build = ttk.Frame(nb)
        self.tab_dps = ttk.Frame(nb)
        self.tab_man = ttk.Frame(nb)
        self.tab_tank = ttk.Frame(nb)
        self.tab_parse = ttk.Frame(nb)
        self.tab_gp = ttk.Frame(nb)
        self.tab_heal = ttk.Frame(nb)
        nb.add(self.tab_build, text="  Build & Sheet  ")
        nb.add(self.tab_dps, text="  DPS Sim  ")
        nb.add(self.tab_man, text="  DPS Manifold  ")
        nb.add(self.tab_tank, text="  Tank  ")
        nb.add(self.tab_parse, text="  Parse Compare  ")
        nb.add(self.tab_gp, text="  DPS/Heal Gear Picker  ")
        nb.add(self.tab_heal, text="  Heal  ")
        self._build_tab_build()
        self._build_tab_dps()
        self._build_tab_manifold()
        self._build_tab_tank()
        self._build_tab_parse()
        self._build_tab_gp()
        self._build_tab_heal()
        bar = ttk.Frame(self)
        bar.pack(fill="x", side="bottom", padx=8, pady=4)
        ttk.Label(bar, textvariable=self.status_var, foreground="#444").pack(side="left")
        ttk.Label(bar, text="Data: SwtorSim 8.0 live blueprints, level 85 curves", foreground="#777").pack(side="right")

    # ---- Choice / loadout controls (Build tab)
    def _build_choice_panel(self, parent):
        frame = ttk.LabelFrame(parent, text="Discipline, tree choices & loadout")
        frame.pack(fill="x", pady=(0, 6))
        top = ttk.Frame(frame); top.pack(fill="x", padx=4, pady=2)
        ttk.Label(top, text="Discipline:").pack(side="left")
        self.build_spec_combo = ttk.Combobox(top, textvariable=self.spec_var, state="readonly", width=28,
                                             values=[s["key"] for s in self.specs])
        self.build_spec_combo.pack(side="left", padx=(2, 8))
        self.build_spec_combo.bind("<<ComboboxSelected>>", lambda e: self._on_spec_change())
        ttk.Button(top, text="Reset to shipped preset", command=self._reset_choice_controls).pack(side="left", padx=4)
        ttk.Label(top, text="  Tree/loadout changes apply to DPS Sim and Manifold", foreground="#666").pack(side="left")
        self.tree_frame = ttk.Frame(frame); self.tree_frame.pack(fill="x", padx=4, pady=2)
        lf = ttk.Frame(frame); lf.pack(fill="x", padx=4, pady=(2, 4))
        ttk.Label(lf, text="Tactical:").grid(row=0, column=0, sticky="w", padx=(0, 2), pady=1)
        self.tac_combo = ttk.Combobox(lf, textvariable=self.loadout_vars["tactical"], state="readonly", width=32)
        self.tac_combo.grid(row=0, column=1, sticky="w", padx=(0, 10), pady=1)
        ttk.Label(lf, text="Legendary 1:").grid(row=1, column=0, sticky="w", padx=(0, 2), pady=1)
        self.leg1_combo = ttk.Combobox(lf, textvariable=self.loadout_vars["legendary1"], state="readonly", width=32)
        self.leg1_combo.grid(row=1, column=1, sticky="w", padx=(0, 10), pady=1)
        ttk.Label(lf, text="Legendary 2:").grid(row=1, column=2, sticky="w", padx=(0, 2), pady=1)
        self.leg2_combo = ttk.Combobox(lf, textvariable=self.loadout_vars["legendary2"], state="readonly", width=32)
        self.leg2_combo.grid(row=1, column=3, sticky="w", padx=(0, 10), pady=1)
        ttk.Label(lf, text="Relic 1:").grid(row=2, column=0, sticky="w", padx=(0, 2), pady=1)
        self.rel1_combo = ttk.Combobox(lf, textvariable=self.loadout_vars["relic1"], state="readonly", width=22)
        self.rel1_combo.grid(row=2, column=1, sticky="w", padx=(0, 10), pady=1)
        ttk.Label(lf, text="Relic 2:").grid(row=2, column=2, sticky="w", padx=(0, 2), pady=1)
        self.rel2_combo = ttk.Combobox(lf, textvariable=self.loadout_vars["relic2"], state="readonly", width=22)
        self.rel2_combo.grid(row=2, column=3, sticky="w", padx=(0, 10), pady=1)
        self._loadout_combos = {
            "tactical": (self.tac_combo, "Tactical"),
            "legendary1": (self.leg1_combo, "Legendary 1"),
            "legendary2": (self.leg2_combo, "Legendary 2"),
            "relic1": (self.rel1_combo, "Relic 1"),
            "relic2": (self.rel2_combo, "Relic 2"),
        }
        for key, (cb, _lbl) in self._loadout_combos.items():
            cb.bind("<<ComboboxSelected>>", lambda e, k=key: self._on_loadout_selected(k))
        ttk.Label(frame, textvariable=self.choice_desc_var, foreground="#1f5fa8", wraplength=1080,
                  justify="left").pack(fill="x", padx=6, pady=(0, 4))

    def _populate_choice_controls(self, spec, preset):
        self._choice_spec_key = spec["key"]
        for w in self.tree_frame.winfo_children():
            w.destroy()
        self.tree_vars = {}
        self.tree_label_maps = {}
        self._tree_desc_maps = {}
        tiers = loadout.tree_options(spec["key"])
        choices = preset.get("choices") or {}
        for idx, tier in enumerate(tiers):
            lv = tier["level"]
            opts = tier["options"]
            labels = [o["label"] for o in opts]
            lmap = {o["label"]: o["column"] for o in opts}
            self._tree_desc_maps[lv] = {o["label"]: o.get("names") or [] for o in opts}
            var = tk.StringVar()
            want = choices.get(str(lv))
            chosen = None
            for o in opts:
                if want is not None and int(want) == int(o["column"]):
                    chosen = o["label"]
                    break
            if chosen is None:
                chosen = labels[0] if labels else ""
            var.set(chosen)
            r = idx // 2
            c = (idx % 2) * 2
            ttk.Label(self.tree_frame, text=f"L{lv}:").grid(row=r, column=c, sticky="w", padx=(0, 2), pady=1)
            cb = ttk.Combobox(self.tree_frame, textvariable=var, values=labels, state="readonly", width=37)
            cb.grid(row=r, column=c + 1, sticky="w", padx=(0, 10), pady=1)
            cb.bind("<<ComboboxSelected>>", lambda e, level=lv: self._on_tree_selected(level))
            self.tree_vars[lv] = var
            self.tree_label_maps[lv] = lmap
        opts = loadout.options_for_class(spec["class"])
        maps = {"tactical": {nm: fqn for nm, fqn in opts["tactical"]},
                "legendary": {nm: fqn for nm, fqn in opts["legendary"]},
                "relic": {nm: fqn for nm, fqn in opts["relic"]}}
        self._loadout_maps = maps

        def set_combo(combo, var, options, fqn):
            names = [nm for nm, _ in options]
            chosen = ""
            if fqn:
                for nm, f in options:
                    if f == fqn:
                        chosen = nm
                        break
                if not chosen:
                    chosen = "(custom) " + str(fqn).split(".")[-1]
                    names = names + [chosen]
            if not chosen and names:
                chosen = names[0]
            combo.configure(values=names)
            var.set(chosen)

        set_combo(self.tac_combo, self.loadout_vars["tactical"], opts["tactical"], preset.get("tactical_fqn"))
        legs = preset.get("legendary_fqns") or []
        set_combo(self.leg1_combo, self.loadout_vars["legendary1"], opts["legendary"], legs[0] if legs else None)
        set_combo(self.leg2_combo, self.loadout_vars["legendary2"], opts["legendary"], legs[1] if len(legs) > 1 else None)
        rels = preset.get("relic_fqns") or []
        set_combo(self.rel1_combo, self.loadout_vars["relic1"], opts["relic"], rels[0] if rels else None)
        set_combo(self.rel2_combo, self.loadout_vars["relic2"], opts["relic"], rels[1] if len(rels) > 1 else None)
        first_lv = sorted(self.tree_vars)[0] if self.tree_vars else None
        if first_lv is not None:
            self._show_tree_desc(first_lv)
        else:
            self.choice_desc_var.set("")

    def _show_tree_desc(self, lv):
        try:
            label = self.tree_vars[lv].get()
            names = (self._tree_desc_maps.get(lv) or {}).get(label) or []
            if not names:
                # label like "1: Name"
                names = [str(label).split(":", 1)[-1].strip()]
            spec = self._current_spec()
            spec_key = spec["key"] if spec else ""
            parts = [descriptions.describe_tree_option(spec_key, nm) for nm in names]
            parts = [p for p in parts if p]
            self.choice_desc_var.set(f"L{lv} — {label}: " + " | ".join(parts))
        except Exception:
            self.choice_desc_var.set("")

    def _show_loadout_desc(self, key):
        try:
            combo, kind_label = self._loadout_combos[key]
            name = self.loadout_vars[key].get()
            kind = "tactical" if key == "tactical" else ("legendary" if key.startswith("legendary") else "relic")
            fqn = (self._loadout_maps.get(kind) or {}).get(name)
            if not fqn:
                self.choice_desc_var.set(f"{kind_label} — {name}: (no item selected)")
                return
            desc = descriptions.describe_loadout_item(fqn, name, kind)
            self.choice_desc_var.set(f"{kind_label} — {name}: {desc}")
        except Exception:
            self.choice_desc_var.set("")

    def _on_tree_selected(self, lv):
        self._on_choice_changed()
        self._show_tree_desc(lv)

    def _on_loadout_selected(self, key):
        self._on_choice_changed()
        self._show_loadout_desc(key)

    def _update_preset_desc(self):
        try:
            label = self.preset_var.get()
            b = dict(getattr(self, "build", {}) or {})
            if not label:
                self.preset_desc_var.set("")
                return
            self.preset_desc_var.set(descriptions.describe_build(label, b))
        except Exception:
            self.preset_desc_var.set("")

    def _on_choice_changed(self):
        self.profile_key = None
        self.profile = None
        self._update_preset_info()
        self._invalidate_manifold("Tree/loadout changed - press 'Compute manifold' (old grid used different choices).")
        self._invalidate_gear_picker("Tree/loadout changed - press 'Compute attainable points'")
        if hasattr(self, "build_analysis_text"):
            self._refresh_build_analysis()
        if hasattr(self, "build_rotation_text"):
            self._refresh_build_rotation_guide()
        if hasattr(self, "build_aoe_text"):
            self._refresh_build_aoe_guide()
        # regenerate AOE rotations for the current loadout choices (same file paths refresh in place)
        try:
            spec = self._current_spec()
            if spec and getattr(self, "_choice_spec_key", None) == spec.get("key"):
                ch = (self._active_preset(spec) or {}).get("choices")
                for _n in (2, 3, 4, 5):
                    aoe_rotations.ensure_rotation(spec["key"], _n, choices=ch)
        except Exception:
            pass
        self.status_var.set("Tree/loadout changed - profile/grid will refit with the new selection")

    def _on_rotation_change(self, *_args):
        self.profile_key = None
        self.profile = None
        self._invalidate_manifold("Rotation/cooldown setting changed - press 'Compute manifold'.")
        self._invalidate_gear_picker("Rotation/cooldown setting changed - press 'Compute attainable points'")
        label = self.rot_var.get()
        if label.startswith("AOE ") and hasattr(self, "targets_var"):
            try:
                n = int(label.split()[1])
                if str(n) != self.targets_var.get():
                    self.targets_var.set(str(n))
                    self._invalidate_manifold("Target count changed - press 'Compute manifold'/profile again.")
                    self._invalidate_gear_picker("Target count changed - press 'Compute attainable points'")
            except Exception:
                pass
        self._update_gp_uses_label()
        if hasattr(self, "build_rotation_text"):
            self._refresh_build_rotation_guide()
        if hasattr(self, "build_aoe_text"):
            self._refresh_build_aoe_guide()
        self.status_var.set("Rotation changed - next run/manifold will use the new selection")

    def _target_count(self):
        try:
            n = int(float(self.targets_var.get()))
        except Exception:
            n = 1
        return max(1, min(5, n))

    def _on_targets_change(self, apply_rotation=True):
        self.profile_key = None
        self.profile = None
        self._invalidate_manifold("Target count changed - press 'Compute manifold'/profile again.")
        self._invalidate_gear_picker("Target count changed - press 'Compute attainable points'")
        if apply_rotation and hasattr(self, "rotation_map") and self.rotation_map:
            n = self._target_count()
            cur = self.rot_var.get()
            if n > 1:
                label = aoe_rotations.aoe_rotation_label(n)
                if label in self.rotation_map and cur != label:
                    self.rot_var.set(label)
            elif cur.startswith("AOE "):
                default = getattr(self, "_shipped_rot_label", "")
                if default in self.rotation_map:
                    self.rot_var.set(default)
            if hasattr(self, "build_rotation_text"):
                self._refresh_build_rotation_guide()
            if hasattr(self, "build_aoe_text"):
                self._refresh_build_aoe_guide()
            if hasattr(self, "gp_uses_var"):
                self._update_gp_uses_label()
        self.status_var.set(f"Targets: {self._target_count()} (AOE rotation auto-selected when available; DPS = total across targets)")

    def _reset_choice_controls(self):
        spec = self._current_spec()
        if not spec:
            return
        self._populate_choice_controls(spec, codex.ensure_preset(spec))
        self._on_choice_changed()

    def _active_preset(self, spec):
        """Shipped preset with the Build tab's tree choices and loadout applied."""
        preset = dict(codex.ensure_preset(spec))
        if getattr(self, "_choice_spec_key", None) != spec["key"] or not self.tree_label_maps:
            return preset
        choices = dict(preset.get("choices") or {})
        for lv, var in self.tree_vars.items():
            col = self.tree_label_maps.get(lv, {}).get(var.get())
            if col is not None:
                choices[str(lv)] = int(col)
        preset["choices"] = choices
        maps = self._loadout_maps or {}
        tac = maps.get("tactical", {}).get(self.loadout_vars["tactical"].get())
        if tac:
            preset["tactical_fqn"] = tac
        legs = [maps.get("legendary", {}).get(self.loadout_vars[k].get()) for k in ("legendary1", "legendary2")]
        legs = [x for x in legs if x]
        if legs:
            preset["legendary_fqns"] = legs
        rels = [maps.get("relic", {}).get(self.loadout_vars[k].get()) for k in ("relic1", "relic2")]
        rels = [x for x in rels if x]
        if rels:
            preset["relic_fqns"] = rels
        return preset

    def _effective_rotation(self, spec, rot):
        if getattr(self, "mute_long_cds_var", None) is not None and self.mute_long_cds_var.get():
            try:
                abs_rot = Path(__file__).resolve().parents[1] / "SwtorSim" / rot
                hint = spec.get("key", "spec").replace(" / ", "/").replace("/", "_").replace(" ", "_")
                tpath, _info = rotation_logic.toggled_rotation_file(
                    rotation_logic.load_rotation(str(abs_rot)), spec_hint=hint, policy="mute_non_resource",
                    spec_key=spec.get("key"), rotation_label=Path(rot).name)
                if tpath:
                    return tpath
            except Exception:
                pass
        return rot

    def _choices_text(self, spec):
        if getattr(self, "_choice_spec_key", None) != spec["key"] or not self.tree_label_maps:
            ch = codex.ensure_preset(spec).get("choices") or {}
            return ",".join(f"{k}:{v}" for k, v in sorted(ch.items(), key=lambda kv: int(kv[0])))
        parts = []
        for lv in sorted(self.tree_vars):
            col = self.tree_label_maps.get(lv, {}).get(self.tree_vars[lv].get())
            if col is not None:
                parts.append(f"{lv}:{int(col)}")
        return ",".join(parts)

    def _update_preset_info(self):
        spec = self._current_spec()
        if not spec:
            return
        try:
            p = self._active_preset(spec)
            info = (f"Preset: {p.get('_lab_source', '?')} | choices {{{self._choices_text(spec)}}} | "
                    f"tactical: {self.loadout_vars['tactical'].get()} | "
                    f"legendary: {self.loadout_vars['legendary1'].get()} / {self.loadout_vars['legendary2'].get()} | "
                    f"relic: {self.loadout_vars['relic1'].get()} / {self.loadout_vars['relic2'].get()}")
            warns = p.get("_lab_warnings") or []
            if warns:
                info += " | WARN: " + "; ".join(warns)
            self.preset_info_var.set(info)
        except Exception:
            pass

    # ---- Build tab
    def _build_tab_build(self):
        f = self.tab_build
        split = ttk.PanedWindow(f, orient="horizontal"); split.pack(fill="both", expand=True)
        left = ttk.Frame(split, padding=8); right = ttk.Frame(split, padding=8)
        split.add(left, weight=0); split.add(right, weight=1)
        self.build_split = split

        ir_frame = ttk.LabelFrame(left, text="8.0 default build — item rating & GCD")
        ir_frame.pack(fill="x", pady=(0, 6))
        irrow = ttk.Frame(ir_frame); irrow.pack(fill="x", padx=4, pady=(4, 2))
        ttk.Label(irrow, text="Item rating:").pack(side="left")
        self.ir_combo = ttk.Combobox(irrow, textvariable=self.ir_var, state="readonly", width=6,
                                     values=[str(x) for x in ir_builds.IR_CHOICES])
        self.ir_combo.pack(side="left", padx=(2, 8))
        self.ir_combo.bind("<<ComboboxSelected>>", lambda e: self._load_ir_build())
        ttk.Label(irrow, text="Build:").pack(side="left")
        self.ir_build_combo = ttk.Combobox(irrow, textvariable=self.ir_build_var, state="readonly", width=15,
                                           values=list(ir_builds.BUILD_KEYS))
        self.ir_build_combo.pack(side="left", padx=(2, 4))
        self.ir_build_combo.bind("<<ComboboxSelected>>", lambda e: self._load_ir_build())
        ttk.Label(ir_frame, textvariable=self.ir_desc_var, foreground="#1f5fa8", wraplength=340,
                  justify="left").pack(fill="x", padx=6, pady=(0, 4))
        save_row = ttk.Frame(ir_frame); save_row.pack(fill="x", padx=4, pady=(0, 4))
        ttk.Button(save_row, text="Save build...", command=self._save_build).pack(side="left")
        ttk.Checkbutton(ir_frame, text="Guild Zeal (+5% Alacrity; off in MM Ops/PvP)",
                        variable=self.zeal_var, command=self._load_ir_build).pack(anchor="w", padx=6, pady=(0, 4))

        grid = ttk.LabelFrame(left, text="Gear ratings (level 85)")
        grid.pack(fill="x")
        for r, (label, key) in enumerate(builds.RATING_FIELDS):
            ttk.Label(grid, text=label, width=18).grid(row=r, column=0, sticky="w", padx=4, pady=2)
            e = ttk.Entry(grid, textvariable=self.build_vars[key], width=10)
            e.grid(row=r, column=1, padx=4, pady=2)
            e.bind("<KeyRelease>", lambda ev: self._on_build_edit())
        r = len(builds.RATING_FIELDS)
        ttk.Label(grid, text="Base HP", width=18).grid(row=r, column=0, sticky="w", padx=4, pady=2)
        e = ttk.Entry(grid, textvariable=self.build_vars["Base HP"], width=10)
        e.grid(row=r, column=1, padx=4, pady=2)
        e.bind("<KeyRelease>", lambda ev: self._on_build_edit())
        ttk.Label(grid, text="Buffs: class (+5% Mastery, +5% dmg) + companion (+1% acc/crit/surge) applied",
                  foreground="#666", wraplength=280).grid(row=r + 1, column=0, columnspan=2, sticky="w", padx=4, pady=(6, 4))

        self._build_choice_panel(right)

        self.build_nb = ttk.Notebook(right)
        self.build_nb.pack(fill="both", expand=True)
        sheet_frame = ttk.Frame(self.build_nb)
        self.build_nb.add(sheet_frame, text="  Character sheet  ")
        sheet_wrap = ttk.Frame(sheet_frame); sheet_wrap.pack(fill="both", expand=True, padx=4, pady=4)
        self.sheet_text = tk.Text(sheet_wrap, font=MONO, wrap="none", state="disabled", bg="#fbfbfb")
        sy = ttk.Scrollbar(sheet_wrap, orient="vertical", command=self.sheet_text.yview)
        sx = ttk.Scrollbar(sheet_wrap, orient="horizontal", command=self.sheet_text.xview)
        self.sheet_text.configure(yscrollcommand=sy.set, xscrollcommand=sx.set)
        self.sheet_text.grid(row=0, column=0, sticky="nsew")
        sy.grid(row=0, column=1, sticky="ns")
        sx.grid(row=1, column=0, sticky="ew")
        sheet_wrap.rowconfigure(0, weight=1); sheet_wrap.columnconfigure(0, weight=1)

        ana_frame = ttk.Frame(self.build_nb)
        self.build_nb.add(ana_frame, text="  Build analysis  ")
        ana_bar = ttk.Frame(ana_frame); ana_bar.pack(fill="x", padx=4, pady=(4, 2))
        ttk.Button(ana_bar, text="Refresh analysis", command=self._refresh_build_analysis).pack(side="left")
        ttk.Label(ana_bar, text="Selected discipline bonuses, buff sources, tree/loadout catalogs",
                  foreground="#666").pack(side="left", padx=6)
        ana_wrap = ttk.Frame(ana_frame); ana_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.build_analysis_text = tk.Text(ana_wrap, font=("Consolas", 9), wrap="none", state="disabled", bg="#fbfbfb")
        ay = ttk.Scrollbar(ana_wrap, orient="vertical", command=self.build_analysis_text.yview)
        ax = ttk.Scrollbar(ana_wrap, orient="horizontal", command=self.build_analysis_text.xview)
        self.build_analysis_text.configure(yscrollcommand=ay.set, xscrollcommand=ax.set)
        self.build_analysis_text.grid(row=0, column=0, sticky="nsew")
        ay.grid(row=0, column=1, sticky="ns")
        ax.grid(row=1, column=0, sticky="ew")
        ana_wrap.rowconfigure(0, weight=1); ana_wrap.columnconfigure(0, weight=1)

        rot_frame = ttk.Frame(self.build_nb)
        self.build_nb.add(rot_frame, text="  Rotation guide  ")
        rot_bar = ttk.Frame(rot_frame); rot_bar.pack(fill="x", padx=4, pady=(4, 2))
        ttk.Button(rot_bar, text="Refresh guide", command=self._refresh_build_rotation_guide).pack(side="left")
        ttk.Label(rot_bar, text="Opener guide · steady-state priority (proc/off-CD aware) · parse uses/order",
                  foreground="#666").pack(side="left", padx=6)
        rot_wrap = ttk.Frame(rot_frame); rot_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.build_rotation_text = tk.Text(rot_wrap, font=("Consolas", 9), wrap="none", state="disabled", bg="#fbfbfb")
        ry = ttk.Scrollbar(rot_wrap, orient="vertical", command=self.build_rotation_text.yview)
        rx = ttk.Scrollbar(rot_wrap, orient="horizontal", command=self.build_rotation_text.xview)
        self.build_rotation_text.configure(yscrollcommand=ry.set, xscrollcommand=rx.set)
        self.build_rotation_text.grid(row=0, column=0, sticky="nsew")
        ry.grid(row=0, column=1, sticky="ns")
        rx.grid(row=1, column=0, sticky="ew")
        rot_wrap.rowconfigure(0, weight=1); rot_wrap.columnconfigure(0, weight=1)

        aoe_frame = ttk.Frame(self.build_nb)
        self.build_nb.add(aoe_frame, text="  AOE guide  ")
        aoe_bar = ttk.Frame(aoe_frame); aoe_bar.pack(fill="x", padx=4, pady=(4, 2))
        ttk.Button(aoe_bar, text="Refresh AOE guide", command=self._refresh_build_aoe_guide).pack(side="left")
        ttk.Label(aoe_bar, text="Suggested AOE priorities for 2 / 3 / 4 / 5 targets from the current loadout",
                  foreground="#666").pack(side="left", padx=6)
        aoe_wrap = ttk.Frame(aoe_frame); aoe_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.build_aoe_text = tk.Text(aoe_wrap, font=("Consolas", 9), wrap="none", state="disabled", bg="#fbfbfb")
        ay2 = ttk.Scrollbar(aoe_wrap, orient="vertical", command=self.build_aoe_text.yview)
        ax2 = ttk.Scrollbar(aoe_wrap, orient="horizontal", command=self.build_aoe_text.xview)
        self.build_aoe_text.configure(yscrollcommand=ay2.set, xscrollcommand=ax2.set)
        self.build_aoe_text.grid(row=0, column=0, sticky="nsew")
        ay2.grid(row=0, column=1, sticky="ns")
        ax2.grid(row=1, column=0, sticky="ew")
        aoe_wrap.rowconfigure(0, weight=1); aoe_wrap.columnconfigure(0, weight=1)

    # ---- DPS Sim tab
    def _build_tab_dps(self):
        f = self.tab_dps
        top = ttk.Frame(f); top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="Spec:").pack(side="left")
        self.spec_combo = ttk.Combobox(top, textvariable=self.spec_var, state="readonly", width=32,
                                       values=[s["key"] for s in self.specs])
        self.spec_combo.pack(side="left", padx=(2, 10))
        self.spec_combo.bind("<<ComboboxSelected>>", lambda e: self._on_spec_change())
        ttk.Label(top, text="Rotation:").pack(side="left")
        self.rot_combo = ttk.Combobox(top, textvariable=self.rot_var, state="readonly", width=34)
        self.rot_combo.pack(side="left", padx=(2, 10))
        self.rot_combo.bind("<<ComboboxSelected>>", lambda e: self._on_rotation_change())
        ttk.Label(top, text="Iterations:").pack(side="left")
        ttk.Entry(top, textvariable=self.iter_var, width=5).pack(side="left", padx=(2, 10))
        ttk.Label(top, text="Duration (s):").pack(side="left")
        ttk.Entry(top, textvariable=self.duration_var, width=6).pack(side="left", padx=(2, 10))
        ttk.Label(top, text="Seed:").pack(side="left")
        ttk.Entry(top, textvariable=self.seed_var, width=5).pack(side="left", padx=(2, 10))
        ttk.Label(top, text="Targets:").pack(side="left")
        tc = ttk.Combobox(top, textvariable=self.targets_var, values=["1", "2", "3", "4", "5"],
                          state="readonly", width=3)
        tc.pack(side="left", padx=(2, 10))
        tc.bind("<<ComboboxSelected>>", lambda e: self._on_targets_change())
        ttk.Button(top, text="Run Single", command=lambda: self._run_dps(False)).pack(side="left", padx=3)
        ttk.Button(top, text="Run Monte Carlo", command=lambda: self._run_dps(True)).pack(side="left", padx=3)
        self.preset_info = ttk.Label(f, textvariable=self.preset_info_var, foreground="#666")
        self.preset_info.pack(fill="x", padx=10)

        deb = ttk.LabelFrame(f, text="Raid debuffs on target (7 = Operation Training Dummy standard; only Sundered is a general 8.0 class debuff)")
        deb.pack(fill="x", padx=8, pady=(2, 0))
        dg = ttk.Frame(deb); dg.pack(fill="x", padx=4, pady=2)
        for idx, (did, label) in enumerate(simcore.TRAINING_DUMMY_DEBUFFS):
            ttk.Checkbutton(dg, text=label, variable=self.debuff_vars[did],
                            command=self._on_debuff_change).grid(row=idx // 4, column=idx % 4, sticky="w", padx=(0, 12), pady=1)
        dbar = ttk.Frame(deb); dbar.pack(fill="x", padx=4, pady=(0, 3))
        ttk.Button(dbar, text="All 7 (dummy standard)", command=lambda: self._set_debuff_preset("all")).pack(side="left", padx=(0, 4))
        ttk.Button(dbar, text="Sundered only (8.0 raid)", command=lambda: self._set_debuff_preset("raid")).pack(side="left", padx=(0, 4))
        ttk.Button(dbar, text="None", command=lambda: self._set_debuff_preset("none")).pack(side="left", padx=(0, 4))
        ttk.Label(dbar, textvariable=self.debuff_mode_var, foreground="#1f5fa8").pack(side="left", padx=8)

        body = ttk.PanedWindow(f, orient="horizontal"); body.pack(fill="both", expand=True, padx=8, pady=6)
        text_pane = ttk.Frame(body); plot = ttk.Frame(body)
        body.add(text_pane, weight=0); body.add(plot, weight=1)
        self.dps_split = body
        self.dps_text = tk.Text(text_pane, font=MONO, width=52, state="disabled", bg="#fbfbfb")
        self.dps_text.pack(fill="both", expand=True)
        self.figures["dps"] = Figure(figsize=(6.4, 4.6), dpi=100)
        self.dps_canvas = FigureCanvasTkAgg(self.figures["dps"], master=plot)
        self.dps_canvas.get_tk_widget().pack(fill="both", expand=True)

    # ---- Manifold tab
    def _build_tab_manifold(self):
        f = self.tab_man
        top = ttk.LabelFrame(f, text="DPS manifold (closed form, or on-demand simulation grid; uses spec/rotation from DPS Sim tab, build/tree/loadout from Build tab)")
        top.pack(fill="x", padx=8, pady=6)
        row1 = ttk.Frame(top); row1.pack(fill="x", padx=4, pady=3)
        ttk.Label(row1, text="X stat:").pack(side="left")
        ttk.Combobox(row1, textvariable=self.mx_var, values=manifold.MANIFOLD_STATS, state="readonly", width=17).pack(side="left", padx=(2, 10))
        ttk.Label(row1, text="min").pack(side="left"); ttk.Entry(row1, textvariable=self.mx_min, width=7).pack(side="left", padx=2)
        ttk.Label(row1, text="max").pack(side="left"); ttk.Entry(row1, textvariable=self.mx_max, width=7).pack(side="left", padx=2)
        ttk.Label(row1, text="   Y stat:").pack(side="left")
        ttk.Combobox(row1, textvariable=self.my_var, values=manifold.MANIFOLD_STATS, state="readonly", width=17).pack(side="left", padx=(2, 10))
        ttk.Label(row1, text="min").pack(side="left"); ttk.Entry(row1, textvariable=self.my_min, width=7).pack(side="left", padx=2)
        ttk.Label(row1, text="max").pack(side="left"); ttk.Entry(row1, textvariable=self.my_max, width=7).pack(side="left", padx=2)
        ttk.Label(row1, text="  Grid N:").pack(side="left"); ttk.Entry(row1, textvariable=self.mn_var, width=4).pack(side="left", padx=2)

        row2 = ttk.Frame(top); row2.pack(fill="x", padx=4, pady=3)
        ttk.Checkbutton(row2, text="Hold pool constant (3rd stat = pool - X - Y)", variable=self.pool_on, command=self._on_pool_toggle).pack(side="left")
        ttk.Label(row2, text="   Pool stat:").pack(side="left")
        self.pool_stat_combo = ttk.Combobox(row2, textvariable=self.pool_stat_var, values=manifold.MANIFOLD_STATS, state="readonly", width=17)
        self.pool_stat_combo.pack(side="left", padx=2)
        ttk.Label(row2, text="Pool total:").pack(side="left"); ttk.Entry(row2, textvariable=self.pool_total_var, width=8).pack(side="left", padx=2)
        ttk.Button(row2, text="Fill pool from build", command=self._fill_pool).pack(side="left", padx=6)
        ttk.Checkbutton(row2, text="Pin pool stat at", variable=self.pool_pin_on, command=self._on_pool_toggle).pack(side="left", padx=(10, 2))
        self.pool_pin_entry = ttk.Entry(row2, textvariable=self.pool_pin_var, width=8, state="disabled")
        self.pool_pin_entry.pack(side="left", padx=2)
        ttk.Label(row2, text="(X+Y <= pool - pin)").pack(side="left", padx=2)
        self._on_pool_toggle()

        row3 = ttk.Frame(top); row3.pack(fill="x", padx=4, pady=3)
        ttk.Button(row3, text="Build profile (3 ref sims)", command=self._build_manifold_profile).pack(side="left", padx=(0, 6))
        ttk.Checkbutton(row3, text="Mute long CDs (keep resource CDs)", variable=self.mute_long_cds_var,
                        command=self._on_rotation_change).pack(side="left", padx=(0, 10))
        ttk.Button(row3, text="Compute manifold", command=self._compute_manifold).pack(side="left", padx=6)
        ttk.Label(row3, text="  click the plot to pick a point (applies to the Build tab)").pack(side="left")

        row4 = ttk.Frame(top); row4.pack(fill="x", padx=4, pady=3)
        ttk.Label(row4, text="Mode:").pack(side="left")
        ttk.Combobox(row4, textvariable=self.man_mode_var, values=["Closed form", "Simulation grid"],
                     state="readonly", width=16).pack(side="left", padx=(2, 10))
        ttk.Label(row4, text="Sims per grid point:").pack(side="left")
        ttk.Entry(row4, textvariable=self.man_sim_seeds_var, width=4).pack(side="left", padx=2)
        ttk.Label(row4, text="  Targets:").pack(side="left")
        mc = ttk.Combobox(row4, textvariable=self.targets_var, values=["1", "2", "3", "4", "5"],
                          state="readonly", width=3)
        mc.pack(side="left", padx=(2, 10))
        mc.bind("<<ComboboxSelected>>", lambda e: self._on_targets_change())
        ttk.Label(row4, text="(1-5; >1 scales primary-AOE damage in the sim/profile)").pack(side="left")

        self.man_info = tk.Text(f, font=MONO, height=9, state="disabled", bg="#fbfbfb")
        self.man_info.pack(fill="x", padx=8)
        plot = ttk.Frame(f); plot.pack(fill="both", expand=True, padx=8, pady=6)
        self.figures["man"] = Figure(figsize=(7.0, 4.8), dpi=100)
        self.man_canvas = FigureCanvasTkAgg(self.figures["man"], master=plot)
        self.man_canvas.get_tk_widget().pack(fill="both", expand=True)
        self.man_canvas.mpl_connect("button_press_event", self._on_man_click)

    # ---- Tank tab
    def _build_tab_tank(self):
        f = self.tab_tank
        split = ttk.PanedWindow(f, orient="horizontal"); split.pack(fill="both", expand=True)
        left = ttk.Frame(split, padding=6); right = ttk.Frame(split, padding=6)
        split.add(left, weight=0); split.add(right, weight=1)
        self.tank_split = split

        cls = ttk.LabelFrame(left, text="Class tank assumptions (8.0 live data)")
        cls.pack(fill="x", pady=(0, 4))
        cb = ttk.Combobox(cls, textvariable=self.tank_preset_var, state="readonly", width=44,
                          values=list(tank.TANK_PRESETS.keys()))
        cb.pack(side="left", padx=4, pady=4)
        ttk.Button(cls, text="Apply", command=self._apply_tank_preset).pack(side="left", padx=4)
        row2 = ttk.Frame(cls)
        row2.pack(side="left", padx=4)
        ttk.Label(row2, text="8.0 choices (e.g. 23:2,39:1)").pack(side="top", anchor="w")
        r2 = ttk.Frame(row2); r2.pack(side="top")
        ttk.Entry(r2, textvariable=self.tank_build_choices_var, width=14).pack(side="left")
        ttk.Button(r2, text="Apply 8.0 build", command=self._apply_tank_build).pack(side="left", padx=3)
        ttk.Checkbutton(cls, text="Guild sets (+5% alacrity, +5% crit; off in MM ops/PvP)",
                        variable=self.tank_guild_sets_var, command=self._toggle_tank_guild_sets).pack(side="left", padx=(6, 4))

        prof_wrap = ttk.Frame(left)
        prof_wrap.pack(fill="x")
        pcanvas = tk.Canvas(prof_wrap, height=372, highlightthickness=0, borderwidth=0)
        psb = ttk.Scrollbar(prof_wrap, orient="vertical", command=pcanvas.yview)
        pcanvas.configure(yscrollcommand=psb.set)
        psb.pack(side="right", fill="y")
        pcanvas.pack(side="left", fill="both", expand=True)
        prof = ttk.LabelFrame(pcanvas, text="Incoming profile & bonuses (8.0 class data; perfect execution)")
        pwin = pcanvas.create_window((0, 0), window=prof, anchor="nw")

        def _prof_cfg(_e=None):
            pcanvas.configure(scrollregion=pcanvas.bbox("all"))
            try:
                pcanvas.itemconfigure(pwin, width=max(prof.winfo_reqwidth(), 420))
            except Exception:
                pass

        prof.bind("<Configure>", _prof_cfg)

        def _prof_wheel(ev):
            pcanvas.yview_scroll(-1 if getattr(ev, "delta", 0) > 0 else 1, "units")

        pcanvas.bind("<Enter>", lambda e: pcanvas.bind_all("<MouseWheel>", _prof_wheel))
        pcanvas.bind("<Leave>", lambda e: pcanvas.unbind_all("<MouseWheel>"))
        for r, (key, label, _default) in enumerate(tank.PROFILE_FIELDS):
            ttk.Label(prof, text=label, width=23).grid(row=r, column=0, sticky="w", padx=4, pady=0)
            e = ttk.Entry(prof, textvariable=self.tank_vars[key], width=8)
            e.grid(row=r, column=1, padx=4, pady=0, sticky="w")
            if key in ("melee_model", "melee_fraction", "bland_fraction", "ft_ke_share"):
                e.bind("<KeyRelease>", lambda ev: self._on_melee_edit())
            else:
                e.bind("<KeyRelease>", lambda ev: self._on_tank_profile_edit())
        r = len(tank.PROFILE_FIELDS)
        ttk.Label(prof, text="Manifold grid N", width=23).grid(row=r, column=0, sticky="w", padx=4, pady=(3, 1))
        e = ttk.Entry(prof, textvariable=self.tank_n_var, width=8); e.grid(row=r, column=1, padx=4, pady=(3, 1), sticky="w")
        e.bind("<KeyRelease>", lambda ev: self._compute_tank())
        ttk.Button(prof, text="Compute DTPS + manifold (Defense vs Shield)", command=self._compute_tank).grid(
            row=r + 1, column=0, columnspan=2, sticky="we", padx=4, pady=(4, 1))
        ttk.Button(prof, text="Melee sweep m = 1.0 -> 0.1 (best d/s/a from pool)", command=self._run_melee_sweep).grid(
            row=r + 2, column=0, columnspan=2, sticky="we", padx=4, pady=(1, 4))
        ttk.Label(prof, text="8.0 gear (IR 380): 10 fixed-stat tank pieces x (Defense 1,064 + Shield/Absorb 876) + 14 augments x 147 (Aug DPS = its augment count). Tank ratings come from the Build tab; armor DR uses Armor Rating x (1 + armor multiplier).",
                  foreground="#666", wraplength=320).grid(row=r + 3, column=0, columnspan=2, sticky="w", padx=4, pady=(0, 3))

        txt_frame = ttk.Frame(left)
        txt_frame.pack(fill="both", expand=True, pady=4)
        self.tank_text = tk.Text(txt_frame, font=MONO, height=12, width=58, wrap="word", state="disabled", bg="#fbfbfb")
        tsb = ttk.Scrollbar(txt_frame, orient="vertical", command=self.tank_text.yview)
        self.tank_text.configure(yscrollcommand=tsb.set)
        self.tank_text.pack(side="left", fill="both", expand=True)
        tsb.pack(side="right", fill="y")

        gp = ttk.LabelFrame(right, text="Gear slot pool: attainable points (click the plot to pick a point)")
        gp.pack(fill="x")
        r1 = ttk.Frame(gp); r1.pack(fill="x", padx=4, pady=2)
        ttk.Label(r1, text="Aug DPS").pack(side="left")
        ttk.Spinbox(r1, from_=0, to=14, textvariable=self.gear_duty_vars["augment_dps"], width=3).pack(side="left", padx=(2, 8))
        ttk.Label(r1, text="DPS tert").pack(side="left")
        ttk.Combobox(r1, textvariable=self.gear_dps_stat_var, values=gear_pool.DPS_STATS, state="readonly", width=15).pack(side="left", padx=(2, 8))
        ttk.Label(r1, text="Score").pack(side="left")
        ttk.Combobox(r1, textvariable=self.gear_score_var, values=["DTPS (min)", "TTL (max)"], state="readonly", width=11).pack(side="left", padx=(2, 8))
        r1b = ttk.Frame(gp); r1b.pack(fill="x", padx=4, pady=(0, 2))
        ttk.Label(r1b, text="Endurance augments").pack(side="left")
        ttk.Scale(r1b, from_=0, to=14, orient="horizontal", length=130, variable=self.gear_end_var,
                  command=self._on_tank_view_change).pack(side="left", padx=(4, 4))
        ttk.Label(r1b, textvariable=self.gear_end_label_var, width=7).pack(side="left", padx=(0, 10))
        ttk.Checkbutton(r1b, text="Zoom to points", variable=self.gear_zoom_var,
                        command=self._on_tank_view_change).pack(side="left")
        r2 = ttk.Frame(gp); r2.pack(fill="x", padx=4, pady=(0, 4))
        ttk.Button(r2, text="Compute attainable points", command=self._compute_gear_points).pack(side="left", padx=(0, 6))
        ttk.Button(r2, text="Run DPS sim with picked build", command=self._run_dps_picked).pack(side="left", padx=(0, 6))
        ttk.Label(gp, textvariable=self.gear_note_var, foreground="#444", wraplength=820, justify="left").pack(fill="x", padx=4, pady=(0, 3))
        ttk.Label(right, textvariable=self.tank_dps_note_var, foreground="#1f5fa8").pack(fill="x", padx=4)

        plot = ttk.Frame(right); plot.pack(fill="both", expand=True)
        self.figures["tank"] = Figure(figsize=(6.4, 5.0), dpi=100)
        self.tank_canvas = FigureCanvasTkAgg(self.figures["tank"], master=plot)
        self.tank_canvas.get_tk_widget().pack(fill="both", expand=True)
        self.tank_canvas.mpl_connect("button_press_event", self._on_tank_click)

        pick_frame = ttk.LabelFrame(right, text="Picked point: slot breakdown")
        pick_frame.pack(fill="x", pady=(4, 0))
        self.tank_pick_text = tk.Text(pick_frame, font=MONO, height=8, width=60, state="disabled", bg="#fbfbfb")
        self.tank_pick_text.pack(fill="x", padx=2, pady=2)

    # ---- Parse Compare tab
    PARSE_BASE_TANK = "8.0 tank build (380)"
    PARSE_BASE_BUILD = "Build tab build"

    def _build_tab_parse(self):
        f = self.tab_parse
        src = ttk.LabelFrame(f, text="Parse source: paste a Parsely parse link (fetched with the stealth browser) or open a saved parse HTML file")
        src.pack(fill="x", padx=8, pady=(6, 2))
        r1 = ttk.Frame(src); r1.pack(fill="x", padx=4, pady=3)
        ttk.Label(r1, text="Parsely link").pack(side="left")
        ttk.Entry(r1, textvariable=self.parse_link_var, width=60).pack(side="left", padx=(4, 6))
        self.parse_link_btn = ttk.Button(r1, text="Load link", command=self._load_parse_link)
        self.parse_link_btn.pack(side="left", padx=(0, 6))
        ttk.Button(r1, text="Open HTML file...", command=self._load_parse_file).pack(side="left", padx=(0, 6))
        self.parse_sample_btn = ttk.Button(r1, text="Load sample (Nefra 8M MM)", command=self._load_parse_sample)
        self.parse_sample_btn.pack(side="left")
        if dist_info.IS_PUBLIC_BUILD:
            self.parse_link_btn.configure(state="disabled")
            self.parse_sample_btn.configure(state="disabled", text="Load sample (not in public build)")
            self.parse_status_var.set("Public build: use 'Open HTML file...' with your own saved Parsely parse. "
                                      "Live link fetch and the bundled sample parse are not included.")
        ttk.Label(src, textvariable=self.parse_status_var, foreground="#444", wraplength=1180, justify="left").pack(fill="x", padx=4, pady=(0, 3))

        self.parse_nb = ttk.Notebook(f)
        self.parse_nb.pack(fill="both", expand=True, padx=8, pady=(2, 4))
        page_cmp = ttk.Frame(self.parse_nb)
        page_hp = ttk.Frame(self.parse_nb)
        page_boss = ttk.Frame(self.parse_nb)
        self.parse_nb.add(page_cmp, text="  Build compare  ")
        self.parse_nb.add(page_hp, text="  Tank HP timeline  ")
        self.parse_nb.add(page_boss, text="  Boss timer table  ")
        self._build_tab_parse_hp(page_hp)
        self._build_tab_parse_boss(page_boss)

        body = ttk.PanedWindow(page_cmp, orient="horizontal"); body.pack(fill="both", expand=True, padx=2, pady=2)
        left = ttk.Frame(body); right = ttk.Frame(body)
        body.add(left, weight=0); body.add(right, weight=1)
        self.parse_split = body
        self.parse_text = tk.Text(left, font=("Consolas", 9), width=72, height=24, wrap="none", state="disabled", bg="#fbfbfb")
        psb = ttk.Scrollbar(left, orient="vertical", command=self.parse_text.yview)
        phb = ttk.Scrollbar(left, orient="horizontal", command=self.parse_text.xview)
        self.parse_text.configure(yscrollcommand=psb.set, xscrollcommand=phb.set)
        self.parse_text.grid(row=0, column=0, sticky="nsew")
        psb.grid(row=0, column=1, sticky="ns")
        phb.grid(row=1, column=0, sticky="ew")
        left.grid_rowconfigure(0, weight=1); left.grid_columnconfigure(0, weight=1)

        ctl = ttk.LabelFrame(right, text="Compare tank builds for this fight (closed-form model, fight profile from the parse)")
        ctl.pack(fill="x")
        c1 = ttk.Frame(ctl); c1.pack(fill="x", padx=4, pady=3)
        ttk.Label(c1, text="Class preset").pack(side="left")
        cb = ttk.Combobox(c1, textvariable=self.parse_preset_var, state="readonly", width=26,
                          values=[parse_ingest.PRESET_SHORT.get(k, k) for k in tank.TANK_PRESETS])
        cb.pack(side="left", padx=(2, 6))
        cb.bind("<<ComboboxSelected>>", lambda e: self._compare_parse_classes())
        ttk.Label(c1, text="Stats").pack(side="left")
        ttk.Combobox(c1, textvariable=self.parse_base_var, state="readonly", width=20,
                     values=[self.PARSE_BASE_TANK, self.PARSE_BASE_BUILD]).pack(side="left", padx=(2, 6))
        ttk.Button(c1, text="Apply fight profile to Tank tab", command=self._apply_parse_to_tank).pack(side="left", padx=(0, 6))
        c2 = ttk.Frame(ctl); c2.pack(fill="x", padx=4, pady=(0, 3))
        ttk.Label(c2, text="Weights by").pack(side="left")
        ttk.Combobox(c2, textvariable=self.parse_weight_var, values=["damage share", "hit share"], state="readonly", width=13).pack(side="left", padx=(2, 8))
        ttk.Label(c2, text="M/R bland share").pack(side="left")
        ttk.Entry(c2, textvariable=self.parse_bland_var, width=6).pack(side="left", padx=(2, 8))
        ttk.Button(c2, text="Recompute comparison", command=self._compare_parse_classes).pack(side="left", padx=(0, 6))
        ttk.Button(c2, text="Add gear-pool optimum for this fight", command=self._add_parse_gear_pool).pack(side="left", padx=(0, 6))
        ttk.Button(c2, text="Clear rows", command=self._clear_parse_rows).pack(side="left")
        c3 = ttk.Frame(ctl); c3.pack(fill="x", padx=4, pady=(0, 3))
        ttk.Checkbutton(c3, text="Use 8.0 build state for class rows", variable=self.parse_build_state_var).pack(side="left")
        ttk.Label(c3, text="choices (tier:col)").pack(side="left", padx=(8, 2))
        ttk.Entry(c3, textvariable=self.parse_build_choices_var, width=14).pack(side="left")
        ttk.Checkbutton(c3, text="Guild sets (+5% alacrity, +5% crit; off in MM ops/PvP)",
                        variable=self.parse_guild_sets_var).pack(side="left", padx=(8, 0))
        ttk.Label(ctl, textvariable=self.parse_note_var, foreground="#444", wraplength=760, justify="left").pack(fill="x", padx=4, pady=(0, 3))

        tf = ttk.Frame(right); tf.pack(fill="x", pady=(4, 0))
        self.parse_result_text = tk.Text(tf, font=("Consolas", 9), height=10, wrap="none", state="disabled", bg="#fbfbfb")
        rsb = ttk.Scrollbar(tf, orient="vertical", command=self.parse_result_text.yview)
        self.parse_result_text.configure(yscrollcommand=rsb.set)
        self.parse_result_text.pack(side="left", fill="both", expand=True)
        rsb.pack(side="right", fill="y")

        plot = ttk.Frame(right); plot.pack(fill="both", expand=True, pady=(4, 0))
        self.figures["parse"] = Figure(figsize=(6.4, 3.0), dpi=100)
        self.parse_canvas = FigureCanvasTkAgg(self.figures["parse"], master=plot)
        self.parse_canvas.get_tk_widget().pack(fill="both", expand=True)
        ttk.Label(right, text=("Model notes: weights come from the Damage Received table by school; swing geometry is the logged M/R burst "
                               "cadence of the main auto/named attack; boss DPS is calibrated so the 8.0 reference tank build (380) takes the "
                               "parsed DTPS. Dark Ward / Bulwark use the parse's swing x hits. 'M/R bland share' = fraction of melee/ranged K/E "
                               "treated as 100%-accuracy basic swings (auto-inferred from 'Melee Attack'/'Ranged Attack' rows)."),
                  foreground="#666", wraplength=760, justify="left").pack(fill="x", padx=2, pady=(2, 0))

    def _build_tab_parse_boss(self, page):
        """Boss parse survey table: swing timers, damage types, amounts and melee/ranged fractions."""
        bar = ttk.Frame(page); bar.pack(fill="x", padx=4, pady=(4, 2))
        ttk.Button(bar, text="Refresh from survey", command=self._refresh_boss_table).pack(side="left")
        ttk.Label(bar, text="21 tank parses / 7 8.0 MM bosses · recorded + est. pre-mitigation columns "
                            "(reference build 380 model) · docs/parse_8_0_mm_boss_timers.md",
                  foreground="#666").pack(side="left", padx=6)
        wrap = ttk.Frame(page); wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))
        self.boss_table_text = tk.Text(wrap, font=("Consolas", 9), wrap="none", state="disabled", bg="#fbfbfb")
        ysb = ttk.Scrollbar(wrap, orient="vertical", command=self.boss_table_text.yview)
        xsb = ttk.Scrollbar(wrap, orient="horizontal", command=self.boss_table_text.xview)
        self.boss_table_text.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        self.boss_table_text.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1); wrap.columnconfigure(0, weight=1)
        self._refresh_boss_table()

    def _refresh_boss_table(self):
        if not hasattr(self, "boss_table_text"):
            return
        try:
            txt = boss_table.to_markdown()
            self._set_text(self.boss_table_text, txt)
            self.status_var.set("Boss timer table refreshed from docs/parses/8_0_mm_tank_survey.jsonl")
        except Exception:
            self._set_text(self.boss_table_text, traceback.format_exc())

    def _build_tab_parse_hp(self, f):
        ctl = ttk.LabelFrame(f, text="Tank HP over time (Replay damage-received / healing-received events; deaths and killing-hit overkill from the Log View)")
        ctl.pack(fill="x", padx=4, pady=(4, 2))
        r1 = ttk.Frame(ctl); r1.pack(fill="x", padx=4, pady=3)
        ttk.Label(r1, text="Max HP").pack(side="left")
        ttk.Entry(r1, textvariable=self.hp_maxhp_var, width=9).pack(side="left", padx=(2, 6))
        ttk.Button(r1, text="Use Build tab health", command=self._use_build_health_for_hp).pack(side="left", padx=(0, 6))
        ttk.Button(r1, text="Recompute HP timeline", command=self._recompute_hp_timeline).pack(side="left", padx=(0, 6))
        ttk.Label(r1, text="blank = auto (from the death event, else estimated from the deepest drawdown)").pack(side="left")
        ttk.Label(ctl, textvariable=self.hp_note_var, foreground="#444", wraplength=1180, justify="left").pack(fill="x", padx=4, pady=(0, 3))

        plot = ttk.Frame(f); plot.pack(fill="both", expand=True, padx=4, pady=(2, 2))
        self.figures["hp"] = Figure(figsize=(10.6, 3.5), dpi=100)
        self.hp_canvas = FigureCanvasTkAgg(self.figures["hp"], master=plot)
        self.hp_canvas.get_tk_widget().pack(fill="both", expand=True)

        tf = ttk.Frame(f); tf.pack(fill="x", padx=4, pady=(2, 4))
        self.hp_text = tk.Text(tf, font=("Consolas", 9), height=12, wrap="none", state="disabled", bg="#fbfbfb")
        hsb = ttk.Scrollbar(tf, orient="vertical", command=self.hp_text.yview)
        self.hp_text.configure(yscrollcommand=hsb.set)
        self.hp_text.pack(side="left", fill="both", expand=True)
        hsb.pack(side="right", fill="y")

    # ---- DPS/Heal gear picker tab
    def _build_tab_gp(self):
        f = self.tab_gp
        top = ttk.LabelFrame(f, text="DPS / Heal gear picker: tertiary pool = build Critical + Alacrity + Accuracy (Slot chunk rates scale with your build)")
        top.pack(fill="x", padx=8, pady=6)
        r1 = ttk.Frame(top); r1.pack(fill="x", padx=4, pady=3)
        ttk.Label(r1, text="Role").pack(side="left")
        cb = ttk.Combobox(r1, textvariable=self.gp_role_var, values=["DPS", "Heal"], state="readonly", width=6)
        cb.pack(side="left", padx=(2, 10))
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_gp_role_change())
        ttk.Label(r1, text="X stat").pack(side="left")
        self.gp_x_combo = ttk.Combobox(r1, textvariable=self.gp_x_var, state="readonly", width=17)
        self.gp_x_combo.pack(side="left", padx=(2, 10))
        ttk.Label(r1, text="Y stat").pack(side="left")
        self.gp_y_combo = ttk.Combobox(r1, textvariable=self.gp_y_var, state="readonly", width=17)
        self.gp_y_combo.pack(side="left", padx=(2, 10))
        ttk.Label(r1, text="Plot").pack(side="left")
        gp_plot_combo = ttk.Combobox(r1, textvariable=self.gp_plot_var, state="readonly", width=16,
                                     values=["Ternary (3 stats)", "X-Y scatter"])
        gp_plot_combo.pack(side="left", padx=(2, 10))
        gp_plot_combo.bind("<<ComboboxSelected>>", lambda e: self._draw_gp())
        ttk.Button(r1, text="Compute attainable points", command=self._compute_gp_points).pack(side="left", padx=(0, 6))
        ttk.Button(r1, text="Run sim with picked build", command=self._run_gp_sim).pack(side="left", padx=(0, 6))
        r2 = ttk.Frame(top); r2.pack(fill="x", padx=4, pady=(0, 2))
        ttk.Label(r2, textvariable=self.gp_note_var, foreground="#444", wraplength=1150, justify="left").pack(side="left")
        ttk.Label(top, textvariable=self.gp_uses_var, foreground="#1f5fa8").pack(fill="x", padx=4, pady=(0, 1))
        ttk.Label(top, text=("Which stats trade (8.0 fixed-stat gear, IR 380): 10 tertiary pieces x 918 (DPS: Critical / Alacrity / Accuracy per piece when customized at 380; "
                             "Heal: Critical / Alacrity only - healer gear cannot roll Accuracy) + 14 augments x 147 (Critical / Alacrity / Accuracy for DPS, Critical / Alacrity / Power for heals). "
                             "Power/Defense on the pieces are fixed; chunk sizes scale to your build's tertiary pool."),
                  foreground="#666", wraplength=1180, justify="left").pack(fill="x", padx=4, pady=(0, 4))
        ttk.Label(f, textvariable=self.gp_sim_note_var, foreground="#1f5fa8").pack(fill="x", padx=10)
        body = ttk.PanedWindow(f, orient="horizontal"); body.pack(fill="both", expand=True, padx=8, pady=4)
        plot = ttk.Frame(body); side = ttk.Frame(body)
        body.add(plot, weight=1); body.add(side, weight=0)
        self.gp_split = body
        self.figures["gp"] = Figure(figsize=(6.6, 5.2), dpi=100)
        self.gp_canvas = FigureCanvasTkAgg(self.figures["gp"], master=plot)
        self.gp_canvas.get_tk_widget().pack(fill="both", expand=True)
        self.gp_canvas.mpl_connect("button_press_event", self._on_gp_click)
        pf = ttk.LabelFrame(side, text="Picked point: slot breakdown")
        pf.pack(fill="both", expand=True)
        self.gp_text = tk.Text(pf, font=MONO, width=58, height=18, wrap="word", state="disabled", bg="#fbfbfb")
        self.gp_text.pack(fill="both", expand=True, padx=2, pady=2)
        self._on_gp_role_change(silent=True)
        self._update_gp_uses_label()
        self._draw_gp()

    # ---- Heal tab
    def _build_tab_heal(self):
        f = self.tab_heal
        heal_specs = [s["key"] for s in self.specs if s["role"] == "heal" and s["class"] in ("Sorcerer", "Operative", "Mercenary")]
        top = ttk.Frame(f); top.pack(fill="x", padx=8, pady=6)
        ttk.Label(top, text="Healer spec:").pack(side="left")
        self.heal_spec_combo = ttk.Combobox(top, textvariable=self.heal_spec_var, values=heal_specs, state="readonly", width=24)
        self.heal_spec_combo.pack(side="left", padx=(2, 8))
        self.heal_spec_combo.bind("<<ComboboxSelected>>", lambda e: self._on_heal_spec_change())
        ttk.Label(top, text="Heal rotation:").pack(side="left")
        self.heal_rot_combo = ttk.Combobox(top, textvariable=self.heal_rot_var, state="readonly", width=36)
        self.heal_rot_combo.pack(side="left", padx=(2, 8))
        ttk.Label(top, text="Iterations:").pack(side="left")
        ttk.Entry(top, textvariable=self.heal_iter_var, width=5).pack(side="left", padx=(2, 8))
        ttk.Label(top, text="Duration (s):").pack(side="left")
        ttk.Entry(top, textvariable=self.heal_duration_var, width=6).pack(side="left", padx=(2, 8))
        ttk.Button(top, text="Run Heal Sim", command=self._run_heal).pack(side="left", padx=4)

        note = ("Heal model: heal amount = coefficient x bonus healing (0.14 Mastery + 0.17 Power + 0.17 F/T Power)"
                " + standard-health% x standard healing (140,160 at 85) + %target HP terms, crit for 1 + Critical Modifier. "
                "Alacrity scaling, casts/channels, cooldowns, resources and rotation come from the engine. "
                "HoT ticks and ground/AoE heals count as healing done; overheal and absorb shields are not modelled. "
                "Republic mirror healers use identical coefficients.")
        self.heal_build_note_label = ttk.Label(f, textvariable=self.heal_build_note_var, foreground="#1f5fa8",
                                               wraplength=1200, justify="left")
        self.heal_build_note_label.pack(fill="x", padx=10, pady=(0, 2))
        ttk.Label(f, text=note, foreground="#555", wraplength=1200, justify="left").pack(fill="x", padx=10, pady=(0, 4))
        body = ttk.Frame(f); body.pack(fill="both", expand=True, padx=8, pady=4)
        self.heal_text = tk.Text(body, font=MONO, state="disabled", bg="#fbfbfb")
        self.heal_text.pack(fill="both", expand=True)
        if heal_specs:
            # Startup default healer; do not hijack the Build-tab discipline while initialising.
            self._syncing_spec = True
            try:
                self.heal_spec_var.set(heal_specs[0])
                self._on_heal_spec_change(sync_build=False)
            finally:
                self._syncing_spec = False

    # ------------------------------------------------------------------ helpers
    def _set_text(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    def _parse_float(self, s, default=0.0):
        try:
            return float(str(s).strip())
        except Exception:
            return default

    def _busy(self, busy, msg=""):
        self.job_running = busy
        self.status_var.set(msg if msg else ("Working..." if busy else "Ready"))

    # ---- Build tab handlers
    def _invalidate_manifold(self, msg):
        """Drop a displayed manifold grid that was fitted for an older build/spec/rotation/selection."""
        if self.manifold_result is not None or self.man_pick is not None:
            self.manifold_result = None
            self.man_pick = None
            self._man_info_base = ""
            self._set_text(self.man_info, msg)
        self.profile_key = None

    def _invalidate_gear_picker(self, msg):
        """Drop DPS/heal gear-picker points computed against an older build/spec/selection."""
        had = self.gp_result is not None or self.gp_pick is not None
        self.gp_result = None
        self.gp_pick = None
        if had:
            self._gp_applied_power = 0
            self.gp_note_var.set(msg)
            try:
                self._set_text(self.gp_text, msg)
                self._draw_gp()
            except Exception:
                pass

    def _invalidate_tank_points(self, msg):
        """Drop tank-tab attainable points/pick computed against older build ratings or profile."""
        had = self.gear_points_result is not None or self.tank_pick is not None
        self.gear_points_result = None
        self.tank_pick = None
        self.tank_sweep_result = None
        self._tank_display = None
        self._gear_applied_endurance = 0
        self._gear_applied_dps = {"Power": 0, "Critical Rating": 0, "Alacrity Rating": 0}
        if had:
            self.gear_note_var.set(msg)
            try:
                self._set_text(self.tank_pick_text, msg)
            except Exception:
                pass

    def _on_build_edit(self):
        for _, key in builds.RATING_FIELDS:
            raw = self.build_vars[key].get().strip()
            try:
                self.build[key] = int(round(float(raw)))
            except Exception:
                self.build[key] = 0
        try:
            self.build["Base HP"] = int(round(float(self.build_vars["Base HP"].get())))
        except Exception:
            pass
        self._refresh_sheet()
        self._invalidate_manifold("Build changed - press 'Compute manifold' (profile stays valid only for the build it was fitted at).")
        self.tank_sweep_result = None
        if not getattr(self, "_keep_tank_points", False):
            self._invalidate_tank_points("Build changed - recompute attainable points")
        if not getattr(self, "_keep_gp", False):
            self._invalidate_gear_picker("Build changed - press 'Compute attainable points'")
        # Tank tab reads self.build + tank profile entries; keep its model, text and plot in sync.
        if hasattr(self, "tank_text") and hasattr(self, "tank_vars"):
            self._compute_tank()

    def _apply_build(self, data, keep_tank_points=False, keep_gp=False):
        b = builds.normalize_build(data)
        self.build = b
        for _, key in builds.RATING_FIELDS:
            self.build_vars[key].set(str(int(b.get(key, 0))))
        self.build_vars["Base HP"].set(str(int(b.get("Base HP", 109482))))
        self._keep_tank_points = bool(keep_tank_points)
        self._keep_gp = bool(keep_gp)
        try:
            self._on_build_edit()
        finally:
            self._keep_tank_points = False
            self._keep_gp = False
        self._fill_pool()
        self._update_preset_desc()

    def _load_ir_build(self):
        try:
            ir = ir_builds.validate_ir(self.ir_var.get())
            key = self.ir_build_var.get()
            zeal = bool(self.zeal_var.get())
            b = ir_builds.build(ir, key, zeal)
            desc = ir_builds.describe(ir, key, zeal)
        except Exception as exc:
            messagebox.showerror("IR default build", str(exc))
            return
        self.ir = ir
        self.ir_key = key
        self.ir_zeal = zeal
        self.ir_var.set(str(ir))
        self.ir_build_var.set(key)
        self._gp_applied_power = 0
        self._gear_applied_endurance = 0
        self._gear_applied_dps = {"Power": 0, "Critical Rating": 0, "Alacrity Rating": 0}
        self.preset_var.set("")
        self._apply_build(b)
        self.preset_desc_var.set("")
        self.ir_desc_var.set(desc)
        self.status_var.set(f"Loaded {ir} IR default build: {key}" + (" + Zeal" if zeal else ""))

    def _apply_tank_default(self):
        self.zeal_var.set(False)
        self.ir_build_var.set("tank_1.5")
        self._load_ir_build()

    def _apply_heal_default(self):
        self.zeal_var.set(False)
        self.ir_build_var.set("heal_1.3")
        self._load_ir_build()

    def _load_preset(self):
        label = self.preset_var.get()
        path = self._preset_paths.get(label)
        if not path:
            return
        try:
            data = builds.preset_build(path)
            self._gp_applied_power = 0
            self._gear_applied_endurance = 0
            self._apply_build(data)
            self.ir_desc_var.set("Legacy / saved preset loaded — select an IR build above to regenerate from 8.0 item budgets.")
            self.status_var.set(f"Loaded preset: {label}")
        except Exception as exc:
            messagebox.showerror("Load preset", str(exc))

    def _save_build(self):
        try:
            p = filedialog.asksaveasfilename(initialdir=str(builds.BUILDS_DIR), defaultextension=".json",
                                             filetypes=[("JSON", "*.json")])
            if not p:
                return
            builds.save_build(self.build, p)
            self._refresh_preset_list()
            self.preset_var.set("Lab: " + Path(p).stem)
            self.status_var.set(f"Saved build: {p}")
        except Exception as exc:
            messagebox.showerror("Save build", str(exc))

    def _sheet_accuracy_bonus(self):
        """Always-on tank stance accuracy for the selected tank discipline (0 for DPS/heal specs)."""
        try:
            spec = self._current_spec()
            if not spec:
                return 0.0, "tank stance"
            preset_key = spec_builds.tank_preset_for_spec(spec.get("key"))
            if not preset_key:
                return 0.0, "tank stance"
            prof = tank.TANK_PRESETS.get(preset_key) or {}
            return float(prof.get("accuracy_passive", 0.0) or 0.0), "tank stance"
        except Exception:
            return 0.0, "tank stance"

    def _refresh_sheet(self):
        try:
            sheet = sheet_from_build(self.build)
            acc_bonus, acc_label = self._sheet_accuracy_bonus()
            txt = format_sheet(sheet, accuracy_bonus=acc_bonus, accuracy_bonus_label=acc_label)
            try:
                txt += "\n" + gear_targets.guild_suggestion_text(self.build)
            except Exception:
                pass
            self._set_text(self.sheet_text, txt)
        except Exception:
            self._set_text(self.sheet_text, traceback.format_exc())
        self._update_heal_build_note()
        if hasattr(self, "build_analysis_text"):
            self._refresh_build_analysis()
        if hasattr(self, "build_rotation_text"):
            self._refresh_build_rotation_guide()
        if hasattr(self, "build_aoe_text"):
            self._refresh_build_aoe_guide()

    def _update_heal_build_note(self):
        if not hasattr(self, "heal_build_note_var"):
            return
        try:
            acc = int(round(float(self.build.get("Accuracy Rating", 0) or 0)))
            if acc > 0:
                self.heal_build_note_var.set(
                    f"Heal note: current build has Accuracy Rating {acc:,} - wasted for healing (heals cannot miss). "
                    "Press 'Heal default (0 accuracy)' on the Build tab, or pick a heal_* IR build.")
            else:
                self.heal_build_note_var.set(
                    "Heal note: Accuracy Rating 0 (no wasted accuracy); heals cannot miss, healer gear cannot roll Accuracy.")
        except Exception:
            pass

    def _refresh_build_analysis(self):
        """Updates the spec-aware Build analysis sub-tab (bonuses, buff sources, catalogs)."""
        if not hasattr(self, "build_analysis_text"):
            return
        try:
            spec = self._current_spec()
            choices = None
            if spec and getattr(self, "_choice_spec_key", None) == spec.get("key"):
                choices = (self._active_preset(spec) or {}).get("choices")
            txt = build_report.build_analysis_text(self.build, self.spec_var.get(), choices=choices)
        except Exception:
            txt = traceback.format_exc()
        self._set_text(self.build_analysis_text, txt)

    def _refresh_build_rotation_guide(self):
        """Updates the Rotation guide sub-tab for the selected discipline/rotation."""
        if not hasattr(self, "build_rotation_text"):
            return
        try:
            spec = self._current_spec()
            choices = None
            if spec and getattr(self, "_choice_spec_key", None) == spec.get("key"):
                choices = (self._active_preset(spec) or {}).get("choices")
            rot = self._rotation_rel() if hasattr(self, "rotation_map") and getattr(self, "rotation_map", None) else None
            txt = rotation_guide.rotation_guide_text(self.spec_var.get() or "", rot, choices, build=self.build)
        except Exception:
            txt = traceback.format_exc()
        self._set_text(self.build_rotation_text, txt)

    def _refresh_build_aoe_guide(self):
        """Updates the AOE guide sub-tab for the selected discipline/loadout."""
        if not hasattr(self, "build_aoe_text"):
            return
        try:
            spec = self._current_spec()
            choices = None
            if spec and getattr(self, "_choice_spec_key", None) == spec.get("key"):
                choices = (self._active_preset(spec) or {}).get("choices")
            rot = self._rotation_rel() if hasattr(self, "rotation_map") and getattr(self, "rotation_map", None) else None
            txt = aoe_guide.aoe_guide_text(self.spec_var.get() or "", rot, choices, build=self.build)
        except Exception:
            txt = traceback.format_exc()
        self._set_text(self.build_aoe_text, txt)

    def _refresh_preset_list(self):
        """Rebuilds the Build-tab preset dropdown (after Save or new files in builds/)."""
        if not hasattr(self, "preset_combo"):
            return
        self._preset_paths = {p[0]: p[1] for p in builds.list_presets()}
        self.preset_combo.configure(values=list(self._preset_paths.keys()))

    # ---- DPS tab handlers
    def _current_spec(self):
        return self.spec_by_key.get(self.spec_var.get())

    def _on_spec_change(self):
        spec = self._current_spec()
        if not spec:
            return
        cls_folder = spec["path"].split("/")[-2]
        spec_folder = Path(spec["path"]).stem
        rot_files = codex.rotation_files_for(spec["path"], cls_folder, spec_folder)
        base_map = {label: rel for label, rel in rot_files}
        # AOE 2-5 target rotations at the top of the rotation dropdown (built from the current loadout)
        choices = None
        if getattr(self, "_choice_spec_key", None) == spec.get("key"):
            choices = (self._active_preset(spec) or {}).get("choices")
        aoe_map = {}
        for n in (2, 3, 4, 5):
            try:
                rel, _info = aoe_rotations.ensure_rotation(spec["key"], n, choices=choices)
            except Exception:
                rel = None
            if rel:
                aoe_map[aoe_rotations.aoe_rotation_label(n)] = rel
        self._aoe_rotation_map = aoe_map
        self.rotation_map = {**aoe_map, **base_map}
        labels = list(self.rotation_map.keys())
        self.rot_combo.configure(values=labels)
        try:
            preset = codex.ensure_preset(spec)
            default_rot = Path(preset.get("rotation_path", "")).name
            if default_rot not in labels and base_map:
                default_rot = next(iter(base_map), default_rot)
            self._shipped_rot_label = default_rot
            target_sel = aoe_rotations.aoe_rotation_label(self._target_count()) if self._target_count() > 1 else ""
            if target_sel and target_sel in labels:
                self.rot_var.set(target_sel)
            elif default_rot in labels:
                self.rot_var.set(default_rot)
            elif labels:
                self.rot_var.set(labels[0])
            info = f"Preset: {preset.get('_lab_source', '?')} | tactical: ...{str(preset.get('tactical_fqn', ''))[-45:]}"
            warns = preset.get("_lab_warnings") or []
            if warns:
                info += " | WARN: " + "; ".join(warns)
            self.preset_info_var.set(info)
        except Exception as exc:
            self.preset_info_var.set(f"Preset error: {exc}")
            if labels:
                self.rot_var.set(labels[0])
        try:
            if hasattr(self, "tree_frame"):
                self._populate_choice_controls(spec, codex.ensure_preset(spec))
                self._update_preset_info()
        except Exception:
            pass
        # One active discipline across tabs: a healer selected here drives the Heal tab too.
        if spec.get("role") == "heal" and hasattr(self, "heal_spec_var"):
            if self.heal_spec_var.get() != spec["key"]:
                self._syncing_spec = True
                try:
                    self.heal_spec_var.set(spec["key"])
                    if hasattr(self, "heal_rot_combo"):
                        self._on_heal_spec_change(sync_build=False)
                finally:
                    self._syncing_spec = False
        # Gear picker Role follows the active discipline (healer -> Heal, otherwise DPS).
        if hasattr(self, "gp_role_var") and hasattr(self, "gp_x_combo"):
            wanted = "Heal" if spec.get("role") == "heal" else "DPS"
            if self.gp_role_var.get() != wanted:
                self.gp_role_var.set(wanted)
                self._on_gp_role_change(silent=True)
        # Tank tab class assumptions follow a tank discipline selected on the Build tab.
        if hasattr(self, "tank_vars") and hasattr(self, "tank_preset_var") and hasattr(self, "tank_text"):
            tank_key = spec_builds.tank_preset_for_spec(spec.get("key"))
            if tank_key and self.tank_preset_var.get() != tank_key:
                self.tank_preset_var.set(tank_key)
                self._apply_tank_preset()
        if hasattr(self, "gp_uses_var"):
            self._update_gp_uses_label()
        self.profile_key = None
        self.profile = None
        if hasattr(self, "manifold_result"):
            self._invalidate_manifold("Spec changed - press 'Compute manifold'.")
        if hasattr(self, "gp_result"):
            self._invalidate_gear_picker("Spec changed - press 'Compute attainable points'")
        if hasattr(self, "sheet_text"):
            self._refresh_sheet()
        if hasattr(self, "build_analysis_text"):
            self._refresh_build_analysis()
        self.status_var.set(f"Spec: {spec['key']} ({spec['role']})")

    def _rotation_rel(self):
        label = self.rot_var.get()
        return self.rotation_map.get(label, self.rot_var.get())

    def _start_job(self, name, fn, on_done):
        if self.job_running:
            self.status_var.set("A job is already running...")
            return
        self._busy(True, f"{name} running...")

        def worker():
            try:
                result = fn()
                self.queue.put(("done", on_done, result))
            except Exception:
                self.queue.put(("error", name, traceback.format_exc()))

        threading.Thread(target=worker, daemon=True).start()

    def _pump(self):
        try:
            while True:
                kind, cb, payload = self.queue.get_nowait()
                if kind == "progress":
                    self.status_var.set(payload)
                elif kind == "done":
                    self._busy(False, "Ready")
                    cb(payload)
                elif kind == "error":
                    self._busy(False, "Error")
                    messagebox.showerror("Error", f"{cb}\n\n{payload[-2000:]}")
        except queue.Empty:
            pass
        except Exception:
            self._busy(False, "Ready")
        finally:
            self.after(80, self._pump)

    def _selected_debuff_ids(self):
        return [did for did, _label in simcore.TRAINING_DUMMY_DEBUFFS if self.debuff_vars[did].get()]

    def _debuff_mode_text(self):
        ids = self._selected_debuff_ids()
        if ids == list(simcore.TRAINING_DUMMY_DEBUFF_IDS):
            return "All 7 raid debuffs (training-dummy standard)"
        if ids == ["sundered"]:
            return "Sundered only (real 8.0 raid)"
        if not ids:
            return "None (no target debuffs)"
        labels = dict(simcore.TRAINING_DUMMY_DEBUFFS)
        return "Custom: " + ", ".join(labels[i] for i in ids)

    def _update_debuff_note(self):
        try:
            self.debuff_mode_var.set(f"Active target: {self._debuff_mode_text()}")
        except Exception:
            pass
        self._update_gp_uses_label()

    def _set_debuff_preset(self, which):
        for did, _label in simcore.TRAINING_DUMMY_DEBUFFS:
            self.debuff_vars[did].set(which == "all" or (which == "raid" and did == "sundered"))
        self._on_debuff_change()

    def _on_debuff_change(self):
        self.profile_key = None
        self.profile = None
        self._invalidate_manifold("Target debuffs changed - press 'Compute manifold'.")
        self._invalidate_gear_picker("Target debuffs changed - press 'Compute attainable points'")
        self._update_debuff_note()
        self.status_var.set(f"Target debuffs: {self._debuff_mode_text()}")

    def _active_dps_preset(self, spec):
        return simcore.apply_target_debuffs(self._active_preset(spec), self._selected_debuff_ids())

    def _run_dps(self, monte_carlo):
        spec = self._current_spec()
        if not spec:
            return
        preset = simcore.endless_preset(self._active_dps_preset(spec))
        rot = self._rotation_rel()
        stats = builds.engine_stats(self.build)
        duration = int(self._parse_float(self.duration_var.get(), 300))
        seed = int(self._parse_float(self.seed_var.get(), 42))
        iterations = max(1, int(self._parse_float(self.iter_var.get(), 10)))
        targets = self._target_count()
        if monte_carlo:
            def job():
                self.queue.put(("progress", None, f"Monte Carlo: {iterations} iterations ({targets} target(s))..."))
                s = simcore.run_batch(preset, stats, rot, iterations=iterations, seed=seed, duration=duration, targets=targets)
                single = simcore.run_single(preset, stats, rot, seed=seed, duration=duration, targets=targets)
                return s, single, duration
            self._start_job("DPS Monte Carlo", job, lambda res: self._show_dps_batch(*res))
        else:
            def job():
                return simcore.run_single(preset, stats, rot, seed=seed, duration=duration, targets=targets)
            self._start_job("DPS single run", job, self._show_dps_single)

    def _dps_breakdown_text(self, single):
        res = single
        tgt_n = int(res.get("targets", 1) or 1)
        tgt_line = f"Targets       {tgt_n}" + (f" (DPS = total across {tgt_n}; per target {res.get('dps_per_target', res['dps']/tgt_n):,.1f})" if tgt_n > 1 else "")
        if tgt_n > 1 and not res.get("aoe_scaled"):
            tgt_line += "  [no primary-AOE ability in this rotation: DPS unchanged; see AOE guide]"
        lines = [f"SPEC          {self.spec_var.get()}",
                 f"ROTATION      {Path(self._rotation_rel()).name}",
                 f"TARGET        {self._debuff_mode_text()}",
                 tgt_line,
                 f"Fight length  {res['duration']:.1f}s   stalls: {res['stalls']}   permanent stall: {res['permanent_stall']}",
                 f"DPS           {res['dps']:,.1f}",
                 f"HPS           {res['hps']:,.1f}" if res["hps"] > 0 else "HPS           -",
                 "=" * 78,
                 f"{'Ability':<30}{'DPS':>10}{'Share':>8}{'Hits':>7}{'Crit%':>7}"]
        for a in res["abilities"][:18]:
            lines.append(f"{a['name'][:30]:<30}{a['dps']:>10,.0f}{a['share']*100:>7.1f}%{a['hits']:>7}{a['crit_pct']:>7.1f}")
        casts = sorted(res.get("casts", {}).items(), key=lambda kv: -kv[1])[:12]
        lines.append("=" * 78)
        lines.append("Casts: " + ", ".join(f"{k} x{v}" for k, v in casts))
        return "\n".join(lines)

    def _draw_ability_chart(self, single):
        fig = self.figures["dps"]
        fig.clear()
        ax = fig.add_subplot(111)
        top = single["abilities"][:12][::-1] if single["dps"] > 0 else single.get("heals", [])[:12][::-1]
        if top:
            names = [a["name"][:22] for a in top]
            vals = [a.get("dps", a.get("hps", 0)) for a in top]
            ax.barh(names, vals, color="#3a6ea5")
            ax.set_xlabel("DPS" if single["dps"] > 0 else "HPS")
            tgt_n = int(single.get("targets", 1) or 1)
            ax.set_title((f"Ability DPS ({single['dps']:,.0f} total, {tgt_n} targets)" if tgt_n > 1
                          else f"Ability DPS (total {single['dps']:,.0f})") if single["dps"] > 0
                         else f"Ability HPS (total {single['hps']:,.0f})")
            ax.tick_params(axis="y", labelsize=8)
        else:
            ax.text(0.5, 0.5, "No damage or healing recorded", ha="center", va="center")
        fig.tight_layout()
        self.dps_canvas.draw_idle()

    def _show_dps_single(self, res):
        self.last_dps_result = res
        self._set_text(self.dps_text, self._dps_breakdown_text(res))
        self._draw_ability_chart(res)
        tgt_n = int(res.get("targets", 1) or 1)
        tgt_tag = f", {tgt_n} targets" if tgt_n > 1 else ""
        self.tank_dps_note_var.set(f"DPS sim with current build: {res['dps']:,.1f}  ({self.spec_var.get()}, {Path(self._rotation_rel()).name}, {res['duration']:.0f}s{tgt_tag})")
        self.gp_sim_note_var.set(f"DPS sim with current build: {res['dps']:,.1f}  ({self.spec_var.get()}, {Path(self._rotation_rel()).name}, {res['duration']:.0f}s{tgt_tag})")
        self.status_var.set(f"DPS {res['dps']:,.1f}" + (f" | HPS {res['hps']:,.1f}" if res["hps"] > 0 else ""))

    def _show_dps_batch(self, summary, single, duration):
        self.last_dps_result = single
        tgt_n = int(summary.get("targets", single.get("targets", 1)) or 1)
        tgt_tag = f", {tgt_n} targets" if tgt_n > 1 else ""
        self.tank_dps_note_var.set(f"DPS MC with current build: avg {summary['dps_mean']:,.1f}  ({self.spec_var.get()}, {Path(self._rotation_rel()).name}, {summary['iterations']}x {duration}s{tgt_tag})")
        self.gp_sim_note_var.set(f"DPS MC with current build: avg {summary['dps_mean']:,.1f}  ({self.spec_var.get()}, {Path(self._rotation_rel()).name}, {summary['iterations']}x {duration}s{tgt_tag})")
        lines = [f"MONTE CARLO ({summary['iterations']} fights, {duration}s, seed base {self.seed_var.get()})",
                 f"Spec: {self.spec_var.get()} | Rotation: {Path(self._rotation_rel()).name}",
                 f"Target: {self._debuff_mode_text()} | Targets: {tgt_n}" + (" (total across targets)" if tgt_n > 1 else ""),
                 "=" * 78,
                 f"Average DPS    {summary['dps_mean']:,.1f}",
                 f"Median DPS     {summary['dps_median']:,.1f}",
                 f"Std dev        +/- {summary['dps_stdev']:,.1f}",
                 f"Min / Max      {summary['dps_min']:,.0f} / {summary['dps_max']:,.0f}",
                 f"Mean duration  {summary['duration_mean']:.1f}s   deadlocks: {summary['stalls']}",
                 ]
        if summary.get("hps_mean", 0) > 0:
            lines += [f"Average HPS    {summary['hps_mean']:,.1f}  (sd {summary['hps_stdev']:,.1f})"]
        if summary.get("failed"):
            lines.append(f"Failed runs: {summary['failed']} {summary.get('errors')}")
        lines.append("=" * 78)
        lines.append("Breakdown (seed base single run):")
        lines.append(self._dps_breakdown_text(single))
        self._set_text(self.dps_text, "\n".join(lines))
        self._draw_ability_chart(single)
        self.status_var.set(f"Monte Carlo avg DPS {summary['dps_mean']:,.1f}")

    # ---- Manifold tab handlers
    def _on_pool_toggle(self):
        on = self.pool_on.get()
        self.pool_stat_combo.configure(state="readonly" if on else "disabled")
        self.pool_pin_entry.configure(state="normal" if on else "disabled")
        if on and self.pool_pin_on.get():
            stat = self.pool_stat_var.get()
            self.pool_pin_var.set(str(int(round(float(self.build.get(stat, 0) or 0)))))
        self._fill_pool()

    def _fill_pool(self):
        if not self.pool_on.get():
            return
        x, y, z = self.mx_var.get(), self.my_var.get(), self.pool_stat_var.get()
        total = sum(float(self.build.get(k, 0) or 0) for k in {x, y, z})
        self.pool_total_var.set(str(int(round(total))))

    def _profile_signature(self, spec, rot):
        stats = builds.engine_stats(self.build)
        p = self._active_preset(spec)
        pl = json.dumps({k: p.get(k) for k in ("choices", "tactical_fqn", "legendary_fqns", "relic_fqns")},
                        sort_keys=True, default=str)
        return (spec["path"], rot, tuple(sorted(stats.items())), int(self._parse_float(self.duration_var.get(), 300)), pl,
                tuple(self._selected_debuff_ids()), self._target_count())

    def _build_manifold_profile(self):
        spec = self._current_spec()
        if not spec:
            return
        preset = self._active_dps_preset(spec)
        rot = self._effective_rotation(spec, self._rotation_rel())
        stats = builds.engine_stats(self.build)
        duration = int(self._parse_float(self.duration_var.get(), 300))
        targets = self._target_count()
        sig = self._profile_signature(spec, rot)

        def job():
            self.queue.put(("progress", None, f"Fitting closed-form model (3 reference fights, {targets} target(s))..."))
            prof = manifold.build_profile(preset, stats, rot, duration=duration, targets=targets)
            return prof, sig

        self._start_job("Manifold profile", job, self._on_profile_built)

    def _on_profile_built(self, payload):
        prof, sig = payload
        self.profile = prof
        self.profile_key = sig
        self._set_man_info(
            f"PROFILE  spec={self.spec_var.get()}  rot={Path(self._rotation_rel()).name} | targets: {prof.get('targets', self._target_count())} | debuffs: {self._debuff_mode_text()}\n"
            f"  DPS ref {prof['dps_ref']:,.1f} | ref+1000 Power {prof['dps_ref_plus']:,.1f} | alac-cal ({prof['alac_cal_rating']:,.0f} rating) {prof['dps_ref_alac']:,.1f}\n"
            f"  X term = 0.20*Mastery_buffed + 0.23*Power   A = {prof['A']:.4f}   B = {prof['B']:,.1f}\n"
            f"  choices {{{self._choices_text(spec)}}} | tactical {self.loadout_vars['tactical'].get()} | "
            f"leg {self.loadout_vars['legendary1'].get()} + {self.loadout_vars['legendary2'].get()}\n"
            f"  Time blend w (GCD 0.1s clock vs cast/channel 0.01s clock) = {prof['w']:.3f}"
            f"  (panel fit rms {prof.get('w_rms_pct', float('nan')):.2f}% over {len(prof.get('alac_panel', []))} alacrity points)\n"
            "  Press 'Compute manifold' to evaluate the grid."
        )
        self._compute_manifold()

    def _compute_manifold(self):
        spec = self._current_spec()
        if not spec:
            return
        if self.man_mode_var.get().startswith("Sim"):
            self._compute_sim_manifold()
            return
        rot = self._effective_rotation(spec, self._rotation_rel())
        sig = self._profile_signature(spec, rot)
        if self.profile is None or self.profile_key != sig:
            self._build_manifold_profile()
            return
        try:
            n = max(2, int(self._parse_float(self.mn_var.get(), 21)))
            x_min, x_max = sorted([self._parse_float(self.mx_min.get(), 0), self._parse_float(self.mx_max.get(), 8000)])
            y_min, y_max = sorted([self._parse_float(self.my_min.get(), 0), self._parse_float(self.my_max.get(), 8000)])
            pool_key = None
            pool_total = None
            pool_fixed = None
            if self.pool_on.get():
                pool_stat = self.pool_stat_var.get()
                candidates = [s for s in (self.mx_var.get(), self.my_var.get(), pool_stat)]
                if len(set(candidates)) == 3:
                    pool_key = pool_stat
                    pool_total = self._parse_float(self.pool_total_var.get(), 0) or sum(float(self.build.get(k, 0) or 0) for k in candidates)
                    if self.pool_pin_on.get():
                        pool_fixed = max(0.0, self._parse_float(self.pool_pin_var.get(), 0.0))
            res = manifold.grid_2d(self.profile, builds.engine_stats(self.build), self.mx_var.get(), self.my_var.get(),
                                   x_min, x_max, y_min, y_max, n=n, pool_key=pool_key, pool_total=pool_total,
                                   fixed_value=pool_fixed)
            self.manifold_result = res
            self.man_pick = None
            self._man_info_base = ""
            self._draw_manifold(res)
            best = res["best"]
            if best:
                b = self.build
                stats_txt = ", ".join(f"{k}={int(round(best['stats'].get(k, 0)))}" for k in manifold.ENGINE_STATS)
                extra = ""
                if pool_key:
                    if pool_fixed is not None:
                        extra = (f" | {pool_key} pinned = {pool_fixed:,.0f}"
                                 f" (X+Y <= {max(0.0, float(pool_total) - pool_fixed):,.0f})")
                    else:
                        extra = f" | {pool_key} (pool remainder) = {int(round(best['stats'].get(pool_key, 0)))}"
                base_info = (
                    f"PROFILE  DPS ref {self.profile['dps_ref']:,.1f}  A={self.profile['A']:.4f}  B={self.profile['B']:,.0f}  w={self.profile['w']:.3f}"
                    f" | targets: {self.profile.get('targets', self._target_count())} | debuffs: {self._debuff_mode_text()}\n"
                    f"GRID  {self.mx_var.get()} [{x_min:,.0f}..{x_max:,.0f}] x {self.my_var.get()} [{y_min:,.0f}..{y_max:,.0f}]  N={n}"
                    + ((f"  pool {pool_key}={pool_total:,.0f}"
                        + (f" pinned {pool_fixed:,.0f}" if pool_fixed is not None else "")) if pool_key else "") + "\n"
                    f"BEST  {best['x']:,.0f} / {best['y']:,.0f}  ->  {best['dps']:,.1f} DPS\n"
                    f"      {stats_txt}{extra}\n"
                    "GCD quanta (alacrity): " + ", ".join(
                        f"{q['gcd']:.1f}s @ {q['rating']:,.0f} ({q['alacrity_pct']*100:.2f}%)"
                        for q in manifold.alacrity_quanta() if q["reachable"])
                    + " | 1.1s/1.0s need >30% (capped)\n"
                    "Model: DPS = G/G_ref * (A*X + B); G = (1+crit*cm)*hit(acc)/T(alac); pure formulas per cell.\n"
                    "T(alac) = w*GCD(ceil 0.1 s) + (1-w)*cast clock(round 0.01 s); w~1 instant-heavy, w~0 cast/channel-heavy."
                )
                self._man_info_base = base_info
                self._set_man_info(base_info)
            else:
                self._man_info_base = ("No valid grid cells for the current pool constraint"
                                       + (f" (pool {pool_key}={pool_total:,.0f}, pinned {pool_fixed:,.0f})"
                                          if pool_key and pool_fixed is not None else "")
                                       + " - widen the X/Y ranges or lower the pin.")
                self._set_man_info(self._man_info_base)
            self.status_var.set("Manifold computed (closed form)")
        except Exception:
            messagebox.showerror("Manifold", traceback.format_exc())

    def _compute_sim_manifold(self):
        spec = self._current_spec()
        if not spec:
            return
        try:
            n = max(2, int(self._parse_float(self.mn_var.get(), 21)))
            seeds = max(1, int(self._parse_float(self.man_sim_seeds_var.get(), 3)))
            x_min, x_max = sorted([self._parse_float(self.mx_min.get(), 0), self._parse_float(self.mx_max.get(), 8000)])
            y_min, y_max = sorted([self._parse_float(self.my_min.get(), 0), self._parse_float(self.my_max.get(), 8000)])
            pool_key = None
            pool_total = None
            pool_fixed = None
            if self.pool_on.get():
                pool_stat = self.pool_stat_var.get()
                candidates = [self.mx_var.get(), self.my_var.get(), pool_stat]
                if len(set(candidates)) == 3:
                    pool_key = pool_stat
                    pool_total = self._parse_float(self.pool_total_var.get(), 0) or sum(float(self.build.get(k, 0) or 0) for k in candidates)
                    if self.pool_pin_on.get():
                        pool_fixed = max(0.0, self._parse_float(self.pool_pin_var.get(), 0.0))
        except Exception:
            messagebox.showerror("Simulation manifold", traceback.format_exc())
            return
        preset = self._active_dps_preset(spec)
        rot = self._effective_rotation(spec, self._rotation_rel())
        stats = builds.engine_stats(self.build)
        duration = int(self._parse_float(self.duration_var.get(), 300))
        targets = self._target_count()
        xstat = self.mx_var.get()
        ystat = self.my_var.get()
        meta = {"n": n, "seeds": seeds, "duration": duration, "targets": targets,
                "x_min": x_min, "x_max": x_max,
                "y_min": y_min, "y_max": y_max, "pool_key": pool_key, "pool_total": pool_total,
                "pool_fixed": pool_fixed, "spec_key": spec["key"], "rot_name": Path(rot).name,
                "choices_text": self._choices_text(spec),
                "tactical": self.loadout_vars["tactical"].get(),
                "debuffs_text": self._debuff_mode_text()}

        def job():
            self.queue.put(("progress", None, f"Simulation manifold: {n}x{n} cells x {seeds} sims..."))
            return sim_manifold.grid_2d_sim(
                preset, stats, rot, xstat, ystat, x_min, x_max, y_min, y_max, n=n, seeds=seeds,
                duration=duration, seed0=42, pool_key=pool_key, pool_total=pool_total, fixed_value=pool_fixed,
                targets=targets,
                progress_cb=lambda done, total: self.queue.put(
                    ("progress", None, f"Simulation manifold: {done}/{total} fights ({100.0 * done / max(1, total):.0f}%)")))

        self._start_job("Simulation manifold", job, lambda res: self._on_sim_manifold_done(res, meta))

    def _on_sim_manifold_done(self, res, meta):
        self.manifold_result = res
        self.man_pick = None
        best = res.get("best")
        if best:
            stats_txt = ", ".join(f"{k}={int(round(best['stats'].get(k, 0)))}" for k in manifold.ENGINE_STATS)
            base_info = (
                f"SIMULATION GRID  {meta['spec_key']}  rot={meta['rot_name']} | targets: {meta.get('targets', res.get('targets', 1))} | debuffs: {meta.get('debuffs_text', '?')}\n"
                f"  choices {{{meta['choices_text']}}} | tactical {meta['tactical']}\n"
                f"  {res['duration']} s fights, {res['seeds']} sims/cell, endless dummy, one shared pool; "
                f"{res['cells']} cells, {res['runs']} runs in {res['elapsed_s']} s; "
                f"stalls {res['stalls']}, failed {res['failed']}\n"
                f"GRID  {res['stat_x']} [{meta['x_min']:,.0f}..{meta['x_max']:,.0f}] x "
                f"{res['stat_y']} [{meta['y_min']:,.0f}..{meta['y_max']:,.0f}]  N={meta['n']}\n"
                f"BEST  {best['x']:,.0f} / {best['y']:,.0f}  ->  {best['dps']:,.1f} DPS  ({stats_txt})\n"
                f"  Cell values = mean of {res['seeds']} sims; single-run DPS sd ~2-3% -> cell SE ~1.4-1.7% at 3 sims. "
                "Use more sims/cell (or closed form) for smoother sweeps."
            )
            self.status_var.set(f"Simulation manifold: best {best['dps']:,.0f} DPS")
        else:
            base_info = ("No valid simulation grid cells (check pool constraint / ranges / rotation stalls; "
                         f"stalls {res['stalls']}, failed {res['failed']} {res.get('errors')})")
            self.status_var.set("Simulation manifold: no valid cells")
        self._man_info_base = base_info
        self._set_man_info(base_info)
        self._draw_manifold(res)

    def _set_man_info(self, text):
        self._set_text(self.man_info, text)

    def _draw_manifold(self, res):
        fig = self.figures["man"]
        fig.clear()
        ax = fig.add_subplot(111)
        self._man_ax = ax
        xs = np.array(res["xs"]); ys = np.array(res["ys"])
        z = np.array([[np.nan if v is None else v for v in row] for row in res["z"]], dtype=float)
        if np.all(np.isnan(z)):
            ax.text(0.5, 0.5, "No valid cells", ha="center", va="center")
            self.man_canvas.draw_idle()
            return
        im = ax.imshow(z, origin="lower", aspect="auto", extent=[xs[0], xs[-1], ys[0], ys[-1]], cmap="viridis")
        fig.colorbar(im, ax=ax, label="DPS")
        if not np.all(np.isnan(z)):
            zmin, zmax = np.nanmin(z), np.nanmax(z)
            levels = np.linspace(zmin, zmax, 12)
            try:
                ax.contour(xs, ys, z, levels=levels, colors="white", linewidths=0.6, alpha=0.8)
            except Exception:
                pass
        best = res["best"]
        if best:
            ax.plot([best["x"]], [best["y"]], marker="*", markersize=14, color="#ff3b30", markeredgecolor="black")
            ax.annotate(f"best {best['dps']:,.0f}", (best["x"], best["y"]), textcoords="offset points", xytext=(6, 6),
                        color="white", fontsize=8)
        pick = self.man_pick
        if pick:
            ax.plot([pick["x"]], [pick["y"]], marker="o", markersize=16, markerfacecolor="none",
                    markeredgecolor="white", markeredgewidth=1.8)
            ax.annotate(f"picked {pick['dps']:,.0f}", (pick["x"], pick["y"]), textcoords="offset points", xytext=(8, -12),
                        color="white", fontsize=8,
                        bbox=dict(facecolor="black", alpha=0.4, edgecolor="none", pad=1.2))
        # alacrity GCD quanta (1.4 / 1.3 / 1.2 s): dashed lines where the quantised GCD drops
        qx = res["stat_x"] == "Alacrity Rating"
        qy = res["stat_y"] == "Alacrity Rating"
        if qx or qy:
            for q in manifold.alacrity_quanta():
                if not q["reachable"] or q["rating"] is None:
                    continue
                if qx and xs[0] <= q["rating"] <= xs[-1]:
                    ax.axvline(q["rating"], color="#00e5ff", ls="--", lw=1.1, alpha=0.95)
                    ax.text(q["rating"], ys[-1], f" GCD {q['gcd']:.1f}s (from {q['rating']:,.0f}) ",
                            color="#00e5ff", fontsize=7, ha="center", va="top",
                            bbox=dict(facecolor="black", alpha=0.45, edgecolor="none", pad=1.2))
                if qy and ys[0] <= q["rating"] <= ys[-1]:
                    ax.axhline(q["rating"], color="#00e5ff", ls="--", lw=1.1, alpha=0.95)
                    ax.text(xs[-1], q["rating"], f" GCD {q['gcd']:.1f}s (from {q['rating']:,.0f}) ",
                            color="#00e5ff", fontsize=7, ha="right", va="bottom",
                            bbox=dict(facecolor="black", alpha=0.45, edgecolor="none", pad=1.2))
        ax.set_xlabel(res["stat_x"]); ax.set_ylabel(res["stat_y"])
        title = "Closed-form DPS manifold"
        if res.get("kind") == "dps_sim":
            title = f"Simulation DPS manifold ({res.get('seeds', '?')} sims/cell, {res.get('duration', '?')} s)"
        if res.get("pool_key"):
            title += f" (pool {res['pool_key']}"
            if res.get("pool_fixed") is not None:
                title += f" pinned {float(res['pool_fixed']):,.0f}"
            title += ")"
        if qx or qy:
            title += " - cyan dashed = GCD quanta"
        title += " - click to pick"
        ax.set_title(title, fontsize=10)
        fig.tight_layout()
        self.man_canvas.draw_idle()

    def _on_man_click(self, event):
        res = self.manifold_result
        if not res or getattr(event, "inaxes", None) is None or event.xdata is None or event.ydata is None:
            return
        if self._man_ax is not None and event.inaxes is not self._man_ax:
            return
        xs, ys, z = res["xs"], res["ys"], res["z"]
        if not xs or not ys:
            return
        xr = float(xs[-1] - xs[0]) or 1.0
        yr = float(ys[-1] - ys[0]) or 1.0
        best = None
        for j, y in enumerate(ys):
            row = z[j] if j < len(z) else []
            for i, x in enumerate(xs):
                if i >= len(row) or row[i] is None:
                    continue
                d = ((float(x) - event.xdata) / xr) ** 2 + ((float(y) - event.ydata) / yr) ** 2
                if best is None or d < best[0]:
                    best = (d, i, j)
        if best is None:
            return
        _, i, j = best
        x, y = float(xs[i]), float(ys[j])
        base = builds.engine_stats(self.build)
        stats = {k: float(base.get(k, 0) or 0) for k in manifold.ENGINE_STATS}
        stats[res["stat_x"]] = float(round(x))
        stats[res["stat_y"]] = float(round(y))
        if res.get("pool_key") and res.get("pool_total") is not None:
            if res.get("pool_fixed") is not None:
                stats[res["pool_key"]] = float(res["pool_fixed"])
            else:
                rem = float(res["pool_total"]) - round(x) - round(y)
                stats[res["pool_key"]] = max(0.0, float(rem))
        pick = {
            "x": x, "y": y, "dps": float(z[j][i]),
            "stat_x": res["stat_x"], "stat_y": res["stat_y"], "pool_key": res.get("pool_key"),
            "stats": stats,
        }
        self._pick_manifold_point(pick)

    def _pick_manifold_point(self, pick):
        res = self.manifold_result
        if not res or not pick:
            return
        b = dict(self.build)
        for k in manifold.ENGINE_STATS:
            b[k] = max(0, int(round(pick["stats"].get(k, 0))))
        base_info = self._man_info_base
        pool_total_txt = self.pool_total_var.get()
        self._apply_build(b)
        # _apply_build -> _on_build_edit invalidates the grid + info and _fill_pool re-reads the
        # pool from the picked build; restore the grid state and the user's pool total so the pick
        # does not shrink the budget (pinned picks can leave slack inside the pool).
        self.manifold_result = res
        self.man_pick = pick
        self._man_info_base = base_info
        self.pool_total_var.set(pool_total_txt)
        self._draw_manifold(res)
        keys = [pick["stat_x"], pick["stat_y"]] + ([pick["pool_key"]] if pick.get("pool_key") else [])
        picked_txt = " / ".join(
            gear_pool.rating_text(k, int(round(pick["stats"].get(k, 0))), digits=1, short=True) for k in keys)
        slack_txt = ""
        if pick.get("pool_key") and res.get("pool_total") is not None:
            slack = float(res["pool_total"]) - sum(float(pick["stats"].get(k, 0) or 0) for k in keys)
            if slack > 0.5:
                slack_txt = f"  (unspent pool {slack:,.0f})"
        base_txt = base_info.rstrip("\n")
        lines = [base_txt] if base_txt else []
        lines.append(f"PICKED  {picked_txt}{slack_txt}  ->  predicted {pick['dps']:,.1f} DPS")
        lines.append("        applied to the Build tab; press 'Compute manifold' to re-fit the profile at this build.")
        self._set_man_info("\n".join(lines))
        compact = " / ".join(
            f"{gear_pool.SHORT_NAMES.get(k, k)} {int(round(pick['stats'].get(k, 0))):,}" for k in keys)
        self.status_var.set(f"Picked {compact}{slack_txt} -> {pick['dps']:,.0f} DPS (applied to Build tab)")

    # ---- Tank tab handlers
    def _gear_duty(self):
        return {"augment_dps": int(self._parse_float(self.gear_duty_vars["augment_dps"].get(), 0))}

    def _compute_gear_points(self):
        try:
            duty = self._gear_duty()
            prof = self._tank_profile()
            dps_stat = self.gear_dps_stat_var.get()
            score_mode = "ttl" if self.gear_score_var.get().startswith("TTL") else "dtps"
            build = dict(self.build)
            pool = self.gear_pool

            def job():
                return gear_pool.evaluate_points(build, prof, pool, duty, dps_stat, score_mode=score_mode)

            self._start_job("Gear point enumeration", job, self._on_gear_points_done)
        except Exception:
            self.status_var.set("Gear points error: " + traceback.format_exc().splitlines()[-1])

    def _on_gear_points_done(self, res):
        self.gear_points_result = res
        pts = res.get("points") or []
        if pts:
            # per-point pool: points with Endurance augments have a smaller Defence+Shield+Absorb
            # sum (the first enumerated point is an all-Endurance augment config, so using
            # pts[0]["pool"] as a shared denominator mis-scaled the whole scatter and the pick ring)
            for p in pts:
                pool_p = float(p.get("pool") or 0) or float(p["defense"] + p["shield"] + p["absorb"]) or 1.0
                p["tx"], p["ty"] = tern_xy(p["defense"] / pool_p, p["shield"] / pool_p, p["absorb"] / pool_p)
        res["base_endurance"] = max(0, int(self.build.get("Endurance", 0) or 0) - int(self._gear_applied_endurance))
        best = res["best"]
        kbest = int(((best or {}).get("augments") or {}).get("Endurance", 0))
        self.gear_end_var.set(kbest)
        self.gear_end_label_var.set(f"{kbest} / 14")
        if res.get("score_mode") == "ttl":
            metric = f"{best['ttl']:,.1f}s TTL"
        else:
            metric = f"{best['dtps']:,.0f} DTPS"
        best_parts = [gear_pool.rating_text(k, v, digits=1, short=True) for k, v in (
            ("Defense Rating", best["defense"]), ("Shield Rating", best["shield"]), ("Absorb Rating", best["absorb"]))]
        self.gear_note_var.set(
            f"{len(pts):,} points | best {metric} @ " + " / ".join(best_parts)
            + f" / End +{best.get('endurance', 0):,} | click the triangle to pick")
        self._compute_tank()

    def _on_tank_click(self, event):
        res = self.gear_points_result
        if not res or getattr(event, "inaxes", None) is None or event.xdata is None or event.ydata is None:
            return
        pts = getattr(self, "_tank_display", None) or res["points"]
        i = gear_pool.nearest_point(pts, event.xdata, event.ydata, x_key="tx", y_key="ty")
        if i is None:
            return
        self._pick_gear_point(pts[i])

    def _pick_gear_point(self, pt):
        b = dict(self.build)
        old = self._gear_applied_dps
        new = pt.get("dps_add", {})
        for stat in ("Power", "Critical Rating", "Alacrity Rating"):
            b[stat] = max(0, int(round(b.get(stat, 0) - old.get(stat, 0) + new.get(stat, 0))))
        b["Defense Rating"] = int(pt["defense"])
        b["Shield Rating"] = int(pt["shield"])
        b["Absorb Rating"] = int(pt["absorb"])
        base_end = self.gear_points_result.get("base_endurance")
        if base_end is None:
            base_end = max(0, int(b.get("Endurance", 0) or 0) - int(self._gear_applied_endurance))
        pt_end = int(pt.get("endurance", 0))
        b["Endurance"] = int(round(float(base_end) + pt_end))
        self._gear_applied_endurance = pt_end
        self._gear_applied_dps = {k: int(new.get(k, 0)) for k in ("Power", "Critical Rating", "Alacrity Rating")}
        self.tank_pick = pt
        self._apply_build(b, keep_tank_points=True)
        self._compute_tank()
        pick_txt = " ".join(gear_pool.rating_text(k, v, digits=1, short=True) for k, v in (
            ("Defense Rating", pt["defense"]), ("Shield Rating", pt["shield"]), ("Absorb Rating", pt["absorb"])))
        self.status_var.set(f"Picked {pick_txt} -> {pt['dtps']:,.0f} DTPS")

    def _run_dps_picked(self):
        if not self.tank_pick:
            self.status_var.set("Pick a gear point first (click the scatter).")
            return
        self.tank_dps_note_var.set("DPS sim running with picked build...")
        self._run_dps(False)

    def _apply_tank_preset(self):
        preset = tank.TANK_PRESETS.get(self.tank_preset_var.get())
        if not preset:
            return
        for key, val in preset.items():
            if key in self.tank_vars:
                self.tank_vars[key].set(str(val))
        self._invalidate_tank_points("Tank preset changed - recompute attainable points")
        self._compute_tank()

    def _apply_tank_build(self):
        """Applies the 8.0 spec build state (column 1 per tier unless choices given) to the profile."""
        key = spec_builds.spec_key_for_preset(self.tank_preset_var.get())
        if not key:
            self.status_var.set("Pick an 8.0 class preset first (Custom has no spec build).")
            return
        try:
            choices = spec_builds.parse_choices_text(self.tank_build_choices_var.get())
            overrides = spec_builds.tank_profile_from_build(key, choices)
        except Exception:
            self.status_var.set("8.0 build error: " + traceback.format_exc().splitlines()[-1])
            return
        for k, v in overrides.items():
            if k in self.tank_vars:
                self.tank_vars[k].set(str(round(float(v), 6)))
        self._invalidate_tank_points("Tank build state changed - recompute attainable points")
        self._compute_tank()
        self.status_var.set(f"Applied 8.0 {key} build state ({len(overrides)} profile fields)")

    def _toggle_tank_guild_sets(self):
        on = bool(self.tank_guild_sets_var.get())
        self.tank_vars["guild_zeal"].set("0.05" if on else "0.0")
        self.tank_vars["guild_fortune"].set("0.05" if on else "0.0")
        self._invalidate_tank_points("Guild sets changed - recompute attainable points")
        self._compute_tank()

    def _on_tank_profile_edit(self):
        """Manual tank-profile entry edit: stale attainable points must be recomputed."""
        self._invalidate_tank_points("Tank profile changed - recompute attainable points")
        self._compute_tank()

    def _on_melee_edit(self):
        """Keeps the weight entries in sync with the melee-fraction model and recomputes."""
        try:
            if int(self._parse_float(self.tank_vars["melee_model"].get(), 0)) != 0:
                m = max(0.0, min(1.0, self._parse_float(self.tank_vars["melee_fraction"].get(), 0.75)))
                fb = max(0.0, min(1.0, self._parse_float(self.tank_vars["bland_fraction"].get(), 0.75)))
                ftk = max(0.0, min(1.0, self._parse_float(self.tank_vars["ft_ke_share"].get(), 1.0)))
                self.tank_vars["kw_named"].set(f"{m * (1.0 - fb):.4f}")
                self.tank_vars["kw_bland"].set(f"{m * fb:.4f}")
                self.tank_vars["kf"].set(f"{(1.0 - m) * ftk:.4f}")
                self.tank_vars["ef"].set(f"{(1.0 - m) * (1.0 - ftk):.4f}")
                self.tank_vars["ew"].set("0.0")
        except Exception:
            pass
        self._invalidate_tank_points("Melee profile changed - recompute attainable points")
        self._compute_tank()

    def _run_melee_sweep(self):
        try:
            prof = self._tank_profile()
            self.tank_sweep_result = tank.melee_sweep(self.build, prof, coarse=11)
            self._compute_tank()
            self.status_var.set(f"Melee sweep done (pool {self.tank_sweep_result['pool']:,.0f})")
        except Exception:
            self.tank_sweep_result = None
            self.status_var.set("Melee sweep error: " + traceback.format_exc().splitlines()[-1])

    def _tank_profile(self):
        prof = {}
        for key, _, default in tank.PROFILE_FIELDS:
            prof[key] = self._parse_float(self.tank_vars[key].get(), default)
        return prof

    def _compute_tank(self):
        try:
            prof = self._tank_profile()
            res = tank.dtps(self.build, prof)
            eff = res["effective"]
            comp = res["components"]
            w = eff["weights"]
            lines = ["DTPS MODEL (squish, level 85)", "=" * 44,
                     f"Boss DPS (pre)        {prof['boss_dps']:>10,.0f}",
                     f"Squish (taken frac)   {res['squish']*100:>9.2f}%",
                     f"DTPS                  {res['dtps']:>10,.0f}",
                     f"Sigma (per-hit sd)    {res['sigma']*100:>9.2f}%  ({res['sigma_dtps']:,.0f} DTPS)",
                     f"Health                {res['health']:>10,.0f}",
                     f"Effective HP          {res['ehp']:>10,.0f}",
                     f"Time to live          {res['ttl']:>10,.1f}s",
                     "-" * 44,
                     f"Weights kw_named {w['kw_named']:.2f} kw_bland {w['kw_bland']:.2f} kf {w['kf']:.2f} ef {w['ef']:.2f} ew {w['ew']:.2f}",
                     f"Defense {eff['defense']*100:6.2f}%  Shield {eff['shield']*100:6.2f}%  Absorb {eff['absorb']*100:6.2f}%  Resist {eff['resist']*100:5.2f}%",
                     ]
            lines.extend(tank.stat_build_up_text(eff, self.tank_preset_var.get()).splitlines())
            lines += [
                     f"Armor rating eff {eff['armor_rating_eff']:,.0f} -> armor DR {eff['armor_dr']*100:.2f}%",
                     f"DR overall {eff['dr_overall']*100:.2f}%  K/E {(1-comp['m_kw'])*100:.2f}%  M/R {eff['dr_w']*100:.2f}%  F/T {eff['dr_f']*100:.2f}%  I/E {eff['dr_e']*100:.2f}%",
                     ]
            try:
                lines.append(f"Defense floor (8.0 tank pieces): {tank.defense_floor():,.0f} rating")
            except Exception:
                pass
            dw = res.get("dark_ward")
            if dw:
                lines.append(f"Dark Ward dyn: p {dw['p_glance']:.3f}/hit  swing {dw['swing']:.2f}s x {dw['hits']:.0f} hits "
                             f"({dw['hits_per_s']:.2f} hits/s)  ward {dw['n_eff']} eff. charges / {dw['d_eff']:.2f}s  T {dw['duration']:.1f}s")
                lines.append(f"  avg stacks {dw['avg_stacks']:.2f} -> +{dw['avg_absorb']*100:.2f}% absorb  uptime {dw['uptime']*100:.0f}%  "
                             f"(exact swing-binomial ward cycle)")
            lines.append("-" * 44)
            lines.append("Category squish (weight x value, share of taken damage):")
            names = {"MR_KE_named": comp["s_kw_named"], "MR_KE_bland": comp["s_kw_bland"], "MR_IE": comp["s_ew"],
                     "FT_KE": comp["s_kf"], "FT_IE": comp["s_ef"]}
            for k, s in res["schools"].items():
                cat = {"MR_KE_named": w["kw_named"], "MR_KE_bland": w["kw_bland"], "MR_IE": w["ew"], "FT_KE": w["kf"], "FT_IE": w["ef"]}[k]
                lines.append(f"  {k:<12} w {cat:.2f}  squish {names[k]:.4f}  {s['dtps']:>8,.0f} DTPS  ({s['weight']*100:4.1f}%)")
            if self.tank_sweep_result:
                sw = self.tank_sweep_result
                lines += ["", "=" * 44,
                          f"MELEE FRACTION SWEEP (pool {sw['pool']:,.0f}, Defense floor {sw.get('defense_floor', 0):,.0f}, bland {sw['bland_fraction']:.2f}, F/T K/E {sw['ft_ke_share']:.2f}, boss {sw['boss_dps']:,.0f} DPS)",
                          f"{'m':>4} {'Defense':>8} {'Shield':>8} {'Absorb':>8} {'Squish':>7} {'DTPS':>8} {'Sigma':>7}"]
                for r in sw["rows"]:
                    lines.append(f"{r['m']:>4.1f} {r['defense_rating']:>8,} {r['shield_rating']:>8,} {r['absorb_rating']:>8,}"
                                 f" {r['squish']*100:>6.2f}% {r['dtps']:>8,.0f} {r['sigma']*100:>6.2f}%")
            self._set_text(self.tank_text, "\n".join(lines))
            if self.tank_pick:
                plines = gear_pool.breakdown_lines(self.gear_pool, self.tank_pick, self.gear_dps_stat_var.get())
                plines.append(f"Model at picked point: squish {res['squish']*100:.2f}%  DTPS {res['dtps']:,.0f}  sigma {res['sigma']*100:.2f}%  EHP {res['ehp']:,.0f}")
                self._set_text(self.tank_pick_text, "\n".join(plines))

            n = max(2, int(self._parse_float(self.tank_n_var.get(), 21)))
            tm = tank.tank_manifold(self.build, prof, n=n)
            self.tank_result = tm
            self._draw_tank(tm)
            self.status_var.set(f"DTPS {res['dtps']:,.0f}  sigma {res['sigma']*100:.2f}%")
        except Exception:
            self.status_var.set("Tank compute error: " + traceback.format_exc().splitlines()[-1])

    def _gear_end_filter(self):
        try:
            return max(0, min(14, int(round(float(self.gear_end_var.get())))))
        except Exception:
            return 0

    def _on_tank_view_change(self, *_args):
        k = self._gear_end_filter()
        self.gear_end_label_var.set(f"{k} / 14")
        if self.gear_points_result is not None or self.tank_result is not None:
            self._draw_tank(self.tank_result)

    def _draw_tank(self, res):
        if res is None and not (self.gear_points_result and self.gear_points_result.get("points")):
            return
        fig = self.figures["tank"]
        fig.clear()
        ax = fig.add_subplot(111)
        labels = ("Defense", "Shield", "Absorb")
        gp_res = self.gear_points_result
        if gp_res and gp_res.get("points"):
            all_pts = gp_res["points"]
            k_end = self._gear_end_filter()
            pts = [p for p in all_pts if int((p.get("augments") or {}).get("Endurance", 0)) == k_end]
            if not pts:
                pts = all_pts
            self._tank_display = pts
            xs = np.array([p["tx"] for p in pts], dtype=float)
            ys = np.array([p["ty"] for p in pts], dtype=float)
            ttl_mode = gp_res.get("score_mode") == "ttl"
            cs = np.array([p["ttl"] if ttl_mode else p["dtps"] for p in pts], dtype=float)
            if ttl_mode:
                sc = ax.scatter(xs, ys, c=cs, cmap="magma", s=14, linewidths=0)
                fig.colorbar(sc, ax=ax, label="TTL seconds (brighter = longer)", shrink=0.8, pad=0.02)
                best = max(pts, key=lambda p: p["ttl"])
                ann = f"best {best['ttl']:,.1f}s"
            else:
                sc = ax.scatter(xs, ys, c=cs, cmap="magma_r", s=14, linewidths=0)
                fig.colorbar(sc, ax=ax, label="DTPS (brighter = better)", shrink=0.8, pad=0.02)
                best = min(pts, key=lambda p: p["dtps"])
                ann = f"best {best['dtps']:,.0f}"
            ax.plot([best["tx"]], [best["ty"]], marker="*", markersize=14, color="#00e5ff",
                    markeredgecolor="black")
            ax.annotate(ann, (best["tx"], best["ty"]),
                        textcoords="offset points", xytext=(6, 6), fontsize=8)
            cx, cy = _ternary_point([float(self.build.get(k, 0) or 0) for k in
                                     ("Defense Rating", "Shield Rating", "Absorb Rating")])
            ax.plot([cx], [cy], marker="s", markersize=8, color="#00ff66", markeredgecolor="black")
            if self.tank_pick and "tx" in self.tank_pick:
                ax.plot([self.tank_pick["tx"]], [self.tank_pick["ty"]], marker="o", markersize=15,
                        markerfacecolor="none", markeredgecolor="white", markeredgewidth=2)
            zoom = _zoom_bounds(xs, ys) if self.gear_zoom_var.get() else None
            _ternary_frame(ax, labels, zoom=zoom)
            metric = "TTL s" if ttl_mode else "DTPS"
            ztxt = " (zoomed)" if zoom is not None else ""
            ax.set_title(f"Tank points: End augs {k_end}/14 ({len(pts):,} pts){ztxt} - color = {metric}", fontsize=9)
            fig.tight_layout()
            self.tank_canvas.draw_idle()
            return
        self._tank_display = None
        # manifold grid -> ternary simplex via triangulation
        xs = np.array(res["xs"], dtype=float)
        ys = np.array(res["ys"], dtype=float)
        zgrid = res["z"]
        pool = float(res.get("pool_total") or 0) or float(xs[-1] + ys[-1])
        if pool <= 0:
            return
        n = len(xs)
        px, py, pv, idx = [], [], [], {}
        for jy in range(len(ys)):
            for ix in range(n):
                v = zgrid[jy][ix]
                x, y = xs[ix], ys[jy]
                if v is None or x + y > pool + 1e-6:
                    continue
                fD, fS = x / pool, y / pool
                fA = max(0.0, 1.0 - fD - fS)
                tx, ty = tern_xy(fD, fS, fA)
                idx[(ix, jy)] = len(px)
                px.append(tx); py.append(ty); pv.append(float(v))
        tris = []
        for jy in range(len(ys) - 1):
            for ix in range(n - 1):
                ids = [idx.get((ix, jy)), idx.get((ix + 1, jy)), idx.get((ix, jy + 1)), idx.get((ix + 1, jy + 1))]
                if all(k is not None for k in ids):
                    a, b, c, d = ids
                    tris.append((a, b, c)); tris.append((b, d, c))
        if not tris:
            return
        tri = mtri.Triangulation(np.array(px), np.array(py), np.array(tris))
        tp = ax.tripcolor(tri, np.array(pv, dtype=float), shading="gouraud", cmap="magma_r")
        fig.colorbar(tp, ax=ax, label="DTPS (brighter = better)", shrink=0.8, pad=0.02)
        best = res.get("best")
        if best:
            fD, fS = best["x"] / pool, best["y"] / pool
            btx, bty = tern_xy(fD, fS, max(0.0, 1.0 - fD - fS))
            ax.plot([btx], [bty], marker="*", markersize=14, color="#00e5ff", markeredgecolor="black")
            ax.annotate(f"min {best['dtps']:,.0f}", (btx, bty), textcoords="offset points", xytext=(6, 6), fontsize=8)
            ax.set_title(f"DTPS on the Defense / Shield / Absorb triangle (pool {pool:,.0f}, Defense floor {res.get('defense_floor', 0):,.0f}, best {best['dtps']:,.0f})", fontsize=9)
        cx, cy = _ternary_point([float(self.build.get(k, 0) or 0) for k in
                                 ("Defense Rating", "Shield Rating", "Absorb Rating")])
        ax.plot([cx], [cy], marker="s", markersize=8, color="#00ff66", markeredgecolor="black")
        zoom = _zoom_bounds(px, py) if self.gear_zoom_var.get() else None
        _ternary_frame(ax, labels, zoom=zoom)
        fig.tight_layout()
        self.tank_canvas.draw_idle()

    # ---- DPS/Heal gear picker handlers
    def _gp_role(self):
        return "heal" if self.gp_role_var.get().lower().startswith("h") else "dps"

    def _gp_active_spec(self):
        """(spec, rotation, source label) the gear picker will use for its current role."""
        if self._gp_role() == "heal":
            spec = self.spec_by_key.get(self.heal_spec_var.get())
            rot = (getattr(self, "_heal_rot_map", {}) or {}).get(self.heal_rot_var.get(), "")
            return spec, rot, "Heal tab healer"
        spec = self._current_spec()
        rot = self._rotation_rel() if hasattr(self, "rotation_map") else ""
        return spec, rot, "Build-tab discipline / DPS Sim rotation"

    def _update_gp_uses_label(self):
        if not hasattr(self, "gp_uses_var"):
            return
        try:
            spec, rot, src = self._gp_active_spec()
            if spec:
                rtxt = Path(rot).name if rot else "(no rotation)"
                txt = f"Gear picker uses: {spec['key']} | {rtxt} | {src}; gear ratings/base from Build tab"
                if self._gp_role() == "dps":
                    txt += f" | target: {self._debuff_mode_text()}"
                if self._gp_role() == "heal":
                    txt += " (select a healer on the Build tab or Heal tab to change it)"
            else:
                txt = "Gear picker uses: pick a discipline on the Build tab"
            self.gp_uses_var.set(txt)
        except Exception:
            pass

    def _on_gp_role_change(self, silent=False):
        role = self._gp_role()
        stats = list(gear_pool.TERTIARY_ROLES[role]["stats"])
        self.gp_x_combo.configure(values=stats)
        self.gp_y_combo.configure(values=stats)
        if self.gp_x_var.get() not in stats:
            self.gp_x_var.set(stats[0])
        if self.gp_y_var.get() not in stats or self.gp_y_var.get() == self.gp_x_var.get():
            self.gp_y_var.set(stats[1])
        self.gp_result = None
        self.gp_pick = None
        self._gp_applied_power = 0
        if not silent:
            self.gp_note_var.set("Role changed - press 'Compute attainable points'")
            self._draw_gp()
        self._update_gp_uses_label()

    def _compute_gp_points(self):
        role = self._gp_role()
        x_stat, y_stat = self.gp_x_var.get(), self.gp_y_var.get()
        if x_stat == y_stat:
            self.status_var.set("Pick two different stats for X and Y.")
            return
        try:
            pool = gear_pool.tertiary_pool(self.build, role)
            base_stats = builds.engine_stats(self.build)
            if role == "heal":
                base_stats["Power"] = max(0.0, float(base_stats.get("Power", 0)) - self._gp_applied_power)
            if role == "dps":
                spec = self._current_spec()
                if not spec:
                    self.status_var.set("Pick a discipline on the Build tab first.")
                    return
                preset = self._active_dps_preset(spec)
                rot = self._rotation_rel()
                duration = int(self._parse_float(self.duration_var.get(), 300))
                sig = self._profile_signature(spec, rot)
                label = f"{spec['key']} / {Path(rot).name}"
                have = self.profile if (self.profile is not None and self.profile_key == sig) else None
            else:
                spec = self.spec_by_key.get(self.heal_spec_var.get())
                if not spec:
                    self.status_var.set("No healer spec selected on the Heal tab.")
                    return
                preset = self._active_preset(spec)
                rot = self._heal_rot_map.get(self.heal_rot_var.get(), "")
                duration = int(self._parse_float(self.heal_duration_var.get(), 120))
                pl = json.dumps({k: preset.get(k) for k in ("choices", "tactical_fqn", "legendary_fqns", "relic_fqns")},
                                sort_keys=True, default=str)
                sig = (spec["path"], rot, tuple(sorted(base_stats.items())), duration, pl)
                label = f"{spec['key']} / {Path(rot).name}"
                have = self.gp_heal_profile if (self.gp_heal_profile is not None and self.gp_heal_profile_key == sig) else None
            self._update_gp_uses_label()
            if not rot:
                self.status_var.set("No rotation selected for the chosen role (check the DPS Sim / Heal tab).")
                return

            def job():
                self.queue.put(("progress", None, f"Gear points: fitting {role.upper()} model + enumerating..."))
                prof = have
                if prof is None:
                    if role == "dps":
                        prof = manifold.build_profile(preset, base_stats, rot, duration=duration,
                                                      targets=self._target_count())
                    else:
                        prof = heal_model.build_profile(preset, base_stats, rot, duration=duration)
                enum = gear_pool.enumerate_tertiary(role, pool)
                predict = manifold.predict if role == "dps" else heal_model.predict
                points = []
                for pt in enum["points"]:
                    st = gear_pool.point_engine_stats(role, base_stats, pt)
                    try:
                        score = predict(prof, st)
                    except Exception:
                        score = None
                    pt2 = dict(pt)
                    pt2["score"] = score
                    pt2["x"] = pt["ratings"].get(x_stat, 0)
                    pt2["y"] = pt["ratings"].get(y_stat, 0)
                    points.append(pt2)
                best = max((p for p in points if p["score"] is not None), key=lambda p: p["score"], default=None)
                return {"role": role, "pool": pool, "x_stat": x_stat, "y_stat": y_stat,
                        "points": points, "best": best, "profile": prof, "profile_key": sig,
                        "base_stats": base_stats, "label": label, "duration": duration}

            self._start_job("Gear point enumeration", job, self._on_gp_points_done)
        except Exception:
            self.status_var.set("Gear picker error: " + traceback.format_exc().splitlines()[-1])

    def _on_gp_points_done(self, res):
        self.gp_result = res
        stats3 = gear_pool.TERTIARY_ROLES[res["role"]]["stats"]
        pool_f = float(res.get("pool") or 0) or 1.0
        for p in res["points"]:
            vals = [float(p["ratings"].get(s, 0) or 0) for s in stats3]
            p["tx"], p["ty"] = tern_xy(vals[0] / pool_f, vals[1] / pool_f, vals[2] / pool_f)
        if res["role"] == "dps":
            self.profile = res["profile"]
            self.profile_key = res["profile_key"]
        else:
            self.gp_heal_profile = res["profile"]
            self.gp_heal_profile_key = res["profile_key"]
        prof = res["profile"]
        best = res["best"]
        unit = "DPS" if res["role"] == "dps" else "HPS"
        bx = res["x_stat"].replace(" Rating", "")
        by = res["y_stat"].replace(" Rating", "")
        note = (f"{len(res['points']):,} points | pool {res['pool']:,} | {res['label']} ({res['duration']}s, "
                f"A={prof['A']:.3f} B={prof['B']:,.0f} w={prof['w']:.2f}) | ")
        if best:
            note += (f"best {best['score']:,.0f} {unit} at "
                     f"{gear_pool.rating_text(res['x_stat'], best['x'], digits=1, short=True)} / "
                     f"{gear_pool.rating_text(res['y_stat'], best['y'], digits=1, short=True)}"
                     f" - click the plot to pick")
        self.gp_note_var.set(note)
        self.gp_pick = None
        self._draw_gp()
        self._update_gp_text(None)
        self.status_var.set(f"Gear points: {len(res['points']):,} ({res['role'].upper()}, pool {res['pool']:,})")

    def _on_gp_click(self, event):
        res = self.gp_result
        if not res or getattr(event, "inaxes", None) is None or event.xdata is None or event.ydata is None:
            return
        pts = res["points"]
        if self.gp_plot_var.get().startswith("Ternary"):
            i = gear_pool.nearest_point(pts, event.xdata, event.ydata, x_key="tx", y_key="ty")
        else:
            i = gear_pool.nearest_point(pts, event.xdata, event.ydata, x_key="x", y_key="y")
        if i is None:
            return
        self._pick_gp_point(pts[i])

    def _pick_gp_point(self, pt):
        res = self.gp_result
        role = res["role"]
        r = pt["ratings"]
        b = dict(self.build)
        b["Critical Rating"] = int(r.get("Critical Rating", 0))
        b["Alacrity Rating"] = int(r.get("Alacrity Rating", 0))
        if role == "dps":
            b["Accuracy Rating"] = int(r.get("Accuracy Rating", 0))
        else:
            b["Accuracy Rating"] = 0
            b["Power"] = int(round(float(res["base_stats"].get("Power", 0)) + float(r.get("Power", 0))))
            self._gp_applied_power = int(r.get("Power", 0))
        self.gp_pick = pt
        self._apply_build(b, keep_gp=True)
        self._draw_gp()
        self._update_gp_text(pt)
        unit = "DPS" if role == "dps" else "HPS"
        self.status_var.set(
            f"Picked {gear_pool.rating_text(res['x_stat'], pt['x'], digits=1, short=True)} / "
            f"{gear_pool.rating_text(res['y_stat'], pt['y'], digits=1, short=True)} -> predicted {pt['score']:,.0f} {unit}")

    def _update_gp_text(self, pt):
        res = self.gp_result
        if not res:
            return
        unit = "DPS" if res["role"] == "dps" else "HPS"
        p = pt if pt is not None else self.gp_pick
        prefix = ""
        if p is None:
            p = res["best"]
            if p is None:
                return
            prefix = "No point picked yet - showing the best attainable point. Click the scatter to pick.\n\n"
        lines = gear_pool.breakdown_tertiary_lines(res["role"], res["pool"], p)
        lines.append(f"Predicted {unit}: {p['score']:,.1f}  ({res['label'].split(' / ')[-1]}, {res['duration']}s)")
        if res["role"] == "heal":
            lines.append(f"Applied: Accuracy -> 0, Power -> {int(round(float(res['base_stats'].get('Power', 0)) + float(p['ratings'].get('Power', 0)))):,}")
        if pt is not None:
            lines.append("Applied to Build tab. Press 'Run sim with picked build' for an engine sim.")
        self._set_text(self.gp_text, prefix + "\n".join(lines))

    def _draw_gp(self):
        fig = self.figures.get("gp")
        if fig is None:
            return
        fig.clear()
        ax = fig.add_subplot(111)
        res = self.gp_result
        if not res or not res["points"]:
            ax.text(0.5, 0.5, "Press 'Compute attainable points'\n(uses spec/rotation from DPS Sim tab, or Heal tab when Role = Heal)",
                    ha="center", va="center")
            ax.set_axis_off()
            fig.tight_layout()
            self.gp_canvas.draw_idle()
            return
        pts = res["points"]
        unit = "DPS" if res["role"] == "dps" else "HPS"
        if self.gp_plot_var.get().startswith("Ternary"):
            stats3 = gear_pool.TERTIARY_ROLES[res["role"]]["stats"]
            short = tuple(s.replace(" Rating", "") for s in stats3)
            xs = np.array([p["tx"] for p in pts], dtype=float)
            ys = np.array([p["ty"] for p in pts], dtype=float)
            cs = np.array([p["score"] if p["score"] is not None else np.nan for p in pts], dtype=float)
            sc = ax.scatter(xs, ys, c=cs, cmap="magma", s=8, linewidths=0)
            fig.colorbar(sc, ax=ax, label=f"{unit} (brighter = higher)", shrink=0.8, pad=0.02)
            best = res["best"]
            if best:
                ax.plot([best["tx"]], [best["ty"]], marker="*", markersize=14, color="#00e5ff", markeredgecolor="black")
                ax.annotate(f"best {best['score']:,.0f}", (best["tx"], best["ty"]), textcoords="offset points",
                            xytext=(6, 6), fontsize=8)
            if res["role"] == "heal":
                # the Power axis is the augment Power share only - build Power includes the huge base Power
                base_p = float((res.get("base_stats") or {}).get("Power", 0.0) or 0.0)
                build_vals = [float(self.build.get("Critical Rating", 0) or 0),
                              float(self.build.get("Alacrity Rating", 0) or 0),
                              max(0.0, float(self.build.get("Power", 0) or 0) - base_p)]
            else:
                build_vals = [float(self.build.get(s, 0) or 0) for s in stats3]
            bx, by = _ternary_point(build_vals)
            ax.plot([bx], [by], marker="s", markersize=8, color="#00ff66", markeredgecolor="black")
            if self.gp_pick:
                ax.plot([self.gp_pick["tx"]], [self.gp_pick["ty"]], marker="o", markersize=15,
                        markerfacecolor="none", markeredgecolor="white", markeredgewidth=2)
            _ternary_frame(ax, short)
            ax.set_title(f"Attainable {res['role'].upper()} gear points (ternary): {short[0]} / {short[1]} / {short[2]}, color = {unit} ({len(pts):,} points; click to pick)", fontsize=9)
            fig.tight_layout()
            self.gp_canvas.draw_idle()
            return
        xs = np.array([p["x"] for p in pts], dtype=float)
        ys = np.array([p["y"] for p in pts], dtype=float)
        cs = np.array([p["score"] if p["score"] is not None else np.nan for p in pts], dtype=float)
        sc = ax.scatter(xs, ys, c=cs, cmap="magma", s=8, linewidths=0)
        fig.colorbar(sc, ax=ax, label=f"{unit} (brighter = higher)")
        best = res["best"]
        if best:
            ax.plot([best["x"]], [best["y"]], marker="*", markersize=14, color="#00e5ff", markeredgecolor="black")
            ax.annotate(f"best {best['score']:,.0f}", (best["x"], best["y"]), textcoords="offset points",
                        xytext=(6, 6), fontsize=8)
        bx = float(self.build.get(res["x_stat"], 0)); by = float(self.build.get(res["y_stat"], 0))
        ax.plot([bx], [by], marker="s", markersize=8, color="#00ff66", markeredgecolor="black")
        if self.gp_pick:
            ax.plot([self.gp_pick["x"]], [self.gp_pick["y"]], marker="o", markersize=15,
                    markerfacecolor="none", markeredgecolor="white", markeredgewidth=2)
        ax.set_xlabel(res["x_stat"])
        ax.set_ylabel(res["y_stat"])
        ax.set_title(f"Attainable {res['role'].upper()} gear points: {res['x_stat']} (x) vs {res['y_stat']} (y), color = {unit} ({len(pts):,} points; click to pick)", fontsize=9)
        fig.tight_layout()
        self.gp_canvas.draw_idle()

    def _run_gp_sim(self):
        if not self.gp_pick:
            self.status_var.set("Pick a point first (click the plot).")
            return
        if self._gp_role() == "dps":
            self.gp_sim_note_var.set("DPS sim running with picked build...")
            self._run_dps(False)
        else:
            self.gp_sim_note_var.set("Heal sim running with picked build...")
            self._run_heal()

    # ---- Heal tab handlers
    def _on_heal_spec_change(self, sync_build=True):
        key = self.heal_spec_var.get()
        spec = self.spec_by_key.get(key)
        if not spec:
            return
        cls_folder = spec["path"].split("/")[-2]
        spec_folder = Path(spec["path"]).stem
        rots = [(l, r) for l, r in codex.rotation_files_for(spec["path"], cls_folder, spec_folder) if "Heal" in l]
        self._heal_rot_map = {l: r for l, r in rots}
        self.heal_rot_combo.configure(values=list(self._heal_rot_map.keys()))
        if rots:
            self.heal_rot_var.set(rots[0][0])
        if sync_build and not getattr(self, "_syncing_spec", False) and self.spec_var.get() != key:
            # Heal-tab healer choice is the active discipline -> carry it to Build / DPS tabs.
            self._syncing_spec = True
            try:
                self.spec_var.set(key)
                self._on_spec_change()
            finally:
                self._syncing_spec = False
        self._update_heal_build_note()
        if hasattr(self, "gp_uses_var"):
            self._invalidate_gear_picker("Healer/rotation changed - press 'Compute attainable points'")
            self._update_gp_uses_label()

    def _run_heal(self):
        spec = self.spec_by_key.get(self.heal_spec_var.get())
        if not spec:
            return
        preset = simcore.endless_preset(self._active_preset(spec))
        rot = self._heal_rot_map.get(self.heal_rot_var.get(), "")
        if not rot:
            messagebox.showinfo("Heal", "No heal rotation selected.")
            return
        stats = builds.engine_stats(self.build)
        iters = max(1, int(self._parse_float(self.heal_iter_var.get(), 5)))
        duration = int(self._parse_float(self.heal_duration_var.get(), 120))
        seed = int(self._parse_float(self.seed_var.get(), 42))

        def job():
            self.queue.put(("progress", None, f"Heal Monte Carlo: {iters} fights..."))
            s = simcore.run_batch(preset, stats, rot, iterations=iters, seed=seed, duration=duration)
            single = simcore.run_single(preset, stats, rot, seed=seed, duration=duration)
            return s, single, duration

        self._start_job("Heal sim", job, lambda res: self._show_heal(*res))

    def _show_heal(self, summary, single, duration):
        self.gp_sim_note_var.set(f"Heal sim with current build: {summary['hps_mean']:,.1f} HPS  ({self.heal_spec_var.get()}, {self.heal_rot_var.get()}, {summary['iterations']}x {duration}s)")
        lines = [f"HEAL SIM  {self.heal_spec_var.get()}  | rotation {self.heal_rot_var.get()} | {duration}s",
                 "=" * 78,
                 f"HPS mean       {summary['hps_mean']:,.1f}   (sd {summary['hps_stdev']:,.1f})",
                 f"HPS median     {summary['hps_median']:,.1f}   min {min(summary['dps_samples']) if not summary.get('hps_samples') else 0:,.0f}",
                 f"Average DPS    {summary['dps_mean']:,.1f}  (heal rotations may still deal damage)",
                 f"Fights         {summary['iterations']}   mean duration {summary['duration_mean']:.1f}s   deadlocks: {summary['stalls']}",
                 "=" * 78,
                 f"{'Heal':<28}{'HPS':>10}{'Share':>8}{'Heals':>7}{'Crit%':>7}"]
        for h in single.get("heals", [])[:18]:
            lines.append(f"{h['name'][:28]:<28}{h['hps']:>10,.0f}{h['share']*100:>7.1f}%{h['hits']:>7}{h['crit_pct']:>7.1f}")
        if single.get("abilities"):
            lines += ["-" * 78, f"{'Damage':<28}{'DPS':>10}{'Share':>8}{'Hits':>7}{'Crit%':>7}"]
            for a in single["abilities"][:8]:
                lines.append(f"{a['name'][:28]:<28}{a['dps']:>10,.0f}{a['share']*100:>7.1f}%{a['hits']:>7}{a['crit_pct']:>7.1f}")
        casts = sorted(single.get("casts", {}).items(), key=lambda kv: -kv[1])[:12]
        lines += ["=" * 78, "Casts: " + ", ".join(f"{k} x{v}" for k, v in casts)]
        self._set_text(self.heal_text, "\n".join(lines))
        self._draw_ability_chart(single)
        self.status_var.set(f"HPS mean {summary['hps_mean']:,.1f}")

    # ---- Parse Compare tab handlers
    def _parse_weight_mode(self):
        return "hits" if self.parse_weight_var.get().lower().startswith("hit") else "damage"

    def _parse_bland_value(self):
        s = self.parse_bland_var.get().strip()
        if not s:
            return None
        try:
            return max(0.0, min(1.0, float(s)))
        except ValueError:
            return None

    def _parse_class_compare_kwargs(self):
        return {"build_state": bool(self.parse_build_state_var.get()),
                "choices": spec_builds.parse_choices_text(self.parse_build_choices_var.get()),
                "guild_sets": bool(self.parse_guild_sets_var.get())}

    def _parse_base_build(self):
        """Candidate-stats base for the class/pool comparisons: Build tab build or the 8.0 tank build."""
        if self.parse_base_var.get() == self.PARSE_BASE_BUILD:
            return dict(self.build), "Build tab build"
        return builds.normalize_build(builds.TANK_BUILD), "8.0 tank build (380)"

    def _parse_preset_key(self):
        """Full tank preset key for the short label shown in the Parse Compare combo box."""
        val = self.parse_preset_var.get()
        if val in tank.TANK_PRESETS:
            return val
        for key, short in parse_ingest.PRESET_SHORT.items():
            if short == val:
                return key
        return parse_ingest.PRESET_CUSTOM

    def _refresh_parse_ctx(self):
        if not self.parse_result:
            return None
        self.parse_ctx = parse_compare.FightContext(
            self.parse_result, weight_mode=self._parse_weight_mode(),
            bland_share=self._parse_bland_value(), ref_build=builds.TANK_BUILD)
        return self.parse_ctx

    def _parse_text_block(self, ctx):
        p = self.parse_result
        preset = self._parse_preset_key()
        prof = ctx.profile_for(preset)
        parts = [parse_ingest.summary_text(p), "", parse_ingest.cadence_text(p), "",
                 parse_ingest.profile_text(prof, anchor=ctx.anchor,
                                           label=f"PRESET {preset}  |  swing ability: {ctx.swing_ability or '?'}")]
        try:
            _eff = tank.effective_stats(builds.TANK_BUILD, prof)
            parts += ["", f"8.0 tank build (380) + {parse_ingest.PRESET_SHORT.get(preset, preset)}:",
                      tank.stat_build_up_text(_eff, preset)]
        except Exception:
            pass
        try:
            parts.append(f"Defense floor (8.0 tank pieces): {tank.defense_floor(self.gear_pool):,.0f} rating")
        except Exception:
            pass
        self._set_text(self.parse_text, "\n".join(parts))
        return prof

    def _on_parse_loaded(self, payload):
        if isinstance(payload, tuple) and len(payload) == 2 and isinstance(payload[1], dict):
            self._parse_html, parsed = payload
        else:
            parsed = payload
        self.parse_result = parsed
        self.parse_rows = []
        try:
            _pk = parse_ingest.preset_for_parse(parsed) or parse_ingest.PRESET_CUSTOM
            self.parse_preset_var.set(parse_ingest.PRESET_SHORT.get(_pk, _pk))
            self.parse_bland_var.set(f"{parse_ingest.infer_bland_share(parsed):.2f}")
            try:
                has_tank_stats = sum(float(self.build.get(k, 0) or 0) for k in
                                     ("Defense Rating", "Shield Rating", "Absorb Rating")) > 0
            except Exception:
                has_tank_stats = False
            self.parse_base_var.set(self.PARSE_BASE_BUILD if has_tank_stats else self.PARSE_BASE_TANK)
            ctx = self._refresh_parse_ctx()
            self._parse_text_block(ctx)
            base, base_label = self._parse_base_build()
            self.parse_rows = [ctx.reference_row()] + parse_compare.class_compare_rows(base, ctx, **self._parse_class_compare_kwargs())
            self.parse_note_var.set(
                f"Loaded {parsed.get('player')} - {parsed.get('type')} on {parsed.get('boss')}: {parsed.get('dtps', 0):,.0f} DTPS. "
                f"Anchor: 8.0 tank build ({parse_ingest.PRESET_SHORT.get(ctx.preset, ctx.preset)}) squish "
                f"{ctx.anchor['squish_ref'] * 100:.2f}% -> boss pre-mitigation DPS {ctx.boss_dps:,.0f} (model). "
                f"Rows: parsed reference + {base_label} x 3 tank class presets.")
            self._show_parse_rows()
            self.parse_status_var.set(
                f"Parse loaded: {parsed.get('player')} - {parsed.get('boss')} ({parsed.get('duration_txt')}), {parsed.get('events')} log rows.")
            self.status_var.set(f"Parse loaded: {parsed.get('player')} on {parsed.get('boss')}")
        except Exception:
            self.parse_status_var.set("Parse loaded, but the comparison failed: " + traceback.format_exc().splitlines()[-1])
        try:
            self._recompute_hp_timeline()
        except Exception:
            self.hp_note_var.set("HP timeline failed: " + traceback.format_exc().splitlines()[-1])

    # ---- Parse HP timeline
    def _recompute_hp_timeline(self):
        if not getattr(self, "_parse_html", ""):
            self.hp_note_var.set("Load a parse first.")
            return
        raw = self.hp_maxhp_var.get().strip().replace(",", "")
        max_hp = None
        if raw:
            try:
                max_hp = float(raw)
            except ValueError:
                max_hp = None
        res = hp_track.build_timeline(self._parse_html, parsed=self.parse_result, max_hp=max_hp)
        self.hp_result = res
        self._set_text(self.hp_text, hp_track.summary_text(res))
        self._draw_hp_chart(res)
        src_txt = {"death": "from the death event", "user": "entered", "estimate": "estimated from the deepest drawdown"}.get(
            res["max_hp_source"], res["max_hp_source"])
        self.hp_note_var.set(
            f"HP timeline: {res['counts'].get('damage_events', 0)} damage + {res['counts'].get('heal_events', 0)} heal events; "
            f"max HP {res['max_hp']:,.0f} ({src_txt}). HP = max HP + effective heals - damage received "
            "(damage = Replay damage-received value incl. absorbed parts, offset by the Static Barrier entries credited in healing-received; "
            "heals clamp at max HP, damage floors at 0, death holds HP at 0 until Revived).")
        self.status_var.set(
            f"HP timeline: min {res['stats']['min']:,.0f} / mean {res['stats']['mean']:,.0f} / max {res['stats']['max']:,.0f} HP, "
            f"sd {res['stats']['sd']:,.0f}")

    def _use_build_health_for_hp(self):
        try:
            self.hp_maxhp_var.set(str(int(round(sheet_from_build(self.build)["health"]))))
        except Exception:
            traceback.print_exc()
        self._recompute_hp_timeline()

    def _draw_hp_chart(self, res):
        fig = self.figures.get("hp")
        if fig is None:
            return
        fig.clear()
        ax = fig.add_subplot(111)
        series = res.get("series") or []
        if not series:
            ax.text(0.5, 0.5, "No HP events", ha="center", va="center")
            self.hp_canvas.draw_idle()
            return
        xs = [p[0] for p in series]; ys = [p[1] for p in series]
        ax.plot(xs, ys, drawstyle="steps-post", color="#1f77b4", lw=1.4, label="HP")
        ax.fill_between(xs, ys, step="post", color="#1f77b4", alpha=0.12)
        ax.axhline(res["max_hp"], color="#888", ls="--", lw=0.8, label=f"max HP {res['max_hp']:,.0f}")
        ax.axhline(res["stats"]["mean"], color="#2ca02c", ls=":", lw=1.0, label=f"mean {res['stats']['mean']:,.0f}")
        top = res["max_hp"] if res["max_hp"] > 0 else 1.0
        for t in (res.get("deaths") or []):
            ax.axvline(t, color="#d62728", ls="--", lw=1.1, alpha=0.85)
            ax.annotate("death", (t, top * 0.98), textcoords="offset points", xytext=(-4, 0),
                        ha="right", va="top", color="#d62728", fontsize=8)
        for t in (res.get("revives") or []):
            ax.axvline(t, color="#2ca02c", ls="--", lw=1.0, alpha=0.8)
            ax.annotate("revived", (t, top * 0.98), textcoords="offset points", xytext=(4, 0),
                        ha="left", va="top", color="#2ca02c", fontsize=8)
        for k, d in enumerate((res.get("drops") or [])[:3]):
            ax.annotate(f"#{k + 1} -{d['drop']:,.0f} ({d['pct_max']:.1f}%)", (d["t"], d["hp_after"]),
                        textcoords="offset points", xytext=(5, -11 if k else 8), color="#111", fontsize=7.5,
                        bbox=dict(facecolor="white", alpha=0.65, edgecolor="none", pad=1.2))
        ax.set_xlim(0, max(res["duration"], series[-1][0]))
        ax.set_ylim(0, top * 1.05)
        ax.set_xlabel("time (s)"); ax.set_ylabel("HP")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"{v / 1000:,.0f}k"))
        name = res.get("player") or "Tank"
        boss = f" - {res['boss']}" if res.get("boss") else ""
        ax.set_title(f"Tank HP over time - {name}{boss}", fontsize=10)
        ax.legend(loc="lower left", fontsize=7, framealpha=0.8, ncol=3)
        ax.grid(alpha=0.25)
        fig.tight_layout()
        self.hp_canvas.draw_idle()

    def _show_parse_rows(self):
        if not self.parse_rows:
            self._set_text(self.parse_result_text, "No comparison rows yet.")
            self._draw_parse_chart()
            return
        self._set_text(self.parse_result_text, parse_compare.rows_text(self.parse_rows))
        self._draw_parse_chart()

    def _draw_parse_chart(self):
        fig = self.figures.get("parse")
        if fig is None:
            return
        fig.clear()
        ax = fig.add_subplot(111)
        rows = [r for r in self.parse_rows if r.get("dtps", 0) > 0]
        if not rows:
            ax.text(0.5, 0.5, "Load a parse to compare tank builds for that fight", ha="center", va="center",
                    transform=ax.transAxes, color="#555")
            ax.set_axis_off()
            fig.tight_layout()
            self.parse_canvas.draw_idle()
            return
        import textwrap
        rows = sorted(rows, key=lambda r: r["dtps"], reverse=True)  # best at the bottom
        labels = [textwrap.fill(r["label"], 36) for r in rows]
        vals = [r["dtps"] for r in rows]
        is_ref = ["reference" in r["label"].lower() for r in rows]
        colors = ["#8a8a8a" if ref else "#1f5fa8" for ref in is_ref]
        ax.barh(range(len(rows)), vals, color=colors, height=0.62)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels(labels, fontsize=8.5)
        vmax = max(vals) or 1.0
        for i, v in enumerate(vals):
            ax.text(v + vmax * 0.012, i, f"{v:,.0f}", va="center", fontsize=8.5)
        ax.set_xlim(0, vmax * 1.2)
        ax.set_xlabel("DTPS under the parsed fight profile (lower = better)", fontsize=9)
        p = self.parse_result or {}
        ax.set_title(f"Tank DTPS for {p.get('boss', 'parsed fight')} - anchored to {p.get('player', '?')} "
                     f"({p.get('dtps', 0):,.0f} DTPS, {p.get('duration_txt', '')})", fontsize=9.5, pad=18)
        ax.grid(axis="x", color="#ddd", lw=0.5)
        if any(is_ref):
            from matplotlib.patches import Patch
            handles = [Patch(color="#1f5fa8", label="candidate build"),
                       Patch(color="#8a8a8a", label="parsed reference (anchor)")]
            ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 1.015), ncol=2,
                      fontsize=7.5, frameon=False)
        fig.tight_layout()
        self.parse_canvas.draw_idle()

    def _load_parse_path(self, path):
        def job():
            html = Path(path).read_text(encoding="utf-8", errors="ignore")
            return html, parse_ingest.parse_html(html)
        self.parse_status_var.set(f"Parsing {Path(path).name}...")
        self._start_job("Parse HTML", job, self._on_parse_loaded)

    def _load_parse_file(self):
        p = filedialog.askopenfilename(
            title="Open a Parsely parse page (saved HTML)",
            initialdir=str(ROOT / "docs" / "parses"),
            filetypes=[("HTML files", "*.html;*.htm"), ("All files", "*.*")])
        if p:
            self._load_parse_path(p)

    def _load_parse_sample(self):
        if dist_info.IS_PUBLIC_BUILD:
            self.parse_status_var.set("The sample parse is not included in the public build. Use 'Open HTML file...' with your own saved Parsely parse.")
            return
        candidates = sorted((ROOT / "docs" / "parses").glob("nefra_*.html"))
        if not candidates:
            self.parse_status_var.set("Sample parse file missing. Use 'Open HTML file...' with your own saved Parsely parse.")
            return
        self._load_parse_path(str(candidates[0]))

    def _load_parse_link(self):
        if dist_info.IS_PUBLIC_BUILD:
            self.parse_status_var.set("Live Parsely link fetch is disabled in the public build. Save the parse page as HTML and use 'Open HTML file...'.")
            return
        url = self.parse_link_var.get().strip()
        try:
            url = parsely_fetch.normalize_url(url)
        except ValueError as exc:
            self.parse_status_var.set(str(exc))
            return
        creds = parsely_fetch.load_creds()
        if not creds:
            user = simpledialog.askstring("Parsely login", "Parsely username:", parent=self)
            if not user:
                return
            pw = simpledialog.askstring("Parsely login", "Parsely password:", parent=self, show="*")
            if not pw:
                return
            parsely_fetch.save_creds(user, pw)
            creds = (user, pw)

        def job():
            html = parsely_fetch.fetch_parse_html(
                url, creds=creds, on_status=lambda m: self.queue.put(("progress", None, m)))
            return html, parse_ingest.parse_html(html)

        self.parse_status_var.set("Fetching parse link (stealth browser; first run can take ~30 s)...")
        self._start_job("Parsely fetch + parse", job, self._on_parse_loaded)

    def _compare_parse_classes(self):
        try:
            ctx = self._refresh_parse_ctx()
            if ctx is None:
                self.parse_status_var.set("Load a parse first.")
                return
            self._parse_text_block(ctx)
            base, base_label = self._parse_base_build()
            self.parse_rows = [ctx.reference_row()] + parse_compare.class_compare_rows(base, ctx, **self._parse_class_compare_kwargs())
            bs_txt = " + 8.0 build state" if self.parse_build_state_var.get() else " with each tank class preset"
            gs_txt = " + guild sets" if self.parse_guild_sets_var.get() else ""
            self.parse_note_var.set(
                f"Comparison: parsed fight reference + {base_label}{bs_txt}{gs_txt} "
                f"(weights by {self.parse_weight_var.get()}, M/R bland share {self.parse_bland_var.get() or 'auto'}).")
            self._show_parse_rows()
            self.status_var.set(f"Comparison recomputed ({len(self.parse_rows)} rows)")
        except Exception:
            self.parse_status_var.set("Recompute failed: " + traceback.format_exc().splitlines()[-1])

    def _apply_parse_to_tank(self):
        try:
            ctx = self._refresh_parse_ctx()
            if ctx is None:
                self.parse_status_var.set("Load a parse first.")
                return
            preset = self._parse_preset_key()
            prof = ctx.profile_for(preset)
            self.tank_preset_var.set(preset)
            for key, _, _default in tank.PROFILE_FIELDS:
                if key in prof:
                    self.tank_vars[key].set(str(prof[key]))
            self.tank_sweep_result = None
            self._compute_tank()
            warn = ""
            try:
                if sum(float(self.build.get(k, 0) or 0) for k in
                       ("Defense Rating", "Shield Rating", "Absorb Rating")) <= 0:
                    warn = " Note: Build tab has no tank ratings (Defense/Shield/Absorb = 0) - load the tank preset on the Build tab."
            except Exception:
                pass
            self.parse_status_var.set(
                f"Fight profile from {self.parse_result.get('boss')} applied to the Tank tab "
                f"(preset {parse_ingest.PRESET_SHORT.get(preset, preset)}).{warn}")
        except Exception:
            self.parse_status_var.set("Apply failed: " + traceback.format_exc().splitlines()[-1])

    def _add_parse_gear_pool(self):
        try:
            ctx = self._refresh_parse_ctx()
            if ctx is None:
                self.parse_status_var.set("Load a parse first.")
                return
            preset = self._parse_preset_key()
            base, _base_label = self._parse_base_build()
            pool = self.gear_pool

            def job():
                self.queue.put(("progress", None, "Scoring attainable 8.0 tank gear points for this fight..."))
                return parse_compare.gear_pool_rows(base, ctx, preset_key=preset, pool=pool)

            self._start_job("Gear pool scoring", job, self._on_parse_gear_done)
        except Exception:
            self.parse_status_var.set("Gear pool failed: " + traceback.format_exc().splitlines()[-1])

    def _on_parse_gear_done(self, res):
        rows = res.get("rows") or []
        if not rows:
            self.parse_note_var.set("Gear pool: no attainable points (check gear_pool.json).")
            return
        have = {r["label"] for r in self.parse_rows}
        for r in rows:
            if r["label"] not in have:
                self.parse_rows.append(r)
        preset = self._parse_preset_key()
        self.parse_note_var.set(
            f"Gear pool ({parse_ingest.PRESET_SHORT.get(preset, preset)}): {res.get('n_points', 0):,} attainable 8.0 tank points "
            f"scored for this fight; added " + ", ".join(r["label"] for r in rows))
        self._show_parse_rows()
        self.status_var.set(f"Gear pool scored {res.get('n_points', 0):,} points")

    def _clear_parse_rows(self):
        self.parse_rows = []
        self._set_text(self.parse_result_text,
                       "Comparison rows cleared. Press 'Recompute comparison' or 'Add gear-pool optimum for this fight'.")
        self._draw_parse_chart()
        self.parse_note_var.set("Rows cleared.")


def launch():
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    app = LabApp()
    try:
        dpi = app.winfo_fpixels("1i")
        app.tk.call("tk", "scaling", dpi / 72.0)
    except Exception:
        pass
    app.mainloop()


if __name__ == "__main__":
    launch()