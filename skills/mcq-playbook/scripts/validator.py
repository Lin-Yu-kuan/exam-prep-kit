"""Validation logic for mcq-playbook cards: schema, Mermaid hygiene, signal coverage, and strict Quality Gate."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

VALID_CARD_TYPES = {"decision_tree", "matrix_card", "signal_alert"}
VALID_TIERS = {"A", "B", "C"}
HTML_TAG_RE = re.compile(r"<\s*(br|div|span|p|b|i|strong|em|ul|li|table|tr|td|th|a|/)\b", re.IGNORECASE)
MERMAID_EDGE_RE = re.compile(r"(-->|-.->|==>)")

REQUIRED_CARD_KEYS = [
    "schema_version",
    "topic_id",
    "topic_label",
    "domain",
    "tier",
    "rank",
    "score",
    "card_type",
    "triage_reason",
    "triggers",
    "trap_radar",
    "dry_run",
]


def _check_mermaid(mermaid_text: Any, errors: list[str]) -> None:
    if not isinstance(mermaid_text, str) or not mermaid_text.strip():
        errors.append("mermaid_tree must be a non-empty string for decision_tree cards.")
        return
    stripped = mermaid_text.strip()
    if not (stripped.startswith("flowchart ") or stripped.startswith("graph ")):
        errors.append("mermaid_tree must start with 'flowchart ' or 'graph '.")
    if HTML_TAG_RE.search(stripped):
        errors.append("mermaid_tree must not contain HTML tags such as <br> or <b>.")
    if len(MERMAID_EDGE_RE.findall(stripped)) < 2:
        errors.append("mermaid_tree must contain at least 2 directed edges (--> / -.-> / ==>) to represent branching logic.")


def _check_matrix(matrix: Any, required: bool, errors: list[str]) -> None:
    if matrix is None:
        if required:
            errors.append("quick_matrix is required for matrix_card cards.")
        return
    if not isinstance(matrix, dict):
        errors.append("quick_matrix must be an object with title, headers, and rows.")
        return
    headers = matrix.get("headers")
    rows = matrix.get("rows")
    if not isinstance(headers, list) or not headers:
        errors.append("quick_matrix.headers must be a non-empty list.")
        return
    if not isinstance(rows, list) or not rows:
        errors.append("quick_matrix.rows must be a non-empty list.")
        return
    col_count = len(headers)
    for idx, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != col_count:
            errors.append(f"quick_matrix.rows[{idx}] must have {col_count} columns matching headers.")


MULTI_CREDIT_RE = re.compile(r"^[A-D](?:\s*(?:或|、|及|,|/)\s*[A-D])+$")


def evaluate_answer_match(predicted: str, official: str) -> bool:
    """Compare predicted option against official/corrected MOEX answer (supports multi-credit & bonus)."""
    pred = predicted.strip().upper()
    off = official.strip().upper()
    if not pred or not off:
        return False
    if pred == off:
        return True
    if off in ("一律給分", "#", "送分"):
        return pred in {"A", "B", "C", "D", "一律給分", "#"}
    if MULTI_CREDIT_RE.fullmatch(off):
        allowed = set(re.findall(r"[A-D]", off))
        pred_letters = set(re.findall(r"[A-D]", pred))
        return bool(pred_letters) and pred_letters.issubset(allowed)
    return False


def _collect_pack_answers(pack: dict[str, Any]) -> dict[str, str]:
    answers: dict[str, str] = {}
    for bucket in ("validation_questions", "history_questions"):
        for q in pack.get(bucket, []):
            qid = q.get("question_id")
            ans = q.get("answer")
            if qid and ans:
                answers[str(qid)] = str(ans).strip().upper()
    return answers


def validate_card(
    card: dict[str, Any],
    pack: dict[str, Any] | None = None,
    min_accuracy: float = 0.85,
    min_dry_run: int = 4,
) -> dict[str, Any]:
    """Validate a single playbook card dict against schema and strict Quality Gate rules."""
    errors: list[str] = []
    warnings: list[str] = []

    for key in REQUIRED_CARD_KEYS:
        if key not in card:
            errors.append(f"Missing required field: '{key}'.")

    topic_id = str(card.get("topic_id", "")).strip()
    if pack is not None and topic_id != str(pack.get("topic_id", "")).strip():
        errors.append(f"topic_id mismatch: card has '{topic_id}', pack has '{pack.get('topic_id')}'.")

    tier = str(card.get("tier", "")).upper()
    if tier not in VALID_TIERS:
        errors.append(f"Invalid tier '{card.get('tier')}'; expected one of A, B, C.")

    card_type = card.get("card_type")
    if card_type not in VALID_CARD_TYPES:
        errors.append(f"Invalid card_type '{card_type}'; expected one of {sorted(VALID_CARD_TYPES)}.")

    triggers = card.get("triggers")
    if not isinstance(triggers, list) or not [t for t in triggers if str(t).strip()]:
        errors.append("triggers must be a non-empty list of strings.")

    if card_type == "decision_tree":
        _check_mermaid(card.get("mermaid_tree"), errors)
        _check_matrix(card.get("quick_matrix"), required=False, errors=errors)
    elif card_type == "matrix_card":
        _check_matrix(card.get("quick_matrix"), required=True, errors=errors)
        if card.get("mermaid_tree"):
            _check_mermaid(card.get("mermaid_tree"), errors)
    elif card_type == "signal_alert":
        if card.get("mermaid_tree"):
            _check_mermaid(card.get("mermaid_tree"), errors)
        _check_matrix(card.get("quick_matrix"), required=False, errors=errors)

    signal_alerts = card.get("signal_alerts") or []
    pack_signals = (pack or {}).get("active_signals") or []
    if card_type == "signal_alert" and (not isinstance(signal_alerts, list) or not signal_alerts):
        errors.append("signal_alerts must be non-empty for signal_alert cards.")
    if pack_signals and (not isinstance(signal_alerts, list) or not signal_alerts):
        errors.append(
            f"Pack has {len(pack_signals)} active_signals; card.signal_alerts must cover them."
        )
    if isinstance(signal_alerts, list):
        for idx, alert in enumerate(signal_alerts):
            if not isinstance(alert, dict) or not alert.get("new_rule_conclusion") or not alert.get("old_rule_warning"):
                errors.append(f"signal_alerts[{idx}] must include old_rule_warning and new_rule_conclusion.")

    pack_answers = _collect_pack_answers(pack) if pack is not None else {}

    noise_qids: set[str] = set()
    noise_questions = card.get("noise_questions") or []
    if not isinstance(noise_questions, list):
        errors.append("noise_questions must be a list.")
    else:
        for idx, nq in enumerate(noise_questions):
            if not isinstance(nq, dict) or not str(nq.get("question_id", "")).strip():
                errors.append(f"noise_questions[{idx}] must include a non-empty question_id.")
                continue
            nqid = str(nq["question_id"]).strip()
            noise_qids.add(nqid)
            if pack is not None and nqid not in pack_answers:
                errors.append(f"noise_questions[{idx}] question_id '{nqid}' not found in pack questions.")

    trap_radar = card.get("trap_radar")
    if not isinstance(trap_radar, list) or len(trap_radar) < 2:
        errors.append("trap_radar must contain at least 2 distractor trap entries.")
    else:
        for idx, trap in enumerate(trap_radar):
            if not isinstance(trap, dict):
                errors.append(f"trap_radar[{idx}] must be an object.")
                continue
            for req in ("trap_name", "distractor_pattern", "counter_rule"):
                if not str(trap.get(req, "")).strip():
                    errors.append(f"trap_radar[{idx}].{req} must be non-empty.")
            ev_qids = trap.get("evidence_qids")
            if not isinstance(ev_qids, list) or not [q for q in ev_qids if str(q).strip()]:
                errors.append(f"trap_radar[{idx}].evidence_qids must contain at least 1 real question_id.")
            elif pack is not None:
                for qid in ev_qids:
                    sqid = str(qid).strip()
                    if sqid and sqid not in pack_answers:
                        errors.append(
                            f"trap_radar[{idx}].evidence_qids contains '{sqid}' which does not exist in pack."
                        )

    dry_run = card.get("dry_run")
    passed_count = 0
    total_count = 0
    accuracy = 0.0

    if not isinstance(dry_run, list) or not dry_run:
        errors.append("dry_run must be a non-empty list of tested questions.")
    else:
        total_count = len(dry_run)
        dry_run_qids: set[str] = set()
        for idx, item in enumerate(dry_run):
            if not isinstance(item, dict):
                errors.append(f"dry_run[{idx}] must be an object.")
                continue
            qid = str(item.get("question_id", "")).strip()
            pred = str(item.get("predicted_answer", "")).strip().upper()
            official = str(item.get("official_answer", "")).strip().upper()
            claimed_passed = item.get("passed")

            if not qid or not pred or not official:
                errors.append(f"dry_run[{idx}] requires question_id, predicted_answer, and official_answer.")
                continue

            dry_run_qids.add(qid)
            if qid in noise_qids:
                errors.append(f"dry_run[{idx}] question_id '{qid}' is also listed in noise_questions.")

            if pack is not None:
                if qid not in pack_answers:
                    errors.append(f"dry_run[{idx}] question_id '{qid}' not found in pack questions.")
                elif pack_answers[qid] != official:
                    errors.append(
                        f"dry_run[{idx}] official_answer mismatch for '{qid}': card says '{official}', pack says '{pack_answers[qid]}'."
                    )

            actual_passed = evaluate_answer_match(pred, official)
            if not isinstance(claimed_passed, bool) or claimed_passed != actual_passed:
                errors.append(
                    f"dry_run[{idx}] passed flag ({claimed_passed}) does not match answer evaluation (predicted '{pred}' vs official '{official}')."
                )
            if actual_passed:
                passed_count += 1

        if pack is not None and min_dry_run > 0:
            non_noise_val_count = sum(
                1 for q in (pack.get("validation_questions") or [])
                if str(q.get("question_id", "")).strip() not in noise_qids
            )
            non_noise_total = sum(1 for qid in pack_answers if qid not in noise_qids)
            target_pool = non_noise_val_count if non_noise_val_count > 0 else non_noise_total
            required_count = min(min_dry_run, max(1, target_pool))
            if total_count < required_count:
                errors.append(
                    f"dry_run has {total_count} questions, fewer than required minimum {required_count} (min_dry_run={min_dry_run}, non_noise_pool={target_pool})."
                )

        accuracy = passed_count / total_count if total_count else 0.0
        if accuracy < min_accuracy:
            errors.append(
                f"dry_run accuracy {accuracy:.2%} ({passed_count}/{total_count}) is below minimum {min_accuracy:.0%}."
            )

    return {
        "topic_id": topic_id,
        "card_type": card_type,
        "ok": len(errors) == 0,
        "passed_count": passed_count,
        "total_count": total_count,
        "accuracy": round(accuracy, 4),
        "errors": errors,
        "warnings": warnings,
    }


def validate_all(
    out_dir: Path,
    topics: list[str] | None = None,
    min_accuracy: float = 0.85,
    min_dry_run: int = 4,
) -> dict[str, Any]:
    """Validate all card JSON files under <out_dir>/cards against <out_dir>/packs."""
    out_resolved = out_dir.resolve()
    cards_dir = out_resolved / "cards"
    packs_dir = out_resolved / "packs"

    if not cards_dir.is_dir():
        raise FileNotFoundError(f"Cards directory not found: {cards_dir}")

    card_files = sorted(cards_dir.glob("*.json"))
    if topics:
        wanted = {t.strip() for t in topics if t.strip()}
        card_files = [p for p in card_files if p.stem in wanted]

    if not card_files:
        raise FileNotFoundError(f"No card JSON files found to validate under {cards_dir}.")

    results: list[dict[str, Any]] = []
    for card_path in card_files:
        card_data = json.loads(card_path.read_text(encoding="utf-8"))
        pack_path = packs_dir / f"{card_path.stem}.json"
        pack_data = json.loads(pack_path.read_text(encoding="utf-8")) if pack_path.is_file() else None
        res = validate_card(
            card_data,
            pack=pack_data,
            min_accuracy=min_accuracy,
            min_dry_run=min_dry_run,
        )
        res["card_path"] = str(card_path)
        res["pack_found"] = pack_data is not None
        if pack_data is None:
            res["warnings"].append(f"Pack file not found at {pack_path}; skipped ground-truth answer check.")
        results.append(res)

    passed_cards = sum(1 for r in results if r["ok"])
    failed_cards = len(results) - passed_cards
    return {
        "ok": failed_cards == 0,
        "checked": len(results),
        "passed_cards": passed_cards,
        "failed_cards": failed_cards,
        "min_accuracy": min_accuracy,
        "min_dry_run": min_dry_run,
        "results": results,
    }
