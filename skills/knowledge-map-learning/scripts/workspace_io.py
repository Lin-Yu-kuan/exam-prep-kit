#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
workspace_io.py - 知識地圖學習法（knowledge-map-learning）確定性目錄與狀態管理 CLI
純 Python 標準庫實作，零外部依賴。
職責：路徑解析、全域註冊表管理、延遲建夾、安全檔名、原子寫入、每回合冪等落盤與總進度表同步。
"""

import argparse
import json
import os
import re
import sys
import tempfile
import uuid
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

WINDOWS_RESERVED_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
INVALID_FILENAME_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
PLAN_REL_PATH = Path("progress") / "總進度表.md"
STATE_BLOCK_RE = re.compile(r"```learning-state\s*\n(.*?)\n```", re.DOTALL)
PLAN_STATE_BLOCK_RE = re.compile(r"```learning-plan-state\s*\n(.*?)\n```", re.DOTALL)
TABLE_BLOCK_RE = re.compile(
    r"(\| ID \| 節點名稱 \| 一句話核心價值 \| 狀態 \|\n\|---\|---\|---\|---\|\n)(.*?)(?=\n\n|\n```|\n#|\Z)",
    re.DOTALL,
)
PLAN_TABLE_BLOCK_RE = re.compile(
    r"(\| 編號 \| 主題名稱 \| 資料夾 \| 狀態 \| 進度 \| 目前節點 \| 筆記／手冊 \|\n\|---\|---\|---\|---\|---\|---\|---\|\n)(.*?)(?=\n\n|\n```|\n#|\Z)",
    re.DOTALL,
)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def now_display() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def default_registry_path(cli_registry: str | None = None) -> Path:
    if cli_registry:
        return Path(cli_registry).expanduser().resolve()
    env_path = os.environ.get("KNOWLEDGE_MAP_REGISTRY")
    if env_path:
        return Path(env_path).expanduser().resolve()
    return (Path.home() / ".gemini" / "knowledge-map-registry.json").resolve()


def default_knowledge_root(registry_data: dict) -> Path:
    custom = registry_data.get("default_root")
    if custom:
        return Path(custom).expanduser().resolve()
    docs = Path.home() / "Documents"
    if docs.is_dir():
        return (docs / "KnowledgeMap").resolve()
    return (Path.home() / ".gemini" / "knowledge-map-notes").resolve()


def atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            prefix=f".{target.stem}_",
            suffix=".tmp",
            delete=False,
        ) as stream:
            temp_path = Path(stream.name)
            stream.write(content)
        os.replace(temp_path, target)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def sanitize_filename(name: str, max_len: int = 80, fallback: str = "learning") -> str:
    cleaned = INVALID_FILENAME_CHARS.sub("-", name or "").strip().strip(".")
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        cleaned = fallback
    stem_before_dot = cleaned.split(".", 1)[0].upper()
    if stem_before_dot in WINDOWS_RESERVED_NAMES:
        cleaned = f"note_{cleaned}"
    if len(cleaned) > max_len:
        cleaned = cleaned[:max_len].rstrip(" .")
    if not cleaned:
        cleaned = fallback
    return cleaned


def unique_path(directory: Path, stem: str, suffix: str = ".md") -> Path:
    candidate = directory / f"{stem}{suffix}"
    if not candidate.exists():
        return candidate
    idx = 2
    while True:
        suffix_str = f"_{idx}"
        trimmed_stem = stem[: max(1, 80 - len(suffix_str))].rstrip(" .")
        candidate = directory / f"{trimmed_stem}{suffix_str}{suffix}"
        if not candidate.exists():
            return candidate
        idx += 1


def load_registry(reg_path: Path) -> dict:
    if not reg_path.exists():
        return {"schema_version": "1.0", "plans": [], "notes": []}
    try:
        data = json.loads(reg_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("plans", [])
            data.setdefault("notes", [])
            return data
    except (OSError, json.JSONDecodeError):
        pass
    return {"schema_version": "1.0", "plans": [], "notes": []}


def save_registry(reg_path: Path, data: dict) -> None:
    atomic_write_text(reg_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def register_plan(reg_path: Path, plan_root: Path, title: str) -> None:
    data = load_registry(reg_path)
    root_str = str(plan_root.resolve())
    plans = [p for p in data.get("plans", []) if p.get("root") != root_str]
    plans.insert(0, {"title": title, "root": root_str, "updated_at": now_iso()})
    data["plans"] = plans[:30]
    save_registry(reg_path, data)


def register_note(reg_path: Path, notes_path: Path, topic: str) -> None:
    data = load_registry(reg_path)
    path_str = str(notes_path.resolve())
    notes = [n for n in data.get("notes", []) if n.get("notes_path") != path_str]
    notes.insert(0, {"topic": topic, "notes_path": path_str, "updated_at": now_iso()})
    data["notes"] = notes[:50]
    save_registry(reg_path, data)


def extract_json_block(text: str, pattern: re.Pattern) -> dict | None:
    match = pattern.search(text)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def replace_json_block(text: str, pattern: re.Pattern, tag: str, payload: dict) -> str:
    replacement = f"```{tag}\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n```"
    if pattern.search(text):
        return pattern.sub(lambda _m: replacement, text, count=1)
    return text.rstrip() + "\n\n" + replacement + "\n"


def render_nodes_table(nodes: list[dict]) -> str:
    lines = [
        "| ID | 節點名稱 | 一句話核心價值 | 狀態 |",
        "|---|---|---|---|",
    ]
    for node in nodes:
        nid = str(node.get("id", "")).replace("|", "\\|")
        title = str(node.get("title", "")).replace("|", "\\|")
        val = str(node.get("value", "")).replace("|", "\\|")
        status = str(node.get("status", "未開始"))
        lines.append(f"| {nid} | {title} | {val} | {status} |")
    return "\n".join(lines)


def render_plan_table(topics: list[dict], plan_root: Path) -> str:
    lines = [
        "| 編號 | 主題名稱 | 資料夾 | 狀態 | 進度 | 目前節點 | 筆記／手冊 |",
        "|---|---|---|---|---|---|---|",
    ]
    for t in topics:
        tid = str(t.get("id", ""))
        title = str(t.get("title", "")).replace("|", "\\|")
        folder = str(t.get("folder", ""))
        status = str(t.get("status", "未開始"))
        progress = str(t.get("progress", "0/0"))
        cur = str(t.get("current_node", "") or "-")
        notes_file = t.get("notes_file", "")
        html_file = t.get("html_file", "")
        links = []
        if notes_file:
            rel_md = Path("..") / folder / notes_file if folder else Path("..") / notes_file
            links.append(f"[筆記]({rel_md.as_posix()})")
        if html_file:
            rel_html = Path("..") / folder / html_file if folder else Path("..") / html_file
            links.append(f"[手冊]({rel_html.as_posix()})")
        link_col = " / ".join(links) if links else "尚未建立"
        folder_col = f"`{folder}/`" if folder else "-"
        lines.append(f"| {tid} | {title} | {folder_col} | {status} | {progress} | {cur} | {link_col} |")
    return "\n".join(lines)


def summarize_note_state(notes_path: Path) -> dict | None:
    if not notes_path.is_file():
        return None
    text = notes_path.read_text(encoding="utf-8")
    state = extract_json_block(text, STATE_BLOCK_RE)
    if not state:
        return None
    nodes = state.get("nodes", [])
    done_count = sum(1 for n in nodes if n.get("status") == "已完成")
    return {
        "notes_path": str(notes_path.resolve()),
        "topic": state.get("topic", notes_path.stem),
        "archetype": state.get("archetype"),
        "current_node": state.get("current_node", ""),
        "progress": f"{done_count}/{len(nodes)}",
        "nodes": nodes,
        "return_stack": state.get("return_stack", []),
        "saved_turn_ids": state.get("saved_turn_ids", []),
    }


def match_topic_in_plan(plan_file: Path, query: str) -> dict | None:
    if not plan_file.is_file():
        return None
    plan_text = plan_file.read_text(encoding="utf-8")
    plan_state = extract_json_block(plan_text, PLAN_STATE_BLOCK_RE)
    if not plan_state:
        return None
    plan_root = plan_file.parent.parent.resolve()
    q_norm = query.strip().lower()
    topics = plan_state.get("topics", [])

    # 1. Exact or substring topic title match
    for t in topics:
        title = str(t.get("title", ""))
        if q_norm and (q_norm == title.lower() or q_norm in title.lower() or title.lower() in q_norm):
            return _build_plan_hit(plan_root, plan_state, t, match_type="topic", matched_unit=None)

    # 2. Unit match inside topics
    for t in topics:
        for idx, unit in enumerate(t.get("units", []), start=1):
            u_str = str(unit)
            if q_norm and (q_norm == u_str.lower() or q_norm in u_str.lower() or u_str.lower() in q_norm):
                return _build_plan_hit(
                    plan_root,
                    plan_state,
                    t,
                    match_type="unit",
                    matched_unit={"index": idx, "title": u_str},
                )

    return {
        "mode": "plan_unmatched",
        "plan_root": str(plan_root),
        "plan_file": str(plan_file.resolve()),
        "plan_title": plan_state.get("plan_title", ""),
        "topics": [{"id": t.get("id"), "title": t.get("title"), "folder": t.get("folder")} for t in topics],
    }


def _summarize_plan_topics(plan_state: dict) -> list[dict]:
    return [
        {
            "id": t.get("id"),
            "title": t.get("title"),
            "status": t.get("status"),
            "progress": t.get("progress"),
            "current_node": t.get("current_node"),
            "html_file": t.get("html_file"),
            "units": t.get("units", []),
        }
        for t in plan_state.get("topics", [])
    ]


def _build_plan_hit(plan_root: Path, plan_state: dict, topic_entry: dict, match_type: str, matched_unit: dict | None) -> dict:
    folder = topic_entry.get("folder", "")
    topic_dir = (plan_root / folder).resolve() if folder else plan_root
    notes_file = topic_entry.get("notes_file", "")
    existing_note = None
    if notes_file and (topic_dir / notes_file).is_file():
        existing_note = summarize_note_state(topic_dir / notes_file)
    elif topic_dir.is_dir():
        mds = sorted(topic_dir.glob("*.md"))
        if mds:
            existing_note = summarize_note_state(mds[0])

    return {
        "mode": "plan_hit",
        "match_type": match_type,
        "matched_unit": matched_unit,
        "plan_root": str(plan_root),
        "plan_title": plan_state.get("plan_title", ""),
        "topic_entry": topic_entry,
        "topic_dir": str(topic_dir),
        "existing_note": existing_note,
        "plan_topics": _summarize_plan_topics(plan_state),
    }


def find_standalone_note(base_dir: Path, topic: str) -> dict | None:
    """檢查 learning-notes/<主題>/<主題>.md 與舊版平放 learning-notes/<主題>.md（向後相容）。"""
    ln_dir = base_dir / "learning-notes"
    if not ln_dir.is_dir():
        return None
    safe = sanitize_filename(topic)
    candidates = [
        ln_dir / safe / f"{safe}.md",
        ln_dir / f"{safe}.md",
    ]
    for c in candidates:
        if c.is_file():
            summary = summarize_note_state(c)
            if summary:
                return summary
    # Fuzzy check across existing .md files inside learning-notes
    q_norm = topic.strip().lower()
    for md in ln_dir.rglob("*.md"):
        summary = summarize_note_state(md)
        if summary and q_norm and q_norm in summary.get("topic", "").lower():
            return summary
    return None


def cmd_resolve(args: argparse.Namespace) -> dict:
    reg_path = default_registry_path(args.registry)
    reg_data = load_registry(reg_path)
    topic = args.topic.strip()

    # Priority 1: Explicit --root
    if args.root:
        root = Path(args.root).expanduser().resolve()
        plan_file = root / PLAN_REL_PATH
        if plan_file.is_file():
            hit = match_topic_in_plan(plan_file, topic)
            if hit:
                hit["source"] = "explicit_root"
                return hit
        note = find_standalone_note(root, topic)
        if note:
            return {"mode": "standalone_resume", "source": "explicit_root", "root": str(root), "existing_note": note}
        return {"mode": "standalone_new", "source": "explicit_root", "root": str(root)}

    # Priority 2: Existing knowledge-map artifacts in --workspace (never pollute clean workspace / git repo)
    if args.workspace:
        ws = Path(args.workspace).expanduser().resolve()
        ws_plan = ws / PLAN_REL_PATH
        if ws_plan.is_file():
            hit = match_topic_in_plan(ws_plan, topic)
            if hit:
                hit["source"] = "workspace_existing"
                return hit
        if (ws / "learning-notes").is_dir():
            note = find_standalone_note(ws, topic)
            if note:
                return {"mode": "standalone_resume", "source": "workspace_existing", "root": str(ws), "existing_note": note}
            return {"mode": "standalone_new", "source": "workspace_existing", "root": str(ws)}

    # Priority 3: Global registry plans & notes
    for plan_rec in reg_data.get("plans", []):
        p_root = Path(plan_rec.get("root", ""))
        plan_file = p_root / PLAN_REL_PATH
        if plan_file.is_file():
            hit = match_topic_in_plan(plan_file, topic)
            if hit and hit.get("mode") == "plan_hit":
                hit["source"] = "registry_plan"
                return hit

    q_norm = topic.lower()
    for note_rec in reg_data.get("notes", []):
        n_path = Path(note_rec.get("notes_path", ""))
        if n_path.is_file():
            n_topic = str(note_rec.get("topic", "")).lower()
            if q_norm == n_topic or q_norm in n_topic:
                summary = summarize_note_state(n_path)
                if summary:
                    return {
                        "mode": "standalone_resume",
                        "source": "registry_note",
                        "root": str(n_path.parent.parent),
                        "existing_note": summary,
                    }

    # Fallback: Global default root (safe outside git repos)
    def_root = default_knowledge_root(reg_data)
    def_plan = def_root / PLAN_REL_PATH
    if def_plan.is_file():
        hit = match_topic_in_plan(def_plan, topic)
        if hit and hit.get("mode") == "plan_hit":
            hit["source"] = "default_root_plan"
            return hit
    note = find_standalone_note(def_root, topic)
    if note:
        return {"mode": "standalone_resume", "source": "default_root", "root": str(def_root), "existing_note": note}

    return {"mode": "standalone_new", "source": "default_root", "root": str(def_root)}


def load_spec(spec_file: str) -> dict:
    if spec_file == "-":
        raw = sys.stdin.read()
    else:
        raw = Path(spec_file).read_text(encoding="utf-8")
    return json.loads(raw)


def cmd_init_plan(args: argparse.Namespace) -> dict:
    reg_path = default_registry_path(args.registry)
    reg_data = load_registry(reg_path)
    if args.root:
        plan_root = Path(args.root).expanduser().resolve()
    else:
        safe_title = sanitize_filename(args.title, max_len=60, fallback="learning-plan")
        plan_root = default_knowledge_root(reg_data) / safe_title

    spec = load_spec(args.spec_file) if args.spec_file else {}
    raw_topics = spec.get("topics", [])
    topics = []
    for idx, t in enumerate(raw_topics, start=1):
        tid = t.get("id") or f"T{idx:02d}"
        title = t.get("title", f"主題 {idx}")
        safe_folder = t.get("folder") or f"{idx:02d}_{sanitize_filename(title, max_len=40)}"
        units = t.get("units", [])
        topics.append({
            "id": tid,
            "title": title,
            "folder": safe_folder,
            "notes_file": "",
            "html_file": "",
            "status": "未開始",
            "progress": f"0/{len(units)}" if units else "0/0",
            "current_node": "",
            "units": units,
        })

    plan_state = {
        "schema_version": "1.0",
        "plan_title": args.title,
        "quick_ref_folder": "99_實戰速查與腳本",
        "updated_at": now_iso(),
        "topics": topics,
    }

    plan_file = plan_root / PLAN_REL_PATH
    content = (
        f"# {args.title} — 總進度表\n\n"
        f"> 最後更新：{now_display()}\n\n"
        f"## 主題進度總覽\n\n"
        f"{render_plan_table(topics, plan_root)}\n\n"
        f"```learning-plan-state\n"
        f"{json.dumps(plan_state, ensure_ascii=False, indent=2)}\n"
        f"```\n"
    )
    atomic_write_text(plan_file, content)
    register_plan(reg_path, plan_root, args.title)

    return {
        "ok": True,
        "plan_root": str(plan_root),
        "plan_file": str(plan_file),
        "topics_count": len(topics),
        "lazy_creation": True,
    }


def _update_plan_for_topic(
    plan_root: Path,
    topic_id: str | None,
    notes_file: str | None = None,
    html_file: str | None = None,
    status: str | None = None,
    progress: str | None = None,
    current_node: str | None = None,
) -> bool:
    plan_file = plan_root / PLAN_REL_PATH
    if not plan_file.is_file():
        return False
    text = plan_file.read_text(encoding="utf-8")
    plan_state = extract_json_block(text, PLAN_STATE_BLOCK_RE)
    if not plan_state:
        return False

    updated = False
    topics = plan_state.get("topics", [])
    for t in topics:
        if topic_id and t.get("id") == topic_id:
            if notes_file is not None:
                t["notes_file"] = notes_file
            if html_file is not None:
                t["html_file"] = html_file
            if status is not None:
                t["status"] = status
            if progress is not None:
                t["progress"] = progress
            if current_node is not None:
                t["current_node"] = current_node
            updated = True
            break

    if not updated:
        return False

    plan_state["updated_at"] = now_iso()
    new_table = render_plan_table(topics, plan_root)
    if PLAN_TABLE_BLOCK_RE.search(text):
        text = PLAN_TABLE_BLOCK_RE.sub(lambda _m: new_table, text, count=1)
    text = re.sub(r"^> 最後更新：.*$", f"> 最後更新：{now_display()}", text, count=1, flags=re.MULTILINE)
    text = replace_json_block(text, PLAN_STATE_BLOCK_RE, "learning-plan-state", plan_state)
    atomic_write_text(plan_file, text)
    return True


def cmd_init_note(args: argparse.Namespace) -> dict:
    reg_path = default_registry_path(args.registry)
    reg_data = load_registry(reg_path)
    spec = load_spec(args.spec_file) if args.spec_file else {}

    safe_topic = sanitize_filename(args.topic)
    root = Path(args.root).expanduser().resolve() if args.root else default_knowledge_root(reg_data)

    plan_file = root / PLAN_REL_PATH
    plan_topic_folder = None
    if args.plan_topic_id and plan_file.is_file():
        plan_text = plan_file.read_text(encoding="utf-8")
        plan_state = extract_json_block(plan_text, PLAN_STATE_BLOCK_RE) or {}
        for t in plan_state.get("topics", []):
            if t.get("id") == args.plan_topic_id:
                plan_topic_folder = t.get("folder") or safe_topic
                break

    if plan_topic_folder:
        topic_dir = root / plan_topic_folder
    else:
        topic_dir = root / "learning-notes" / safe_topic

    topic_dir.mkdir(parents=True, exist_ok=True)
    notes_path = unique_path(topic_dir, safe_topic, ".md")

    nodes = spec.get("nodes", [])
    current_node = spec.get("current_node") or (nodes[0]["id"] if nodes else "M1-1")
    outline_md = spec.get("outline_md", "").strip()

    state = {
        "schema_version": "1.0",
        "course_id": spec.get("course_id") or uuid.uuid4().hex[:12],
        "topic": args.topic,
        "outline_version": 1,
        "archetype": args.archetype or spec.get("archetype") or "dynamic",
        "nodes": nodes,
        "current_node": current_node,
        "return_stack": [],
        "saved_turn_ids": [],
    }

    parts = [f"# {args.topic}\n"]
    if outline_md:
        parts.append(outline_md + "\n")
    parts.append(render_nodes_table(nodes) + "\n")
    parts.append(f"```learning-state\n{json.dumps(state, ensure_ascii=False, indent=2)}\n```\n")
    parts.append("## 學習紀錄\n")

    atomic_write_text(notes_path, "\n".join(parts))
    register_note(reg_path, notes_path, args.topic)

    if args.plan_topic_id and plan_file.is_file():
        _update_plan_for_topic(
            root,
            args.plan_topic_id,
            notes_file=notes_path.name,
            status="進行中",
            progress=f"0/{len(nodes)}",
            current_node=current_node,
        )

    return {
        "ok": True,
        "notes_path": str(notes_path.resolve()),
        "topic_dir": str(topic_dir.resolve()),
        "current_node": current_node,
        "nodes_count": len(nodes),
    }


def _find_plan_root_for_note(notes_path: Path) -> tuple[Path | None, str | None]:
    """向上尋找是否屬於某個學習計畫，回傳 (plan_root, topic_id)。"""
    for parent in (notes_path.parent.parent, notes_path.parent):
        plan_file = parent / PLAN_REL_PATH
        if plan_file.is_file():
            text = plan_file.read_text(encoding="utf-8")
            pstate = extract_json_block(text, PLAN_STATE_BLOCK_RE) or {}
            folder_name = notes_path.parent.name
            for t in pstate.get("topics", []):
                if t.get("folder") == folder_name or t.get("notes_file") == notes_path.name:
                    return parent.resolve(), t.get("id")
    return None, None


def cmd_flush(args: argparse.Namespace) -> dict:
    notes_path = Path(args.notes).expanduser().resolve()
    if not notes_path.is_file():
        raise FileNotFoundError(f"找不到筆記檔案：{notes_path}")

    text = notes_path.read_text(encoding="utf-8")
    state = extract_json_block(text, STATE_BLOCK_RE)
    if not state:
        raise ValueError("筆記檔案缺少有效的 learning-state JSON 區塊")

    saved_ids = state.setdefault("saved_turn_ids", [])
    turn_id = str(args.turn_id)
    if turn_id in saved_ids:
        return {
            "ok": True,
            "already_saved": True,
            "notes_path": str(notes_path),
            "turn_id": turn_id,
        }

    content = (
        sys.stdin.read()
        if args.content_file == "-"
        else Path(args.content_file).read_text(encoding="utf-8")
    ).strip()

    nodes = state.get("nodes", [])
    if args.mark_done and args.node_id:
        for n in nodes:
            if n.get("id") == args.node_id:
                n["status"] = "已完成"
                break

    if args.current_node:
        state["current_node"] = args.current_node
        for n in nodes:
            if n.get("id") == args.current_node and n.get("status") == "未開始":
                n["status"] = "進行中"
                break

    stack = state.setdefault("return_stack", [])
    if args.push_return and (not stack or stack[-1] != args.push_return):
        stack.append(args.push_return)
    if args.pop_return and stack:
        stack.pop()

    saved_ids.append(turn_id)

    # Update table & state block
    new_table = render_nodes_table(nodes)
    if TABLE_BLOCK_RE.search(text):
        text = TABLE_BLOCK_RE.sub(lambda _m: new_table, text, count=1)
    text = replace_json_block(text, STATE_BLOCK_RE, "learning-state", state)

    section_header = f"#### 回合 {turn_id}｜{args.node_id}"
    if args.kind == "qa":
        section_header += "（問答互動）"
    elif args.kind == "summary":
        section_header += "（總覽）"

    text = text.rstrip() + f"\n\n{section_header}\n\n{content}\n"
    atomic_write_text(notes_path, text)

    done_count = sum(1 for n in nodes if n.get("status") == "已完成")
    progress_str = f"{done_count}/{len(nodes)}"

    # Tier-2 event-driven sync if inside a learning plan and milestone reached
    plan_synced = False
    if args.mark_done:
        plan_root, tid = _find_plan_root_for_note(notes_path)
        if plan_root and tid:
            status = "已完成" if (nodes and done_count == len(nodes)) else "進行中"
            plan_synced = _update_plan_for_topic(
                plan_root,
                tid,
                notes_file=notes_path.name,
                status=status,
                progress=progress_str,
                current_node=state.get("current_node", ""),
            )

    return {
        "ok": True,
        "already_saved": False,
        "notes_path": str(notes_path),
        "turn_id": turn_id,
        "progress": progress_str,
        "current_node": state.get("current_node", ""),
        "plan_synced": plan_synced,
    }


def cmd_sync_plan(args: argparse.Namespace) -> dict:
    plan_root = Path(args.plan).expanduser().resolve()
    plan_file = plan_root / PLAN_REL_PATH
    if not plan_file.is_file():
        raise FileNotFoundError(f"找不到總進度表：{plan_file}")

    html_name = Path(args.html_file).name if args.html_file else None
    notes_name = Path(args.notes_file).name if args.notes_file else None
    if args.topic_id and (html_name or notes_name or args.status):
        _update_plan_for_topic(
            plan_root,
            args.topic_id,
            notes_file=notes_name,
            html_file=html_name,
            status=args.status,
            progress=args.progress,
            current_node=args.current_node,
        )

    text = plan_file.read_text(encoding="utf-8")
    pstate = extract_json_block(text, PLAN_STATE_BLOCK_RE) or {}
    return {
        "ok": True,
        "plan_root": str(plan_root),
        "plan_file": str(plan_file),
        "plan_title": pstate.get("plan_title", ""),
        "topics": _summarize_plan_topics(pstate),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="knowledge-map-learning workspace & state CLI")
    parser.add_argument("--registry", help="自訂全域註冊表 JSON 路徑（測試隔離用）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_res = sub.add_parser("resolve", help="解析存檔根目錄並偵測既有計畫或續學筆記")
    p_res.add_argument("--topic", required=True)
    p_res.add_argument("--root")
    p_res.add_argument("--workspace")

    p_ip = sub.add_parser("init-plan", help="延遲建夾初始化學習計畫總進度表")
    p_ip.add_argument("--title", required=True)
    p_ip.add_argument("--root")
    p_ip.add_argument("--spec-file")

    p_in = sub.add_parser("init-note", help="建立主題資料夾與初始 Markdown 筆記")
    p_in.add_argument("--topic", required=True)
    p_in.add_argument("--root")
    p_in.add_argument("--plan-topic-id")
    p_in.add_argument("--archetype")
    p_in.add_argument("--spec-file")

    p_fl = sub.add_parser("flush", help="逐回合冪等原子落盤並同步狀態")
    p_fl.add_argument("--notes", required=True)
    p_fl.add_argument("--turn-id", required=True)
    p_fl.add_argument("--node-id", required=True)
    p_fl.add_argument("--kind", choices=["lecture", "qa", "summary"], default="lecture")
    p_fl.add_argument("--mark-done", action="store_true")
    p_fl.add_argument("--current-node")
    p_fl.add_argument("--push-return")
    p_fl.add_argument("--pop-return", action="store_true")
    p_fl.add_argument("--content-file", required=True)

    p_sp = sub.add_parser("sync-plan", help="同步學習計畫總進度表並輸出摘要")
    p_sp.add_argument("--plan", required=True)
    p_sp.add_argument("--topic-id")
    p_sp.add_argument("--notes-file")
    p_sp.add_argument("--html-file")
    p_sp.add_argument("--status")
    p_sp.add_argument("--progress")
    p_sp.add_argument("--current-node")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "resolve":
            res = cmd_resolve(args)
        elif args.command == "init-plan":
            res = cmd_init_plan(args)
        elif args.command == "init-note":
            res = cmd_init_note(args)
        elif args.command == "flush":
            res = cmd_flush(args)
        elif args.command == "sync-plan":
            res = cmd_sync_plan(args)
        else:
            raise ValueError(f"未知指令：{args.command}")
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
