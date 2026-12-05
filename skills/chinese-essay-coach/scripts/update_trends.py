"""
國考國文作文題庫增量更新與互動趨勢報告編譯器 (chinese-essay-coach)

用法：
  python update_trends.py --build [--window 7] [--out path/to/dashboard.html]
  python update_trends.py --ingest <zip_or_folder_path> [--window 7]
  python update_trends.py --diff 115 114
"""

from __future__ import annotations

import argparse
import html as html_lib
import json
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
DB_PATH = SKILL_DIR / "data" / "essays_db.json"
DEFAULT_MD_PATH = SKILL_DIR / "references" / "trend-report.md"
DEFAULT_HTML_PATH = SKILL_DIR / "assets" / "essay_trends_dashboard.html"
DEFAULT_HANDBOOK_HTML = SKILL_DIR / "assets" / "guokao_essay_handbook.html"
DEFAULT_HANDBOOK_MD = SKILL_DIR / "assets" / "guokao_essay_handbook.md"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from handbook_builder import build_handbook_html, build_notion_toggle_markdown

THEME_ORDER = [
    "逆境韌性與自我修養",
    "閱讀思辨與文化傳承",
    "職場倫理與公僕精神",
    "人際溝通與社會關懷",
    "宏觀視野與創新變革",
    "科技衝擊與數位素養",
    "永續發展與環境共生",
]

FORMAT_ORDER = [
    "長文-引導論述",
    "長文-傳統命題",
    "短文-閱讀評析",
    "短文-情境應用",
]

THEMES_KEYWORDS = [
    (
        "職場倫理與公僕精神",
        [
            "公務", "公僕", "廉潔", "貪", "子罕", "誠信", "正直", "誠實", "詐欺", "詐騙", "自欺",
            "民無信", "防微杜漸", "敬業", "職業", "專業", "工匠", "匠心", "負責", "責任", "倫理", "法治", "正義",
            "清廉", "執法", "司法", "公平", "秩序", "破窗", "守法", "初心", "使命", "公私",
            "分寸", "權力", "監督", "信任", "信賴", "服務", "奉獻", "勞動", "工作", "多工",
            "過勞", "躺平", "倦怠", "職人", "盡責", "當責", "公部門", "行政",
        ],
    ),
    (
        "科技衝擊與數位素養",
        [
            "AI", "人工智慧", "數位", "網路", "社群", "手機", "科技", "演算法", "機器人",
            "自動化", "資訊", "假訊息", "查證", "真實性", "取消文化", "鉤癮", "上癮",
            "網紅", "虛擬", "元宇宙", "媒體", "大數據", "智慧", "線上", "遠距", "螢幕",
        ],
    ),
    (
        "逆境韌性與自我修養",
        [
            "挫折", "逆境", "失敗", "困難", "困境", "壓力", "弱點", "缺陷", "磨難", "痛苦",
            "勇氣", "堅持", "毅力", "擇善", "執著", "放下", "寬容", "包容", "謙虛", "謙卑",
            "反省", "自省", "自律", "孤獨", "獨處", "靜", "慢", "等待", "沉潛", "破繭",
            "際遇", "選擇", "抉擇", "改變", "轉念", "樂觀", "自信", "焦慮", "恐懼", "突破",
            "挑戰", "適應", "彈性", "韌性", "長大", "成熟", "人生", "生命", "態度", "習慣",
            "細節", "自我定位", "按部就班", "隨遇而安", "留白", "珍惜",
        ],
    ),
    (
        "人際溝通與社會關懷",
        [
            "溝通", "傾聽", "同理", "尊重", "人際", "五倫", "朋友", "家庭", "父母", "親情",
            "代溝", "衝突", "合作", "團隊", "共好", "利他", "給予", "分享", "善良", "博愛座",
            "弱勢", "公益", "志工", "關懷", "偏鄉", "長照", "高齡", "老人", "孤老", "社工",
            "助人", "溫暖", "善意", "愛", "禮讓", "陪伴", "對話", "理解", "誤解", "和諧",
        ],
    ),
    (
        "永續發展與環境共生",
        [
            "環境", "生態", "自然", "永續", "氣候", "暖化", "減碳", "能源", "環保", "塑膠",
            "農藥", "木村秋則", "土地", "山林", "海洋", "垃圾", "資源", "節儉", "惜物",
            "極簡", "消費", "居住", "房價", "都市", "鄉村", "地方創生", "食安", "糧食",
        ],
    ),
    (
        "閱讀思辨與文化傳承",
        [
            "閱讀", "讀書", "書籍", "書寫", "文字", "文學", "詩", "詞", "經典", "文化",
            "傳統", "歷史", "記憶", "收藏", "古人", "藝術", "美學", "語言", "故事", "想像力",
            "思考", "思辨", "真知", "無知", "判斷", "陳述", "知識", "學習", "教育", "終身學習",
            "求知", "好奇", "博物館", "古蹟", "本土", "母語", "故鄉", "地方",
        ],
    ),
    (
        "宏觀視野與創新變革",
        [
            "創新", "變革", "改革", "突破框架", "舒適圈", "蜜蜂", "人造花", "視野", "格局",
            "國際", "全球", "跨界", "多元", "未來", "時代", "潮流", "趨勢", "競爭力",
            "領導", "決策", "遠見", "長期", "理想", "夢想", "目標", "時間", "效率",
            "變化", "通變",
        ],
    ),
]

