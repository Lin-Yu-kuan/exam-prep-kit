"""Unit tests for the mcq-playbook skill."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from cli import main as cli_main  # noqa: E402
from compiler import build_handbook  # noqa: E402
from packer import extract_packs  # noqa: E402
from validator import validate_all, validate_card  # noqa: E402


def _sample_forecast() -> dict:
    return {
        "train_years": [112, 113],
        "spillover_years": [114],
        "as_of": "2026-11-28",
        "rankings": [
            {
                "topic_id": "ORG-02",
                "domain": "行政組織",
                "label": "管轄權、委任、委託與委辦區分",
                "rank": 1,
                "tier": "A",
                "score": 0.9,
                "components": {"S_freq": 0.9, "S_cycle": 0.0, "S_spillover": 0.8, "S_change": 0.0},
                "raw": {"active_signals": []},
            },
            {
                "topic_id": "APA-11",
                "domain": "行政程序",
                "label": "行政程序之送達、期日期間與陳情",
                "rank": 2,
                "tier": "B",
                "score": 0.5,
                "components": {"S_freq": 0.5, "S_cycle": 0.0, "S_spillover": 0.4, "S_change": 0.0},
                "raw": {"active_signals": []},
            },
            {
                "topic_id": "ORG-04",
                "domain": "地方制度",
                "label": "地方制度法與地方自治",
                "rank": 3,
                "tier": "C",
                "score": 0.3,
                "components": {"S_freq": 0.2, "S_cycle": 0.0, "S_spillover": 0.3, "S_change": 0.7},
                "raw": {
                    "active_signals": [
                        {
                            "signal_id": "SIG-TEST-01",
                            "title": "地方制度法修法（停職停薪）",
                            "published_date": "2025-12-03",
                            "effective_weight": 1.0,
                        }
                    ]
                },
            },
        ],
    }


def _sample_dataset() -> dict:
    return {
        "papers": [
            {
                "paper_id": "112_地特四等",
                "year": 112,
                "exam_group": "地特四等",
                "is_target": True,
                "questions": [
                    {
                        "question_id": "112_地特四等_Q09",
                        "question_number": 9,
                        "year": 112,
                        "exam_group": "地特四等",
                        "is_target": True,
                        "primary_topic": "ORG-02",
                        "secondary_topics": [],
                        "stem": "行政機關將權限委託不相隸屬機關辦理，稱為何者？",
                        "options": {"A": "委任", "B": "委託", "C": "委辦", "D": "職務協助"},
                        "answer": "B",
                    }
                ],
            },
            {
                "paper_id": "113_地特四等",
                "year": 113,
                "exam_group": "地特四等",
                "is_target": True,
                "questions": [
                    {
                        "question_id": "113_地特四等_Q10",
                        "question_number": 10,
                        "year": 113,
                        "exam_group": "地特四等",
                        "is_target": True,
                        "primary_topic": "ORG-02",
                        "secondary_topics": [],
                        "stem": "甲機關委任所屬下級乙機關辦理業務，訴願管轄為何？",
                        "options": {"A": "甲機關", "B": "乙機關", "C": "行政院", "D": "總統府"},
                        "answer": "A",
                    },
                    {
                        "question_id": "113_地特四等_Q20",
                        "question_number": 20,
                        "year": 113,
                        "exam_group": "地特四等",
                        "is_target": True,
                        "primary_topic": "APA-11",
                        "secondary_topics": [],
                        "stem": "寄存送達何時發生效力？",
                        "options": {"A": "寄存之日", "B": "領取之日", "C": "經十日", "D": "隔日"},
                        "answer": "A",
                    },
                ],
            },
            {
                "paper_id": "114_原民四等",
                "year": 114,
                "exam_group": "原民四等",
                "is_target": False,
                "questions": [
                    {
                        "question_id": "114_原民四等_Q10",
                        "question_number": 10,
                        "year": 114,
                        "exam_group": "原民四等",
                        "is_target": False,
                        "primary_topic": "ORG-02",
                        "secondary_topics": [],
                        "stem": "縣政府交由鄉公所辦理非屬該鄉事務，屬何性質？",
                        "options": {"A": "委任", "B": "委託", "C": "委辦", "D": "職務協助"},
                        "answer": "C",
                    },
                    {
                        "question_id": "114_原民四等_Q26",
                        "question_number": 26,
                        "year": 114,
                        "exam_group": "原民四等",
                        "is_target": False,
                        "primary_topic": "ORG-04",
                        "secondary_topics": [],
                        "stem": "關於地方首長停職薪給，依新法下列何者正確？",
                        "options": {"A": "領半薪", "B": "一律停發", "C": "全額發給", "D": "議會決定"},
                        "answer": "B",
                    },
                ],
            },
        ]
    }


def _sample_signals() -> dict:
    return {
        "signals": [
            {
                "signal_id": "SIG-TEST-01",
                "type": "statute_amendment",
                "title": "地方制度法修法（停職停薪）",
                "published_date": "2025-12-03",
                "effective_date": "2025-12-05",
                "mapped_topic_ids": ["ORG-04"],
                "mapped_articles": ["地方制度法"],
                "source_url": "https://www.moi.gov.tw/",
            }
        ]
    }


def _valid_tree_card() -> dict:
    return {
        "schema_version": 1,
        "topic_id": "ORG-02",
        "topic_label": "管轄權、委任、委託與委辦區分",
        "domain": "行政組織",
        "tier": "A",
        "rank": 1,
        "score": 0.9,
        "card_type": "decision_tree",
        "triage_reason": "行為定性與訴願歸屬高度分支化，適合決策樹。",
        "triggers": ["交由辦理", "委任", "委辦", "訴願管轄"],
        "mermaid_tree": 'flowchart TD\n  A["是否同一行政主體?"] -- "否" --> B["委辦"]\n  A -- "是" --> C["權限委任或委託"]',
        "quick_matrix": {
            "title": "訴願管轄對照",
            "headers": ["類型", "訴願機關"],
            "rows": [["委任", "受委任機關直接上級"], ["委辦", "受委辦機關直接上級"]],
        },
        "signal_alerts": [],
        "supplement_rules": ["權限移轉須法規依據並公告刊登公報。"],
        "trap_radar": [
            {
                "trap_name": "縣交鄉誤選委任",
                "distractor_pattern": "以縣政府委請鄉公所誘答為權限委任",
                "counter_rule": "不同公法人一律選委辦",
                "evidence_qids": ["114_原民四等_Q10"],
            },
            {
                "trap_name": "委任訴願找錯機關",
                "distractor_pattern": "寫成向受委任機關自己提訴願",
                "counter_rule": "應向受委任機關之直接上級（原委任機關）提起",
                "evidence_qids": ["113_地特四等_Q10"],
            },
        ],
        "noise_questions": [],
        "dry_run": [
            {
                "question_id": "113_地特四等_Q10",
                "summary": "甲機關委任下級乙機關辦理業務之訴願管轄",
                "path_taken": "速殺表（權限委任 → 找受委任機關之直接上級甲機關）",
                "predicted_answer": "A",
                "official_answer": "A",
                "passed": True,
                "note": "符合陷阱2反制規則",
            },
            {
                "question_id": "114_原民四等_Q10",
                "summary": "縣政府交鄉公所辦理事務",
                "path_taken": "不同行政主體 -> 委辦",
                "predicted_answer": "C",
                "official_answer": "C",
                "passed": True,
                "note": "符合陷阱1反制規則",
            },
        ],
    }


class TestMcqPlaybook(unittest.TestCase):
    def _setup_nested_workdir(self, root: Path) -> Path:
        wd = root / "work"
        (wd / "outputs").mkdir(parents=True)
        (wd / "structured").mkdir(parents=True)
        (wd / "signals").mkdir(parents=True)
        (wd / "outputs" / "forecast_115.json").write_text(
            json.dumps(_sample_forecast(), ensure_ascii=False), encoding="utf-8"
        )
        (wd / "structured" / "mcq_annotated.json").write_text(
            json.dumps(_sample_dataset(), ensure_ascii=False), encoding="utf-8"
        )
        (wd / "signals" / "change_signals.json").write_text(
            json.dumps(_sample_signals(), ensure_ascii=False), encoding="utf-8"
        )
        return wd

    def test_extract_packs_nested_and_flat(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested_wd = self._setup_nested_workdir(root)
            out_dir = root / "playbook_nested"
            res = extract_packs(nested_wd, out_dir)
            self.assertEqual(res["pack_count"], 3)
            self.assertEqual(res["topic_ids"], ["ORG-02", "APA-11", "ORG-04"])

            org02 = json.loads((out_dir / "packs" / "ORG-02.json").read_text(encoding="utf-8"))
            self.assertEqual(org02["suggested_card_type"], "decision_tree")
            self.assertEqual(len(org02["history_questions"]), 1)
            self.assertEqual(org02["history_questions"][0]["question_id"], "112_地特四等_Q09")
            self.assertEqual(len(org02["validation_questions"]), 2)
            self.assertEqual(
                [q["question_id"] for q in org02["validation_questions"]],
                ["113_地特四等_Q10", "114_原民四等_Q10"],
            )

            apa11 = json.loads((out_dir / "packs" / "APA-11.json").read_text(encoding="utf-8"))
            self.assertEqual(apa11["suggested_card_type"], "matrix_card")

            org04 = json.loads((out_dir / "packs" / "ORG-04.json").read_text(encoding="utf-8"))
            self.assertEqual(org04["suggested_card_type"], "signal_alert")
            self.assertEqual(org04["active_signals"][0]["mapped_articles"], ["地方制度法"])

            flat_wd = root / "flat"
            flat_wd.mkdir()
            (flat_wd / "forecast_115.json").write_text(
                json.dumps(_sample_forecast(), ensure_ascii=False), encoding="utf-8"
            )
            (flat_wd / "mcq_annotated.json").write_text(
                json.dumps(_sample_dataset(), ensure_ascii=False), encoding="utf-8"
            )
            flat_res = extract_packs(flat_wd, root / "playbook_flat", topics=["ORG-02"])
            self.assertEqual(flat_res["pack_count"], 1)

    def test_validator_rules_and_error_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wd = self._setup_nested_workdir(root)
            out_dir = root / "playbook"
            extract_packs(wd, out_dir)

            org02_pack = json.loads((out_dir / "packs" / "ORG-02.json").read_text(encoding="utf-8"))
            org04_pack = json.loads((out_dir / "packs" / "ORG-04.json").read_text(encoding="utf-8"))

            valid_card = _valid_tree_card()
            ok_res = validate_card(valid_card, pack=org02_pack)
            self.assertTrue(ok_res["ok"], ok_res["errors"])

            # 1. Missing mermaid_tree on decision_tree
            bad_tree = dict(valid_card, mermaid_tree="")
            res1 = validate_card(bad_tree, pack=org02_pack)
            self.assertFalse(res1["ok"])
            self.assertTrue(any("mermaid_tree" in e for e in res1["errors"]))

            # 2. HTML <br> tag inside mermaid_tree
            bad_html = dict(valid_card, mermaid_tree='flowchart TD\n  A["line1<br>line2"] --> B["end"]')
            res2 = validate_card(bad_html, pack=org02_pack)
            self.assertFalse(res2["ok"])
            self.assertTrue(any("HTML tags" in e for e in res2["errors"]))

            # 3. Missing signal_alerts when pack has active_signals
            missing_sig_card = {
                "schema_version": 1,
                "topic_id": "ORG-04",
                "topic_label": "地方制度法與地方自治",
                "domain": "地方制度",
                "tier": "C",
                "rank": 3,
                "score": 0.3,
                "card_type": "matrix_card",
                "triage_reason": "test",
                "triggers": ["地方首長停職"],
                "quick_matrix": {"title": "t", "headers": ["項目", "結論"], "rows": [["停職", "停發"]]},
                "signal_alerts": [],
                "trap_radar": [
                    {"trap_name": "t1", "distractor_pattern": "p1", "counter_rule": "c1", "evidence_qids": []},
                    {"trap_name": "t2", "distractor_pattern": "p2", "counter_rule": "c2", "evidence_qids": []},
                ],
                "dry_run": [
                    {
                        "question_id": "114_原民四等_Q26",
                        "summary": "停職薪給",
                        "path_taken": "新法一律停發",
                        "predicted_answer": "B",
                        "official_answer": "B",
                        "passed": True,
                        "note": "",
                    }
                ],
            }
            res3 = validate_card(missing_sig_card, pack=org04_pack)
            self.assertFalse(res3["ok"])
            self.assertTrue(any("active_signals" in e for e in res3["errors"]))

            # 4. Official answer mismatch & lying passed flag
            bad_ans = dict(valid_card)
            bad_ans["dry_run"] = [
                {
                    "question_id": "114_原民四等_Q10",
                    "summary": "test",
                    "path_taken": "test",
                    "predicted_answer": "A",
                    "official_answer": "A",
                    "passed": True,
                    "note": "",
                }
            ]
            res4 = validate_card(bad_ans, pack=org02_pack)
            self.assertFalse(res4["ok"])
            self.assertTrue(any("official_answer mismatch" in e for e in res4["errors"]))

            # 5. Low accuracy
            low_acc = dict(valid_card)
            low_acc["dry_run"] = [
                {
                    "question_id": "114_原民四等_Q10",
                    "summary": "test",
                    "path_taken": "wrong",
                    "predicted_answer": "A",
                    "official_answer": "C",
                    "passed": False,
                    "note": "",
                }
            ]
            res5 = validate_card(low_acc, pack=org02_pack)
            self.assertFalse(res5["ok"])
            self.assertTrue(any("below minimum" in e for e in res5["errors"]))

            # 6. Quality Gate: trivial Mermaid tree (< 2 edges)
            trivial_tree = dict(valid_card, mermaid_tree='flowchart TD\n  A["單一節點"] --> B["終點"]')
            res6 = validate_card(trivial_tree, pack=org02_pack)
            self.assertFalse(res6["ok"])
            self.assertTrue(any("at least 2 directed edges" in e for e in res6["errors"]))

            # 7. Quality Gate: fabricated evidence_qids
            fake_ev = dict(valid_card)
            fake_ev["trap_radar"] = [
                {
                    "trap_name": "t1",
                    "distractor_pattern": "p1",
                    "counter_rule": "c1",
                    "evidence_qids": ["999_不存在_Q99"],
                },
                valid_card["trap_radar"][1],
            ]
            res7 = validate_card(fake_ev, pack=org02_pack)
            self.assertFalse(res7["ok"])
            self.assertTrue(any("does not exist in pack" in e for e in res7["errors"]))

            # 8. Quality Gate: noise_questions overlapping dry_run
            overlap_noise = dict(valid_card, noise_questions=[{"question_id": "114_原民四等_Q10", "reason": "overlap"}])
            res8 = validate_card(overlap_noise, pack=org02_pack)
            self.assertFalse(res8["ok"])
            self.assertTrue(any("also listed in noise_questions" in e for e in res8["errors"]))

            # 9. Quality Gate: insufficient dry_run coverage
            short_dr = dict(valid_card, dry_run=[valid_card["dry_run"][0]])
            res9 = validate_card(short_dr, pack=org02_pack, min_dry_run=4)
            self.assertFalse(res9["ok"])
            self.assertTrue(any("fewer than required minimum" in e for e in res9["errors"]))

    def test_cli_end_to_end_and_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wd = self._setup_nested_workdir(root)
            out_dir = root / "playbook"

            rc1 = cli_main(["extract-pack", "--work-dir", str(wd), "--out-dir", str(out_dir), "--topics", "ORG-02"])
            self.assertEqual(rc1, 0)

            (out_dir / "cards" / "ORG-02.json").write_text(
                json.dumps(_valid_tree_card(), ensure_ascii=False, indent=2), encoding="utf-8"
            )

            rc2 = cli_main(["validate", "--out-dir", str(out_dir)])
            self.assertEqual(rc2, 0)

            val_summary = validate_all(out_dir)
            self.assertTrue(val_summary["ok"])
            self.assertEqual(val_summary["passed_cards"], 1)

            rc3 = cli_main(
                ["build", "--out-dir", str(out_dir), "--subject", "行政法概要", "--target-exam", "115地特四等"]
            )
            self.assertEqual(rc3, 0)

            md_text = (out_dir / "playbook_handbook.md").read_text(encoding="utf-8")
            html_text = (out_dir / "playbook_handbook.html").read_text(encoding="utf-8")
            self.assertIn("```mermaid", md_text)
            self.assertIn("ORG-02", md_text)
            self.assertIn('class="mermaid"', html_text)
            self.assertIn("quizToggle", html_text)
            self.assertIn("themeToggleBtn", html_text)
            self.assertIn("toggleCardDone", html_text)
            self.assertIn("undoneFilterBtn", html_text)

    def test_multi_credit_and_bonus_answers_validation(self) -> None:
        pack = {
            "topic_id": "T-MULTI",
            "active_signals": [],
            "validation_questions": [
                {"question_id": "Q1", "answer": "C或D"},
                {"question_id": "Q2", "answer": "一律給分"},
            ],
            "history_questions": [],
        }
        base_card = {
            "schema_version": 1,
            "topic_id": "T-MULTI",
            "topic_label": "更正答案驗證測試",
            "domain": "測試",
            "tier": "A",
            "rank": 1,
            "score": 0.9,
            "card_type": "matrix_card",
            "triage_reason": "test",
            "triggers": ["關鍵字"],
            "quick_matrix": {"title": "t", "headers": ["A", "B"], "rows": [["1", "2"]]},
            "trap_radar": [
                {"trap_name": "t1", "distractor_pattern": "p1", "counter_rule": "c1", "evidence_qids": ["Q1"]},
                {"trap_name": "t2", "distractor_pattern": "p2", "counter_rule": "c2", "evidence_qids": ["Q2"]},
            ],
            "noise_questions": [],
            "dry_run": [
                {
                    "question_id": "Q1",
                    "summary": "雙答案更正題",
                    "path_taken": "推導 C",
                    "predicted_answer": "C",
                    "official_answer": "C或D",
                    "passed": True,
                    "note": "",
                },
                {
                    "question_id": "Q2",
                    "summary": "一律給分題",
                    "path_taken": "推導 B",
                    "predicted_answer": "B",
                    "official_answer": "一律給分",
                    "passed": True,
                    "note": "",
                },
            ],
        }
        res_ok = validate_card(base_card, pack=pack, min_dry_run=2)
        self.assertTrue(res_ok["ok"], res_ok["errors"])

        # Lying about official_answer (writing "C" instead of "C或D") must still fail
        lying_card = dict(base_card)
        lying_card["dry_run"] = [
            dict(base_card["dry_run"][0], official_answer="C"),
            base_card["dry_run"][1],
        ]
        res_lie = validate_card(lying_card, pack=pack, min_dry_run=2)
        self.assertFalse(res_lie["ok"])
        self.assertTrue(any("official_answer mismatch" in e for e in res_lie["errors"]))

    def test_non_law_terminology_and_passage_propagation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wd = root / "work"
            (wd / "config").mkdir(parents=True)
            (wd / "outputs").mkdir(parents=True)
            (wd / "structured").mkdir(parents=True)
            (wd / "signals").mkdir(parents=True)

            (wd / "config" / "profile.json").write_text(
                json.dumps({
                    "schema_version": 1,
                    "archetype": "theory_mcq",
                    "terminology": {
                        "signal_card_label": "C 型｜變動／時事紅燈卡",
                        "signal_card_short": "變動紅燈",
                        "signal_section_heading": "⚠️ 近期變動／時事紅燈區",
                        "old_rule_label": "舊觀念／舊制誤區",
                        "new_rule_label": "現行趨勢／最新結論",
                    },
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (wd / "config" / "taxonomy.json").write_text(
                json.dumps({
                    "topics": [{"topic_id": "ADM-01", "preferred_card_type": "decision_tree"}]
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (wd / "outputs" / "forecast_115.json").write_text(
                json.dumps({
                    "train_years": [113],
                    "spillover_years": [114],
                    "as_of": "2026-11-28",
                    "rankings": [{
                        "topic_id": "ADM-01",
                        "domain": "公共管理",
                        "label": "政府數位轉型",
                        "rank": 1,
                        "tier": "C",
                        "score": 0.45,
                        "components": {"S_freq": 0.2, "S_cycle": 0.3, "S_spillover": 0.3, "S_change": 0.8},
                        "raw": {"active_signals": [{"signal_id": "SIG-POL-1", "title": "數位治理綱領", "published_date": "2026-01-10", "effective_weight": 1.0}]},
                    }],
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (wd / "structured" / "mcq_annotated.json").write_text(
                json.dumps({
                    "papers": [{
                        "paper_id": "114_高考三級",
                        "year": 114,
                        "exam_group": "高考三級",
                        "is_target": True,
                        "questions": [{
                            "question_id": "114_高考三級_Q24",
                            "question_number": 24,
                            "year": 114,
                            "exam_group": "高考三級",
                            "is_target": True,
                            "primary_topic": "ADM-01",
                            "secondary_topics": [],
                            "passage_context": "某縣政府導入 AI 輔助審核機制以縮短民眾申請時程。",
                            "stem": "承上題組，該做法最符合下列何種治理概念？",
                            "options": {"A": "官僚僵化", "B": "數位治理", "C": "目標錯置", "D": "集權控制"},
                            "answer": "B",
                        }],
                    }]
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            (wd / "signals" / "change_signals.json").write_text(
                json.dumps({
                    "signals": [{
                        "signal_id": "SIG-POL-1",
                        "type": "policy_trend",
                        "title": "數位治理綱領",
                        "published_date": "2026-01-10",
                        "mapped_topic_ids": ["ADM-01"],
                        "source_url": "https://example.gov.tw/",
                    }]
                }, ensure_ascii=False),
                encoding="utf-8",
            )

            out_dir = root / "playbook"
            extract_packs(wd, out_dir)
            pack = json.loads((out_dir / "packs" / "ADM-01.json").read_text(encoding="utf-8"))
            self.assertIn("AI 輔助審核機制", pack["validation_questions"][0]["passage_context"])

            card = {
                "schema_version": 1,
                "topic_id": "ADM-01",
                "topic_label": "政府數位轉型",
                "domain": "公共管理",
                "tier": "C",
                "rank": 1,
                "score": 0.45,
                "card_type": "signal_alert",
                "triage_reason": "配合政策趨勢切換紅燈卡",
                "triggers": ["數位治理", "AI 輔助審核"],
                "signal_alerts": [{
                    "signal_id": "SIG-POL-1",
                    "title": "數位治理綱領",
                    "old_rule_warning": "傳統電子化政府僅止於線上表單下載",
                    "new_rule_conclusion": "現行強調資料治理與跨機關 AI 流程再造",
                }],
                "trap_radar": [
                    {"trap_name": "混淆電子化與數位治理", "distractor_pattern": "將純數位掃描視為數位轉型", "counter_rule": "需包含流程再造", "evidence_qids": ["114_高考三級_Q24"]},
                    {"trap_name": "誤選集權控制", "distractor_pattern": "把標準化誤認集權", "counter_rule": "以民眾便利為核心", "evidence_qids": ["114_高考三級_Q24"]},
                ],
                "noise_questions": [],
                "dry_run": [{
                    "question_id": "114_高考三級_Q24",
                    "summary": "縣府導入 AI 審核",
                    "path_taken": "紅燈區現行結論 -> 數位治理",
                    "predicted_answer": "B",
                    "official_answer": "B",
                    "passed": True,
                    "note": "",
                }],
            }
            (out_dir / "cards" / "ADM-01.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(cli_main(["validate", "--out-dir", str(out_dir)]), 0)
            self.assertEqual(cli_main(["build", "--out-dir", str(out_dir), "--subject", "行政學", "--target-exam", "115高考三級"]), 0)

            md_text = (out_dir / "playbook_handbook.md").read_text(encoding="utf-8")
            html_text = (out_dir / "playbook_handbook.html").read_text(encoding="utf-8")
            self.assertIn("C 型｜變動／時事紅燈卡", md_text)
            self.assertIn("舊觀念／舊制誤區", md_text)
            self.assertIn("變動紅燈", html_text)
            self.assertNotIn("新法紅燈", html_text)

    def test_handbook_mermaid_zoom_and_fullscreen_modal_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            packs_dir = root / "packs"
            cards_dir = root / "cards"
            packs_dir.mkdir()
            cards_dir.mkdir()
            (packs_dir / "manifest.json").write_text(json.dumps({"topics": []}), encoding="utf-8")

            card = {
                "schema_version": 1,
                "topic_id": "HRS-03",
                "topic_label": "公務人員考績、懲戒與保障",
                "domain": "人事行政",
                "tier": "A",
                "rank": 1,
                "score": 0.9,
                "card_type": "decision_tree",
                "triage_reason": "流程分流判斷",
                "triggers": ["復審", "申訴"],
                "mermaid_tree": 'flowchart TD\nA["身分改變？"] -->|是| B["復審"]\nA -->|否| C["申訴"]',
                "trap_radar": [
                    {"trap_name": "救濟混淆", "distractor_pattern": "管理措施誤選復審", "counter_rule": "身分改變才復審", "evidence_qids": ["Q1"]},
                    {"trap_name": "期間錯置", "distractor_pattern": "把30日改成60日", "counter_rule": "均為30日", "evidence_qids": ["Q1"]},
                ],
                "noise_questions": [],
                "dry_run": [
                    {"question_id": "Q1", "summary": "免職救濟", "path_taken": "身分改變 -> 復審", "predicted_answer": "A", "official_answer": "A", "passed": True, "note": ""},
                ],
            }
            (cards_dir / "HRS-03.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
            build_handbook(root, subject="行政學概要", target_exam="115年地方特考四等")

            html_text = (root / "playbook_handbook.html").read_text(encoding="utf-8")
            self.assertIn("useMaxWidth: false", html_text)
            self.assertIn('fontSize: "17px"', html_text)
            self.assertIn("mermaid-toolbar", html_text)
            self.assertIn("mermaid-viewport", html_text)
            self.assertIn('id="mermaidModal"', html_text)
            self.assertIn("openMermaidModal", html_text)
            self.assertIn("zoomInlineMermaid", html_text)
            self.assertIn("fitInlineMermaid", html_text)
            self.assertIn("_cloneMermaidSvgForModal", html_text)
            self.assertNotIn('clone.removeAttribute("id")', html_text)
            self.assertIn("_computeFitScale", html_text)
            self.assertIn("min(92vw, 1280px)", html_text)
            self.assertIn("min(84vh, 780px)", html_text)
            self.assertIn(".pannable", html_text)
            self.assertNotIn("Math.max(1.0, Math.round(fitScale", html_text)


if __name__ == "__main__":
    unittest.main()
