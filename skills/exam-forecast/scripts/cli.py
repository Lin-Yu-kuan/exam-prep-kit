"""Standalone unified CLI for the exam-forecast skill."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from annotator import annotate_dataset  # noqa: E402
from backtest import run_backtest  # noqa: E402
from html_reporter import render_forecast_html  # noqa: E402
from ingest import run_inventory_and_extract, stage_raw_inputs  # noqa: E402
from parse_mcq import build_mcq_dataset  # noqa: E402
from profile import VALID_ARCHETYPES, init_subject_workspace, load_subject_profile  # noqa: E402
from reporter import render_backtest_report, render_forecast_report  # noqa: E402
from scorer import score_topics  # noqa: E402

DEFAULT_TAXONOMY = SKILL_DIR / "templates" / "taxonomy_admin_law.json"
DEFAULT_WEIGHTS = SKILL_DIR / "templates" / "weights_default.json"
_INVALID_SEGMENT_RE = re.compile(r'[<>:"/\\|?*\s]+')


def _parse_int_list(val: str) -> list[int]:
    return [int(x.strip()) for x in val.split(",") if x.strip()]


def _sanitize_folder_segment(text: str | None) -> str:
    if not text:
        return ""
    cleaned = _INVALID_SEGMENT_RE.sub("_", text.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    return cleaned


def resolve_work_dir(
    work_dir: Path | None = None,
    base_dir: Path | None = None,
    subject: str | None = None,
    target_exam: str | None = None,
) -> Path:
    """Resolve subject workspace directory: explicit --work-dir > <base_dir>/<subject>_<target_exam>."""
    if work_dir is not None:
        return work_dir.resolve()

    if base_dir is not None:
        root = base_dir
    else:
        env_root = os.environ.get("EXAM_FORECAST_ROOT", "").strip()
        root = Path(env_root) if env_root else (Path.home() / ".gemini" / "exam-forecast-runs")

    sub = _sanitize_folder_segment(subject)
    exam = _sanitize_folder_segment(target_exam)
    if sub and exam:
        folder_name = f"{sub}_{exam}"
    elif sub:
        folder_name = sub
    else:
        folder_name = "default"
    return (root / folder_name).resolve()


def resolve_config_path(
    explicit: Path | None,
    work_dir: Path,
    filename: str,
    fallback: Path,
) -> Path:
    """Resolve per-subject config: explicit CLI arg > <work_dir>/config/<name> > <work_dir>/<name> > fallback."""
    if explicit is not None:
        return explicit.resolve()
    for cand in (work_dir / "config" / filename, work_dir / filename):
        if cand.is_file():
            return cand.resolve()
    return fallback.resolve()


def _find_optional_config(work_dir: Path, filename: str) -> Path | None:
    for cand in (work_dir / "config" / filename, work_dir / filename):
        if cand.is_file():
            return cand.resolve()
    return None


def _latest_upstream_run(work_dir: Path) -> Path:
    runs = sorted((work_dir / "upstream_analysis").glob("run_*"))
    if not runs:
        raise FileNotFoundError(f"No upstream run_* found under {work_dir / 'upstream_analysis'}. Run ingest first.")
    return runs[-1]


def _add_common_subject_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--work-dir", type=Path, default=None)
    p.add_argument("--base-dir", type=Path, default=None)
    p.add_argument("--subject", type=str, default=None)
    p.add_argument("--target-exam", type=str, default=None)
    p.add_argument("--profile", type=Path, default=None)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(prog="exam-forecast", description="Exam Forecast Skill CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init-subject", help="Initialize a subject workspace with profile.json and weights.json")
    p_init.add_argument("--subject", type=str, required=True)
    p_init.add_argument("--target-exam", type=str, required=True)
    p_init.add_argument("--archetype", type=str, choices=VALID_ARCHETYPES, default="law_mcq")
    p_init.add_argument("--target-keyword", type=str, default=None)
    p_init.add_argument("--work-dir", type=Path, default=None)
    p_init.add_argument("--base-dir", type=Path, default=None)
    p_init.add_argument("--overwrite", action="store_true")

    p_ing = sub.add_parser("ingest", help="Unzip/stage raw PDFs and extract text (dual-mode)")
    p_ing.add_argument("--raw-dir", type=Path, required=True)
    _add_common_subject_args(p_ing)
    p_ing.add_argument("--target-keyword", type=str, default=None)
    p_ing.add_argument("--analyze-skill", type=Path, default=None)
    p_ing.add_argument("--builtin-extract", action="store_true")

    p_parse = sub.add_parser("parse-mcq", help="Parse extracted PDFs into structured MCQ dataset")
    _add_common_subject_args(p_parse)
    p_parse.add_argument("--extraction", type=Path, default=None)
    p_parse.add_argument("--selection", type=Path, default=None)
    p_parse.add_argument("--taxonomy", type=Path, default=None)
    p_parse.add_argument("--expected-questions", type=str, default=None)
    p_parse.add_argument("--output", type=Path, default=None)

    p_ann = sub.add_parser("annotate", help="Assign granular topics using taxonomy + optional AI overrides")
    _add_common_subject_args(p_ann)
    p_ann.add_argument("--dataset", type=Path, default=None)
    p_ann.add_argument("--taxonomy", type=Path, default=None)
    p_ann.add_argument("--overrides", type=Path, default=None)
    p_ann.add_argument("--output", type=Path, default=None)
    p_ann.add_argument("--low-conf-out", type=Path, default=None)

    p_bt = sub.add_parser("backtest", help="Run blind temporal backtest vs frequency-only baseline")
    _add_common_subject_args(p_bt)
    p_bt.add_argument("--dataset", type=Path, default=None)
    p_bt.add_argument("--taxonomy", type=Path, default=None)
    p_bt.add_argument("--weights", type=Path, default=None)
    p_bt.add_argument("--signals", type=Path, default=None)
    p_bt.add_argument("--train-years", type=str, required=True)
    p_bt.add_argument("--test-year", type=int, required=True)
    p_bt.add_argument("--spillover-years", type=str, required=True)
    p_bt.add_argument("--as-of", type=str, required=True)
    p_bt.add_argument("--json-out", type=Path, default=None)
    p_bt.add_argument("--md-out", type=Path, default=None)

    p_fc = sub.add_parser("forecast", help="Score topics and generate forecast report for target year")
    _add_common_subject_args(p_fc)
    p_fc.add_argument("--dataset", type=Path, default=None)
    p_fc.add_argument("--taxonomy", type=Path, default=None)
    p_fc.add_argument("--weights", type=Path, default=None)
    p_fc.add_argument("--signals", type=Path, default=None)
    p_fc.add_argument("--train-years", type=str, required=True)
    p_fc.add_argument("--spillover-years", type=str, required=True)
    p_fc.add_argument("--target-year", type=int, required=True)
    p_fc.add_argument("--as-of", type=str, default=date.today().isoformat())
    p_fc.add_argument("--json-out", type=Path, default=None)
    p_fc.add_argument("--md-out", type=Path, default=None)
    p_fc.add_argument("--html-out", type=Path, default=None)
    p_fc.add_argument("--quiz", type=Path, default=None)
    p_fc.add_argument("--no-html", action="store_true")

    p_rh = sub.add_parser("render-html", help="Render or recompile interactive HTML dashboard from forecast JSON")
    _add_common_subject_args(p_rh)
    p_rh.add_argument("--target-year", type=int, required=True)
    p_rh.add_argument("--forecast", type=Path, default=None)
    p_rh.add_argument("--quiz", type=Path, default=None)
    p_rh.add_argument("--html-out", type=Path, default=None)

    args = parser.parse_args(argv)
    wd = resolve_work_dir(
        args.work_dir,
        args.base_dir,
        args.subject or "行政法概要",
        args.target_exam or "地方特考四等",
    )

    if args.cmd == "init-subject":
        res = init_subject_workspace(
            work_dir=wd,
            subject=args.subject,
            target_exam=args.target_exam,
            archetype=args.archetype,
            target_keyword=args.target_keyword,
            overwrite=args.overwrite,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    profile, profile_path = load_subject_profile(wd, getattr(args, "profile", None))
    effective_subject = args.subject or (profile.get("subject") if profile_path else None) or "行政法概要"
    effective_target_exam = args.target_exam or (profile.get("target_exam") if profile_path else None) or "地方特考四等"
    terminology = profile.get("terminology") if profile_path else None

    if args.cmd == "ingest":
        extracted_dir = wd / "raw" / "extracted"
        staged = stage_raw_inputs(args.raw_dir.resolve(), extracted_dir)
        active_profile = profile if profile_path is not None else None
        if args.target_keyword is not None:
            eff_kw = args.target_keyword
            if active_profile is not None:
                active_profile = json.loads(json.dumps(active_profile))
                active_profile.setdefault("ingestion", {})["target_keywords"] = [eff_kw]
                active_profile["ingestion"]["target_match_mode"] = "any"
        elif active_profile is not None:
            t_kws = active_profile.get("ingestion", {}).get("target_keywords") or ["地方"]
            eff_kw = str(t_kws[0])
        else:
            eff_kw = "地方"

        up = run_inventory_and_extract(
            extracted_dir=extracted_dir,
            upstream_out_dir=wd / "upstream_analysis",
            subject=effective_subject,
            target_exam=effective_target_exam,
            target_keyword=eff_kw,
            analyze_skill_path=args.analyze_skill,
            force_builtin=args.builtin_extract,
            profile=active_profile,
        )
        print(json.dumps({"work_dir": str(wd), "profile": str(profile_path) if profile_path else None, "staged": staged, "upstream": up}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "parse-mcq":
        run_dir = _latest_upstream_run(wd)
        ext = args.extraction or (run_dir / "extraction.json")
        sel = args.selection or (run_dir / "selection.json")
        out = args.output or (wd / "structured" / "mcq_dataset.json")
        tax_p = args.taxonomy.resolve() if args.taxonomy else _find_optional_config(wd, "taxonomy.json")

        if args.expected_questions is not None:
            raw_exp = args.expected_questions.strip().lower()
            exp_val: int | str = "auto" if raw_exp == "auto" else int(raw_exp)
        elif profile_path is not None:
            exp_val = profile.get("parsing", {}).get("expected_questions", "auto")
        else:
            exp_val = 50

        ds = build_mcq_dataset(
            ext,
            sel,
            out,
            expected_questions_per_paper=exp_val,
            taxonomy_path=tax_p,
            profile=profile if profile_path is not None else None,
        )
        print(json.dumps({
            "work_dir": str(wd),
            "output": str(out),
            "paper_count": ds["paper_count"],
            "total_questions": ds["total_questions"],
            "validation_issue_count": ds["validation_issue_count"],
            "validation_issues": ds["validation_issues"],
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "annotate":
        ds_p = args.dataset or (wd / "structured" / "mcq_dataset.json")
        tax_p = resolve_config_path(args.taxonomy, wd, "taxonomy.json", DEFAULT_TAXONOMY)
        ov_p = args.overrides or (wd / "structured" / "ai_overrides.json")
        out_p = args.output or (wd / "structured" / "mcq_annotated.json")
        low_p = args.low_conf_out or (wd / "structured" / "low_conf_batch.json")
        res = annotate_dataset(ds_p, tax_p, out_p, ov_p, low_p)
        print(json.dumps({"work_dir": str(wd), "taxonomy": str(tax_p), "output": str(out_p), "low_conf_out": str(low_p), **res}, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "backtest":
        ds_p = args.dataset or (wd / "structured" / "mcq_annotated.json")
        tax_p = resolve_config_path(args.taxonomy, wd, "taxonomy.json", DEFAULT_TAXONOMY)
        w_p = resolve_config_path(args.weights, wd, "weights.json", DEFAULT_WEIGHTS)
        sig_p = args.signals if args.signals is not None else (wd / "signals" / "change_signals.json")
        json_out = args.json_out or (wd / "outputs" / f"backtest_{args.test_year}.json")
        md_out = args.md_out or (wd / "outputs" / f"backtest_{args.test_year}_report.md")
        bt = run_backtest(
            dataset_path=ds_p, taxonomy_path=tax_p, weights_path=w_p,
            signals_path=sig_p, train_years=_parse_int_list(args.train_years),
            test_year=args.test_year, spillover_years=_parse_int_list(args.spillover_years),
            as_of=args.as_of, output_path=json_out,
        )
        render_backtest_report(
            bt, md_out, subject=effective_subject, target_exam=effective_target_exam, terminology=terminology
        )
        print(json.dumps({
            "work_dir": str(wd),
            "taxonomy": str(tax_p),
            "multi_factor_eval": bt["multi_factor_eval"],
            "baseline_freq_eval": bt["baseline_freq_eval"],
            "lift": bt["lift"],
            "rescued_count": len(bt["rescued_by_multifactor_top20"]),
            "missed_count": len(bt["missed_outside_abc"]),
            "report": str(md_out),
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "forecast":
        ds_p = args.dataset or (wd / "structured" / "mcq_annotated.json")
        tax_p = resolve_config_path(args.taxonomy, wd, "taxonomy.json", DEFAULT_TAXONOMY)
        w_p = resolve_config_path(args.weights, wd, "weights.json", DEFAULT_WEIGHTS)
        sig_p = args.signals if args.signals is not None else (wd / "signals" / "change_signals.json")
        json_out = args.json_out or (wd / "outputs" / f"forecast_{args.target_year}.json")
        md_out = args.md_out or (wd / "outputs" / f"forecast_{args.target_year}_report.md")

        ds = json.loads(ds_p.read_text(encoding="utf-8"))
        tax = json.loads(tax_p.read_text(encoding="utf-8"))
        wcfg = json.loads(w_p.read_text(encoding="utf-8"))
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
            fc,
            args.target_year,
            md_out,
            subject=effective_subject,
            target_exam=effective_target_exam,
            cost_ledger=ledger,
            terminology=terminology,
        )

        html_out_path: str | None = None
        if not args.no_html:
            html_out = args.html_out or (wd / "outputs" / f"forecast_{args.target_year}_report.html")
            quiz_path = args.quiz or (wd / "outputs" / f"practice_quiz_{args.target_year}.json")
            quiz_questions = None
            if quiz_path.is_file():
                quiz_payload = json.loads(quiz_path.read_text(encoding="utf-8"))
                quiz_questions = quiz_payload.get("questions", quiz_payload) if isinstance(quiz_payload, dict) else quiz_payload
            render_forecast_html(
                fc,
                args.target_year,
                html_out,
                subject=effective_subject,
                target_exam=effective_target_exam,
                quiz_questions=quiz_questions,
                cost_ledger=ledger,
                terminology=terminology,
            )
            html_out_path = str(html_out)

        print(json.dumps({
            "work_dir": str(wd),
            "taxonomy": str(tax_p),
            "target_year": args.target_year,
            "top_10": [(r["rank"], r["tier"], r["topic_id"], r["score"]) for r in fc["rankings"][:10]],
            "report": str(md_out),
            "html_report": html_out_path,
        }, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "render-html":
        fc_path = args.forecast or (wd / "outputs" / f"forecast_{args.target_year}.json")
        if not fc_path.is_file():
            raise FileNotFoundError(f"Forecast JSON not found: {fc_path}")
        fc = json.loads(fc_path.read_text(encoding="utf-8"))

        quiz_path = args.quiz or (wd / "outputs" / f"practice_quiz_{args.target_year}.json")
        quiz_questions = None
        if quiz_path.is_file():
            quiz_payload = json.loads(quiz_path.read_text(encoding="utf-8"))
            quiz_questions = quiz_payload.get("questions", quiz_payload) if isinstance(quiz_payload, dict) else quiz_payload

        ds_p = wd / "structured" / "mcq_annotated.json"
        ledger = None
        if ds_p.is_file():
            ds = json.loads(ds_p.read_text(encoding="utf-8"))
            ann_stats = ds.get("annotation_stats", {})
            ledger = {
                "納入分析試卷數": f"{ds.get('paper_count', 0)} 份",
                "結構化題數與異常數": f"{ds.get('total_questions', 0)} 題（異常 {ds.get('validation_issue_count', 0)} 筆）",
                "考點標註覆蓋": f"規則高/中 {ann_stats.get('high', 0) + ann_stats.get('medium', 0)} 題 + AI 覆核 {ann_stats.get('override', 0)} 題（未歸類 {ann_stats.get('unmapped', 0)} 題）",
                "外部付費 LLM API 費用": "$0（確定性 Python 管線 + 宿主 AI 精簡覆核）",
            }

        html_out = args.html_out or (wd / "outputs" / f"forecast_{args.target_year}_report.html")
        render_forecast_html(
            fc,
            args.target_year,
            html_out,
            subject=effective_subject,
            target_exam=effective_target_exam,
            quiz_questions=quiz_questions,
            cost_ledger=ledger,
            terminology=terminology,
        )
        print(json.dumps({
            "work_dir": str(wd),
            "forecast": str(fc_path),
            "quiz_count": len(quiz_questions) if quiz_questions else 0,
            "html_report": str(html_out),
        }, ensure_ascii=False, indent=2))
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