THEME_TIPS = {
    "逆境韌性與自我修養": "扣緊「接納限制 → 沉潛轉化 → 實踐突破」，避免空談心靈雞湯，結合具體挫折克服案例。",
    "閱讀思辨與文化傳承": "從「資訊碎片化」對比「深度閱讀／獨立判斷」，進而連結公共決策所需的思辨力與人文底蘊。",
    "職場倫理與公僕精神": "國考最愛母題之一！務必帶入「依法行政、廉潔誠信、當責服務、程序正義」的公職視角。",
    "人際溝通與社會關懷": "由「傾聽同理」推展至「多元共融與制度善意」，強調溝通不是妥協，而是尋求公共最大公約數。",
    "宏觀視野與創新變革": "切忌只談口號，善用「跳脫慣性（人造花實驗）→ 跨界學習 → 制度微調」展現前瞻治理思維。",
    "科技衝擊與數位素養": "採「科技為用、人文為本」正反合立場：肯定效率便利，同時反思演算法偏見、假訊息與身心平衡。",
    "永續發展與環境共生": "新制佔比翻倍母題！建議將環保從個人惜物拉高到「世代正義、淨零轉型與在地韌性」。",
}


def normalize_text(text: str) -> str:
    t = re.sub(r"\s+", "", text)
    return t.replace("：", ":").replace("，", ",").replace("。", ".").replace("「", "").replace("」", "")


def clean_header_footer(text: str) -> str:
    skip_patterns = [
        r"^代號[:：]", r"^頁次[:：]", r"^座號[:：]", r"^全一張",
        r"^（正面）$", r"^（背面）$", r"^（請接背面）$", r"^※注意[:：]",
        r"^請以[藍藍]、黑色鋼筆", r"^請以[藍藍]、黑色鋼筆", r"^禁止使用電子計算器",
        r"^請以[藍藍]、黑色鋼筆", r"^不得於試卷上書寫姓名", r"^不得於試卷上書寫姓名",
        r"^不得於試卷上書寫姓名", r"^考試別\s*[:：]", r"^等\s*別\s*[:：]", r"^等\s*級\s*[:：]",
        r"^類\s*科", r"^科\s*目\s*[:：]", r"^考試時間\s*[:：]",
        r"^\d{3}\s*年.*考試試題$", r"^\d{3}\s*年.*特種考試", r"^\d{3}\s*年專門職業",
    ]
    combined_re = re.compile("|".join(skip_patterns))
    cleaned = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            cleaned.append("")
            continue
        if combined_re.match(s) or re.match(r"^\d{4,5}(-\d{4,5})?$", s) or re.match(r"^\d+－\d+$", s):
            continue
        cleaned.append(s)
    return "\n".join(cleaned)


def isolate_essay_section(full_text: str, folder: str) -> tuple[str, str]:
    if "本試題為單一選擇題" in full_text and "作文" not in full_text and "甲、" not in full_text:
        return ("pure_mcq", "")
    if re.search(r"本科目共\s*\d+\s*題", full_text) and "申論試卷" not in full_text:
        return ("pure_mcq", "")
    if folder == "國文(包括公文格式用語)":
        return ("pure_mcq", "")

    text = clean_header_footer(full_text)
    cut_markers = [
        r"\n\s*乙\s*[、.]\s*測驗", r"\n\s*二\s*[、.]\s*測驗",
        r"\n\s*乙\s*[、.]\s*英文", r"\n\s*丙\s*[、.]\s*測驗",
        r"\n\s*二\s*[、.]\s*公文", r"\n\s*二\s*[、.]\s*翻譯",
        r"\n\s*參\s*[、.]\s*測驗",
    ]
    for cm in cut_markers:
        m = re.search(cm, text)
        if m:
            text = text[: m.start()]

    start_markers = [
        r"甲\s*[、.]\s*作文與公文部分\s*[:：]?", r"甲\s*[、.]\s*作文與翻譯部分\s*[:：]?",
        r"甲\s*[、.]\s*作文部分\s*[:：]?", r"甲\s*[、.]\s*作文\s*[:：]?",
        r"甲\s*[、.]\s*申論題部分\s*[:：]?",
    ]
    for sm in start_markers:
        m = re.search(sm, text)
        if m:
            text = text[m.end() :]
            break

    lines = [l for l in text.splitlines() if l.strip()]
    while lines and re.match(r"^[※]", lines[0]):
        lines.pop(0)
    cleaned = "\n".join(lines).strip()
    if not cleaned or len(cleaned) < 30:
        return ("no_essay_marker", cleaned)
    if "下列" in cleaned[:120] and "\ue18c" in cleaned and "作文" not in cleaned:
        return ("pure_mcq", "")
    return ("ok", cleaned)


