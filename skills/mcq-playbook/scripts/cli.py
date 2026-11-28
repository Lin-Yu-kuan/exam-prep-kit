"""Standalone unified CLI for the mcq-playbook skill."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from compiler import build_handbook  # noqa: E402
from packer import extract_packs  # noqa: E402
from validator import validate_all  # noqa: E402


def _parse_csv(value: str | None) -> list[str] | None:
    if not value:
        return None
    items = [x.strip() for x in value.split(",") if x.strip()]
    return items or None


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="mcq-playbook", description="MCQ Playbook Skill CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ext = sub.add_parser("extract-pack", help="Slice forecast + annotated MCQs + signals into per-topic packs")
    p_ext.add_argument("--work-dir", type=Path, required=True)
    p_ext.add_argument("--out-dir", type=Path, default=None)
    p_ext.add_argument("--forecast", type=Path, default=None)
    p_ext.add_argument("--dataset", type=Path, default=None)
    p_ext.add_argument("--signals", type=Path, default=None)
    p_ext.add_argument("--tiers", type=str, default="A,B,C")
    p_ext.add_argument("--topics", type=str, default=None)
    p_ext.add_argument("--top", type=int, default=None)

    p_val = sub.add_parser("validate", help="Validate card JSON schemas, Mermaid hygiene, signals, and Dry-Run accuracy")
    p_val.add_argument("--out-dir", type=Path, required=True)
    p_val.add_argument("--topics", type=str, default=None)
    p_val.add_argument("--min-accuracy", type=float, default=0.85)
    p_val.add_argument("--min-dry-run", type=int, default=4)

    p_bld = sub.add_parser("build", help="Compile validated cards into Markdown and interactive HTML handbook")
    p_bld.add_argument("--out-dir", type=Path, required=True)
    p_bld.add_argument("--title", type=str, default=None)
    p_bld.add_argument("--subject", type=str, default=None)
    p_bld.add_argument("--target-exam", type=str, default=None)
    p_bld.add_argument("--md-out", type=Path, default=None)
    p_bld.add_argument("--html-out", type=Path, default=None)

    args = parser.parse_args(argv)

    if args.cmd == "extract-pack":
        out_dir = args.out_dir or (args.work_dir / "playbook")
        res = extract_packs(
            work_dir=args.work_dir,
            out_dir=out_dir,
            forecast_path=args.forecast,
            dataset_path=args.dataset,
            signals_path=args.signals,
            tiers=_parse_csv(args.tiers),
            topics=_parse_csv(args.topics),
            top=args.top,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "validate":
        res = validate_all(
            out_dir=args.out_dir,
            topics=_parse_csv(args.topics),
            min_accuracy=args.min_accuracy,
            min_dry_run=args.min_dry_run,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if args.cmd == "build":
        res = build_handbook(
            out_dir=args.out_dir,
            title=args.title,
            subject=args.subject,
            target_exam=args.target_exam,
            md_out=args.md_out,
            html_out=args.html_out,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
