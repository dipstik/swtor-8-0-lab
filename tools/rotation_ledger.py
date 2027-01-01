"""Resource/rotation ledger CLI.

Examples:
  .venv\\Scripts\\python.exe tools/rotation_ledger.py --spec "Sorcerer / Lightning" --targets 1,2,3,4,5 --duration 60
  .venv\\Scripts\\python.exe tools/rotation_ledger.py --spec "Operative / Lethality" --compare-st 3
  .venv\\Scripts\\python.exe tools/rotation_ledger.py --all --targets 3 --duration 30 --json research\\rotation_ledger_all.json
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from lab import codex, rotation_ledger as RL


def parse_choices(text):
    if not text:
        return None
    out = {}
    for part in text.split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip()] = int(v.strip())
    return out or None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rotation resource ledger and AOE comparison")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--spec", help="Discipline key, e.g. 'Sorcerer / Lightning'")
    g.add_argument("--all", action="store_true", help="All disciplines")
    ap.add_argument("--targets", default="1,2,3,4,5", help="comma list of target counts")
    ap.add_argument("--duration", type=int, default=60)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--choices", default=None, help="tree choices, e.g. 23:2,27:2,...")
    ap.add_argument("--compare-st", type=int, default=None, help="compare ST vs AOE rotation at N targets")
    ap.add_argument("--json", default=None, help="write full results JSON")
    args = ap.parse_args(argv)
    targets = [int(x) for x in args.targets.split(",") if x.strip()]
    choices = parse_choices(args.choices)
    specs = codex.list_specs() if args.all else [RL._spec_entry(args.spec)]
    out = []
    for spec in specs:
        key = spec["key"]
        if args.compare_st:
            pair = RL.compare_st_vs_aoe(key, targets=args.compare_st, duration=args.duration,
                                        seed=args.seed, choices=choices)
            print(f"\n=== {key} — ST vs AOE {args.compare_st}T ===")
            for label, res in (("ST rotation", pair["st"]), ("AOE rotation", pair["aoe"])):
                if res:
                    print(RL.format_ledger(res.get("ledger"), label + ": "))
                    print(f"  DPS(total) {res.get('dps', 0):,.0f} | DPS/target {res.get('dps_per_target', 0):,.0f} | "
                          f"stall {res.get('permanent_stall')} | AOE {res.get('aoe_abilities_scaled')}")
            out.append({"spec": key, "mode": "compare_st", "targets": args.compare_st, "pair": pair})
        else:
            rows = RL.compare_targets(key, targets=targets, duration=args.duration,
                                      seed=args.seed, choices=choices)
            # strip huge detail? keep rows
            print(RL.format_target_table(rows, key))
            out.append({"spec": key, "mode": "table", "rows": rows})
    if args.json:
        p = Path(args.json)
        if not p.is_absolute():
            p = ROOT / p
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
        print(f"\nwrote {p}")


if __name__ == "__main__":
    main()
