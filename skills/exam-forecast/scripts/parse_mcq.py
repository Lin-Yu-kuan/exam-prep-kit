"""Parse Taiwan MOEX MCQ & mixed-format papers and pair official/corrected answers."""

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
    re.compile(r"^\d{2,3}年(?:特種考試|公務人員|普通考試|高等考試).*$", re.MULTILINE),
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

BASE_STATUTE_NAMES = (
    "行政程序法",
    "行政罰法",
    "行政執行法",
    "訴願法",
    "行政訴訟法",
    "國家賠償法",
    "地方制度法",
    "公務員懲戒法",
    "公務人員考績法",
    "公務人員保障法",
    "公務人員任用法",
    "公務員服務法",
    "公務人員行政中立法",
    "政府資訊公開法",
    "中央法規標準法",
    "中央行政機關組織基準法",
    "土地徵收條例",
    "憲法增修條文",
    "憲法",
    "民法",
    "刑法",
    "民事訴訟法",
    "刑事訴訟法",
)

BOOK_STATUTE_RE = re.compile(
    r"《([^》\n]{2,24}?(?:法|條例|細則|準則|辦法|規則|通則|綱要))》(?:\s*第\s*(\d+(?:之\d+)?)\s*條)?"
)
INTERP_RE = re.compile(r"(?:司法院)?釋字第\s*(\d+)\s*號")
CONST_JUDG_RE = re.compile(r"(\d{2,3})\s*年憲判字第\s*(\d+)\s*號")
GRAND_CHAMBER_RE = re.compile(r"(?:最高(?:行政)?法院)?(\d{2,3})\s*年度?(大字|判字)第\s*(\d+)\s*號")

MIXED_MCQ_SECTION_RE = re.compile(r"(?:^|\n)\s*(?:乙|貳)[、．.\s]*(?:測驗題部分|測驗式試題)[^\n]*")
PASSAGE_HEADER_RE = re.compile(
    r"(?:請依下文回答第?\s*(\d{1,3})\s*題?\s*(?:至|～|~|-|到)\s*第?\s*(\d{1,3})\s*題"
    r"|第\s*(\d{1,3})\s*題?\s*(?:至|～|~|-|到)\s*第?\s*(\d{1,3})\s*題為題組)[：:。，\s]*",
    re.MULTILINE,
)
VISUAL_REF_RE = re.compile(r"(如下圖|如右圖|如左圖|如附圖|由下圖|依下圖|如下表|如附表|如圖所示)")


def extract_law_names_from_taxonomy(taxonomy: dict[str, Any] | None) -> list[str]:
    """Extract unique statute/regulation names from taxonomy topic definitions."""
    if not taxonomy:
        return []
    names: list[str] = []
    seen: set[str] = set()
    for topic in taxonomy.get("topics", []):
        for entry in topic.get("statutes", []):
            cleaned = re.sub(r"第\s*\d+(?:之\d+)?\s*條.*$", "", str(entry).strip()).strip("《》 ")
            if len(cleaned) >= 2 and cleaned not in seen:
                seen.add(cleaned)
                names.append(cleaned)
    return names


def build_statute_regex(extra_law_names: list[str] | None = None) -> re.Pattern[str]:
    """Compile statute citation regex combining base laws and subject-specific laws."""
    all_names = list(BASE_STATUTE_NAMES)
    seen = set(all_names)
    for name in extra_law_names or []:
        cleaned = str(name).strip("《》 ")
        if len(cleaned) >= 2 and cleaned not in seen:
            seen.add(cleaned)
            all_names.append(cleaned)
    all_names.sort(key=len, reverse=True)
    escaped = "|".join(re.escape(n) for n in all_names)
    return re.compile(rf"({escaped})(?:第\s*(\d+(?:之\d+)?)\s*條)?")


STATUTE_RE = build_statute_regex()


