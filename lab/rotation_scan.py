"""Benchmark every rotation file in the SwtorSim rotation library (8.0 live data).

Inventory: data/rotations/<class>/<spec>/*.json + data/rotations/custom/<class>/<spec>/*.json
(52 files, all mapped to the 48 specs; 7 specs have two rotations: the shipped one and an
alternate/test/custom one).  Each rotation is run with the spec's shipped preset choices and
builds.DEFAULT_BUILD, Monte Carlo iterations x duration, one ProcessPool.  The shipped preset
rotation (`codex.ensure_preset(spec)["rotation_path"]`) is the reference for delta%.

Primary metric: HPS for rotations whose filename contains "Heal"; DPS otherwise (a non-heal
rotation of a healer spec is scored as DPS).  Both DPS and HPS means are stored regardless.
Outputs docs/rotations/rotation_scan.json + ROTATION_SCAN.md.
"""
import glob, json, math, os, time
from concurrent.futures import ProcessPoolExecutor, as_completed

from lab import builds, codex, simcore
from lab import spec_stat_catalog as SSC

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE_ROT = os.path.join(ROOT, "SwtorSim", "data", "rotations")
OUT = os.path.join(ROOT, "docs", "rotations")

def spec_maps():
    by_key = {s["key"].replace(" / ", "/"): s for s in codex.list_specs()}
    by_cls = {}
    for s in codex.list_specs():
        cls_folder = s["path"].split("/")[-2]
        spec_folder = os.path.splitext(os.path.basename(s["path"]))[0]
        by_cls.setdefault(cls_folder, {})[spec_folder] = s
    return by_key, by_cls

def inventory():
    by_key, by_cls = spec_maps()
    out = []
    for f in sorted(glob.glob(os.path.join(ENGINE_ROT, "**", "*.json"), recursive=True)):
        rel = os.path.relpath(f, ENGINE_ROT).replace("\\", "/")
        parts = rel.split("/")
        if parts[0] == "custom":
            cls_folder, spec_folder = parts[1], parts[2]
        else:
            cls_folder, spec_folder = parts[0], parts[1]
        smap = by_cls.get(cls_folder, {})
        spec = smap.get(spec_folder)
        if spec is None:
            norm = lambda x: x.replace("_", "").lower()
            cands = [k for k in smap if norm(k) == norm(spec_folder)]
            if not cands and spec_folder == "shieldtech":
                cands = ["shield_tech"]
            spec = smap[cands[0]] if cands else None
        if spec is None:
            continue
        key = spec["key"].replace(" / ", "/")
        role = SSC.role_of(key)
        label = os.path.basename(f)
        engine_rel = "data/rotations/" + rel
        # primary metric: HPS for files whose name contains "Heal"; DPS otherwise (a non-heal
        # rotation of a healer spec is its DPS rotation, scored as DPS)
        primary = "hps" if "heal" in label.lower() else "dps"
        out.append({"spec": key, "role": role, "rel": engine_rel, "label": label,
                    "custom": rel.startswith("custom/"), "primary_metric": primary,
                    "spec_path": spec["path"]})
    return out

def _worker(payload):
    key, res = payload
    return key, simcore._task(res)