def split_and_classify(essay_text: str, year: int, folder: str, exam_file: str, base_id: str) -> list[dict]:
    if "翻譯" in folder:
        m2 = re.search(r"\n\s*二\s*[、.]", essay_text)
        if m2 and "作文" not in essay_text[m2.start() : m2.start() + 30]:
            essay_text = essay_text[: m2.start()].strip()
        parts = [essay_text]
    else:
        m2 = re.search(r"\n\s*二\s*[、.]\s*", essay_text)
        if m2:
            p1 = essay_text[: m2.start()].strip()
            p2 = essay_text[m2.start() :].strip()
            parts = [p2] if len(p1) < 40 else [p1, p2]
        else:
            parts = [essay_text.strip()]

    out = []
    era = "112-115 新制" if year >= 112 else "107-111 舊制"
    for idx, p in enumerate(parts, 1):
        all_pts = re.findall(r"[（(]\s*(\d+)\s*分\s*[）)]", p)
        if len(all_pts) >= 2 and all_pts[0] == "80":
            pts = int(all_pts[-1])
        elif all_pts:
            pts = int(all_pts[-1])
        else:
            pts = None

        wm = re.search(r"(?:限|不超過|約|以)\s*(\d{2,4})\s*字", p)
        word_limit = int(wm.group(1)) if wm else None
        tm = re.search(r"(?:以|為題)[「『]([^」』]+)[」』]|以[「『]([^」』]+)[」』](?:為題)?", p)
        title = re.sub(r"\s+", "", (tm.group(1) or tm.group(2))) if tm else ""

        is_short = (
            "短文" in p[:40]
            or (pts is not None and pts <= 35)
            or (word_limit is not None and word_limit <= 500)
        )
        if is_short:
            if any(k in p for k in ["如果你", "假如你", "身為", "如何因應", "建議", "看法", "策略", "處理", "面對此情境"]):
                fmt = "短文-情境應用"
            else:
                fmt = "短文-閱讀評析"
        else:
            if len(p) >= 180 or any(k in p for k in ["上文", "上述", "故事", "研究", "實驗", "學者", "引文", "摘錄", "報導", "書中"]):
                fmt = "長文-引導論述"
            else:
                fmt = "長文-傳統命題"

        scores = {}
        for tname, kws in THEMES_KEYWORDS:
            sc = sum((3 if kw in title else 0) + (1 if kw in p else 0) for kw in kws)
            scores[tname] = sc
        best_theme = max(scores, key=lambda k: scores[k])
        best_score = scores[best_theme]
        if best_score == 0:
            best_theme = "逆境韌性與自我修養"

        out.append({
            "qid": f"{base_id}-{idx}" if len(parts) > 1 else base_id,
            "paper_id": base_id,
            "is_dual_paper": len(parts) > 1,
            "q_num": idx,
            "year": year,
            "era": era,
            "folder": folder,
            "exam": exam_file,
            "points": pts,
            "word_limit": word_limit,
            "title": title,
            "format": fmt,
            "theme": best_theme,
            "theme_score": best_score,
            "text": p,
        })
    return out


def load_db() -> dict:
    if not DB_PATH.exists():
        return {"schema_version": "1.0", "default_window_years": 7, "questions": []}
    with open(DB_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def save_db(db: dict) -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DB_PATH, "w", encoding="utf-8") as f:
        json.dump(db, f, ensure_ascii=False, indent=2)


def ingest_source(source_path: Path) -> int:
    try:
        import pymupdf
    except ImportError:
        print("Error: pymupdf is required for --ingest. Install with `pip install pymupdf`.", file=sys.stderr)
        sys.exit(1)

    db = load_db()
    existing = db.get("questions", [])
    seen_keys = {(q["year"], normalize_text(q["text"])) for q in existing}
    max_paper_num = 0
    for q in existing:
        m = re.match(r"E(\d+)", q.get("paper_id", ""))
        if m:
            max_paper_num = max(max_paper_num, int(m.group(1)))

    pdf_items: list[tuple[str, str, bytes]] = []  # (folder, filename, bytes)
    if source_path.is_file() and source_path.suffix.lower() == ".zip":
        with zipfile.ZipFile(source_path, "r") as z:
            for name in z.namelist():
                if name.endswith("/") or not name.lower().endswith(".pdf"):
                    continue
                parts = name.split("/")
                folder = parts[0] if len(parts) > 1 else ""
                fn = parts[-1]
                if "測驗答案" in fn or "測驗試題" in fn or folder == "國文(包括公文格式用語)":
                    continue
                pdf_items.append((folder, fn, z.read(name)))
    elif source_path.is_dir():
        for p in source_path.rglob("*.pdf"):
            fn = p.name
            folder = p.parent.name
            if "測驗答案" in fn or "測驗試題" in fn or folder == "國文(包括公文格式用語)":
                continue
            pdf_items.append((folder, fn, p.read_bytes()))
    else:
        print(f"Error: Unsupported source path: {source_path}", file=sys.stderr)
        sys.exit(1)

    added_qs = 0
    added_papers = 0
    skipped_dup = 0
    for folder, fn, data in pdf_items:
        ym = re.match(r"^(\d{3})_", fn)
        year = int(ym.group(1)) if ym else 0
        if year == 0:
            ym2 = re.search(r"(1\d{2})年", fn)
            year = int(ym2.group(1)) if ym2 else 0
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
            full_text = "\n".join(page.get_text() for page in doc)
        except Exception:
            continue
        if len(full_text.strip()) < 50:
            continue
        status, essay_text = isolate_essay_section(full_text, folder)
        if status != "ok":
            continue

        max_paper_num += 1
        base_id = f"E{max_paper_num:03d}"
        split_qs = split_and_classify(essay_text, year, folder, fn, base_id)
        paper_added = False
        for q in split_qs:
            key = (q["year"], normalize_text(q["text"]))
            if key in seen_keys:
                skipped_dup += 1
                continue
            seen_keys.add(key)
            existing.append(q)
            added_qs += 1
            paper_added = True
        if paper_added:
            added_papers += 1
        else:
            max_paper_num -= 1

    db["questions"] = sorted(existing, key=lambda x: (x["year"], x["qid"]))
    save_db(db)
    print(f"[Ingest] Scanned {len(pdf_items)} candidate PDFs -> Added {added_qs} new questions ({added_papers} papers), skipped {skipped_dup} duplicates. Total DB: {len(db['questions'])}.")
    return added_qs


def compute_dist(qs: list[dict]) -> dict:
    total = len(qs)
    themes = Counter(q["theme"] for q in qs)
    formats = Counter(q["format"] for q in qs)
    papers = {q["paper_id"] for q in qs}
    dual_papers = {q["paper_id"] for q in qs if q.get("is_dual_paper")}
    return {
        "total": total,
        "papers": len(papers),
        "dual_papers": len(dual_papers),
        "themes": {t: themes.get(t, 0) for t in THEME_ORDER},
        "formats": {f: formats.get(f, 0) for f in FORMAT_ORDER},
    }


