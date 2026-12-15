"""Exercise CLI parsing and real note state using an isolated registry."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import workspace_io as io


class CourseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.registry = self.root / "registry.json"
        self.spec = self.root / "draft.json"
        self.body = self.root / "turn.md"
        self.body.write_text("原始講義與提問 🧭", encoding="utf-8")
        self.parser = io.build_parser()
        self.nodes = [
            {"id": "M1-1", "title": "陣列", "module": "儲存", "value": "連續位址"},
            {"id": "M1-2", "title": "串列", "value": "節點 | 鏈結"},
            {"id": "M2-1", "title": "樹", "module": "樹狀結構"},
        ]

    def run_cmd(self, command, *args, spec=None):
        tokens = ["--registry", str(self.registry), command, *map(str, args)]
        if spec is not None:
            self.spec.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            tokens.extend(["--spec-file", str(self.spec)])
        opts = self.parser.parse_args(tokens)
        return getattr(io, "cmd_" + command.replace("-", "_"))(opts)

    def plan(self):
        self.run_cmd("init-plan", "--root", self.root, "--title", "計畫", spec={"topics": [
            {"title": "資料庫系統", "units": ["正規化", "索引"]},
            {"title": "資料庫", "units": ["系統", "索引"]},
            {"title": "資料結構", "units": ["儲存", "樹狀結構"]},
        ]})

    def note(self, plan=False):
        args = ["--plan-topic-id", "T03"] if plan else []
        result = self.run_cmd("init-note", "--root", self.root, "--topic", "資料結構",
                              *args, spec={"nodes": self.nodes})
        self.path = Path(result["notes_path"])
        return self.path

    def flush(self, turn="a", node="M1-1", *args):
        return self.run_cmd("flush", "--notes", self.path, "--node-id", node,
                            "--turn-id", turn, "--content-file", self.body, *args)

    def nav(self, action, *options):
        return self.run_cmd("navigate", "--notes", self.path, "--action", action, *options)

    def sync(self):
        return self.run_cmd("sync-plan", "--plan", self.root)

    def test_preview_matches_saved_note_and_escapes_table(self):
        result = self.run_cmd("outline", spec={"nodes": self.nodes})
        self.assertFalse(self.registry.exists())
        self.assertIn("- **M1 儲存**", result["markdown"])
        self.assertIn(r"節點 \| 鏈結", result["markdown"])
        self.assertIn(result["markdown"], self.note().read_text(encoding="utf-8"))
        self.assertEqual(self.run_cmd("outline", "--notes", self.path), result)

    def test_init_cannot_replace_existing_plan_or_detach_note(self):
        self.plan()
        self.assertEqual(self.sync()["topics"][2]["progress"], "0/0")
        self.note(True)
        self.flush("a", "M1-1", "--mark-done")
        previous = (self.root / io.PLAN_REL_PATH).read_bytes()
        with self.assertRaises(FileExistsError):
            self.plan()
        with self.assertRaises(FileExistsError):
            self.note(True)
        self.assertEqual((self.root / io.PLAN_REL_PATH).read_bytes(), previous)
        self.assertEqual(self.sync()["topics"][2]["progress"], "1/3")

    def test_match_priorities_and_ambiguity(self):
        self.plan()
        def match(query):
            return self.run_cmd("resolve", "--topic", query)
        self.assertEqual(match("資料庫")["topic_entry"]["id"], "T02")
        self.assertEqual(match("系統")["match_type"], "unit")
        self.assertEqual(len(match("索引")["candidates"]), 2)
        self.assertEqual(match("資料")["mode"], "ambiguous")
        self.assertEqual(match("樹狀")["matched_unit"]["index"], 2)
        chosen = self.run_cmd("resolve", "--topic", "索引", "--root", self.root, "--plan-topic-id", "T02")
        self.assertEqual(chosen["topic_entry"]["id"], "T02")

    def test_duplicate_name_resolution(self):
        first = self.note()
        second = self.note()
        self.assertNotEqual(first, second)
        for args in [(), ("--root", self.root), ("--workspace", self.root)]:
            r = self.run_cmd("resolve", "--topic", "資料結構", *args)
            self.assertEqual(Path(r["existing_note"]["notes_path"]), second)
            self.assertEqual(Path(r["root"]), self.root)

    def test_index_rechecks_changed_files_and_detects_new_notes(self):
        path = self.note()
        self.assertEqual(self.run_cmd("index-notes", "--root", self.root)["indexed"], 1)
        text = path.read_text(encoding="utf-8").replace("資料結構", "演算法分析")
        path.write_text(text, encoding="utf-8")
        result = self.run_cmd("resolve", "--root", self.root, "--topic", "演算法")
        self.assertEqual(result["existing_note"]["topic"], "演算法分析")
        (path.parent / "legacy.md").write_text(text.replace("演算法分析", "網路管理"), encoding="utf-8")
        result = self.run_cmd("resolve", "--root", self.root, "--topic", "網路")
        self.assertEqual(result["existing_note"]["topic"], "網路管理")

    def test_jump_return_and_sync_repair(self):
        self.plan()
        self.note(True)
        plan_file = self.root / io.PLAN_REL_PATH
        stale = plan_file.read_bytes()
        self.assertTrue(self.nav("jump", "--target", "M2-1")["plan_synced"])
        self.assertEqual(self.nav("jump", "--target", "M2-1")["return_stack"], ["M1-1"])
        self.assertEqual(self.sync()["topics"][2]["current_node"], "M2-1")
        plan_file.write_bytes(stale)
        repaired = self.sync()
        self.assertTrue(repaired["changed"])
        self.assertEqual(repaired["topics"][2]["current_node"], "M2-1")
        self.assertFalse(self.sync()["changed"])
        self.assertEqual(self.nav("return")["current_node"], "M1-1")
        self.assertEqual(self.nav("return")["current_node"], "M1-1")

    def test_legacy_pop_restores_anchor(self):
        self.note()
        self.flush("a", "M2-1", "--current-node", "M2-1", "--push-return", "M1-1")
        result = self.flush("b", "M2-1", "--pop-return")
        self.assertEqual(result["current_node"], "M1-1")
        self.assertEqual(result["return_stack"], [])

    def test_jump_back_preserves_both_unanswered_questions(self):
        self.note()
        self.flush()
        self.nav("jump", "--target", "M2-1")
        self.flush("b", "M2-1")
        self.assertEqual(self.nav("return")["phase"], "awaiting_answer")
        state = io.summarize_note_state(self.path)
        self.assertEqual(state["phase"], "awaiting_answer")
        self.assertEqual(state["nodes"][2]["status"], "進行中")
        self.flush("c", "M1-1", "--mark-done")
        self.assertEqual(self.nav("jump", "--target", "M2-1")["phase"], "awaiting_answer")
        self.assertEqual(self.nav("return")["phase"], "node_done")

    def test_invalid_input_keeps_original_bytes(self):
        self.note()
        original = self.path.read_bytes()
        for extra in [("--current-node", "M9-1"), ("--push-return", "M9-1"), ("--advance",)]:
            with self.assertRaises(ValueError):
                self.flush("a", "M1-1", *extra)
        with self.assertRaises(ValueError):
            self.flush("a", "M9-1", "--mark-done")
        with self.assertRaises(ValueError):
            self.nav("jump", "--target", "M0-1")
        for items in [[], self.nodes * 2, [{"id": "M1", "title": "錯誤"}],
                      [{"id": "M1-1", "title": "測試", "status": "不明"}]]:
            with self.assertRaises(ValueError):
                self.run_cmd("update-outline", "--notes", self.path, spec={"nodes": items})
        self.assertEqual(original, self.path.read_bytes())

    def test_revision_keeps_history_and_restores_completed_ids(self):
        self.plan()
        self.note(True)
        self.flush("a", "M1-1", "--mark-done", "--advance")
        self.nav("jump", "--target", "M2-1")
        def update(version, nodes):
            return self.run_cmd("update-outline", "--notes", self.path, "--version", version,
                                spec={"nodes": nodes})
        insert = {"id": "M1-1a", "title": "新概念", "status": "已完成"}
        result = update(1, [self.nodes[0], insert])
        self.assertEqual(result["return_stack"], [])
        self.assertEqual(result["current_node"], "M1-1a")
        self.assertEqual(self.sync()["topics"][2]["progress"], "1/2")
        with self.assertRaises(ValueError):
            update(1, [insert])
        self.assertEqual(update(2, [insert])["progress"], "0/1")
        self.assertEqual(update(3, self.nodes)["progress"], "1/3")
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(text.count("原始講義與提問 🧭"), 1)
        self.assertEqual(text.count("### 🧭 學習脈絡全景圖"), 1)
        self.assertTrue(self.flush()["already_saved"])

    def test_phase_order_wraparound_and_retry(self):
        self.note()
        self.assertEqual(self.flush()["phase"], "awaiting_answer")
        self.nav("jump", "--target", "M2-1")
        result = self.flush("b", "M2-1", "--mark-done", "--advance")
        self.assertEqual(result["current_node"], "M1-1")
        self.assertTrue(self.flush("b", "M2-1", "--mark-done", "--advance")["already_saved"])
        self.assertEqual(self.flush("c", "M1-1", "--mark-done")["phase"], "node_done")
        self.assertEqual(self.nav("next")["current_node"], "M1-2")
        self.assertEqual(self.flush("d", "M1-2", "--mark-done", "--advance")["phase"], "completed")
        self.assertEqual(self.nav("next")["progress"], "3/3")

    def test_missing_note_never_resets_progress(self):
        self.plan()
        self.note(True)
        self.flush("a", "M1-1", "--mark-done")
        self.path.rename(self.root / "moved.md")
        r = self.sync()
        self.assertTrue(r["warnings"])
        self.assertEqual(r["topics"][2]["progress"], "1/3")

    def test_legacy_note_without_table_can_resume(self):
        self.path = self.root / "legacy.md"
        state = {"nodes": self.nodes, "current_node": "M1-1", "saved_turn_ids": ["old"]}
        self.path.write_text("# 舊課程\n\n```learning-state\n" + json.dumps(state)
                             + "\n```\n\n歷史紀錄\n", encoding="utf-8")
        self.assertEqual(self.flush()["phase"], "awaiting_answer")
        self.assertTrue(self.flush("old")["already_saved"])
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("歷史紀錄", text)
        self.assertEqual(text.count("| ID |"), 1)


if __name__ == "__main__":
    unittest.main()
