import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_notes
import workspace_io


class WorkspaceIOTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.registry = self.base / "registry.json"
        self.default_root = self.base / "DefaultKnowledgeMap"
        self.registry.write_text(
            json.dumps(
                {
                    "schema_version": "1.0",
                    "default_root": str(self.default_root),
                    "plans": [],
                    "notes": [],
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args, stdin_data=None):
        cmd = [sys.executable, str(SCRIPTS_DIR / "workspace_io.py"), "--registry", str(self.registry), *args]
        proc = subprocess.run(
            cmd,
            input=stdin_data,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=True,
        )
        return json.loads(proc.stdout)

    def test_sanitize_filename_and_windows_reserved(self):
        self.assertEqual(workspace_io.sanitize_filename("CON"), "note_CON")
        self.assertEqual(workspace_io.sanitize_filename("aux.txt"), "note_aux.txt")
        self.assertEqual(workspace_io.sanitize_filename('a/b:c*d?"e<f>g|h'), "a-b-c-d--e-f-g-h")
        self.assertEqual(workspace_io.sanitize_filename("...   "), "learning")
        long_name = "中" * 100
        self.assertEqual(len(workspace_io.sanitize_filename(long_name)), 80)

    def test_clean_workspace_not_polluted(self):
        git_repo = self.base / "my-code-repo"
        (git_repo / ".git").mkdir(parents=True)
        res = self.run_cli("resolve", "--topic", "TCP 背壓", "--workspace", str(git_repo))
        self.assertEqual(res["mode"], "standalone_new")
        self.assertEqual(res["source"], "default_root")
        self.assertEqual(Path(res["root"]).resolve(), self.default_root.resolve())
        self.assertFalse((git_repo / "learning-notes").exists())

    def test_existing_workspace_backward_compatible_flat_note(self):
        legacy_ws = self.base / "legacy-ws"
        ln = legacy_ws / "learning-notes"
        ln.mkdir(parents=True)
        legacy_md = ln / "HTTP快取.md"
        legacy_md.write_text(
            '# HTTP快取\n\n```learning-state\n{"schema_version":"1.0","topic":"HTTP快取","nodes":[{"id":"M1-1","title":"快取","value":"加速","status":"進行中"}],"current_node":"M1-1","return_stack":[],"saved_turn_ids":["t1"]}\n```\n',
            encoding="utf-8",
        )
        res = self.run_cli("resolve", "--topic", "HTTP快取", "--workspace", str(legacy_ws))
        self.assertEqual(res["mode"], "standalone_resume")
        self.assertEqual(res["source"], "workspace_existing")
        self.assertEqual(Path(res["existing_note"]["notes_path"]).resolve(), legacy_md.resolve())

    def test_lazy_creation_plan_portable_and_end_to_end(self):
        plan_root = self.base / "windows-server-plan"
        plan_spec = {
            "topics": [
                {"id": "T01", "title": "基礎與純內網認知", "units": ["NetBIOS 與 SMB", "內網分段"]},
                {"id": "T02", "title": "Active Directory 網域", "units": ["Kerberos 認證"]},
            ]
        }
        init_res = self.run_cli(
            "init-plan",
            "--title",
            "Windows Server 學習計畫",
            "--root",
            str(plan_root),
            "--spec-file",
            "-",
            stdin_data=json.dumps(plan_spec, ensure_ascii=False),
        )
        self.assertTrue(init_res["ok"])
        self.assertTrue((plan_root / "progress" / "總進度表.md").is_file())
        # Lazy creation: topic folders must NOT be created yet
        self.assertFalse((plan_root / "01_基礎與純內網認知").exists())
        self.assertFalse((plan_root / "02_Active Directory 網域").exists())

        # Cross-conversation resolve via registry (even without --root or --workspace)
        hit = self.run_cli("resolve", "--topic", "Kerberos 認證")
        self.assertEqual(hit["mode"], "plan_hit")
        self.assertEqual(hit["match_type"], "unit")
        self.assertEqual(hit["topic_entry"]["id"], "T02")
        self.assertEqual(len(hit["plan_topics"]), 2)
        self.assertEqual(hit["plan_topics"][0]["units"], ["NetBIOS 與 SMB", "內網分段"])

        # Initialize note for T02 (folder created lazily now)
        note_spec = {
            "archetype": "stem_it",
            "outline_md": "### 🧭 學習脈絡全景圖\n- **M1 核心**：\n  - `M1-1` Kerberos 認證：票證交換",
            "nodes": [
                {"id": "M1-1", "title": "Kerberos 認證", "value": "票證交換", "status": "進行中"},
                {"id": "M1-2", "title": "TGT 與 TGS", "value": "雙票證分離", "status": "未開始"},
            ],
        }
        note_res = self.run_cli(
            "init-note",
            "--topic",
            "Active Directory 網域",
            "--root",
            str(plan_root),
            "--plan-topic-id",
            "T02",
            "--spec-file",
            "-",
            stdin_data=json.dumps(note_spec, ensure_ascii=False),
        )
        notes_path = Path(note_res["notes_path"])
        self.assertTrue(notes_path.is_file())
        self.assertTrue((plan_root / "02_Active Directory 網域").is_dir())

        # Flush lecture turn + mark done
        flush_res = self.run_cli(
            "flush",
            "--notes",
            str(notes_path),
            "--turn-id",
            "turn-001",
            "--node-id",
            "M1-1",
            "--kind",
            "lecture",
            "--mark-done",
            "--current-node",
            "M1-2",
            "--content-file",
            "-",
            stdin_data="### Active Directory 網域 > Kerberos 認證（M1-1）\n\n#### 1. 核心問題\n避免明文密碼在網路重複傳輸。",
        )
        self.assertTrue(flush_res["ok"])
        self.assertFalse(flush_res["already_saved"])
        self.assertEqual(flush_res["progress"], "1/2")
        self.assertTrue(flush_res["plan_synced"])

        # Idempotent retry of same turn_id
        dup_res = self.run_cli(
            "flush",
            "--notes",
            str(notes_path),
            "--turn-id",
            "turn-001",
            "--node-id",
            "M1-1",
            "--kind",
            "lecture",
            "--content-file",
            "-",
            stdin_data="重複內容不應寫入",
        )
        self.assertTrue(dup_res["already_saved"])
        self.assertNotIn("重複內容不應寫入", notes_path.read_text(encoding="utf-8"))

        # Portability test: move plan folder to a new location and verify sync-plan & build_notes still work
        moved_root = self.base / "moved-plan"
        plan_root.rename(moved_root)
        moved_notes = moved_root / "02_Active Directory 網域" / notes_path.name
        self.assertTrue(build_notes.build_notes(moved_notes))
        html_path = moved_notes.with_name(moved_notes.stem + "-Interactive-Notes.html")
        self.assertTrue(html_path.is_file())

        sync_res = self.run_cli(
            "sync-plan",
            "--plan",
            str(moved_root),
            "--topic-id",
            "T02",
            "--html-file",
            str(html_path),
            "--status",
            "已完成",
        )
        t02 = next(t for t in sync_res["topics"] if t["id"] == "T02")
        self.assertEqual(t02["status"], "已完成")
        self.assertEqual(t02["html_file"], html_path.name)
        self.assertEqual(t02["units"], ["Kerberos 認證"])

    def test_no_silent_overwrite_on_collision(self):
        note_spec = {"nodes": [{"id": "M1-1", "title": "A", "value": "B", "status": "進行中"}]}
        r1 = self.run_cli("init-note", "--topic", "TCP", "--spec-file", "-", stdin_data=json.dumps(note_spec))
        r2 = self.run_cli("init-note", "--topic", "TCP", "--spec-file", "-", stdin_data=json.dumps(note_spec))
        self.assertNotEqual(r1["notes_path"], r2["notes_path"])
        self.assertTrue(Path(r1["notes_path"]).is_file())
        self.assertTrue(Path(r2["notes_path"]).is_file())


if __name__ == "__main__":
    unittest.main()
