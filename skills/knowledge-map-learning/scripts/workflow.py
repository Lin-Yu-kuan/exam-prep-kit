"""知識地圖的節點驗證、狀態轉移和大綱渲染。所有操作不依賴檔案系統。"""

import re

PENDING, ACTIVE, DONE = "未開始", "進行中", "已完成"
NODE_ID = re.compile(r"M[1-9]\d*-[1-9]\d*[a-z]?")


def normalize_nodes(raw, previous=None):
    """更新時以前一版進度為準，禁止靠提交大綱改寫完成紀錄。"""
    if not isinstance(raw, list) or not raw:
        raise ValueError("請提供非空的 nodes 陣列")
    nodes = []
    seen = set()
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("節點必須是物件")
        node = dict(item)
        nid = node.get("id")
        if not isinstance(nid, str) or not NODE_ID.fullmatch(nid) or nid in seen:
            raise ValueError(f"節點 ID 無效或重複：{nid}")
        seen.add(nid)
        for key in ("title", "value", "module"):
            value = node.get(key, "")
            if not isinstance(value, str) or (key == "title" and not value.strip()):
                raise ValueError(f"{nid} 欄位無效：{key}")
            if key in node:
                node[key] = " ".join(value.split())
        if node.setdefault("status", PENDING) not in (PENDING, ACTIVE, DONE):
            raise ValueError(f"{nid} 狀態無效")
        if previous is not None:
            node["status"] = previous.get(nid, PENDING)
        nodes.append(node)
    return nodes


def check_id(state, nid):
    if not any(n["id"] == nid for n in state["nodes"]):
        raise ValueError(f"大綱中沒有節點 {nid}")


def progress(state):
    nodes = state["nodes"]
    return f"{sum(n.get('status') == DONE for n in nodes)}/{len(nodes)}"


def phase(state):
    current = state["current_node"]
    if all(n.get("status") == DONE for n in state["nodes"]):
        return "completed"
    if any(n["id"] == current and n.get("status") == DONE for n in state["nodes"]):
        return "node_done"
    return "awaiting_answer" if state.get("phase") == "awaiting_answer" else "ready"


def select(state, target):
    check_id(state, target)
    # 舊版只記錄當前回合，第一次切換時把原問題保留在該節點。
    waiting = set(state.get("awaiting_nodes", []))
    if state.get("phase") == "awaiting_answer":
        waiting.add(state["current_node"])
    state["awaiting_nodes"] = [
        n["id"] for n in state["nodes"] if n["id"] in waiting and n.get("status") != DONE
    ]
    state["phase"] = "awaiting_answer" if target in state["awaiting_nodes"] else "ready"
    state["current_node"] = target
    for n in state["nodes"]:
        if n.get("status") != DONE:
            n["status"] = ACTIVE if n["id"] == target or n["id"] in waiting else PENDING
    state["phase"] = phase(state)


def navigate(state, action, target=None):
    """依正式大綱的排列順序前進，不假設 ID 連號。跳讀不自動完成節點。"""
    current = state["current_node"]
    check_id(state, current)
    stack = state.setdefault("return_stack", [])
    if action == "jump":
        check_id(state, target)
        if target != current and (not stack or stack[-1] != current):
            stack.append(current)
    elif action == "return":
        target = stack.pop() if stack else current
    elif action == "next":
        nodes = state["nodes"]
        idx = next(i for i, n in enumerate(nodes) if n["id"] == current)
        ordered = nodes[idx + 1:] + nodes[:idx + 1]
        target = next((n["id"] for n in ordered if n.get("status") != DONE), current)
    else:
        raise ValueError("未知導覽動作")
    select(state, target)


def save_turn(state, args):
    check_id(state, args.node_id)
    if args.current_node:
        check_id(state, args.current_node)
    if args.push_return:
        check_id(state, args.push_return)
    if args.push_return and args.pop_return:
        raise ValueError("不能同時推入與取出返回錨點")
    if getattr(args, "advance", False) and (args.current_node or args.pop_return or args.push_return
                                          or not args.mark_done or args.node_id != state["current_node"]):
        raise ValueError("自動前進僅適用於完成目前節點，不可另指定導航")
    if args.mark_done:
        for node in state["nodes"]:
            if node["id"] == args.node_id:
                node["status"] = DONE
    stack = state.setdefault("return_stack", [])
    if args.push_return and args.push_return != args.current_node and (not stack or stack[-1] != args.push_return):
        stack.append(args.push_return)
    if args.pop_return:
        if args.current_node and stack and args.current_node != stack[-1]:
            raise ValueError("指定節點與返回錨點不符")
        navigate(state, "return")
    elif getattr(args, "advance", False):
        navigate(state, "next")
    else:
        select(state, args.current_node or state["current_node"])
    if args.node_id == state["current_node"] and state["phase"] == "ready" and args.kind != "summary":
        state["phase"] = "awaiting_answer"
        state["awaiting_nodes"].append(args.node_id)


def revise(state, spec):
    previous = {n["id"]: n.get("status", PENDING) for n in state["nodes"]}
    archived = state.get("archived_status", {})
    nodes = normalize_nodes(spec.get("nodes"), {**archived, **previous})
    ids = {n["id"] for n in nodes}
    old = state["current_node"]
    fallback = next((n["id"] for n in nodes if n["status"] != DONE), nodes[0]["id"])
    target = spec.get("current_node") or (old if old in ids else fallback)
    state["nodes"] = nodes
    state["archived_status"] = {k: v for k, v in {**archived, **previous}.items() if k not in ids}
    state["return_stack"] = [nid for nid in state.get("return_stack", []) if nid in ids]
    state["outline_version"] = state.get("outline_version", 1) + 1
    select(state, target)


def render_outline(nodes):
    names = {}
    for node in nodes:
        group = node["id"].split("-")[0]
        if node.get("module"):
            if names.setdefault(group, node["module"]) != node["module"]:
                raise ValueError(f"{group} 模組名稱不一致")
    lines = ["### 🧭 學習脈絡全景圖", ""]
    last = None
    for node in nodes:
        group = node["id"].split("-")[0]
        if group != last:
            label = f"{group} {names.get(group, '')}".strip()
            lines.append(f"- **{label}**")
            last = group
        detail = f"：{node['value']}" if node.get("value") else ""
        lines.append(f"  - `{node['id']}` {node['title']}{detail}")
    return "\n".join(lines)
