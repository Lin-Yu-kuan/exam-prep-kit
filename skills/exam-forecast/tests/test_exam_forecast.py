"""Unit tests for exam-forecast skill scripts."""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILL_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_DIR / "scripts"))

from backtest import run_backtest  # noqa: E402
from cli import DEFAULT_TAXONOMY, DEFAULT_WEIGHTS, main as cli_main, resolve_config_path, resolve_work_dir  # noqa: E402
from html_reporter import render_forecast_html  # noqa: E402
from ingest import classify_pdf_metadata, run_inventory_and_extract  # noqa: E402
from parse_mcq import (  # noqa: E402
    extract_citations,
    normalize_moex_text,
    parse_answer_sheet,
    parse_mcq_questions,
)
from signals import load_active_signals  # noqa: E402


class TestExamForecastSkill(unittest.TestCase):
    def test_pua_normalization_and_split_50(self) -> None:
        pages = []
        p1 = "代號：40150\n頁次：4－1\n113年特種考試地方政府公務人員考試試題\n"
        for i in range(1, 26):
            p1 += (
                f"{i} 依行政程序法第92條及第117條規定，下列敘述何者正確？\n"
                f"\ue18c選項甲內容\ue18d選項乙內容\n"
                f"\ue18e選項丙內容\ue18f選項丁內容\n"
            )
        p2 = "代號：40150\n頁次：4－2\n"
        for i in range(26, 51):
            p2 += (
                f"{i} 有關釋字第785號及113年憲判字第7號意旨，下列何者錯誤？\n"
                f"(A)甲 (B)乙 (C)丙 (D)丁\n"
            )
        pages.extend([p1, p2])

        qs = parse_mcq_questions(pages)
        self.assertEqual(len(qs), 50)
        self.assertEqual(qs[0]["options"]["A"], "選項甲內容")
        self.assertIn("行政程序法第92條", qs[0]["citations"]["statutes"])
        self.assertIn("釋字第785號", qs[25]["citations"]["interpretations"])
        self.assertIn("113年憲判字第7號", qs[25]["citations"]["constitutional_judgments"])

    def test_answer_sheet_layout_and_correction(self) -> None:
        ans_text = [
            "題號   第1題 第2題 第3題 第4題 第5題\n"
            "答案     A     B     #     D     A\n"
            "備註：第3題答Ｃ或Ｄ者均給分。\n"
        ]
        parsed = parse_answer_sheet(ans_text)
        self.assertEqual(parsed[1], "A")
        self.assertEqual(parsed[3], "C或D")

    def test_metadata_guards(self) -> None:
        m_ok = classify_pdf_metadata("114_司法四等_執行員_行政法概要_試題.pdf")
        self.assertIsNone(m_ok["excluded_reason"])
        self.assertEqual(m_ok["exam_group"], "司特四等")

        m_essay = classify_pdf_metadata("114_司法四等_法院書記官_行政法概要_試題.pdf")
        self.assertIsNotNone(m_essay["excluded_reason"])

        m_corr = classify_pdf_metadata("111_地方政府_行政法概要__m1_測驗答案.pdf")
        self.assertEqual(m_corr["role"], "corrected_answer")

    def test_builtin_fallback_mode_without_external_skill(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            ext_dir = tdir / "extracted"
            ext_dir.mkdir()
            (ext_dir / "114_地方政府_四等_行政法概要_試題.pdf").write_bytes(b"%PDF-1.4\n%fake\n")
            out_dir = tdir / "upstream_analysis"
            res = run_inventory_and_extract(ext_dir, out_dir, force_builtin=True)
            self.assertEqual(res["mode"], "builtin-pypdf")
            self.assertEqual(res["selected_count"], 1)
            self.assertTrue(Path(res["extraction_path"]).exists())

    def test_as_of_anti_leakage(self) -> None:
        payload = {
            "signals": [
                {"signal_id": "PAST", "published_date": "2024-08-09", "mapped_topic_ids": ["ORG-04"], "weight_hint": 1.0},
                {"signal_id": "FUTURE", "published_date": "2025-12-03", "mapped_topic_ids": ["ORG-04"], "weight_hint": 1.0},
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "signals.json"
            p.write_text(json.dumps(payload), encoding="utf-8")
            res = load_active_signals(p, as_of="2025-11-30")
            self.assertEqual(res["active_count"], 1)
            self.assertEqual(res["filtered_out_count"], 1)

    def test_backtest_lift_and_missing_signals(self) -> None:
        taxonomy = {"topics": [{"topic_id": "T1", "domain": "D1", "label": "高頻"}, {"topic_id": "T2", "domain": "D1", "label": "熱點"}]}
        weights = {
            "weights": {"freq": 0.65, "cycle": 0.0, "spillover": 0.25, "change": 0.10},
            "spillover_exam_weights": {"普考": 1.5},
            "tiers": {"tier_a_top_n": 1, "tier_b_top_n": 2, "tier_c_min_signal_or_spillover": 0.25},
        }
        dataset = {
            "papers": [
                {"year": 113, "exam_group": "地特四等", "is_target": True, "questions": [
                    {"question_id": "113_Q1", "question_number": 1, "primary_topic": "T1", "secondary_topics": [], "stem": "a"},
                ]},
                {"year": 114, "exam_group": "普考", "is_target": False, "questions": [
                    {"question_id": "114P_Q1", "question_number": 1, "primary_topic": "T2", "secondary_topics": [], "stem": "b"},
                ]},
                {"year": 114, "exam_group": "地特四等", "is_target": True, "questions": [
                    {"question_id": "114_Q1", "question_number": 1, "primary_topic": "T1", "secondary_topics": [], "stem": "c"},
                    {"question_id": "114_Q2", "question_number": 2, "primary_topic": "T2", "secondary_topics": [], "stem": "d"},
                ]},
            ]
        }
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            p_ds, p_tax, p_w = tdir / "ds.json", tdir / "tax.json", tdir / "w.json"
            p_ds.write_text(json.dumps(dataset), encoding="utf-8")
            p_tax.write_text(json.dumps(taxonomy), encoding="utf-8")
            p_w.write_text(json.dumps(weights), encoding="utf-8")
            bt = run_backtest(p_ds, p_tax, p_w, None, [113], 114, [114], "2025-11-30")
            self.assertEqual(bt["multi_factor_eval"]["Tier_AB_Coverage"], 1.0)

    def test_resolve_work_dir_per_subject_and_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "subjects"
            wd = resolve_work_dir(None, base, "政治學概要", "地方特考四等")
            self.assertEqual(wd, (base / "政治學概要_地方特考四等").resolve())

            sanitized = resolve_work_dir(None, base, "法學知識 / 英文", "普考:四等")
            self.assertEqual(sanitized, (base / "法學知識_英文_普考_四等").resolve())

            explicit = Path(tmp) / "custom_dir"
            self.assertEqual(
                resolve_work_dir(explicit, base, "政治學概要", "地方特考四等"),
                explicit.resolve(),
            )

            with mock.patch.dict(os.environ, {"EXAM_FORECAST_ROOT": str(base)}):
                env_wd = resolve_work_dir(None, None, "行政法概要", "地方特考四等")
                self.assertEqual(env_wd, (base / "行政法概要_地方特考四等").resolve())

    def test_resolve_config_path_precedence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp) / "subj"
            wd.mkdir(parents=True)

            # Fallback to built-in default when no local config exists
            self.assertEqual(
                resolve_config_path(None, wd, "taxonomy.json", DEFAULT_TAXONOMY),
                DEFAULT_TAXONOMY.resolve(),
            )

            # <work-dir>/taxonomy.json overrides built-in
            root_tax = wd / "taxonomy.json"
            root_tax.write_text("{}", encoding="utf-8")
            self.assertEqual(
                resolve_config_path(None, wd, "taxonomy.json", DEFAULT_TAXONOMY),
                root_tax.resolve(),
            )

            # <work-dir>/config/taxonomy.json overrides <work-dir>/taxonomy.json
            cfg_dir = wd / "config"
            cfg_dir.mkdir()
            cfg_tax = cfg_dir / "taxonomy.json"
            cfg_tax.write_text("{}", encoding="utf-8")
            self.assertEqual(
                resolve_config_path(None, wd, "taxonomy.json", DEFAULT_TAXONOMY),
                cfg_tax.resolve(),
            )

            # Explicit CLI path overrides everything
            explicit = wd / "custom.json"
            explicit.write_text("{}", encoding="utf-8")
            self.assertEqual(
                resolve_config_path(explicit, wd, "taxonomy.json", DEFAULT_TAXONOMY),
                explicit.resolve(),
            )
            self.assertEqual(
                resolve_config_path(None, wd, "weights.json", DEFAULT_WEIGHTS),
                DEFAULT_WEIGHTS.resolve(),
            )

    def test_render_forecast_html_and_cli_render_html(self) -> None:
        forecast = {
            "train_years": [112, 113, 114],
            "spillover_years": [114],
            "as_of": "2026-11-28",
            "weights": {"freq": 0.65, "cycle": 0.0, "spillover": 0.25, "change": 0.1},
            "signal_summary": {"active_count": 1},
            "rankings": [
                {
                    "topic_id": "ORG-01",
                    "label": "行政主體</script><script>alert(1)</script>",
                    "rank": 1,
                    "tier": "A",
                    "score": 0.88,
                    "components": {"S_freq": 1.0, "S_cycle": 0.0, "S_spillover": 0.8, "S_change": 0.0},
                    "raw": {
                        "target_hits": 12,
                        "target_years_active": [112, 113, 114],
                        "spillover_hits": ["114普考#4"],
                        "active_signals": [],
                        "target_examples": ["113_地特四等_Q01"],
                    },
                },
                {
                    "topic_id": "ORG-04",
                    "label": "地方制度法",
                    "rank": 2,
                    "tier": "C",
                    "score": 0.35,
                    "components": {"S_freq": 0.2, "S_cycle": 0.0, "S_spillover": 0.4, "S_change": 0.8},
                    "raw": {
                        "target_hits": 2,
                        "target_years_active": [114],
                        "spillover_hits": ["114原民四等#7"],
                        "active_signals": [{"signal_id": "SIG-1", "title": "地制法修正"}],
                        "target_examples": [],
                    },
                },
            ],
        }
        quiz = {
            "schema_version": 1,
            "questions": [
                {
                    "id": 1,
                    "tags": ["ORG-04"],
                    "source": "新修法演練",
                    "question": "測試題目？",
                    "options": [{"key": "A", "text": "甲"}, {"key": "B", "text": "乙"}],
                    "answer": "B",
                    "explanation": "解析",
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp) / "政治學概要_地方特考四等"
            (wd / "outputs").mkdir(parents=True)
            fc_path = wd / "outputs" / "forecast_115.json"
            fc_path.write_text(json.dumps(forecast, ensure_ascii=False), encoding="utf-8")

            # Without quiz: quiz tab should be hidden
            no_quiz_html = wd / "outputs" / "no_quiz.html"
            render_forecast_html(forecast, 115, no_quiz_html, subject="政治學概要", target_exam="地方特考四等")
            html_no_quiz = no_quiz_html.read_text(encoding="utf-8")
            self.assertIn('class="tab-btn hidden" role="tab" aria-selected="false" data-tab="quiz"', html_no_quiz)
            self.assertNotIn("</script><script>alert(1)</script>", html_no_quiz)
            self.assertIn("themeToggleBtn", html_no_quiz)

            # With quiz via cli render-html
            quiz_path = wd / "outputs" / "practice_quiz_115.json"
            quiz_path.write_text(json.dumps(quiz, ensure_ascii=False), encoding="utf-8")
            rc = cli_main([
                "render-html",
                "--work-dir", str(wd),
                "--subject", "政治學概要",
                "--target-exam", "地方特考四等",
                "--target-year", "115",
            ])
            self.assertEqual(rc, 0)
            out_html = (wd / "outputs" / "forecast_115_report.html").read_text(encoding="utf-8")
            self.assertIn("考前擬真單選實戰", out_html)
            self.assertIn("測試題目？", out_html)
            self.assertIn("forecast_115_checked_", out_html)


if __name__ == "__main__":
    unittest.main()
