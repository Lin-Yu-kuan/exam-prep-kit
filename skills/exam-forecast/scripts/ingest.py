"""Dual-mode PDF ingestion: optional analyze-exam-subject subprocess or built-in pypdf fallback."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import Any


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def discover_analyze_skill(explicit_path: Path | None = None) -> Path | None:
    """Locate analyze-exam-subject/scripts/skill.py if installed on this machine."""
    if explicit_path is not None:
        return explicit_path if explicit_path.exists() else None
    candidates = [
        Path.home() / ".gemini" / "config" / "skills" / "analyze-exam-subject" / "scripts" / "skill.py",
        Path.home() / ".codex" / "skills" / "analyze-exam-subject" / "scripts" / "skill.py",
    ]
    for cand in candidates:
        if cand.exists():
            return cand
    return None


def _matches_keywords(text: str, keywords: list[str], mode: str = "any") -> bool:
    kws = [k for k in keywords if k]
    if not kws:
        return False
    if mode == "all":
        return all(k in text for k in kws)
    return any(k in text for k in kws)


def classify_pdf_metadata(
    path_str: str,
    target_keyword: str = "地方",
    exclude_keywords: tuple[str, ...] = ("書記官", "監所", "三等", "申論", "關務"),
    ingestion_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Infer exam metadata (year, exam_group, role, is_target) from filename/relative_path."""
    norm = path_str.replace("\\", "/")
    name = Path(norm).name

    if "更正答案" in name or "__m1_" in name or ("更正" in name and "答案" in name):
        role = "corrected_answer"
    elif "答案" in name or "解答" in name:
        role = "official_answer"
    else:
        role = "question"

    year: int | None = None
    m_lead = re.match(r"^(0?\d{2,3})[_年\-]", name)
    if m_lead:
        year = int(m_lead.group(1))
    else:
        m_any = re.search(r"(10\d|11\d|09\d)", norm)
        if m_any:
            year = int(m_any.group(1))

    exam_group = "其他"
    is_target = False
    excluded_reason: str | None = None

    if ingestion_cfg is not None:
        sub_overrides = ingestion_cfg.get("sub_target_overrides") or []
        matched_override = False
        for ov in sub_overrides:
            if _matches_keywords(norm, ov.get("keywords", []), ov.get("match_mode", "any")):
                exam_group = str(ov.get("exam_group", "其他"))
                is_target = bool(ov.get("is_target", False))
                matched_override = True
                break

        if not matched_override:
            t_kws = ingestion_cfg.get("target_keywords") or ([target_keyword] if target_keyword else [])
            t_mode = ingestion_cfg.get("target_match_mode", "any")
            if _matches_keywords(norm, t_kws, t_mode):
                is_target = True
                exam_group = str(ingestion_cfg.get("target_group_label") or target_keyword or "目標考試")
            else:
                for grp in ingestion_cfg.get("spillover_groups") or []:
                    if _matches_keywords(norm, grp.get("keywords", []), grp.get("match_mode", "any")):
                        exam_group = str(grp.get("exam_group", "其他"))
                        break

        for kw in ingestion_cfg.get("exclude_keywords") or []:
            if kw and kw in norm:
                excluded_reason = f"排除關鍵字命中（{kw}）"
                break
    else:
        if target_keyword and target_keyword in norm:
            if "離島" in norm and target_keyword == "地方":
                exam_group = "離島四等"
            else:
                exam_group = "地特四等" if target_keyword == "地方" else target_keyword
                is_target = True
        elif "普通考試" in norm or "普考" in norm:
            exam_group = "普考"
        elif "司法" in norm:
            exam_group = "司特四等"
        elif "原住民" in norm or "原民" in norm:
            exam_group = "原民四等"
        elif "身心障礙" in norm or "身障" in norm:
            exam_group = "身障四等"
        elif "關務" in norm:
            exam_group = "關務四等"
        elif "初等" in norm:
            exam_group = "初等考"

        for kw in exclude_keywords:
            if kw and kw in norm:
                excluded_reason = f"排除關鍵字命中（{kw}，非全選擇題目標卷）"
                break

    return {
        "year": year,
        "exam_group": exam_group,
        "is_target": is_target,
        "role": role,
        "excluded_reason": excluded_reason,
    }