def scan(iterations=20, duration=120, seed0=2000, workers=None, progress=None):
    inv = inventory()
    by_key, _ = spec_maps()
    jobs = []
    meta = {}
    for item in inv:
        spec = by_key[item["spec"]]
        preset = codex.ensure_preset(spec)
        shipped = (preset.get("rotation_path") or "").replace("\\", "/")
        stats = builds.engine_stats(builds.DEFAULT_BUILD)
        meta[item["spec"] + "|" + item["rel"]] = dict(item, shipped_rel=shipped,
                                                       is_shipped=(item["rel"] == shipped))
        pre = dict(preset)
        pre["rotation_path"] = item["rel"]
        for i in range(iterations):
            jobs.append(((item["spec"] + "|" + item["rel"]), (pre, stats, item["rel"], seed0 + i, duration)))
    workers = workers or min(24, os.cpu_count() or 8)
    samples = {}
    done = 0
    t0 = time.time()
    with ProcessPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(_worker, j) for j in jobs]
        for fut in as_completed(futs):
            k, res = fut.result()
            done += 1
            if res.get("ok"):
                samples.setdefault(k, []).append((float(res.get("dps") or 0.0),
                                                  float(res.get("hps") or 0.0),
                                                  bool(res.get("permanent_stall"))))
            if progress and done % max(1, len(jobs) // 10) == 0:
                progress(f"  {done}/{len(jobs)} runs ({time.time()-t0:.0f}s)")
    results = {}
    for k, m in meta.items():
        vals = samples.get(k) or []
        n = len(vals)
        def stat(idx):
            xs = [v[idx] for v in vals]
            mean = sum(xs) / n if n else 0.0
            sd = math.sqrt(sum((x - mean) ** 2 for x in xs) / n) if n > 1 else 0.0
            return round(mean, 1), round(sd, 1), round(sd / math.sqrt(n), 1) if n else 0.0
        dps_mean, dps_sd, dps_se = stat(0)
        hps_mean, hps_sd, hps_se = stat(1)
        stalls = sum(1 for v in vals if v[2])
        metric = m["primary_metric"]
        results[k] = {**{kk: m[kk] for kk in ("spec", "role", "rel", "label", "custom",
                                               "primary_metric", "shipped_rel", "is_shipped")},
                      "n": n, "stalls": stalls,
                      "dps_mean": dps_mean, "dps_sd": dps_sd, "dps_se": dps_se,
                      "hps_mean": hps_mean, "hps_sd": hps_sd, "hps_se": hps_se,
                      "primary_mean": round(dps_mean if metric == "dps" else hps_mean, 1),
                      "primary_se": round(dps_se if metric == "dps" else hps_se, 1)}
    # delta vs shipped rotation of the same spec
    for k, r in results.items():
        ref = next((x for x in results.values()
                    if x["spec"] == r["spec"] and x["is_shipped"] and
                    x["primary_metric"] == r["primary_metric"]), None)
        if ref is None:
            ref = next((x for x in results.values() if x["spec"] == r["spec"] and x["label"] == "placeholder"), None)
        if ref and ref is not r and ref["primary_mean"]:
            r["shipped_primary_mean"] = ref["primary_mean"]
            r["delta_pct"] = round((r["primary_mean"] - ref["primary_mean"]) / ref["primary_mean"] * 100.0, 2)
        else:
            r["shipped_primary_mean"] = r["primary_mean"] if r["is_shipped"] else None
            r["delta_pct"] = 0.0 if r["is_shipped"] else None
    return results

def report(results, out_dir=OUT):
    os.makedirs(out_dir, exist_ok=True)
    by_spec = {}
    for k, r in results.items():
        by_spec.setdefault(r["spec"], []).append(r)
    lines = ["# Rotation library benchmark (8.0 live engine)", "",
             "Each rotation: spec's shipped preset choices, `DEFAULT_BUILD`, 20 seeds x 120 s;",
             "mean ± stderr.  Reference = the spec's shipped preset rotation (Δ% on the primary",
             "metric: DPS, or HPS for rotations whose name contains 'Heal').  'stalls' = runs that",
             "hit a permanent stall.", ""]
    multi = {sp: rs for sp, rs in by_spec.items() if len(rs) > 1}
    lines += ["## Specs with more than one rotation", "",
              "| spec | rotation | custom | primary | mean ±SE | Δ% vs shipped | stalls |",
              "|---|---|---|---|---|---|---|"]
    for sp in sorted(multi):
        for r in sorted(multi[sp], key=lambda x: -(x["primary_mean"])):
            dp = r.get("delta_pct")
            lines.append(f"| {sp} | {r['label']} | {'yes' if r['custom'] else 'no'} | {r['primary_metric']} | "
                         f"{r['primary_mean']:,.1f} ±{r['primary_se']:.1f} | "
                         f"{'— (shipped)' if r['is_shipped'] else (f'{dp:+.2f}%' if dp is not None else 'n/a')} | {r['stalls']} |")
    lines += ["", "## All rotations", "",
              "| spec | rotation | custom | metric | mean ±SE | Δ% vs shipped | stalls |",
              "|---|---|---|---|---|---|---|"]
    for sp in sorted(by_spec):
        for r in sorted(by_spec[sp], key=lambda x: -(x["primary_mean"])):
            dp = r.get("delta_pct")
            lines.append(f"| {sp} | {r['label']} | {'yes' if r['custom'] else 'no'} | {r['primary_metric']} | "
                         f"{r['primary_mean']:,.1f} ±{r['primary_se']:.1f} | "
                         f"{'— (shipped)' if r['is_shipped'] else (f'{dp:+.2f}%' if dp is not None else 'n/a')} | {r['stalls']} |")
    p = os.path.join(out_dir, "ROTATION_SCAN.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return p

def main(iterations=20, duration=120, progress=print):
    t0 = time.time()
    res = scan(iterations=iterations, duration=duration, progress=progress)
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "rotation_scan.json"), "w", encoding="utf-8") as fh:
        json.dump({"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "iterations": iterations,
                   "duration": duration, "rotations": res}, fh, indent=1)
    p = report(res)
    progress(f"done {time.time()-t0:.0f}s -> {p} ({len(res)} rotations)")
    return res
