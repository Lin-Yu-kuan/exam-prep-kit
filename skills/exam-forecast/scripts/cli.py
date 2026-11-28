"""Standalone unified CLI for the exam-forecast skill."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from annotator import annotate_dataset  # noqa: E402
from backtest import run_backtest  # noqa: E402
from ingest import run_inventory_and_extract, stage_raw_inputs  # noqa: E402
from parse_mcq import build_mcq_dataset  # noqa: E402
from reporter import render_backtest_report, render_forecast_report  # noqa: E402
from scorer import score_topics  # noqa: E402

DEFAULT_TAXONOMY = SKILL_DIR / "templates" / "taxonomy_admin_law.json"
DEFAULT_WEIGHTS = SKILL_DIR / "templates" / "weights_default.json"


def _parse_int_list(val: str) -> list[int]:
    return [int(x.strip()) for x in val.split(",") if x.strip()]


def _default_work_dir() -> Path:
    return Path.home() / ".gemini" / "exam-forecast-runs" / "default"


def _latest_upstream_run(work_dir: Path) -> Path:
    runs = sorted((work_dir / "upstream_analysis").glob("run_*"))
    if not runs:
        raise FileNotFoundError(f"No upstream run_* found under {work_dir / 'upstream_analysis'}. Run ingest first.")
    return runs[-1]


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="exam-forecast", description="Exam Forecast Skill CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ing = sub.add_parser("ingest", help="Unzip/stage raw PDFs and extract text (dual-mode)")
    p_ing.add_argument("--raw-dir", type=Path, required=True)
    p_ing.add_argument("--work-dir", type=Path, default=_default_work_dir())
    p_ing.add_argument("--subject", type=str, default="行政法概要")
    p_ing.add_argument("--target-exam", type=str, default="地方特考四等")
    p_ing.add_argument("--target-keyword", type=str, default="地方")
    p_ing.add_argument("--analyze-skill", type=Path, default=None)
    p_ing.add_argument("--builtin-extract", action="store_true")

    p_parse = sub.add_parser("parse-mcq", help="Parse extracted PDFs into structured MCQ dataset")
    p_parse.add_argument("--work-dir", type=Path, default=_default_work_dir())
    p_parse.add_argument("--extraction", type=Path, default=None)
    p_parse.add_argument("--selection", type=Path, default=None)
    p_parse.add_argument("--expected-questions", type=int, default=50)
    p_parse.add_argument("--output", type=Path, default=None)

    p_ann = sub.add_parser("annotate", help="Assign granular topics using taxonomy + optional AI overrides")
    p_ann.add_argument("--work-dir", type=Path, default=_default_work_dir())
    p_ann.add_argument("--dataset", type=Path, default=None)
    p_ann.add_argument("--taxonomy", type=Path, default=DEFAULT_TAXONOMY)
    p_ann.add_argument("--overrides", type=Path, default=None)
    p_ann.add_argument("--output", type=Path, default=None)
    p_ann.add_argument("--low-conf-out", type=Path, default=None)

    p_bt = sub.add_parser("backtest", help="Run blind temporal backtest vs frequency-only baseline")
    p_bt.add_argument("--work-dir", type=Path, default=_default_work_dir())
    p_bt.add_argument("--dataset", type=Path, default=None)
    p_bt.add_argument("--taxonomy", type=Path, default=DEFAULT_TAXONOMY)
    p_bt.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p_bt.add_argument("--signals", type=Path, default=None)
    p_bt.add_argument("--train-years", type=str, required=True)
    p_bt.add_argument("--test-year", type=int, required=True)
    p_bt.add_argument("--spillover-years", type=str, required=True)
    p_bt.add_argument("--as-of", type=str, required=True)
    p_bt.add_argument("--subject", type=str, default="行政法概要")
    p_bt.add_argument("--target-exam", type=str, default="地方特考四等")
    p_bt.add_argument("--json-out", type=Path, default=None)
    p_bt.add_argument("--md-out", type=Path, default=None)

    p_fc = sub.add_parser("forecast", help="Score topics and generate forecast report for target year")
    p_fc.add_argument("--work-dir", type=Path, default=_default_work_dir())
    p_fc.add_argument("--dataset", type=Path, default=None)
    p_fc.add_argument("--taxonomy", type=Path, default=DEFAULT_TAXONOMY)
    p_fc.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p_fc.add_argument("--signals", type=Path, default=None)
    p_fc.add_argument("--train-years", type=str, required=True)
    p_fc.add_argument("--spillover-years", type=str, required=True)
    p_fc.add_argument("--target-year", type=int, required=True)
    p_fc.add_argument("--as-of", type=str, default=date.today().isoformat())
    p_fc.add_argument("--subject", type=str, default="行政法概要")
    p_fc.add_argument("--target-exam", type=str, default="地方特考四等")
    p_fc.add_argument("--json-out", type=Path, default=None)
    p_fc.add_argument("--md-out", type=Path, default=None)

    args = parser.parse_args(argv)

    if args.cmd == "ingest":
        wd = args.work_dir.resolve()
        extracted_dir = wd / "extracted"
        staged = stage_raw_inputs(args.raw_dir.resolve(), extracted_dir)
        up = run_inventory_and_extract(
            extracted_dir=extracted_dir,
            upstream_out_dir=wd / "upstream_analysis",
            subject=args.subject,
            target_exam=args.target_exam,
            target_keyword=args.target_keyword,
            analyze_skill_path=args.analyze_skill,
            force_builtin=args.builtin_extract,
        )
        print(json.dumps({"work_dir": str(wd), "staged": staged, "upstream": up}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "parse-mcq":
        wd = args.work_dir.resolve()
        run_dir = _latest_upstream_run(wd)
        ext = args.extraction or (run_dir / "extraction.json")
        sel = args.selection or (run_dir / "selection.json")
        out = args.output or (wd / "structured" / "mcq_dataset.json")
        ds = build_mcq_dataset(ext, sel, out, expected_questions_per_paper=args.expected_questions)
        print(json.dumps({
            "output": str(out),
            "paper_count": ds["paper_count"],
            "total_questions": ds["total_questions"],
            "validation_issue_count": ds["validation_issue_count"],
            "validation_issues": ds["validation_issues"],
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "annotate":
        wd = args.work_dir.resolve()
        ds_p = args.dataset or (wd / "structured" / "mcq_dataset.json")
        ov_p = args.overrides or (wd / "structured" / "ai_overrides.json")
        out_p = args.output or (wd / "structured" / "mcq_annotated.json")
        low_p = args.low_conf_out or (wd / "structured" / "low_conf_batch.json")
        res = annotate_dataset(ds_p, args.taxonomy, out_p, ov_p, low_p)
        print(json.dumps({"output": str(out_p), "low_conf_out": str(low_p), **res}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "backtest":
        wd = args.work_dir.resolve()
        ds_p = args.dataset or (wd / "structured" / "mcq_annotated.json")
        sig_p = args.signals if args.signals is not None else (wd / "signals" / "change_signals.json")
        json_out = args.json_out or (wd / "outputs" / f"backtest_{args.test_year}.json")
        md_out = args.md_out or (wd / "outputs" / f"backtest_{args.test_year}_report.md")
        bt = run_backtest(
            dataset_path=ds_p, taxonomy_path=args.taxonomy, weights_path=args.weights,
            signals_path=sig_p, train_years=_parse_int_list(args.train_years),
            test_year=args.test_year, spillover_years=_parse_int_list(args.spillover_years),
            as_of=args.as_of, output_path=json_out,
        )
        render_backtest_report(bt, md_out, subject=args.subject, target_exam=args.target_exam)
        print(json.dumps({
            "multi_factor_eval": bt["multi_factor_eval"],
            "baseline_freq_eval": bt["baseline_freq_eval"],
            "lift": bt["lift"],
            "rescued_count": len(bt["rescued_by_multifactor_top20"]),
            "missed_count": len(bt["missed_outside_abc"]),
            "report": str(md_out),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "forecast":
        wd = args.work_dir.resolve()
        ds_p = args.dataset or (wd / "structured" / "mcq_annotated.json")
        sig_p = args.signals if args.signals is not None else (wd / "signals" / "change_signals.json")
        json_out = args.json_out or (wd / "outputs" / f"forecast_{args.target_year}.json")
        md_out = args.md_out or (wd / "outputs" / f"forecast_{args.target_year}_report.md")

        ds = json.loads(ds_p.read_text(encoding="utf-8"))
        tax = json.loads(args.taxonomy.read_text(encoding="utf-8"))
        wcfg = json.loads(args.weights.read_text(encoding="utf-8"))
        fc = score_topics(
            dataset=ds, taxonomy=tax, weights_cfg=wcfg, signals_path=sig_p,
            train_years=_parse_int_list(args.train_years),
            spillover_years=_parse_int_list(args.spillover_years), as_of=args.as_of,
        )
        json_out.parent.mkdir(parents=True, exist_ok=True)
        json_out.write_text(json.dumps(fc, ensure_ascii=False, indent=2), encoding="utf-8")

        ann_stats = ds.get("annotation_stats", {})
        ledger = {
            "納入分析試卷數": f"{ds.get('paper_count', 0)} 份",
            "結構化題數與異常數": f"{ds.get('total_questions', 0)} 題（異常 {ds.get('validation_issue_count', 0)} 筆）",
            "考點標註覆蓋": f"規則高/中 {ann_stats.get('high', 0) + ann_stats.get('medium', 0)} 題 + AI 覆核 {ann_stats.get('override', 0)} 題（未歸類 {ann_stats.get('unmapped', 0)} 題）",
            "外部付費 LLM API 費用": "$0（確定性 Python 管線 + 宿主 AI 精簡覆核）",
        }
        render_forecast_report(
            fc, args.target_year, md_out, subject=args.subject, target_exam=args.target_exam, cost_ledger=ledger
        )
        print(json.dumps({
            "target_year": args.target_year,
            "top_10": [(r["rank"], r["tier"], r["topic_id"], r["score"]) for r in fc["rankings"][:10]],
            "report": str(md_out),
        }, ensure_ascii=False, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