def stage_raw_inputs(raw_dir: Path, extracted_dir: Path) -> list[dict[str, Any]]:
    """Unzip all .zip archives into extracted_dir (and support loose PDFs in raw_dir)."""
    extracted_dir.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    for zpath in sorted(raw_dir.glob("*.zip")):
        batch_dir = extracted_dir / zpath.stem
        batch_dir.mkdir(parents=True, exist_ok=True)
        count = 0
        with zipfile.ZipFile(zpath, "r") as zf:
            for member in zf.infolist():
                if member.is_dir():
                    continue
                dest = (batch_dir / member.filename).resolve()
                if not str(dest).startswith(str(batch_dir.resolve())):
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                if not dest.exists():
                    with zf.open(member, "r") as src, open(dest, "wb") as out:
                        out.write(src.read())
                count += 1
        records.append({"zip": str(zpath), "dest": str(batch_dir), "files": count})

    loose_pdfs = [p for p in sorted(raw_dir.rglob("*.pdf")) if extracted_dir not in p.parents and p != extracted_dir]
    if loose_pdfs:
        loose_dir = extracted_dir / "_loose_pdfs"
        loose_dir.mkdir(parents=True, exist_ok=True)
        for p in loose_pdfs:
            dest = loose_dir / p.name
            if not dest.exists():
                dest.write_bytes(p.read_bytes())
        records.append({"loose_dir": str(raw_dir), "dest": str(loose_dir), "files": len(loose_pdfs)})
    return records