def _normalize_fullwidth_alpha(text: str) -> str:
    trans = str.maketrans("ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ", "ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    return text.translate(PUA_OPTION_MAP).translate(trans)


def slice_mcq_section(pages_text: list[str], mixed_paper_mode: str = "auto") -> tuple[list[str], bool]:
    """Strip preceding essay section when paper contains an explicit MCQ section header."""
    if mixed_paper_mode == "full":
        return pages_text, False
    joined = "\n".join(pages_text).replace("\r\n", "\n").replace("\r", "\n")
    m = MIXED_MCQ_SECTION_RE.search(joined)
    if m:
        return [joined[m.end():]], True
    return pages_text, False


def normalize_moex_text(text: str) -> str:
    """Normalize MOEX PUA option glyphs, whitespace, and strip running headers."""
    text = text.translate(PUA_OPTION_MAP)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for pat in HEADER_NOISE_PATTERNS:
        text = pat.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_citations(text: str, statute_re: re.Pattern[str] | None = None) -> dict[str, list[str]]:
    """Extract statute citations, J.Y. Interpretations, Constitutional Judgments, and Grand Chamber rulings."""
    active_re = statute_re or STATUTE_RE
    statutes: list[str] = []
    seen_s: set[str] = set()
    for pat in (active_re, BOOK_STATUTE_RE):
        for m in pat.finditer(text):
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


def _parse_passage_match(m: re.Match[str]) -> tuple[int, int]:
    s = m.group(1) or m.group(3)
    e = m.group(2) or m.group(4)
    return int(s), int(e)


def _detect_question_warnings(stem: str, options: dict[str, str]) -> list[str]:
    warnings: list[str] = []
    combined = stem + " " + " ".join(options.values())
    if VISUAL_REF_RE.search(combined):
        warnings.append("references_figure_or_table")
    if len(options) == 4 and any(not str(v).strip() for v in options.values()):
        warnings.append("empty_option_text")
    return warnings


def _latin_letter_ratio(text: str) -> float:
    """Return ratio of ASCII Latin letters to (ASCII letters + CJK ideographs)."""
    latin_cnt = len(re.findall(r"[A-Za-z]", text))
    cjk_cnt = len(re.findall(r"[\u4e00-\u9fff]", text))
    total = latin_cnt + cjk_cnt
    if total == 0:
        return 0.0
    return latin_cnt / total


def _extract_paper_code(pages_text: list[str]) -> str | None:
    """Extract MOEX paper code (e.g. 試題代號/代號 3301) from first page text."""
    if not pages_text:
        return None
    head = pages_text[0]
    m = re.search(r"(?:試\s*題\s*)?代\s*號\s*[:：]\s*(\d{3,5})", head)
    return m.group(1) if m else None


def _extract_subject_signature(pages_text: list[str]) -> str:
    """Extract normalized subject title from page 1 for code-less answer sheet matching."""
    if not pages_text:
        return ""
    m = re.search(r"科\s*目(?:\s*名\s*稱)?\s*[:：]\s*([^\n]+)", pages_text[0])
    if not m:
        return ""
    sig = m.group(1).translate(PUA_OPTION_MAP)
    sig = re.sub(r"\(試題代號.*$", "", sig)
    return re.sub(r"\s+", "", sig)


def resolve_question_range(
    exam_group: str,
    relative_path: str,
    parsing_cfg: dict[str, Any] | None,
    header_text: str = "",
) -> tuple[int, int] | None:
    """Match question_range_rules for composite papers (e.g. Q1-30 excluding English)."""
    if not parsing_cfg:
        return None
    rules = parsing_cfg.get("question_range_rules") or []
    norm_path = relative_path.replace("\\", "/")
    search_text = f"{norm_path}\n{header_text}" if header_text else norm_path
    for rule in rules:
        if not isinstance(rule, dict):
            continue
        rule_groups = [str(g) for g in (rule.get("exam_groups") or []) if g]
        rule_kws = [str(k) for k in (rule.get("keywords") or []) if k]
        match_mode = str(rule.get("match_mode", "any")).lower()

        if rule_groups and exam_group not in rule_groups:
            continue
        if rule_kws:
            matched_kw = (
                all(k in search_text for k in rule_kws)
                if match_mode == "all"
                else any(k in search_text for k in rule_kws)
            )
            if not matched_kw:
                continue

        if "start" in rule and "end" in rule:
            start_q = int(rule["start"])
            end_q = int(rule["end"])
            if 1 <= start_q <= end_q:
                return start_q, end_q
    return None


def parse_mcq_questions(
    pages_text: list[str],
    expected_total: int | None = 50,
    mixed_paper_mode: str = "auto",
    enable_passage_inheritance: bool = True,
    flag_visual_or_formula_gaps: bool = True,
    statute_re: re.Pattern[str] | None = None,
) -> list[dict[str, Any]]:
    """Parse sequential MCQ items from PDF pages (supporting mixed papers & passage groups)."""
    sliced_pages, _ = slice_mcq_section(pages_text, mixed_paper_mode=mixed_paper_mode)
    combined = "\n".join(normalize_moex_text(p) for p in sliced_pages)
    max_q = 120 if (expected_total is None or expected_total <= 0) else expected_total

    q_start_re = re.compile(r"(?:^|\n)\s*([1-9]\d{0,2})(?:[\s\.、]+)(?=\S)")
    matches = list(q_start_re.finditer(combined))

    filtered: list[tuple[int, int, int]] = []
    expected = 1
    for m in matches:
        num = int(m.group(1))
        if num > max_q:
            continue
        if num == expected or (expected <= max_q and expected < num <= expected + 3):
            filtered.append((num, m.start(), m.end()))
            expected = num + 1

    passages: list[tuple[int, int, str]] = []
    if enable_passage_inheritance and filtered:
        preamble = combined[:filtered[0][1]]
        m_pre = PASSAGE_HEADER_RE.search(preamble)
        if m_pre:
            sq, eq = _parse_passage_match(m_pre)
            ptext = re.sub(r"\s+", " ", preamble[m_pre.end():]).strip()
            if ptext:
                passages.append((sq, eq, ptext))

    questions: list[dict[str, Any]] = []
    for idx, (qnum, _ms, body_start) in enumerate(filtered):
        body_end = filtered[idx + 1][1] if idx + 1 < len(filtered) else len(combined)
        raw_block = combined[body_start:body_end].strip()

        clean_block = raw_block
        if enable_passage_inheritance:
            m_tail = PASSAGE_HEADER_RE.search(raw_block)
            if m_tail:
                clean_block = raw_block[:m_tail.start()].strip()
                sq, eq = _parse_passage_match(m_tail)
                ptext = re.sub(r"\s+", " ", raw_block[m_tail.end():]).strip()
                if ptext:
                    passages.append((sq, eq, ptext))

        stem, options = _split_stem_and_options(clean_block)
        q_entry: dict[str, Any] = {
            "question_number": qnum,
            "stem": stem,
            "options": options,
            "citations": extract_citations(clean_block, statute_re=statute_re),
            "raw_length": len(clean_block),
        }
        if flag_visual_or_formula_gaps:
            q_warnings = _detect_question_warnings(stem, options)
            if q_warnings:
                q_entry["warnings"] = q_warnings
        questions.append(q_entry)

    if enable_passage_inheritance and passages:
        for sq, eq, ptext in passages:
            for q in questions:
                if sq <= q["question_number"] <= eq:
                    q["passage_context"] = ptext
                    q["passage_range"] = [sq, eq]

    return questions


def parse_answer_sheet(pages_text: list[str], expected_total: int | None = 50) -> dict[int, str]:
    """Parse MOEX official/corrected answer PDF into {question_number: answer_str}."""
    max_q = 120 if (expected_total is None or expected_total <= 0) else expected_total
    full = _normalize_fullwidth_alpha("\n".join(pages_text))
    answers: dict[int, str] = {}

    lines = [ln.strip() for ln in full.splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        if "題號" in ln:
            nums = [int(x) for x in re.findall(r"第(\d{1,3})題", ln)]
            if not nums:
                nums = [int(x) for x in re.findall(r"\b(\d{1,3})\b", ln)]
            if nums and i + 1 < len(lines) and lines[i + 1].startswith("答案"):
                ans_line = lines[i + 1][len("答案"):].strip()
                tokens = re.findall(r"(?:[A-D](?:或[A-D])?)|#|一律給分", ans_line)
                if len(tokens) >= len(nums):
                    for q, tok in zip(nums, tokens):
                        if 1 <= q <= max_q:
                            answers[q] = tok

    if len(answers) < int(max_q * 0.8):
        explicit = re.findall(
            r"第\s*(\d{1,3})\s*題[^\nA-D#一律給分]*?([A-D](?:\s*或\s*[A-D])?|#|一律給分)",
            full,
        )
        for q_s, ans in explicit:
            q = int(q_s)
            if 1 <= q <= max_q and q not in answers:
                answers[q] = ans.replace(" ", "")

    if len(answers) < int(max_q * 0.8):
        pairs = re.findall(r"\b([1-9]\d{0,2})\b[\s\.、:：]+([A-D]|#)\b", full)
        for q_s, tok in pairs:
            q = int(q_s)
            if 1 <= q <= max_q and q not in answers:
                answers[q] = tok

    note_section = full
    m_note = re.search(r"備\s*註[:：](.*)", full, flags=re.DOTALL)
    if m_note:
        note_section = m_note.group(1)

    for m in re.finditer(
        r"第\s*(\d{1,3})\s*題[^，。\n]*?(?:更正為|答)\s*([A-D](?:[、或及][A-D])*)",
        note_section,
    ):
        q = int(m.group(1))
        if 1 <= q <= max_q:
            answers[q] = m.group(2)

    for m in re.finditer(r"第\s*(\d{1,3})\s*題[^，。\n]*?一律給分", note_section):
        q = int(m.group(1))
        if 1 <= q <= max_q:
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
    expected_questions_per_paper: int | str = 50,
    taxonomy_path: Path | None = None,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build structured MCQ dataset pairing questions and official/corrected answers."""
    ext_data = json.loads(extraction_path.read_text(encoding="utf-8"))
    sel_data = json.loads(selection_path.read_text(encoding="utf-8"))
    target_keyword = sel_data.get("target_keyword", "地方")
    active_profile = profile or sel_data.get("profile")
    ingestion_cfg = active_profile.get("ingestion") if active_profile else None
    parsing_cfg = (active_profile or {}).get("parsing") or {}

    mixed_paper_mode = str(parsing_cfg.get("mixed_paper_mode", "auto"))
    enable_passage = bool(parsing_cfg.get("enable_passage_inheritance", True))
    flag_visual = bool(parsing_cfg.get("flag_visual_or_formula_gaps", True))

    extra_laws: list[str] = list(parsing_cfg.get("extra_statute_names") or [])
    if taxonomy_path is not None and taxonomy_path.is_file():
        tax_data = json.loads(taxonomy_path.read_text(encoding="utf-8"))
        extra_laws.extend(extract_law_names_from_taxonomy(tax_data))
    statute_re = build_statute_regex(extra_laws) if extra_laws else STATUTE_RE

    auto_expected = (
        expected_questions_per_paper is None
        or str(expected_questions_per_paper).strip().lower() == "auto"
        or (isinstance(expected_questions_per_paper, int) and expected_questions_per_paper <= 0)
    )
    fixed_expected = None if auto_expected else int(expected_questions_per_paper)

    doc_by_sha = {d["sha256"]: d for d in ext_data.get("documents", [])}
    papers_by_key: dict[tuple[int | None, str], dict[str, Any]] = {}

    for src in sel_data.get("selected_sources", []):
        meta = classify_pdf_metadata(
            src["relative_path"],
            target_keyword=target_keyword,
            ingestion_cfg=ingestion_cfg,
        )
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

    expanded_buckets: dict[tuple[int | None, str], dict[str, Any]] = {}
    for (year, exam_group), bucket in papers_by_key.items():
        if len(bucket["question_sources"]) <= 1:
            expanded_buckets[(year, exam_group)] = bucket
            continue

        def _src_pages(src_item: dict[str, Any]) -> list[str]:
            return [p.get("text", "") for p in doc_by_sha.get(src_item["sha256"], {}).get("pages", [])]

        def _src_stem_prefix(src_item: dict[str, Any]) -> str:
            fname = Path(src_item["relative_path"]).name
            return re.sub(r"(?:__m\d+|__s\d+)?_(?:試題|測驗答案|更正答案|答案|解答)\.pdf$", "", fname)

        q_codes: list[str] = []
        q_sigs: dict[str, str] = {}
        q_prefixes: dict[str, str] = {}
        q_grades: dict[str, str | None] = {}
        for idx, q_src in enumerate(bucket["question_sources"], start=1):
            q_pages = _src_pages(q_src)
            code = _extract_paper_code(q_pages) or f"p{idx}"
            q_codes.append(code)
            q_sigs[code] = _extract_subject_signature(q_pages)
            q_prefixes[code] = _src_stem_prefix(q_src)
            q_meta_txt = f"{q_src['relative_path']}\n{q_pages[0] if q_pages else ''}"
            q_grades[code] = next((g for g in ("三等", "四等", "五等") if g in q_meta_txt), None)
            sub_group = f"{exam_group}_{code}"
            sub_b = expanded_buckets.setdefault(
                (year, sub_group),
                {
                    "year": year,
                    "exam_group": sub_group,
                    "base_exam_group": exam_group,
                    "is_target": bucket["is_target"],
                    "question_sources": [],
                    "official_answer_sources": [],
                    "corrected_answer_sources": [],
                },
            )
            sub_b["question_sources"].append(q_src)

        for role_key in ("official_answer_sources", "corrected_answer_sources"):
            for a_src in bucket[role_key]:
                a_pages = _src_pages(a_src)
                code = _extract_paper_code(a_pages)
                if not code:
                    layout_pages = _extract_layout_pages(Path(a_src["path"]))
                    if layout_pages:
                        a_pages = layout_pages
                        code = _extract_paper_code(layout_pages)
                target_code = code if code in q_codes else None
                if target_code is None:
                    a_prefix = _src_stem_prefix(a_src)
                    pref_hits = [c for c, p in q_prefixes.items() if p and a_prefix == p]
                    if len(pref_hits) == 1:
                        target_code = pref_hits[0]
                if target_code is None:
                    a_sig = _extract_subject_signature(a_pages)
                    cands = q_codes
                    if a_sig:
                        sig_hits = [c for c, s in q_sigs.items() if s and (a_sig == s or a_sig in s or s in a_sig)]
                        if sig_hits:
                            cands = sig_hits
                    a_meta_txt = f"{a_src['relative_path']}\n{a_pages[0] if a_pages else ''}"
                    a_grade = next((g for g in ("三等", "四等", "五等") if g in a_meta_txt), None)
                    if a_grade and len(cands) > 1:
                        grade_hits = [c for c in cands if q_grades.get(c) == a_grade]
                        if grade_hits:
                            cands = grade_hits
                    if len(cands) == 1:
                        target_code = cands[0]
                if target_code is None:
                    target_code = code or q_codes[0]

                eff_role = role_key
                head_txt = a_pages[0] if a_pages else ""
                if role_key == "official_answer_sources" and ("標準答案更正" in head_txt or "更正答案" in head_txt):
                    eff_role = "corrected_answer_sources"

                sub_group = f"{exam_group}_{target_code}"
                sub_b = expanded_buckets.setdefault(
                    (year, sub_group),
                    {
                        "year": year,
                        "exam_group": sub_group,
                        "base_exam_group": exam_group,
                        "is_target": bucket["is_target"],
                        "question_sources": [],
                        "official_answer_sources": [],
                        "corrected_answer_sources": [],
                    },
                )
                sub_b[eff_role].append(a_src)

    papers: list[dict[str, Any]] = []
    total_questions = 0
    validation_issues: list[dict[str, Any]] = []

    for (year, exam_group), bucket in sorted(
        expanded_buckets.items(), key=lambda kv: (kv[0][0] or 0, kv[0][1])
    ):
        if not bucket["question_sources"]:
            validation_issues.append({"year": year, "exam_group": exam_group, "issue": "missing_question_pdf"})
            continue

        ans_scan_limit = None if auto_expected else fixed_expected
        off_ans: dict[int, str] = {}
        for a_src in bucket["official_answer_sources"]:
            layout_pages = _extract_layout_pages(Path(a_src["path"]))
            pages = layout_pages if layout_pages else [p.get("text", "") for p in doc_by_sha.get(a_src["sha256"], {}).get("pages", [])]
            off_ans.update(parse_answer_sheet(pages, ans_scan_limit))

        corr_ans: dict[int, str] = {}
        for c_src in bucket["corrected_answer_sources"]:
            layout_pages = _extract_layout_pages(Path(c_src["path"]))
            pages = layout_pages if layout_pages else [p.get("text", "") for p in doc_by_sha.get(c_src["sha256"], {}).get("pages", [])]
            corr_ans.update(parse_answer_sheet(pages, ans_scan_limit))

        max_ans_q = max(list(off_ans.keys()) + list(corr_ans.keys()), default=0)
        q_parse_limit = (max_ans_q if max_ans_q > 0 else None) if auto_expected else fixed_expected

        q_src = bucket["question_sources"][0]
        q_doc = doc_by_sha.get(q_src["sha256"], {})
        raw_pages = [p.get("text", "") for p in q_doc.get("pages", [])]
        _, is_mixed = slice_mcq_section(raw_pages, mixed_paper_mode=mixed_paper_mode)
        parsed_qs = parse_mcq_questions(
            raw_pages,
            expected_total=q_parse_limit,
            mixed_paper_mode=mixed_paper_mode,
            enable_passage_inheritance=enable_passage,
            flag_visual_or_formula_gaps=flag_visual,
            statute_re=statute_re,
        )

        header_text = raw_pages[0] if raw_pages else ""
        slice_range = resolve_question_range(
            bucket.get("base_exam_group", exam_group),
            q_src["relative_path"],
            parsing_cfg,
            header_text=header_text,
        )
        if slice_range is not None:
            start_q, end_q = slice_range
            parsed_qs = [q for q in parsed_qs if start_q <= q["question_number"] <= end_q]
            paper_expected = end_q - start_q + 1
        elif auto_expected:
            if max_ans_q > 0:
                paper_expected = max_ans_q
            elif len(parsed_qs) in (15, 20, 25, 30, 40, 50, 60, 75, 80, 100):
                paper_expected = len(parsed_qs)
            else:
                paper_expected = 50
        else:
            paper_expected = int(fixed_expected)

        paper_id = f"{year}_{exam_group}"
        missing_ans: list[int] = []
        missing_opts: list[int] = []
        visual_warning_qnums: list[int] = []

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
            if q.get("warnings"):
                visual_warning_qnums.append(qnum)

        non_cjk_qnums: list[int] = []
        if slice_range is not None:
            warn_ratio = float(parsing_cfg.get("warn_non_cjk_ratio", 0.5))
            for q in parsed_qs:
                stem_txt = str(q.get("stem", ""))
                if len(stem_txt) >= 20 and _latin_letter_ratio(stem_txt) >= warn_ratio:
                    non_cjk_qnums.append(q["question_number"])
        suspect_wrong_slice = bool(
            slice_range is not None
            and parsed_qs
            and len(non_cjk_qnums) >= max(2, int(len(parsed_qs) * 0.15))
        )

        status = "ok"
        if len(parsed_qs) != paper_expected or missing_ans or missing_opts or suspect_wrong_slice:
            status = "needs_manual_check"
            issue_entry: dict[str, Any] = {
                "paper_id": paper_id,
                "expected_count": paper_expected,
                "parsed_count": len(parsed_qs),
                "missing_answers": missing_ans[:10],
                "missing_options": missing_opts[:10],
                "visual_warnings": visual_warning_qnums[:10],
                "source": q_src["relative_path"],
            }
            if suspect_wrong_slice:
                issue_entry["suspect_wrong_section_slice"] = non_cjk_qnums[:10]
            validation_issues.append(issue_entry)

        total_questions += len(parsed_qs)
        paper_entry: dict[str, Any] = {
            "paper_id": paper_id,
            "year": year,
            "exam_group": exam_group,
            "is_target": bucket["is_target"],
            "is_mixed_paper": is_mixed,
            "expected_count": paper_expected,
            "question_file": q_src["relative_path"],
            "answer_files": [s["relative_path"] for s in bucket["official_answer_sources"]],
            "corrected_answer_files": [s["relative_path"] for s in bucket["corrected_answer_sources"]],
            "parsed_count": len(parsed_qs),
            "status": status,
            "questions": parsed_qs,
        }
        if slice_range is not None:
            paper_entry["slice_range"] = [slice_range[0], slice_range[1]]
        papers.append(paper_entry)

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
