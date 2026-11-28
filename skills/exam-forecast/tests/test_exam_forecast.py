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

from annotator import annotate_dataset  # noqa: E402
from backtest import run_backtest  # noqa: E402
from cli import DEFAULT_TAXONOMY, DEFAULT_WEIGHTS, main as cli_main, resolve_config_path, resolve_work_dir  # noqa: E402
from html_reporter import render_forecast_html  # noqa: E402
from ingest import classify_pdf_metadata, run_inventory_and_extract  # noqa: E402
from parse_mcq import (  # noqa: E402
    build_mcq_dataset,
    build_statute_regex,
    extract_citations,
    extract_law_names_from_taxonomy,
    normalize_moex_text,
    parse_answer_sheet,
    parse_mcq_questions,
)
from profile import load_subject_profile  # noqa: E402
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

    def test_init_subject_archetypes_and_profile_merge(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "subjects"
            rc = cli_main([
                "init-subject",
                "--subject", "行政學",
                "--target-exam", "高考三級",
                "--archetype", "mixed_mcq",
                "--base-dir", str(base),
            ])
            self.assertEqual(rc, 0)
            wd = (base / "行政學_高考三級").resolve()
            self.assertTrue((wd / "config" / "profile.json").is_file())
            self.assertTrue((wd / "config" / "weights.json").is_file())
            self.assertTrue((wd / "signals" / "change_signals.json").is_file())

            weights = json.loads((wd / "config" / "weights.json").read_text(encoding="utf-8"))
            self.assertEqual(weights["weights"]["cycle"], 0.15)

            prof_path = wd / "config" / "profile.json"
            prof_raw = json.loads(prof_path.read_text(encoding="utf-8"))
            self.assertNotIn("三等", prof_raw["ingestion"]["exclude_keywords"])
            self.assertNotIn("申論", prof_raw["ingestion"]["exclude_keywords"])

            # Partial override should deep-merge cleanly over archetype defaults
            prof_path.write_text(
                json.dumps({
                    "archetype": "mixed_mcq",
                    "subject": "行政學",
                    "target_exam": "高考三級",
                    "parsing": {"extra_statute_names": ["預算法"]},
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            merged, found = load_subject_profile(wd)
            self.assertIsNotNone(found)
            self.assertEqual(merged["parsing"]["extra_statute_names"], ["預算法"])
            self.assertEqual(merged["terminology"]["signal_card_short"], "變動紅燈")

    def test_mixed_essay_and_25_mcq_paper_auto_count(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            profile, _ = load_subject_profile(archetype="mixed_mcq")
            profile["ingestion"]["target_keywords"] = ["高考三級", "高考"]
            profile["ingestion"]["target_group_label"] = "高考三級"

            mixed_q_text = (
                "114年公務人員高等考試三級考試試題\n"
                "甲、申論題部分：\n"
                "1. 請說明新公共管理的核心主張與對我國政府改造之影響。\n"
                "2. 何謂公私協力夥伴關係（PPP）？試舉例說明。\n"
                "乙、測驗題部分：\n"
            ) + "".join(
                f"{i} 關於新公共管理與黑堡宣言第{i}題之比較，下列何者正確？\n(A)選項甲 (B)選項乙 (C)選項丙 (D)選項丁\n"
                for i in range(1, 26)
            )
            mixed_ans_text = (
                "題號 " + " ".join(f"第{i}題" for i in range(1, 26)) + "\n"
                "答案 " + " ".join("A" for _ in range(25)) + "\n"
            )
            pukao_q_text = "".join(
                f"{i} 普考行政學第{i}題測驗題幹內容為何？\n(A)甲 (B)乙 (C)丙 (D)丁\n"
                for i in range(1, 51)
            )
            pukao_ans_text = (
                "題號 " + " ".join(f"第{i}題" for i in range(1, 51)) + "\n"
                "答案 " + " ".join("B" for _ in range(50)) + "\n"
            )

            ext_path = wd / "extraction.json"
            sel_path = wd / "selection.json"
            out_path = wd / "mcq_dataset.json"

            ext_path.write_text(json.dumps({
                "documents": [
                    {"sha256": "h_mq", "pages": [{"page": 1, "text": mixed_q_text}]},
                    {"sha256": "h_ma", "pages": [{"page": 1, "text": mixed_ans_text}]},
                    {"sha256": "h_pq", "pages": [{"page": 1, "text": pukao_q_text}]},
                    {"sha256": "h_pa", "pages": [{"page": 1, "text": pukao_ans_text}]},
                ]
            }, ensure_ascii=False), encoding="utf-8")
            sel_path.write_text(json.dumps({
                "target_keyword": "高考",
                "profile": profile,
                "selected_sources": [
                    {"path": str(wd / "nonexistent_ma.pdf"), "relative_path": "114_高考三級_行政學_答案.pdf", "sha256": "h_ma"},
                    {"path": str(wd / "nonexistent_mq.pdf"), "relative_path": "114_高考三級_行政學_試題.pdf", "sha256": "h_mq"},
                    {"path": str(wd / "nonexistent_pa.pdf"), "relative_path": "114_普考_行政學概要_答案.pdf", "sha256": "h_pa"},
                    {"path": str(wd / "nonexistent_pq.pdf"), "relative_path": "114_普考_行政學概要_試題.pdf", "sha256": "h_pq"},
                ],
            }, ensure_ascii=False), encoding="utf-8")

            ds = build_mcq_dataset(ext_path, sel_path, out_path, expected_questions_per_paper="auto")
            self.assertEqual(ds["paper_count"], 2)
            self.assertEqual(ds["validation_issue_count"], 0)
            by_group = {p["exam_group"]: p for p in ds["papers"]}
            self.assertTrue(by_group["高考三級"]["is_mixed_paper"])
            self.assertEqual(by_group["高考三級"]["expected_count"], 25)
            self.assertEqual(by_group["高考三級"]["parsed_count"], 25)
            self.assertIn("新公共管理", by_group["高考三級"]["questions"][0]["stem"])
            self.assertFalse(by_group["普考"]["is_mixed_paper"])
            self.assertEqual(by_group["普考"]["expected_count"], 50)

    def test_passage_group_inheritance_and_clean_option_d(self) -> None:
        page = (
            "1 下列何者屬於傳統公共行政時期之代表學者？\n"
            "(A)威爾遜 (B)韋伯 (C)泰勒 (D)歐斯朋\n"
            "請依下文回答第2題至第3題：\n"
            "某國中央銀行宣布調升重貼現率並於公開市場賣出公債。\n"
            "2 承上題組，該國中央銀行採取之貨幣政策效果如下圖所示，下列何者正確？\n"
            "(A)利率上升 (B)利率下降 (C)貨幣供給增加 (D)投資增加\n"
            "3 承上題組，若短期內物價下降，此舉最可能抑制何種現象？\n"
            "(A)停滯性通膨 (B)需求拉動型通膨 (C)通貨緊縮 (D)流動性陷阱\n"
        )
        qs = parse_mcq_questions([page], expected_total=3)
        self.assertEqual(len(qs), 3)
        self.assertEqual(qs[0]["options"]["D"], "歐斯朋")
        self.assertIn("重貼現率", qs[1]["passage_context"])
        self.assertEqual(qs[1]["passage_range"], [2, 3])
        self.assertIn("重貼現率", qs[2]["passage_context"])
        self.assertIn("references_figure_or_table", qs[1].get("warnings", []))

    def test_dynamic_statute_injection_and_core_keywords(self) -> None:
        taxonomy = {
            "topics": [
                {
                    "topic_id": "LAW-CON",
                    "domain": "商事與民法",
                    "label": "消費者保護法七日猶豫期",
                    "statutes": ["消費者保護法第19條"],
                    "core_keywords": ["通訊交易", "七日解除權"],
                    "keywords": ["退貨"],
                },
                {
                    "topic_id": "POL-SYS",
                    "domain": "政治制度",
                    "label": "選舉制度與政黨體系",
                    "statutes": [],
                    "core_keywords": ["杜瓦傑法則"],
                    "keywords": ["兩黨制", "單一選區"],
                    "negative_keywords": ["比例代表制"],
                },
            ]
        }
        extra_laws = extract_law_names_from_taxonomy(taxonomy)
        self.assertIn("消費者保護法", extra_laws)
        custom_re = build_statute_regex(extra_laws)
        cites = extract_citations("依消費者保護法第19條規定，通訊交易消費者得於收受商品後七日內退回。", statute_re=custom_re)
        self.assertIn("消費者保護法第19條", cites["statutes"])

        dataset = {
            "papers": [{
                "paper_id": "114_普考",
                "year": 114,
                "exam_group": "普考",
                "is_target": True,
                "questions": [
                    {
                        "question_id": "114_普考_Q01",
                        "question_number": 1,
                        "stem": "依消費者保護法第19條規定，網購商品得於幾日內解除契約？",
                        "options": {"A": "3日", "B": "7日", "C": "10日", "D": "15日"},
                        "citations": cites,
                    },
                    {
                        "question_id": "114_普考_Q02",
                        "question_number": 2,
                        "stem": "下列何者符合杜瓦傑法則對單一選區相對多數決之推論？",
                        "options": {"A": "兩黨制", "B": "多黨制", "C": "一黨專政", "D": "聯合內閣"},
                        "citations": {"statutes": []},
                    },
                ],
            }]
        }
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            p_ds, p_tax, p_out = td / "ds.json", td / "tax.json", td / "ann.json"
            p_ds.write_text(json.dumps(dataset, ensure_ascii=False), encoding="utf-8")
            p_tax.write_text(json.dumps(taxonomy, ensure_ascii=False), encoding="utf-8")
            res = annotate_dataset(p_ds, p_tax, p_out)
            self.assertEqual(res["stats"]["high"], 2)
            ann = json.loads(p_out.read_text(encoding="utf-8"))
            self.assertEqual(ann["papers"][0]["questions"][0]["primary_topic"], "LAW-CON")
            self.assertEqual(ann["papers"][0]["questions"][1]["primary_topic"], "POL-SYS")

    def test_theory_terminology_and_cycle_html_card(self) -> None:
        profile, _ = load_subject_profile(archetype="theory_mcq")
        forecast = {
            "train_years": [112, 113, 114],
            "spillover_years": [114],
            "as_of": "2026-11-28",
            "weights": {"freq": 0.60, "cycle": 0.15, "spillover": 0.20, "change": 0.05},
            "signal_summary": {"active_count": 1},
            "rankings": [{
                "topic_id": "ADM-01",
                "label": "新公共管理與新公共服務",
                "rank": 1,
                "tier": "C",
                "score": 0.72,
                "components": {"S_freq": 0.5, "S_cycle": 0.8, "S_spillover": 0.6, "S_change": 0.5},
                "raw": {
                    "target_hits": 4,
                    "target_years_active": [112, 113],
                    "spillover_hits": ["114高考三級#2"],
                    "active_signals": [{"signal_id": "SIG-TREND-1", "title": "數位治理白皮書"}],
                    "target_examples": [],
                },
            }],
        }
        with tempfile.TemporaryDirectory() as tmp:
            out_html = Path(tmp) / "theory.html"
            render_forecast_html(
                forecast,
                115,
                out_html,
                subject="行政學概要",
                target_exam="普通考試",
                terminology=profile["terminology"],
            )
            text = out_html.read_text(encoding="utf-8")
            self.assertIn("隔年輪考週期 (cycle)", text)
            self.assertIn("只看有近期變動／時事訊號", text)
            self.assertNotIn("只看有新修法／判決訊號", text)

    def _build_composite_50q_fixture(self) -> tuple[str, str]:
        q_lines: list[str] = []
        for i in range(1, 16):
            q_lines.append(
                f"{i} 依憲法增修條文第{i}條意旨，關於憲法基本權之保障，下列何者正確？\n"
                "(A)甲 (B)乙 (C)丙 (D)丁\n"
            )
        for i in range(16, 31):
            q_lines.append(
                f"{i} 依民法及刑法第{i}條規定，關於法律適用與權利義務，下列何者正確？\n"
                "(A)甲 (B)乙 (C)丙 (D)丁\n"
            )
        for i in range(31, 51):
            q_lines.append(
                f"{i} The municipal council decided to implement an innovative recycling policy to reduce urban waste.\n"
                "(A)enhance (B)abandon (C)postpone (D)ignore\n"
            )
        ans_text = (
            "題號 " + " ".join(f"第{i}題" for i in range(1, 51)) + "\n"
            "答案 " + " ".join("ABCD"[i % 4] for i in range(50)) + "\n"
        )
        return "".join(q_lines), ans_text

    def test_composite_paper_question_range_slicing(self) -> None:
        q_text, ans_text = self._build_composite_50q_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            profile, _ = load_subject_profile(archetype="law_mcq")
            profile["ingestion"]["target_keywords"] = ["地方"]
            profile["ingestion"]["target_group_label"] = "地特三等"
            profile["parsing"]["question_range_rules"] = [
                {"keywords": ["英文"], "match_mode": "any", "start": 1, "end": 30}
            ]

            ext_path = wd / "extraction.json"
            sel_path = wd / "selection.json"
            out_path = wd / "mcq_dataset.json"
            ext_path.write_text(json.dumps({
                "documents": [
                    {"sha256": "hq", "pages": [{"page": 1, "text": q_text}]},
                    {"sha256": "ha", "pages": [{"page": 1, "text": ans_text}]},
                ]
            }, ensure_ascii=False), encoding="utf-8")
            sel_path.write_text(json.dumps({
                "target_keyword": "地方",
                "profile": profile,
                "selected_sources": [
                    {"path": str(wd / "a.pdf"), "relative_path": "114_地方三等_法學知識與英文_答案.pdf", "sha256": "ha"},
                    {"path": str(wd / "q.pdf"), "relative_path": "114_地方三等_法學知識與英文_試題.pdf", "sha256": "hq"},
                ],
            }, ensure_ascii=False), encoding="utf-8")

            ds = build_mcq_dataset(ext_path, sel_path, out_path, expected_questions_per_paper="auto")
            self.assertEqual(ds["paper_count"], 1)
            self.assertEqual(ds["validation_issue_count"], 0)
            paper = ds["papers"][0]
            self.assertEqual(paper["slice_range"], [1, 30])
            self.assertEqual(paper["expected_count"], 30)
            self.assertEqual(paper["parsed_count"], 30)
            self.assertEqual(paper["questions"][0]["question_number"], 1)
            self.assertEqual(paper["questions"][-1]["question_number"], 30)
            self.assertEqual(paper["questions"][0]["answer"], "A")
            self.assertEqual(paper["questions"][29]["answer"], "B")

    def test_composite_paper_wrong_slice_triggers_english_warning(self) -> None:
        q_text, ans_text = self._build_composite_50q_fixture()
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            profile, _ = load_subject_profile(archetype="law_mcq")
            profile["parsing"]["question_range_rules"] = [
                {"keywords": ["英文"], "match_mode": "any", "start": 31, "end": 45}
            ]

            ext_path = wd / "extraction.json"
            sel_path = wd / "selection.json"
            out_path = wd / "mcq_dataset.json"
            ext_path.write_text(json.dumps({
                "documents": [
                    {"sha256": "hq", "pages": [{"page": 1, "text": q_text}]},
                    {"sha256": "ha", "pages": [{"page": 1, "text": ans_text}]},
                ]
            }, ensure_ascii=False), encoding="utf-8")
            sel_path.write_text(json.dumps({
                "target_keyword": "地方",
                "profile": profile,
                "selected_sources": [
                    {"path": str(wd / "a.pdf"), "relative_path": "114_地方三等_法學知識與英文_答案.pdf", "sha256": "ha"},
                    {"path": str(wd / "q.pdf"), "relative_path": "114_地方三等_法學知識與英文_試題.pdf", "sha256": "hq"},
                ],
            }, ensure_ascii=False), encoding="utf-8")

            ds = build_mcq_dataset(ext_path, sel_path, out_path, expected_questions_per_paper="auto")
            self.assertEqual(ds["validation_issue_count"], 1)
            issue = ds["validation_issues"][0]
            self.assertIn("suspect_wrong_section_slice", issue)
            self.assertGreaterEqual(len(issue["suspect_wrong_section_slice"]), 2)
            self.assertEqual(ds["papers"][0]["status"], "needs_manual_check")

    def test_hash_filename_paper_code_split_and_header_slice(self) -> None:
        q_body, ans_body = self._build_composite_50q_fixture()
        q_3301 = "科 目：法學知識與英文（包括中華民國憲法、法學緒論、英文）\n代號：3301\n" + q_body
        q_3401 = "科 目：法學知識與英文（包括中華民國憲法、法學緒論、英文）\n代號：3401\n" + q_body
        a_3301 = "試題代號：3301\n" + ans_body
        a_3401 = "試題代號：3401\n題號 " + " ".join(f"第{i}題" for i in range(1, 51)) + "\n答案 " + " ".join("D" for _ in range(50)) + "\n"

        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            profile, _ = load_subject_profile(archetype="law_mcq")
            profile["ingestion"]["target_keywords"] = ["地方"]
            profile["ingestion"]["target_group_label"] = "地特三四等"
            profile["parsing"]["question_range_rules"] = [
                {"keywords": ["法學知識與英文"], "match_mode": "any", "start": 1, "end": 30}
            ]
            ext_path = wd / "extraction.json"
            sel_path = wd / "selection.json"
            out_path = wd / "mcq_dataset.json"
            ext_path.write_text(json.dumps({
                "documents": [
                    {"sha256": "hq33", "pages": [{"page": 1, "text": q_3301}]},
                    {"sha256": "hq34", "pages": [{"page": 1, "text": q_3401}]},
                    {"sha256": "ha33", "pages": [{"page": 1, "text": a_3301}]},
                    {"sha256": "ha34", "pages": [{"page": 1, "text": a_3401}]},
                ]
            }, ensure_ascii=False), encoding="utf-8")
            sel_path.write_text(json.dumps({
                "target_keyword": "地方",
                "profile": profile,
                "selected_sources": [
                    {"path": str(wd / "a1.pdf"), "relative_path": "114_114年地方考試_地方_871805_測驗答案.pdf", "sha256": "ha33"},
                    {"path": str(wd / "a2.pdf"), "relative_path": "114_114年地方考試_地方_6b6df0_測驗答案.pdf", "sha256": "ha34"},
                    {"path": str(wd / "q1.pdf"), "relative_path": "114_114年地方考試_地方政府_15d0c0_試題.pdf", "sha256": "hq33"},
                    {"path": str(wd / "q2.pdf"), "relative_path": "114_114年地方考試_地方政府_3281d6_試題.pdf", "sha256": "hq34"},
                ],
            }, ensure_ascii=False), encoding="utf-8")

            ds = build_mcq_dataset(ext_path, sel_path, out_path, expected_questions_per_paper="auto")
            self.assertEqual(ds["paper_count"], 2)
            self.assertEqual(ds["validation_issue_count"], 0)
            by_id = {p["paper_id"]: p for p in ds["papers"]}
            self.assertIn("114_地特三四等_3301", by_id)
            self.assertIn("114_地特三四等_3401", by_id)
            self.assertEqual(by_id["114_地特三四等_3301"]["parsed_count"], 30)
            self.assertEqual(by_id["114_地特三四等_3301"]["questions"][0]["answer"], "A")
            self.assertEqual(by_id["114_地特三四等_3401"]["questions"][0]["answer"], "D")


if __name__ == "__main__":
    unittest.main()