def _builtin_inventory(extracted_dir: Path, inv_path: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for p in sorted(extracted_dir.rglob("*.pdf")):
        rel = p.relative_to(extracted_dir).as_posix()
        try:
            sha = sha256_file(p)
            files.append({
                "path": str(p.resolve()),
                "relative_path": rel,
                "sha256": sha,
                "size": p.stat().st_size,
                "status": "inventoried",
                "metadata": [],
            })
        except Exception as exc:
            files.append({
                "path": str(p.resolve()),
                "relative_path": rel,
                "status": "failed",
                "error": str(exc),
            })
    inv_data = {"schema_version": 1, "root": str(extracted_dir.resolve()), "files": files, "warnings": []}
    inv_path.write_text(json.dumps(inv_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return inv_data


def _builtin_extract(selected_sources: list[dict[str, Any]], ext_path: Path) -> dict[str, Any]:
    try:
        import pypdf
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError(
            "缺少 pypdf 套件，無法解析 PDF。請先執行：python -m pip install \"pypdf>=6,<7\""
        ) from exc

    docs_by_sha: dict[str, dict[str, Any]] = {}
    for src in selected_sources:
        sha = src["sha256"]
        if sha in docs_by_sha:
            docs_by_sha[sha]["paths"].append(src["path"])
            continue
        pages_out: list[dict[str, Any]] = []
        status = "extracted"
        err_msg = None
        try:
            reader = PdfReader(src["path"])
            for idx, page in enumerate(reader.pages, start=1):
                txt = page.extract_text() or ""
                pages_out.append({
                    "page": idx,
                    "text": txt,
                    "status": "text_extracted" if txt.strip() else "needs_visual_review",
                })
        except Exception as exc:
            status = "failed"
            err_msg = str(exc)
        doc_entry: dict[str, Any] = {
            "sha256": sha,
            "paths": [src["path"]],
            "status": status,
            "pages": pages_out,
        }
        if err_msg:
            doc_entry["error"] = err_msg
        docs_by_sha[sha] = doc_entry

    ext_data = {
        "schema_version": 1,
        "tool_version": "builtin-pypdf",
        "pypdf_version": getattr(pypdf, "__version__", "unknown"),
        "documents": list(docs_by_sha.values()),
    }
    ext_path.write_text(json.dumps(ext_data, ensure_ascii=False, indent=2), encoding="utf-8")
    return ext_data


def run_inventory_and_extract(
    extracted_dir: Path,
    upstream_out_dir: Path,
    subject: str = "行政法概要",
    target_exam: str = "地方特考四等",
    target_keyword: str = "地方",
    analyze_skill_path: Path | None = None,
    force_builtin: bool = False,
    profile: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run inventory + extract via analyze-exam-subject if available, else built-in pypdf fallback."""
    upstream_out_dir.mkdir(parents=True, exist_ok=True)
    existing = sorted(upstream_out_dir.glob("run_*"))
    run_dir = upstream_out_dir / f"run_{len(existing) + 1:03d}"
    run_dir.mkdir(parents=True, exist_ok=True)

    inv_path = run_dir / "inventory.json"
    sel_path = run_dir / "selection.json"
    ext_path = run_dir / "extraction.json"

    skill_script = None if force_builtin else discover_analyze_skill(analyze_skill_path)
    mode = "analyze-exam-subject" if skill_script else "builtin-pypdf"

    if skill_script is not None:
        res_inv = subprocess.run(
            [sys.executable, str(skill_script), "inventory", str(extracted_dir), "--output", str(inv_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if res_inv.returncode != 0:
            raise RuntimeError(f"Upstream inventory failed:\n{res_inv.stderr}\n{res_inv.stdout}")
        inv_data = json.loads(inv_path.read_text(encoding="utf-8"))
    else:
        inv_data = _builtin_inventory(extracted_dir, inv_path)

    selected_sources: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    excluded_files: list[dict[str, Any]] = []
    ingestion_cfg = profile.get("ingestion") if profile else None

    for f in inv_data.get("files", []):
        if f.get("status") not in ("ok", "inventoried"):
            excluded_files.append({"relative_path": f.get("relative_path"), "reason": f.get("error", f.get("status"))})
            continue
        meta = classify_pdf_metadata(
            f["relative_path"],
            target_keyword=target_keyword,
            ingestion_cfg=ingestion_cfg,
        )
        if meta["excluded_reason"]:
            excluded_files.append({"relative_path": f["relative_path"], "reason": meta["excluded_reason"]})
            continue
        sha = f["sha256"]
        if sha in seen_hashes:
            continue
        seen_hashes.add(sha)
        selected_sources.append({
            "path": f["path"],
            "relative_path": f["relative_path"],
            "sha256": sha,
            "official_subject": subject,
            "role": meta["role"],
            "year": meta["year"],
            "exam_name": meta["exam_group"],
            "category": meta["exam_group"],
            "is_target": meta["is_target"],
            "metadata_evidence": "filename",
        })

    selection_payload: dict[str, Any] = {
        "schema_version": 1,
        "study_subject": subject,
        "target_exam": target_exam,
        "target_keyword": target_keyword,
        "classification_version": "2",
        "selected_sources": selected_sources,
    }
    if profile is not None:
        selection_payload["profile"] = profile
    sel_path.write_text(json.dumps(selection_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    if skill_script is not None:
        res_ext = subprocess.run(
            [
                sys.executable, str(skill_script), "extract",
                "--inventory", str(inv_path), "--selection", str(sel_path), "--output", str(ext_path),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if res_ext.returncode != 0:
            raise RuntimeError(f"Upstream extract failed:\n{res_ext.stderr}\n{res_ext.stdout}")
    else:
        _builtin_extract(selected_sources, ext_path)

    return {
        "mode": mode,
        "run_dir": str(run_dir),
        "inventory_path": str(inv_path),
        "selection_path": str(sel_path),
        "extraction_path": str(ext_path),
        "selected_count": len(selected_sources),
        "excluded_count": len(excluded_files),
        "excluded_files": excluded_files,
    }
