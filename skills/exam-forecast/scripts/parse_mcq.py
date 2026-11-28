"""Parse 50-question Taiwan MOEX MCQ papers and pair official/corrected answers."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ingest import classify_pdf_metadata

PUA_OPTION_MAP = str.maketrans({
    "\ue18c": "(A)",
    "\ue18d": "(B)",
    "\ue18e": "(C)",
    "\ue18f": "(D)",
    "（": "(",
    "）": ")",
})

HEADER_NOISE_PATTERNS = [
    re.compile(r"^代號[:：].*$", re.MULTILINE),
    re.compile(r"^頁次[:：].*$", re.MULTILINE),
    re.compile(r"^\d{2,3}年(?:特種考試|公務人員|普通考試).*$", re.MULTILINE),
    re.compile(r"^等\s*別[:：].*$", re.MULTILINE),
    re.compile(r"^類\s*科[:：].*$", re.MULTILINE),
    re.compile(r"^科\s*目[:：].*$", re.MULTILINE),
    re.compile(r"^考試時間[:：].*$", re.MULTILINE),
    re.compile(r"^座號[:：].*$", re.MULTILINE),
    re.compile(r"^※注意[:：].*$", re.MULTILINE),
    re.compile(r"^不必抄題.*$", re.MULTILINE),
    re.compile(r"^禁止使用電子計算器.*$", re.MULTILINE),
    re.compile(r"^甲、申論題部分.*$", re.MULTILINE),
    re.compile(r"^乙、測驗題部分.*$", re.MULTILINE),
]

STATUTE_RE = re.compile(
    r"(行政程序法|行政罰法|行政執行法|訴願法|行政訴訟法|國家賠償法|地方制度法|"
    r"公務員懲戒法|公務人員考績法|公務人員保障法|公務人員任用法|公務員服務法|"
    r"公務人員行政中立法|政府資訊公開法|中央法規標準法|中央行政機關組織基準法|"
    r"土地徵收條例|憲法增修條文|憲法|民法|刑法|民事訴訟法|刑事訴訟法)"
    r"(?:第\s*(\d+(?:之\d+)?)\s*條)?"
)
INTERP_RE = re.compile(r"(?:司法院)?釋字第\s*(\d+)\s*號")
CONST_JUDG_RE = re.compile(r"(\d{2,3})\s*年憲判字第\s*(\d+)\s*號")
GRAND_CHAMBER_RE = re.compile(r"(?:最高(?:行政)?法院)?(\d{2,3})\s*年度?(大字|判字)第\s*(\d+)\s*號")


def _normalize_fullwidth_alpha(text: str) -> str:
    trans = str.maketrans("ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    return text.translate(PUA_OPTION_MAP).translate(trans)


def normalize_moex_text(text: str) -> str:
    """Normalize MOEX PUA option glyphs, whitespace, and strip running headers."""
    text = text.translate(PUA_OPTION_MAP)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for pat in HEADER_NOISE_PATTERNS:
        text = pat.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_citations(text: str) -> dict[str, list[str]]:
    """Extract statute citations, J.Y. Interpretations, Constitutional Judgments, and Grand Chamber rulings."""
    statutes: list[str] = []
    seen_s: set[str] = set()
    for m in STATUTE_RE.finditer(text):
        law = m.group(1)
        art = m.group(2)
        item = f"{law}第{art}條" if art else law
        if item not in seen_s:
            seen_s.add(item)
            statutes.append(item)

    return {
        "statutes": statutes,
        "interpretations": sorted({f"釋字第{m.group(1)}號" for m in INTERP_RE.finditer(text)}),
        "constitutional_judgments": sorted({f"{m.group(1)}年憲判字第{m.group(2)}號" for m in CONST_JUDG_RE.finditer(text)}),
        "grand_chamber": sorted({f"{m.group(1)}年度{m.group(2)}第{m.group(3)}號" for m in GRAND_CHAMBER_RE.finditer(text)}),
    }


def _split_stem_and_options(q_body: str) -> tuple[str, dict[str, str]]:
    opt_matches = list(re.finditer(r"\(([A-D])\)", q_body))
    if not opt_matches:
        return q_body.strip(), {}

    first_a_idx = next((m.start() for m in opt_matches if m.group(1) == "A"), None)
    if first_a_idx is None:
        return q_body.strip(), {}

    stem = re.sub(r"\s+", " ", q_body[:first_a_idx]).strip()
    parts = re.split(r"\(([A-D])\)", q_body[first_a_idx:])
    options: dict[str, str] = {}
    i = 1
    while i + 1 < len(parts):
        letter = parts[i]
        val = re.sub(r"\s+", " ", parts[i + 1]).strip()
        if letter in ("A", "B", "C", "D") and letter not in options:
            options[letter] = val
        i += 2
    return stem, options


def parse_mcq_questions(pages_text: list[str], expected_total: int = 50) -> list[dict[str, Any]]:
    """Parse sequential MCQ items from PDF pages."""
    combined = "\n".join(normalize_moex_text(p) for p in pages_text)
    q_start_re = re.compile(r"(?:^|\n)\s*([1-9]|[1-9]\d)(?:[\s\.、]+)(?=\S)")
    matches = list(q_start_re.finditer(combined))

    filtered: list[tuple[int, int, int]] = []
    expected = 1
    for m in matches:
        num = int(m.group(1))
        if num > expected_total:
            continue
        if num == expected or (expected <= expected_total and expected < num <= expected + 3):
            filtered.append((num, m.start(), m.end()))
            expected = num + 1

    questions: list[dict[str, Any]] = []
    for idx, (qnum, _ms, body_start) in enumerate(filtered):
        body_end = filtered[idx + 1][1] if idx + 1 < len(filtered) else len(combined)
        raw_block = combined[body_start:body_end].strip()
        stem, options = _split_stem_and_options(raw_block)
        questions.append({
            "question_number": qnum,
            "stem": stem,
            "options": options,
            "citations": extract_citations(raw_block),
            "raw_length": len(raw_block),
        })
    return questions


def parse_answer_sheet(pages_text: list[str], expected_total: int = 50) -> dict[int, str]:
    """Parse MOEX official/corrected answer PDF into {question_number: answer_str}."""
    full = _normalize_fullwidth_alpha("\n".join(pages_text))
    answers: dict[int, str] = {}

    lines = [ln.strip() for ln in full.splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        if "題號" in ln:
            nums = [int(x) for x in re.findall(r"第(\d{1,2})題", ln)]
            if not nums:
                nums = [int(x) for x in re.findall(r"\b(\d{1,2})\b", ln)]
            if nums and i + 1 < len(lines) and lines[i + 1].startswith("答案"):
                ans_line = lines[i + 1][len("答案"):].strip()
                tokens = re.findall(r"(?:[A-D](?:或[A-D])?)|#|一律給分", ans_line)
                if len(tokens) >= len(nums):
                    for q, tok in zip(nums, tokens):
                        if 1 <= q <= expected_total:
                            answers[q] = tok

    if len(answers) < int(expected_total * 0.8):
        explicit = re.findall(
            r"第\s*(\d{1,2})\s*題[^\nA-D#一律給分]*?([A-D](?:\s*或\s*[A-D])?|#|一律給分)",
            full,
        )
        for q_s, ans in explicit:
            q = int(q_s)
            if 1 <= q <= expected_total and q not in answers:
                answers[q] = ans.replace(" ", "")

    if len(answers) < int(expected_total * 0.8):
        pairs = re.findall(r"\b([1-9]|[1-9]\d)\b[\s\.、:：]+([A-D]|#)\b", full)
        for q_s, tok in pairs:
            q = int(q_s)
            if 1 <= q <= expected_total and q not in answers:
                answers[q] = tok

    note_section = full
    m_note = re.search(r"備\s*註[:：](.*)", full, flags=re.DOTALL)
    if m_note:
        note_section = m_note.group(1)

    for m in re.finditer(
        r"第\s*(\d{1,2})\s*題[^，。\n]*?(?:更正為|答)\s*([A-D](?:[、或及][A-D])*)",
        note_section,
    ):
        q = int(m.group(1))
        if 1 <= q <= expected_total:
            answers[q] = m.group(2)

    for m in re.finditer(r"第\s*(\d{1,2})\s*題[^，。\n]*?一律給分", note_section):
        q = int(m.group(1))
        if 1 <= q <= expected_total:
            answers[q] = "一律給分"

    return dict(sorted(answers.items()))


def _extract_layout_pages(pdf_path: Path) -> list[str] | None:
    if not pdf_path.exists():
        return None
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(pdf_path))
        return [page.extract_text(extraction_mode="layout") or "" for page in reader.pages]
    except Exception:
        return None


def build_mcq_dataset(
    extraction_path: Path,
    selection_path: Path,
    output_path: Path,
    expected_questions_per_paper: int = 50,
) -> dict[str, Any]:
    """Build structured MCQ dataset pairing questions and official/corrected answers."""
    ext_data = json.loads(extraction_path.read_text(encoding="utf-8"))
    sel_data = json.loads(selection_path.read_text(encoding="utf-8"))
    target_keyword = sel_data.get("target_keyword", "地方")

    doc_by_sha = {d["sha256"]: d for d in ext_data.get("documents", [])}
    papers_by_key: dict[tuple[int | None, str], dict[str, Any]] = {}

    for src in sel_data.get("selected_sources", []):
        meta = classify_pdf_metadata(src["relative_path"], target_keyword=target_keyword)
        key = (meta["year"], meta["exam_group"])
        bucket = papers_by_key.setdefault(
            key,
            {
                "year": meta["year"],
                "exam_group": meta["exam_group"],
                "is_target": meta["is_target"],
                "question_sources": [],
                "official_answer_sources": [],
                "corrected_answer_sources": [],
            },
        )
        if meta["role"] == "question":
            bucket["question_sources"].append(src)
        elif meta["role"] == "corrected_answer":
            bucket["corrected_answer_sources"].append(src)
        else:
            bucket["official_answer_sources"].append(src)

    papers: list[dict[str, Any]] = []
    total_questions = 0
    validation_issues: list[dict[str, Any]] = []

    for (year, exam_group), bucket in sorted(
        papers_by_key.items(), key=lambda kv: (kv[0][0] or 0, kv[0][1])
    ):
        if not bucket["question_sources"]:
            validation_issues.append({"year": year, "exam_group": exam_group, "issue": "missing_question_pdf"})
            continue

        q_src = bucket["question_sources"][0]
        q_doc = doc_by_sha.get(q_src["sha256"], {})
        parsed_qs = parse_mcq_questions([p.get("text", "") for p in q_doc.get("pages", [])], expected_questions_per_paper)

        off_ans: dict[int, str] = {}
        for a_src in bucket["official_answer_sources"]:
            layout_pages = _extract_layout_pages(Path(a_src["path"]))
            pages = layout_pages if layout_pages else [p.get("text", "") for p in doc_by_sha.get(a_src["sha256"], {}).get("pages", [])]
            off_ans.update(parse_answer_sheet(pages, expected_questions_per_paper))

        corr_ans: dict[int, str] = {}
        for c_src in bucket["corrected_answer_sources"]:
            layout_pages = _extract_layout_pages(Path(c_src["path"]))
            pages = layout_pages if layout_pages else [p.get("text", "") for p in doc_by_sha.get(c_src["sha256"], {}).get("pages", [])]
            corr_ans.update(parse_answer_sheet(pages, expected_questions_per_paper))

        paper_id = f"{year}_{exam_group}"
        missing_ans: list[int] = []
        missing_opts: list[int] = []

        for q in parsed_qs:
            qnum = q["question_number"]
            q["question_id"] = f"{paper_id}_Q{qnum:02d}"
            q["year"] = year
            q["exam_group"] = exam_group
            q["is_target"] = bucket["is_target"]
            orig = off_ans.get(qnum)
            corr = corr_ans.get(qnum)
            final_ans = corr if corr else orig
            q["official_answer"] = orig
            q["corrected_answer"] = corr
            q["answer"] = final_ans
            q["answer_overridden"] = bool(corr and orig and corr != orig)
            if not final_ans:
                missing_ans.append(qnum)
            if len(q["options"]) < 4:
                missing_opts.append(qnum)

        status = "ok"
        if len(parsed_qs) != expected_questions_per_paper or missing_ans or missing_opts:
            status = "needs_manual_check"
            validation_issues.append({
                "paper_id": paper_id,
                "parsed_count": len(parsed_qs),
                "missing_answers": missing_ans[:10],
                "missing_options": missing_opts[:10],
                "source": q_src["relative_path"],
            })

        total_questions += len(parsed_qs)
        papers.append({
            "paper_id": paper_id,
            "year": year,
            "exam_group": exam_group,
            "is_target": bucket["is_target"],
            "question_file": q_src["relative_path"],
            "answer_files": [s["relative_path"] for s in bucket["official_answer_sources"]],
            "corrected_answer_files": [s["relative_path"] for s in bucket["corrected_answer_sources"]],
            "parsed_count": len(parsed_qs),
            "status": status,
            "questions": parsed_qs,
        })

    dataset = {
        "schema_version": 1,
        "paper_count": len(papers),
        "total_questions": total_questions,
        "validation_issue_count": len(validation_issues),
        "validation_issues": validation_issues,
        "papers": papers,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(dataset, ensure_ascii=False, indent=2), encoding="utf-8")
    return dataset