def print_diff(year_a: int, year_b: int) -> None:
    db = load_db()
    qs = db["questions"]
    qa = [q for q in qs if q["year"] == year_a]
    qb = [q for q in qs if q["year"] == year_b]
    if not qa or not qb:
        print(f"Insufficient data for diff: {year_a} ({len(qa)} qs) vs {year_b} ({len(qb)} qs)")
        return
    da, db_dist = compute_dist(qa), compute_dist(qb)
    print(f"=== 年度差異比對：{year_a} 年 ({da['total']} 題) vs {year_b} 年 ({db_dist['total']} 題) ===")
    print("\n【母題佔比變化】")
    for t in THEME_ORDER:
        pa = da["themes"][t] / da["total"] * 100
        pb = db_dist["themes"][t] / db_dist["total"] * 100
        delta = pa - pb
        sign = "+" if delta > 0 else ""
        print(f"  {t:12s} | {year_a}: {pa:5.1f}% ({da['themes'][t]:2d}) | {year_b}: {pb:5.1f}% ({db_dist['themes'][t]:2d}) | {sign}{delta:5.1f}%")
    print("\n【體裁佔比變化】")
    for f in FORMAT_ORDER:
        pa = da["formats"][f] / da["total"] * 100
        pb = db_dist["formats"][f] / db_dist["total"] * 100
        delta = pa - pb
        sign = "+" if delta > 0 else ""
        print(f"  {f:10s} | {year_a}: {pa:5.1f}% ({da['formats'][f]:2d}) | {year_b}: {pb:5.1f}% ({db_dist['formats'][f]:2d}) | {sign}{delta:5.1f}%")


def build_markdown(qs: list[dict], window_years: int) -> str:
    years = sorted({q["year"] for q in qs})
    max_y = max(years)
    min_active = (max_y - window_years + 1) if window_years > 0 else min(years)
    active_qs = [q for q in qs if q["year"] >= min_active]
    archived_qs = [q for q in qs if q["year"] < min_active]

    d_active = compute_dist(active_qs)
    prev_y = max_y - 1
    d_latest = compute_dist([q for q in qs if q["year"] == max_y])
    d_prev = compute_dist([q for q in qs if q["year"] == prev_y])

    lines = [
        f"# 國考國文作文歷屆趨勢報告（自動編譯版）",
        "",
        f"> **更新日期**：{datetime.now().strftime('%Y-%m-%d')} ｜ **主趨勢視窗**：{min_active}～{max_y} 年（近 {window_years if window_years > 0 else len(years)} 年，共 {d_active['total']} 題 / {d_active['papers']} 份試卷）｜ **歷史封存**：{len(archived_qs)} 題（{min(years)}～{min_active - 1 if archived_qs else min_active} 年）",
        "",
        "## 一、主趨勢視窗母題分布（依熱度排序）",
        "",
        "| 排名 | 核心母題 | 近視窗題數 | 佔比 | 核心切入重心 |",
        "| :---: | :--- | :---: | :---: | :--- |",
    ]
    ranked = sorted(THEME_ORDER, key=lambda t: -d_active["themes"][t])
    for i, t in enumerate(ranked, 1):
        cnt = d_active["themes"][t]
        pct = cnt / d_active["total"] * 100 if d_active["total"] else 0
        lines.append(f"| {i} | **{t}** | {cnt} 題 | {pct:.1f}% | {THEME_TIPS[t]} |")

    lines.extend([
        "",
        f"## 二、最新年度跨年比對（{max_y} 年 vs {prev_y} 年）",
        "",
        f"- **{max_y} 年**：{d_latest['total']} 題（{d_latest['papers']} 份試卷，雙題組 {d_latest['dual_papers']} 份）",
        f"- **{prev_y} 年**：{d_prev['total']} 題（{d_prev['papers']} 份試卷，雙題組 {d_prev['dual_papers']} 份）",
        "",
        "| 母題／體裁 | " + f"{max_y} 年佔比" + " | " + f"{prev_y} 年佔比" + " | 增減幅度 |",
        "| :--- | :---: | :---: | :---: |",
    ])
    for t in THEME_ORDER:
        p1 = d_latest["themes"][t] / d_latest["total"] * 100 if d_latest["total"] else 0
        p2 = d_prev["themes"][t] / d_prev["total"] * 100 if d_prev["total"] else 0
        diff = p1 - p2
        arrow = f"↑ +{diff:.1f}%" if diff > 0.05 else (f"↓ {diff:.1f}%" if diff < -0.05 else "— 0.0%")
        lines.append(f"| {t} | {p1:.1f}% ({d_latest['themes'][t]}) | {p2:.1f}% ({d_prev['themes'][t]}) | {arrow} |")
    for f in FORMAT_ORDER:
        p1 = d_latest["formats"][f] / d_latest["total"] * 100 if d_latest["total"] else 0
        p2 = d_prev["formats"][f] / d_prev["total"] * 100 if d_prev["total"] else 0
        diff = p1 - p2
        arrow = f"↑ +{diff:.1f}%" if diff > 0.05 else (f"↓ {diff:.1f}%" if diff < -0.05 else "— 0.0%")
        lines.append(f"| `[體裁]` {f} | {p1:.1f}% ({d_latest['formats'][f]}) | {p2:.1f}% ({d_prev['formats'][f]}) | {arrow} |")

    lines.append("")
    return "\n".join(lines)


def build_html(qs: list[dict], window_years: int) -> str:
    years = sorted({q["year"] for q in qs})
    max_y = max(years)
    min_active = (max_y - window_years + 1) if window_years > 0 else min(years)
    payload = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "window_years": window_years,
        "min_active_year": min_active,
        "max_year": max_y,
        "years": years,
        "themes": THEME_ORDER,
        "formats": FORMAT_ORDER,
        "theme_tips": THEME_TIPS,
        "questions": qs,
    }
    embedded_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")

    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>國考國文作文歷屆趨勢儀表板（{min(years)}–{max_y} 年）</title>
