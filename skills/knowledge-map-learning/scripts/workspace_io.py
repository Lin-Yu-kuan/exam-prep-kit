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

if __package__:
    from . import workflow
else:
    import workflow

if hasattr(sys.stdin, "reconfigure") and not sys.stdin.isatty():
    sys.stdin.reconfigure(encoding="utf-8-sig")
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
    # 僅讀到第一個狀態區塊結束，避免把歷年講義載入記憶體。
    with notes_path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            if line.strip() == "```learning-state":
                break
        else:
            return None
        block = []
        for line in stream:
            if line.strip() == "```":
                break
            block.append(line)
        else:
            return None
    try:
        state = json.loads("".join(block))
    except json.JSONDecodeError:
        return None
    if not state:
        return None
    nodes = state.get("nodes", [])
    if not nodes or not state.get("current_node"):
        return None
    return {
        "notes_path": str(notes_path.resolve()),
        "topic": state.get("topic", notes_path.stem),
        "archetype": state.get("archetype"),
        "current_node": state.get("current_node", ""),
        "progress": workflow.progress(state),
        "phase": workflow.phase(state),
        "outline_version": state.get("outline_version", 1),
        "nodes": nodes,
        "return_stack": state.get("return_stack", []),
        "saved_turn_ids": state.get("saved_turn_ids", []),
    }


def _rank(query, title, unit=False):
    name = title.strip().casefold()
    if not query or not name:
        return None
    if query == name:
        return int(unit)
    if query in name or name in query:
        return 2 + int(unit)
    return None


def _match_plans(files, query, *, explicit=False):
    """先跨計畫比較順位，平手時交由使用者消歧。"""
    q = query.strip().casefold()
    matches = []
    unmatched = None
    for path in files:
        if not path.is_file():
            continue
        state = extract_json_block(path.read_text(encoding="utf-8"), PLAN_STATE_BLOCK_RE)
        if not state:
            if explicit:
                raise ValueError("總進度表缺少有效狀態，未建立新筆記")
            continue
        root = path.parent.parent.resolve()
        topics = state.get("topics", [])
        if explicit:
            unmatched = dict(mode="plan_unmatched", plan_root=str(root), plan_file=str(path),
                             plan_title=state.get("plan_title", ""), topics=_summarize_plan_topics(state))
        for t in topics:
            names = [t.get("title", ""), *t.get("units", [])]
            for i, name in enumerate(names):
                score = _rank(q, str(name), i > 0)
                if score is not None:
                    matches.append((score, root, state, t, i, name))
    if not matches:
        return unmatched
    best = min(m[0] for m in matches)
    hits = [m for m in matches if m[0] == best]
    if len(hits) > 1:
        return {"mode": "ambiguous", "candidates": [
            dict(plan_root=str(root), id=t["id"], title=t["title"], unit=name if i else None,
                 unit_index=i or None, folder=t["folder"])
            for _, root, _, t, i, name in hits]}
    _, root, state, topic, i, name = hits[0]
    unit = {"index": i, "title": name} if i else None
    return _build_plan_hit(root, state, topic, "unit" if unit else "topic", unit)


def match_topic_in_plan(plan_file: Path, query: str) -> dict | None:
    return _match_plans([plan_file], query, explicit=True)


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


def _registered_notes(registry, topic, root=None, *, exact=False):
    query = topic.strip().casefold()
    ranked = []
    for record in registry.get("notes", []):
        path = Path(record.get("notes_path", ""))
        if root is not None and root / "learning-notes" not in (path.parent, path.parent.parent):
            continue
        score = _rank(query, record.get("topic", ""))
        if score is not None and (not exact or score == 0):
            ranked.append((score, path))
    # 註冊表已按建立時間由新到舊排列，同名筆記取最新建立者。
    for _, path in sorted(ranked, key=lambda item: item[0]):
        summary = summarize_note_state(path)
        if summary and _rank(query, summary["topic"]) is not None:
            return summary
    return None


def _file_stamp(path):
    stat = path.stat()
    return [stat.st_mtime_ns, stat.st_size]


def cmd_index_notes(args):
    """建立選用的標題索引，不複製講義或學生問答。"""
    root = Path(args.root).expanduser().resolve() / "learning-notes"
    if not root.is_dir():
        raise ValueError("找不到 learning-notes 目錄")
    reg_path = default_registry_path(args.registry)
    registry = load_registry(reg_path)
    entries = {}
    for path in root.rglob("*.md"):
        stamp = _file_stamp(path)
        summary = summarize_note_state(path)
        if summary:
            entries[str(path)] = [stamp, summary["topic"]]
    registry.setdefault("topic_index", {})[str(root)] = entries
    save_registry(reg_path, registry)
    return {"ok": True, "indexed": len(entries)}


