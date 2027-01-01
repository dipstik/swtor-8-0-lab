"""Optimize AOE rotations per discipline/target count using the engine resource ledger.

Examples:
  python tools/optimize_aoe_rotations.py --spec "Sorcerer / Lightning" --targets 2,3,4,5 --duration 30 --dry-run
  python tools/optimize_aoe_rotations.py --all --targets 2,3,4,5 --duration 30 --seeds 42,43 --workers 8
"""
import argparse
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from lab import aoe_optimizer, rotation_ledger as RL


def main(argv=None):
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--spec")
    g.add_argument("--all", action="store_true")
    ap.add_argument("--targets", default="2,3,4,5")
    ap.add_argument("--duration", type=int, default=30)
    ap.add_argument("--seeds", default="42")
    ap.add_argument("--choices", default=None)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report", default=None)
    args = ap.parse_args(argv)
    targets = [int(x) for x in args.targets.split(",") if x.strip()]
    seeds = tuple(int(x) for x in args.seeds.split(",") if x.strip())
    choices = None
    if args.choices:
        choices = {}
        for p in args.choices.split(","):
            if ":" in p:
                k, v = p.split(":", 1); choices[k.strip()] = int(v.strip())
    specs = None if args.all else [RL._spec_entry(args.spec)["key"]]
    aoe_optimizer.optimize(specs, targets=targets, duration=args.duration, seeds=seeds,
                           choices=choices, workers=args.workers, dry_run=args.dry_run,
                           report_path=args.report)


if __name__ == "__main__":
    main()