<style>
  :root {{
    --bg: #FAF8F5;
    --surface: #FFFFFF;
    --border: #E7E2D8;
    --ink: #1E3A5F;
    --ink-soft: #2E507B;
    --accent: #C27D2E;
    --accent-bg: #FDF4E7;
    --text: #22252A;
    --muted: #636A75;
    --up: #1E7E48;
    --up-bg: #EAF6EF;
    --down: #B83A3A;
    --down-bg: #FDECEC;
    --c1: #1E3A5F;
    --c2: #4A7298;
    --c3: #C27D2E;
    --c4: #D9A760;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 0;
    background: var(--bg); color: var(--text);
    font-family: "Noto Sans TC", "Microsoft JhengHei", system-ui, -apple-system, sans-serif;
    line-height: 1.6;
  }}
  .tnum {{ font-variant-numeric: tabular-nums; }}
  header {{
    background: var(--ink); color: #FAF8F5;
    padding: 28px 24px 24px; border-bottom: 4px solid var(--accent);
  }}
  .container {{ max-width: 1180px; margin: 0 auto; padding: 0 20px; }}
  header h1 {{
    margin: 0 0 6px; font-family: "Noto Serif TC", "PMingLiU", Georgia, serif;
    font-size: 1.75rem; font-weight: 700; letter-spacing: 0.03em;
  }}
  header .sub {{ color: #D7E1EC; font-size: 0.92rem; display: flex; flex-wrap: wrap; gap: 14px; align-items: center; }}
  .badge {{
    display: inline-block; padding: 2px 10px; border-radius: 999px;
    font-size: 0.78rem; font-weight: 600; background: rgba(255,255,255,0.14); color: #FFF;
  }}
  main {{ padding: 24px 0 60px; }}
  .kpi-grid {{
    display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: 14px; margin-bottom: 22px;
  }}
  .card {{
    background: var(--surface); border: 1px solid var(--border);
    border-radius: 10px; padding: 18px 20px;
    box-shadow: 0 1px 3px rgba(30,58,95,0.04);
  }}
  .kpi-label {{ font-size: 0.82rem; color: var(--muted); margin-bottom: 4px; }}
  .kpi-val {{ font-size: 1.65rem; font-weight: 700; color: var(--ink); line-height: 1.2; }}
  .kpi-note {{ font-size: 0.78rem; color: var(--muted); margin-top: 4px; }}
  h2.sec-title {{
    font-family: "Noto Serif TC", "PMingLiU", Georgia, serif;
    font-size: 1.25rem; color: var(--ink); margin: 0 0 14px;
    padding-bottom: 8px; border-bottom: 2px solid var(--border);
    display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;
  }}
  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin-bottom: 22px; }}
  @media (max-width: 860px) {{ .two-col {{ grid-template-columns: 1fr; }} }}
  .bar-row {{ margin-bottom: 11px; }}
  .bar-head {{ display: flex; justify-content: space-between; font-size: 0.88rem; margin-bottom: 4px; }}
  .bar-track {{ height: 11px; background: #EFECE5; border-radius: 6px; overflow: hidden; }}
  .bar-fill {{ height: 100%; background: var(--ink); border-radius: 6px; transition: width 0.35s ease; }}
  .bar-fill.top3 {{ background: var(--accent); }}
  .controls {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-bottom: 14px; }}
  select, input[type="text"] {{
    padding: 7px 11px; border: 1px solid var(--border); border-radius: 6px;
    background: #FFF; color: var(--text); font-size: 0.88rem; font-family: inherit;
  }}
  label.chk {{ font-size: 0.86rem; color: var(--muted); display: inline-flex; align-items: center; gap: 6px; cursor: pointer; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.88rem; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
  th {{ color: var(--muted); font-weight: 600; font-size: 0.82rem; background: #FAF8F5; }}
  td.num, th.num {{ text-align: right; }}
  .delta {{
    display: inline-block; padding: 1px 8px; border-radius: 999px; font-size: 0.78rem; font-weight: 600;
  }}
  .delta.up {{ background: var(--up-bg); color: var(--up); }}
  .delta.down {{ background: var(--down-bg); color: var(--down); }}
  .delta.flat {{ background: #F1EFEA; color: var(--muted); }}
  .stack-row {{ display: flex; align-items: center; gap: 10px; margin-bottom: 8px; font-size: 0.84rem; }}
  .stack-yr {{ width: 46px; font-weight: 600; color: var(--ink); }}
  .stack-bar {{ flex: 1; height: 16px; display: flex; border-radius: 4px; overflow: hidden; background: #EFECE5; }}
  .stack-seg {{ height: 100%; }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 12px; font-size: 0.8rem; color: var(--muted); margin-bottom: 10px; }}
  .legend span {{ display: inline-flex; align-items: center; gap: 5px; }}
  .dot {{ width: 10px; height: 10px; border-radius: 2px; display: inline-block; }}
  .q-list {{ display: grid; gap: 10px; }}
  .q-card {{
    border: 1px solid var(--border); border-radius: 8px; padding: 13px 16px;
    background: #FFF; transition: border-color 0.2s;
  }}
  .q-card:hover {{ border-color: var(--ink-soft); }}
  .q-meta {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 6px; font-size: 0.78rem; }}
  .tag {{ padding: 2px 8px; border-radius: 4px; font-weight: 600; }}
  .tag-yr {{ background: #EBF0F5; color: var(--ink); }}
  .tag-fmt {{ background: var(--accent-bg); color: #9A5E1A; }}
  .tag-thm {{ background: #F2EFE9; color: #4A4E57; }}
  .tag-arc {{ background: #ECEEF2; color: #636A75; }}
  .q-title {{ font-weight: 700; color: var(--ink); font-size: 0.98rem; margin-bottom: 4px; }}
  .q-body {{ font-size: 0.88rem; color: #363A42; white-space: pre-wrap; display: none; margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--border); }}
  .q-card.open .q-body {{ display: block; }}
  .q-toggle {{ background: none; border: none; color: var(--ink-soft); cursor: pointer; font-size: 0.82rem; padding: 0; font-weight: 600; }}
  .tips-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; margin-top: 18px; }}
  .tip-card {{ border-left: 4px solid var(--accent); background: #FFF; border-top: 1px solid var(--border); border-right: 1px solid var(--border); border-bottom: 1px solid var(--border); border-radius: 0 8px 8px 0; padding: 12px 14px; }}
  .tip-card h4 {{ margin: 0 0 4px; color: var(--ink); font-size: 0.95rem; }}
  .tip-card p {{ margin: 0; font-size: 0.84rem; color: var(--muted); }}
</style>
</head>
<body>
<header>
  <div class="container">
    <h1>國考國文作文歷屆趨勢儀表板</h1>
    <div class="sub">
      <span>收錄年度：<strong class="tnum">{min(years)}–{max_y} 年</strong></span>
      <span class="badge tnum">主趨勢視窗：{min_active}–{max_y} 年（近 {window_years if window_years > 0 else len(years)} 年）</span>
      <span>編譯時間：{payload["generated_at"]}</span>
    </div>
  </div>
</header>

<main class="container">
  <section class="kpi-grid" id="kpi-grid"></section>

  <section class="two-col">
    <div class="card">
      <h2 class="sec-title">七大高頻母題分布 <span style="font-size:0.8rem;color:var(--muted);font-weight:400;">（近 {window_years if window_years > 0 else len(years)} 年主趨勢）</span></h2>
      <div id="theme-bars"></div>
    </div>
    <div class="card">
      <h2 class="sec-title">歷年體裁演變（短文 vs 長文）</h2>
      <div class="legend">
        <span><i class="dot" style="background:var(--c1)"></i>長文-引導論述</span>
        <span><i class="dot" style="background:var(--c2)"></i>長文-傳統命題</span>
        <span><i class="dot" style="background:var(--c3)"></i>短文-閱讀評析</span>
        <span><i class="dot" style="background:var(--c4)"></i>短文-情境應用</span>
      </div>
      <div id="format-stacks"></div>
    </div>
  </section>

  <section class="card" style="margin-bottom:22px;">
    <h2 class="sec-title">
      <span>跨年度差異比對器（YoY Diff）</span>
      <div class="controls" style="margin:0;">
        <select id="diff-a"></select>
        <span style="font-size:0.85rem;color:var(--muted);">對比</span>
        <select id="diff-b"></select>
      </div>
    </h2>
    <div style="overflow-x:auto;">
      <table>
        <thead>
          <tr><th>母題／體裁</th><th class="num" id="th-a"></th><th class="num" id="th-b"></th><th class="num">變化幅度</th></tr>
        </thead>
        <tbody id="diff-tbody"></tbody>
      </table>
    </div>
  </section>

  <section class="card" style="margin-bottom:22px;">
    <h2 class="sec-title">歷屆真題互動檢索庫 <span id="q-count" style="font-size:0.85rem;color:var(--muted);font-weight:400;"></span></h2>
    <div class="controls">
      <select id="flt-year"><option value="">全部年度</option></select>
      <select id="flt-theme"><option value="">全部母題</option></select>
      <select id="flt-fmt"><option value="">全部體裁</option></select>
      <input type="text" id="flt-kw" placeholder="搜尋題目或關鍵字..." style="min-width:210px;" />
      <label class="chk"><input type="checkbox" id="flt-archive" checked /> 顯示 {min_active} 年以前歷史封存題目</label>
    </div>
    <div class="q-list" id="q-list"></div>
  </section>

  <section>
    <h2 class="sec-title">七大母題考場切入策略速查</h2>
    <div class="tips-grid" id="tips-grid"></div>
  </section>
</main>

<script id="essay-data" type="application/json">{embedded_json}</script>
<script>
const DATA = JSON.parse(document.getElementById("essay-data").textContent);
const QS = DATA.questions;
const ACTIVE = QS.filter(q => q.year >= DATA.min_active_year);

function calcStats(list) {{
  const total = list.length || 1;
  const themes = {{}}, formats = {{}};
  DATA.themes.forEach(t => themes[t] = 0);
  DATA.formats.forEach(f => formats[f] = 0);
  const papers = new Set(), dualPapers = new Set();
  list.forEach(q => {{
    themes[q.theme] = (themes[q.theme] || 0) + 1;
    formats[q.format] = (formats[q.format] || 0) + 1;
    papers.add(q.paper_id);
    if (q.is_dual_paper) dualPapers.add(q.paper_id);
  }});
  return {{ total: list.length, denom: total, papers: papers.size, dualPapers: dualPapers.size, themes, formats }};
}}

function renderKPI() {{
  const s = calcStats(ACTIVE);
  const newEra = QS.filter(q => q.year >= 112);
  const newPapers = new Set(newEra.map(q => q.paper_id)).size;
  const newDual = new Set(newEra.filter(q => q.is_dual_paper).map(q => q.paper_id)).size;
  const dualPct = newPapers ? ((newDual / newPapers) * 100).toFixed(1) : "0.0";
  const top3 = [...DATA.themes].sort((a,b) => s.themes[b] - s.themes[a]).slice(0,3);
  const top3Pct = ((top3.reduce((acc,t) => acc + s.themes[t], 0) / s.denom) * 100).toFixed(1);

  const cards = [
    {{ label: `主視窗收錄 (${{DATA.min_active_year}}–${{DATA.max_year}}年)`, val: `${{s.total}} 題`, note: `來自 ${{s.papers}} 份試卷（全庫共 ${{QS.length}} 題）` }},
    {{ label: "112+ 新制雙題組佔比", val: `${{dualPct}}%`, note: `${{newDual}} / ${{newPapers}} 份新制試卷採雙題制` }},
    {{ label: "前三大母題集中度", val: `${{top3Pct}}%`, note: top3.map(t => t.slice(0,4)).join(" · ") }},
    {{ label: "歷史封存題庫", val: `${{QS.length - ACTIVE.length}} 題`, note: `${{DATA.min_active_year}} 年以前（不計入主趨勢，保留檢索）` }},
  ];
  document.getElementById("kpi-grid").innerHTML = cards.map(c => `
    <div class="card">
      <div class="kpi-label">${{c.label}}</div>
      <div class="kpi-val tnum">${{c.val}}</div>
      <div class="kpi-note">${{c.note}}</div>
    </div>
  `).join("");
}}

function renderThemeBars() {{
  const s = calcStats(ACTIVE);
  const sorted = [...DATA.themes].sort((a,b) => s.themes[b] - s.themes[a]);
  const maxVal = Math.max(...sorted.map(t => s.themes[t]), 1);
  document.getElementById("theme-bars").innerHTML = sorted.map((t, idx) => {{
    const cnt = s.themes[t];
    const pct = (cnt / s.denom * 100).toFixed(1);
    const w = (cnt / maxVal * 100).toFixed(1);
    return `
      <div class="bar-row">
        <div class="bar-head"><span>${{idx+1}}. ${{t}}</span><strong class="tnum">${{cnt}} 題 (${{pct}}%)</strong></div>
        <div class="bar-track"><div class="bar-fill ${{idx < 3 ? 'top3' : ''}}" style="width:${{w}}%"></div></div>
      </div>
    `;
  }}).join("");
}}

function renderFormatStacks() {{
  const colors = {{ "長文-引導論述": "var(--c1)", "長文-傳統命題": "var(--c2)", "短文-閱讀評析": "var(--c3)", "短文-情境應用": "var(--c4)" }};
  const rows = [...DATA.years].reverse().map(yr => {{
    const list = QS.filter(q => q.year === yr);
    const s = calcStats(list);
    const segs = DATA.formats.map(f => {{
      const pct = (s.formats[f] / s.denom * 100).toFixed(1);
      return `<div class="stack-seg" style="width:${{pct}}%;background:${{colors[f]}}" title="${{yr}}年 ${{f}}: ${{s.formats[f]}}題 (${{pct}}%)"></div>`;
    }}).join("");
    const shortCnt = s.formats["短文-閱讀評析"] + s.formats["短文-情境應用"];
    return `<div class="stack-row"><span class="stack-yr tnum">${{yr}}年</span><div class="stack-bar">${{segs}}</div><span class="tnum" style="width:78px;text-align:right;color:var(--muted);">${{s.total}}題(短${{shortCnt}})</span></div>`;
  }}).join("");
  document.getElementById("format-stacks").innerHTML = rows;
}}

function setupDiff() {{
  const selA = document.getElementById("diff-a");
  const selB = document.getElementById("diff-b");
  const opts = [
    ... [...DATA.years].reverse().map(y => ({{ val: `y:${{y}}`, label: `${{y}} 年度` }})),
    {{ val: "era:new", label: "112+ 新制整體" }},
    {{ val: "era:old", label: "107–111 舊制整體" }},
  ];
  const htmlOpts = opts.map(o => `<option value="${{o.val}}">${{o.label}}</option>`).join("");
  selA.innerHTML = htmlOpts; selB.innerHTML = htmlOpts;
  selA.value = `y:${{DATA.max_year}}`;
  selB.value = `y:${{DATA.years.includes(DATA.max_year - 1) ? DATA.max_year - 1 : DATA.years[0]}}`;
  selA.onchange = renderDiff; selB.onchange = renderDiff;
  renderDiff();
}}

function pickSlice(val) {{
  if (val === "era:new") return QS.filter(q => q.year >= 112);
  if (val === "era:old") return QS.filter(q => q.year < 112);
  const yr = parseInt(val.split(":")[1], 10);
  return QS.filter(q => q.year === yr);
}}

function renderDiff() {{
  const selA = document.getElementById("diff-a"), selB = document.getElementById("diff-b");
  document.getElementById("th-a").textContent = selA.options[selA.selectedIndex].text;
  document.getElementById("th-b").textContent = selB.options[selB.selectedIndex].text;
  const sa = calcStats(pickSlice(selA.value)), sb = calcStats(pickSlice(selB.value));
  const rows = [
    ...DATA.themes.map(t => ({{ name: t, ca: sa.themes[t], cb: sb.themes[t], pa: sa.themes[t]/sa.denom*100, pb: sb.themes[t]/sb.denom*100 }})),
    ...DATA.formats.map(f => ({{ name: `[體裁] ${{f}}`, ca: sa.formats[f], cb: sb.formats[f], pa: sa.formats[f]/sa.denom*100, pb: sb.formats[f]/sb.denom*100 }})),
  ];
  document.getElementById("diff-tbody").innerHTML = rows.map(r => {{
    const d = r.pa - r.pb;
    const cls = d > 0.05 ? "up" : (d < -0.05 ? "down" : "flat");
    const txt = d > 0.05 ? `↑ +${{d.toFixed(1)}}%` : (d < -0.05 ? `↓ ${{d.toFixed(1)}}%` : "— 0.0%");
    return `<tr><td>${{r.name}}</td><td class="num tnum">${{r.pa.toFixed(1)}}% (${{r.ca}})</td><td class="num tnum">${{r.pb.toFixed(1)}}% (${{r.cb}})</td><td class="num"><span class="delta ${{cls}} tnum">${{txt}}</span></td></tr>`;
  }}).join("");
}}

function setupExplorer() {{
  const fy = document.getElementById("flt-year");
  const ft = document.getElementById("flt-theme");
  const ff = document.getElementById("flt-fmt");
  const fkw = document.getElementById("flt-kw");
  const farc = document.getElementById("flt-archive");

  fy.innerHTML += [...DATA.years].reverse().map(y => `<option value="${{y}}">${{y}} 年</option>`).join("");
  ft.innerHTML += DATA.themes.map(t => `<option value="${{t}}">${{t}}</option>`).join("");
  ff.innerHTML += DATA.formats.map(f => `<option value="${{f}}">${{f}}</option>`).join("");

  [fy, ft, ff, farc].forEach(el => el.onchange = renderExplorer);
  fkw.oninput = renderExplorer;
  renderExplorer();
}}

function esc(s) {{
  return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}}

function renderExplorer() {{
  const y = document.getElementById("flt-year").value;
  const t = document.getElementById("flt-theme").value;
  const f = document.getElementById("flt-fmt").value;
  const kw = document.getElementById("flt-kw").value.trim().toLowerCase();
  const showArc = document.getElementById("flt-archive").checked;

  const filtered = QS.filter(q => {{
    if (!showArc && q.year < DATA.min_active_year) return false;
    if (y && String(q.year) !== y) return false;
    if (t && q.theme !== t) return false;
    if (f && q.format !== f) return false;
    if (kw && !(`${{q.title}} ${{q.text}} ${{q.exam}}`).toLowerCase().includes(kw)) return false;
    return true;
  }}).slice().reverse();

  document.getElementById("q-count").textContent = `顯示 ${{Math.min(filtered.length, 60)}} / 共符合 ${{filtered.length}} 題`;
  document.getElementById("q-list").innerHTML = filtered.slice(0, 60).map(q => {{
    const isArc = q.year < DATA.min_active_year;
    const pts = q.points ? ` · ${{q.points}}分` : "";
    const title = q.title ? `《${{esc(q.title)}}》` : esc(q.text.replace(/\\s+/g," ").slice(0, 48)) + "…";
    return `
      <div class="q-card">
        <div class="q-meta">
          <span class="tag tag-yr tnum">${{q.year}}年${{pts}}</span>
          <span class="tag tag-fmt">${{esc(q.format)}}</span>
          <span class="tag tag-thm">${{esc(q.theme)}}</span>
          ${{isArc ? '<span class="tag tag-arc">歷史封存</span>' : ''}}
          <span style="color:var(--muted);">${{esc(q.exam.replace(/_試題\\.pdf|_混合試題\\.pdf/g,""))}}</span>
        </div>
        <div class="q-title">${{title}}</div>
        <button class="q-toggle" onclick="this.parentElement.classList.toggle('open'); this.textContent = this.parentElement.classList.contains('open') ? '收合完整題幹 ▲' : '展開完整題幹 ▼';">展開完整題幹 ▼</button>
        <div class="q-body">${{esc(q.text)}}</div>
      </div>
    `;
  }}).join("") || `<div style="color:var(--muted);padding:16px;">查無符合條件的題目。</div>`;
}}

function renderTips() {{
  document.getElementById("tips-grid").innerHTML = DATA.themes.map(t => `
    <div class="tip-card">
      <h4>${{t}}</h4>
      <p>${{DATA.theme_tips[t]}}</p>
    </div>
  `).join("");
}}

renderKPI();
renderThemeBars();
renderFormatStacks();
setupDiff();
setupExplorer();
renderTips();
</script>
</body>
</html>
"""


def build_outputs(window_years: int, out_html: Path | None = None) -> None:
    db = load_db()
    qs = db.get("questions", [])
    if not qs:
        print("Error: essays_db.json is empty.", file=sys.stderr)
        sys.exit(1)

    md_text = build_markdown(qs, window_years)
    DEFAULT_MD_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_MD_PATH.write_text(md_text, encoding="utf-8")

    html_target = out_html or DEFAULT_HTML_PATH
    html_target.parent.mkdir(parents=True, exist_ok=True)
    html_target.write_text(build_html(qs, window_years), encoding="utf-8")

    DEFAULT_HANDBOOK_HTML.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_HANDBOOK_HTML.write_text(
        build_handbook_html(SKILL_DIR, qs, window_years, THEME_ORDER, FORMAT_ORDER, THEME_TIPS),
        encoding="utf-8",
    )
    DEFAULT_HANDBOOK_MD.write_text(build_notion_toggle_markdown(SKILL_DIR), encoding="utf-8")

    print(f"[Build] Total DB: {len(qs)} questions | Window: {window_years} yrs")
    print(f"  -> Markdown     : {DEFAULT_MD_PATH}")
    print(f"  -> Dashboard    : {html_target}")
    print(f"  -> Handbook HTML: {DEFAULT_HANDBOOK_HTML}")
    print(f"  -> Handbook MD  : {DEFAULT_HANDBOOK_MD}")


def main() -> None:
    parser = argparse.ArgumentParser(description="國考國文作文題庫增量更新與互動趨勢報告編譯器")
    parser.add_argument("--ingest", type=str, help="匯入新年度考題 Zip 檔或資料夾路徑")
    parser.add_argument("--build", action="store_true", help="重新編譯 trend-report.md 與互動式 HTML 網頁")
    parser.add_argument("--window", type=int, default=7, help="主趨勢滾動年數（預設 7 年，0 代表全部年度）")
    parser.add_argument("--out", type=str, help="自訂 HTML 輸出路徑")
    parser.add_argument("--diff", nargs=2, type=int, metavar=("YEAR_A", "YEAR_B"), help="比對兩個年度的母題與體裁佔比差異")
    args = parser.parse_args()

    if args.ingest:
        ingest_source(Path(args.ingest))
        build_outputs(args.window, Path(args.out) if args.out else None)
    elif args.build:
        build_outputs(args.window, Path(args.out) if args.out else None)
    elif args.diff:
        print_diff(args.diff[0], args.diff[1])
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