def find_standalone_note(base_dir: Path, topic: str, registry=None) -> dict | None:
    ln_dir = base_dir / "learning-notes"
    if not ln_dir.is_dir():
        return None
    hit = _registered_notes(registry or {}, topic, base_dir, exact=True)
    if hit:
        return hit
    safe = sanitize_filename(topic)
    query = topic.strip().casefold()
    for path in (ln_dir / safe / f"{safe}.md", ln_dir / f"{safe}.md"):
        summary = summarize_note_state(path)
        if summary and _rank(query, summary["topic"]) == 0:
            return summary
    # 舊版筆記或已移動的資料夾仍可利用狀態區塊尋找。
    index = (registry or {}).get("topic_index", {}).get(str(ln_dir), {})
    best = None
    for path in ln_dir.rglob("*.md"):
        cached = index.get(str(path))
        if cached and _rank(query, cached[1]) is None and cached[0] == _file_stamp(path):
            continue
        summary = summarize_note_state(path)
        if summary:
            rank = _rank(query, summary["topic"])
            if rank == 0:
                return summary
            if rank is not None and best is None:
                best = summary
    return best


def cmd_resolve(args: argparse.Namespace) -> dict:
    reg_path = default_registry_path(args.registry)
    reg_data = load_registry(reg_path)
    topic = args.topic.strip()

    if not topic:
        raise ValueError("主題不能為空")
    selected = getattr(args, "plan_topic_id", None)
    if selected:
        if not args.root:
            raise ValueError("依主題 ID 定位需要 --root")
        root = Path(args.root).expanduser().resolve()
        text = (root / PLAN_REL_PATH).read_text(encoding="utf-8")
        state = extract_json_block(text, PLAN_STATE_BLOCK_RE) or {}
        entry = next((t for t in state.get("topics", []) if t["id"] == selected), None)
        if not entry:
            raise ValueError("指定的計畫主題不存在")
        hit = _build_plan_hit(root, state, entry, "topic", None)
        return dict(hit, source="explicit_root")

    # Priority 1: Explicit --root
    if args.root:
        root = Path(args.root).expanduser().resolve()
        plan_file = root / PLAN_REL_PATH
        if plan_file.is_file():
            hit = match_topic_in_plan(plan_file, topic)
            if hit:
                hit["source"] = "explicit_root"
                return hit
        note = find_standalone_note(root, topic, reg_data)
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
            note = find_standalone_note(ws, topic, reg_data)
            if note:
                return {"mode": "standalone_resume", "source": "workspace_existing", "root": str(ws), "existing_note": note}
            return {"mode": "standalone_new", "source": "workspace_existing", "root": str(ws)}

    # Priority 3: Global registry plans & notes
    plans = [Path(p["root"]) / PLAN_REL_PATH for p in reg_data.get("plans", [])]
    hit = _match_plans(plans, topic)
    if hit:
        hit["source"] = "registry_plan"
        return hit

    summary = _registered_notes(reg_data, topic)
    if summary:
        folder = Path(summary["notes_path"]).parent
        if folder.parent.name == "learning-notes":
            folder = folder.parent
        return {"mode": "standalone_resume", "source": "registry_note",
                "root": str(folder.parent), "existing_note": summary}

    # Fallback: Global default root (safe outside git repos)
    def_root = default_knowledge_root(reg_data)
    def_plan = def_root / PLAN_REL_PATH
    if def_plan.is_file():
        hit = match_topic_in_plan(def_plan, topic)
        if hit and hit.get("mode") in ("plan_hit", "ambiguous"):
            hit["source"] = "default_root_plan"
            return hit
    note = find_standalone_note(def_root, topic, reg_data)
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

    plan_file = plan_root / PLAN_REL_PATH
    if plan_file.exists():
        raise FileExistsError("此處已有學習計畫，請用 resolve 續學，或指定其他根目錄")
    spec = load_spec(args.spec_file) if args.spec_file else {}
    raw_topics = spec.get("topics", [])
    topics = []
    for idx, t in enumerate(raw_topics, start=1):
        tid = t.get("id") or f"T{idx:02d}"
        title = t.get("title", f"主題 {idx}")
        safe_folder = t.get("folder") or f"{idx:02d}_{sanitize_filename(title, max_len=40)}"
        units = t.get("units", [])
        if not isinstance(tid, str) or not tid.strip() or not str(title).strip():
            raise ValueError("請提供有效的主題 ID 和名稱")
        if safe_folder in (".", "..") or sanitize_filename(safe_folder) != safe_folder:
            raise ValueError("主題資料夾須為單一合法名稱")
        if any(prev["id"] == tid or prev["folder"].casefold() == safe_folder.casefold() for prev in topics):
            raise ValueError("主題 ID 或資料夾重複")
        if not isinstance(units, list) or not all(isinstance(u, str) and u.strip() for u in units):
            raise ValueError("units 須為單元名稱陣列")
        topics.append({
            "id": tid,
            "title": title,
            "folder": safe_folder,
            "notes_file": "",
            "html_file": "",
            "status": "未開始",
            "progress": "0/0",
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

    _save_plan(plan_root, text, plan_state)
    return True


def _save_plan(plan_root, text, plan_state):
    plan_file = plan_root / PLAN_REL_PATH
    topics = plan_state["topics"]
    plan_state["updated_at"] = now_iso()
    new_table = render_plan_table(topics, plan_root)
    if not PLAN_TABLE_BLOCK_RE.search(text):
        raise ValueError("總進度表格式有異，保留原檔")
    text = PLAN_TABLE_BLOCK_RE.sub(lambda _m: new_table, text, count=1)
    text = re.sub(r"^> 最後更新：.*$", f"> 最後更新：{now_display()}", text, count=1, flags=re.MULTILINE)
    text = replace_json_block(text, PLAN_STATE_BLOCK_RE, "learning-plan-state", plan_state)
    atomic_write_text(plan_file, text)


def _initial_state(spec):
    nodes = workflow.normalize_nodes(spec.get("nodes"))
    state = {
        "schema_version": "1.0",
        "outline_version": 1,
        "nodes": nodes,
        "return_stack": [],
        "saved_turn_ids": [],
    }
    workflow.select(state, spec.get("current_node") or nodes[0]["id"])
    return state


def _outline(state):
    return workflow.render_outline(state["nodes"]) + "\n\n" + render_nodes_table(state["nodes"])


def cmd_outline(args):
    if args.notes:
        _, _, state = _read_note(args.notes)
    else:
        state = _initial_state(load_spec(args.spec_file))
    return {"markdown": _outline(state), **_status(state)}


def cmd_init_note(args: argparse.Namespace) -> dict:
    reg_path = default_registry_path(args.registry)
    reg_data = load_registry(reg_path)
    spec = load_spec(args.spec_file) if args.spec_file else {}

    safe_topic = sanitize_filename(args.topic)
    root = Path(args.root).expanduser().resolve() if args.root else default_knowledge_root(reg_data)

    plan_file = root / PLAN_REL_PATH
    plan_topic_folder = None
    if args.plan_topic_id:
        if not plan_file.is_file():
            raise ValueError("指定的學習計畫不存在")
        plan_state = extract_json_block(plan_file.read_text(encoding="utf-8"), PLAN_STATE_BLOCK_RE) or {}
        topic = next((t for t in plan_state.get("topics", []) if t["id"] == args.plan_topic_id), None)
        if not topic:
            raise ValueError("指定的計畫主題不存在")
        plan_topic_folder = topic["folder"]
        if topic.get("notes_file") or any((root / plan_topic_folder).glob("*.md")):
            raise FileExistsError("此計畫主題已有筆記，請使用 resolve 續學或 update-outline")

    state = _initial_state(spec)
    state.update(course_id=spec.get("course_id") or uuid.uuid4().hex[:12], topic=args.topic,
                 archetype=args.archetype or spec.get("archetype") or "dynamic")
    nodes = state["nodes"]
    outline_md = spec.get("outline_md", "").strip() or workflow.render_outline(nodes)
    if plan_topic_folder:
        topic_dir = root / plan_topic_folder
    else:
        topic_dir = root / "learning-notes" / safe_topic

    topic_dir.mkdir(parents=True, exist_ok=True)
    notes_path = unique_path(topic_dir, safe_topic, ".md")

    parts = [f"# {args.topic}\n"]
    if outline_md:
        parts.append(outline_md + "\n")
    parts.append(render_nodes_table(nodes) + "\n")
    parts.append(f"```learning-state\n{json.dumps(state, ensure_ascii=False, indent=2)}\n```\n")
    parts.append("## 學習紀錄\n")

    atomic_write_text(notes_path, "\n".join(parts))
    register_note(reg_path, notes_path, args.topic)

    if args.plan_topic_id:
        _sync_note(notes_path, state)

    return {
        "ok": True,
        "notes_path": str(notes_path.resolve()),
        "topic_dir": str(topic_dir.resolve()),
        "nodes_count": len(nodes),
        **_status(state),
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
                if t.get("folder") == folder_name and t.get("notes_file") in ("", None, notes_path.name):
                    return parent.resolve(), t.get("id")
    return None, None


def _status(state):
    return dict(progress=workflow.progress(state), current_node=state["current_node"],
                phase=workflow.phase(state), return_stack=state.get("return_stack", []),
                outline_version=state.get("outline_version", 1))


def _topic_fields(path, state):
    return dict(notes_file=path.name, progress=workflow.progress(state),
                status="已完成" if workflow.phase(state) == "completed" else "進行中",
                current_node=state["current_node"])


def _sync_note(path, state):
    root, tid = _find_plan_root_for_note(path)
    return bool(root and tid and _update_plan_for_topic(root, tid, **_topic_fields(path, state)))


def _read_note(path):
    path = Path(path).expanduser().resolve()
    text = path.read_text(encoding="utf-8")
    state = extract_json_block(text, STATE_BLOCK_RE)
    if not state:
        raise ValueError("筆記缺少有效 learning-state，保留原檔")
    state["nodes"] = workflow.normalize_nodes(state.get("nodes"))
    workflow.check_id(state, state.get("current_node"))
    return path, text, state


def _write_note(path, text, state, *, append="", revise=False, sync=True):
    block = STATE_BLOCK_RE.search(text)
    table = TABLE_BLOCK_RE.search(text, 0, block.start())
    if not table and "| ID |" not in text[:block.start()]:
        # 最早期的平放筆記可能只有狀態區塊，首次儲存時補回表格。
        text = text[:block.start()] + render_nodes_table(state["nodes"]) + "\n\n" + text[block.start():]
        table = TABLE_BLOCK_RE.search(text)
    if not table:
        raise ValueError("筆記進度表格式有異，保留原檔")
    if revise:
        # 既有自訂前言保留，只替換自動產生的大綱與表格。
        heading = re.search(r"^### 🧭 學習脈絡全景圖[^\n]*$", text[:table.start()], re.M)
        start = heading.start() if heading else table.start()
        text = text[:start] + _outline(state) + text[table.end():]
    else:
        text = text[:table.start()] + render_nodes_table(state["nodes"]) + text[table.end():]
    text = replace_json_block(text, STATE_BLOCK_RE, "learning-state", state)
    if append:
        text = text.rstrip() + "\n\n" + append + "\n"
    atomic_write_text(path, text)
    result = dict(ok=True, notes_path=str(path), plan_synced=False, **_status(state))
    if sync:
        try:
            result["plan_synced"] = _sync_note(path, state)
        except (ValueError, OSError) as exc:
            result["sync_warning"] = f"筆記已儲存，請修復總表後執行 sync-plan：{exc}"
    return result


def cmd_navigate(args):
    path, text, state = _read_note(args.notes)
    if (args.action == "jump") != bool(args.target):
        raise ValueError("僅 jump 需要 --target")
    workflow.navigate(state, args.action, args.target)
    return _write_note(path, text, state)


def cmd_update_outline(args):
    path, text, state = _read_note(args.notes)
    if args.version is not None and args.version != state.get("outline_version", 1):
        raise ValueError("大綱已變更，請取得最新版本再調整")
    workflow.revise(state, load_spec(args.spec_file))
    return _write_note(path, text, state, revise=True)


def cmd_flush(args: argparse.Namespace) -> dict:
    path, text, state = _read_note(args.notes)
    saved = state.setdefault("saved_turn_ids", [])
    turn_id = args.turn_id or uuid.uuid4().hex
    if turn_id in saved:
        return dict(ok=True, already_saved=True, notes_path=str(path), turn_id=turn_id, **_status(state))
    before = state["current_node"]
    workflow.save_turn(state, args)
    content = (sys.stdin.read() if args.content_file == "-" else
               Path(args.content_file).read_text(encoding="utf-8")).strip()
    if not content:
        raise ValueError("回合內容不可空白")
    saved.append(turn_id)
    suffix = {"qa": "（問答互動）", "summary": "（總覽）"}.get(args.kind, "")
    entry = f"#### 回合 {turn_id}｜{args.node_id}{suffix}\n\n{content}"
    result = _write_note(path, text, state, append=entry,
                         sync=args.mark_done or before != state["current_node"])
    return dict(result, already_saved=False, turn_id=turn_id)


def cmd_sync_plan(args: argparse.Namespace) -> dict:
    root = Path(args.plan).expanduser().resolve()
    plan_file = root / PLAN_REL_PATH
    text = plan_file.read_text(encoding="utf-8")
    plan = extract_json_block(text, PLAN_STATE_BLOCK_RE)
    if not plan or not isinstance(plan.get("topics"), list):
        raise ValueError("無法讀取總進度表，保留原檔")
    topics = plan["topics"]
    if args.topic_id and not any(t["id"] == args.topic_id for t in topics):
        raise ValueError("指定的主題不存在")
    changed = False
    warnings = []
    for topic in topics:
        if args.topic_id and topic["id"] != args.topic_id:
            continue
        folder = root / topic["folder"]
        fields = {}
        filename = topic.get("notes_file")
        if filename:
            path = folder / filename
        else:
            candidates = list(folder.glob("*.md"))
            path = candidates[0] if len(candidates) == 1 else None
            if len(candidates) > 1:
                warnings.append(f"{topic['id']} 有多份筆記，未自動選擇")
            elif not candidates:
                fields["progress"] = "0/0"
        if path:
            try:
                summary = summarize_note_state(path)
                if not summary:
                    raise ValueError("筆記遺失或狀態異常")
                summary["nodes"] = workflow.normalize_nodes(summary["nodes"])
                workflow.check_id(summary, summary["current_node"])
                fields = _topic_fields(path, summary)
            except (ValueError, OSError) as exc:
                warnings.append(f"{topic['id']} 保留原進度，{exc}")
        # 保留舊版 CLI 的單主題手動指定欄位；下一次一般同步仍依筆記重算。
        if args.topic_id:
            for key in ("html_file", "notes_file", "status", "progress", "current_node"):
                value = getattr(args, key)
                if value is not None:
                    fields[key] = Path(value).name if key.endswith("_file") else value
        if any(topic.get(k) != v for k, v in fields.items()):
            topic.update(fields)
            changed = True
    if changed:
        _save_plan(root, text, plan)
    return dict(ok=True, plan_root=str(root), plan_file=str(plan_file),
                plan_title=plan.get("plan_title", ""), topics=_summarize_plan_topics(plan),
                warnings=warnings, changed=changed)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="knowledge-map-learning workspace & state CLI")
    parser.add_argument("--registry", help="自訂全域註冊表 JSON 路徑（測試隔離用）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_res = sub.add_parser("resolve", help="解析存檔根目錄並偵測既有計畫或續學筆記")
    p_res.add_argument("--topic", required=True)
    p_res.add_argument("--root")
    p_res.add_argument("--workspace")
    p_res.add_argument("--plan-topic-id", help="搭配 --root 選取同名主題")

    p_index = sub.add_parser("index-notes", help="為大型獨立筆記目錄建立標題索引")
    p_index.add_argument("--root", required=True)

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

    p_outline = sub.add_parser("outline", help="從一份節點資料產生大綱與進度表")
    source = p_outline.add_mutually_exclusive_group(required=True)
    source.add_argument("--spec-file")
    source.add_argument("--notes")
    p_update = sub.add_parser("update-outline", help="更新大綱，保留歷史講義")
    p_update.add_argument("--notes", required=True)
    p_update.add_argument("--spec-file", required=True)
    p_update.add_argument("--version", type=int)
    p_nav = sub.add_parser("navigate", help="跳讀、返回或前往下一個未完成節點")
    p_nav.add_argument("--notes", required=True)
    p_nav.add_argument("--action", required=True, choices=["jump", "return", "next"])
    p_nav.add_argument("--target")

    p_fl = sub.add_parser("flush", help="逐回合冪等原子落盤並同步狀態")
    p_fl.add_argument("--advance", action="store_true")
    p_fl.add_argument("--notes", required=True)
    p_fl.add_argument("--turn-id")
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
    p_sp.add_argument("--status", choices=[workflow.PENDING, workflow.ACTIVE, workflow.DONE])
    p_sp.add_argument("--progress")
    p_sp.add_argument("--current-node")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "resolve":
            res = cmd_resolve(args)
        elif args.command == "index-notes":
            res = cmd_index_notes(args)
        elif args.command == "init-plan":
            res = cmd_init_plan(args)
        elif args.command == "init-note":
            res = cmd_init_note(args)
        elif args.command == "outline":
            res = cmd_outline(args)
        elif args.command == "update-outline":
            res = cmd_update_outline(args)
        elif args.command == "navigate":
            res = cmd_navigate(args)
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
