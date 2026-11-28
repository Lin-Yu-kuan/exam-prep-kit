# `mcq-playbook` 資料結構與規格說明

本文件定義 `extract-pack` 輸出的真題包格式，以及 AI 產出 `cards/<topic_id>.json` 時必須遵守的嚴格 Schema（供 `validate` 與 `build` 使用）。

---

## 1. 拆包輸出格式：`packs/<topic_id>.json`

由 `cli.py extract-pack` 自動產生，包含單一考點建卡所需的全部材料：

```json
{
  "schema_version": 1,
  "topic_id": "ORG-02",
  "topic_label": "管轄權、委任、委託、委辦與行政委託",
  "domain": "行政組織與地方制度",
  "tier": "A",
  "rank": 9,
  "score": 0.404,
  "components": {
    "S_freq": 0.4931,
    "S_cycle": 0.0,
    "S_spillover": 0.34,
    "S_change": 0.0
  },
  "suggested_card_type": "decision_tree",
  "active_signals": [
    {
      "signal_id": "SIG-2025-ORG",
      "type": "statute_amendment",
      "title": "地方制度法部分條文修正公布...",
      "published_date": "2025-12-03",
      "effective_date": "2025-12-05",
      "mapped_articles": ["地方制度法"],
      "source_url": "https://www.moi.gov.tw/"
    }
  ],
  "total_questions": 24,
  "validation_questions": [
    {
      "question_id": "114_原民四等_Q10",
      "paper_id": "114_原民四等",
      "year": 114,
      "exam_group": "原民四等",
      "is_target": false,
      "question_number": 10,
      "match_role": "primary",
      "stem": "...",
      "options": {"A": "...", "B": "...", "C": "...", "D": "..."},
      "answer": "D",
      "citations": {}
    }
  ],
  "history_questions": []
}
```

---

## 2. 解題卡輸入格式：`cards/<topic_id>.json`

由宿主 AI 閱讀對應的 `packs/<topic_id>.json` 後產出，交由 `cli.py validate` 檢查。

### 必填欄位一覽

| 欄位名稱 | 型別 | 規範說明 |
| :--- | :--- | :--- |
| `schema_version` | `int` | 固定為 `1`。 |
| `topic_id` | `str` | 考點代碼，需與檔名 `<topic_id>.json` 及 `pack` 一致。 |
| `topic_label` | `str` | 考點名稱。 |
| `domain` | `str` | 所屬領域名稱。 |
| `tier` | `str` | `"A"`、`"B"` 或 `"C"`。 |
| `rank` | `int` | 預測排名（正整數）。 |
| `score` | `float` | 預測總分。 |
| `card_type` | `str` | 僅允許 `"decision_tree"`、`"matrix_card"`、`"signal_alert"`。 |
| `triage_reason` | `str` | 說明為何選用此 `card_type` 的簡短理由。 |
| `triggers` | `list[str]` | 至少 1 筆。題幹常見觸發關鍵字或問法特徵。 |
| `mermaid_tree` | `str \| null` | 當 `card_type == "decision_tree"` 時**必填非空字串**；必須以 `flowchart ` 或 `graph ` 開頭，含括號或符號的節點文字需以雙引號包住（如 `A["委辦（地制 §2）"]`），**嚴禁使用 `<br>`、`<br/>` 等任何 HTML 標籤**。其他卡型可為 `null` 或選填輔助流程圖。 |
| `quick_matrix` | `object \| null` | 當 `card_type == "matrix_card"` 時**必填**；其他卡型可作為伴隨速殺表或設為 `null`。結構：`{"title": str, "headers": list[str], "rows": list[list[str]]}`，每列長度必須等於 `headers` 長度。 |
| `signal_alerts` | `list[object]` | 當 `card_type == "signal_alert"` **或** `pack.active_signals` 非空時**必填至少 1 筆**。每筆結構：`{"signal_id": str, "title": str, "old_rule_warning": str, "new_rule_conclusion": str}`。 |
| `supplement_rules` | `list[str]` | 選填（可為 `[]`）。補充支線規則、法條細節或口訣。 |
| `trap_radar` | `list[object]` | **至少 2 筆**。從歷屆錯誤選項歸納的誘答陷阱。每筆結構：`{"trap_name": str, "distractor_pattern": str, "counter_rule": str, "evidence_qids": list[str]}`。 |
| `noise_questions` | `list[object]` | 可為 `[]`。記錄標註誤判題：`{"question_id": str, "reason": str}`。 |
| `dry_run` | `list[object]` | **至少 1 筆**（建議涵蓋全部 `validation_questions` 扣除非雜訊題）。每筆結構：`{"question_id": str, "summary": str, "path_taken": str, "predicted_answer": str, "official_answer": str, "passed": bool, "note": str}`。 |

### `validate` 自動檢核規則（Quality Gate）
1. `question_id` 必須存在於對應的 `packs/<topic_id>.json` 中。
2. `official_answer` 必須與 `pack` 內的官方正解 `answer` 完全相同（防止幻覺改寫正解，更正答案題亦須如實保留 `"C或D"`、`"一律給分"` 等原文）。
3. `passed` 必須誠實等於作答比對結果：除單選完全相同外，亦支援考選部更正答案格式——當 `official_answer` 為 `"一律給分"`／`"#"` 時任一 `A`～`D` 皆視為通過；當為 `"C或D"`／`"A、B"` 等複選給分時，只要 `predicted_answer` 落在合法給分選項集合內即為通過。
4. `dry_run` 整體通過率（`passed_count / total_count`）必須 `>= min_accuracy`（預設 `0.85`），且題數不得少於 `min(min_dry_run, 非雜訊驗證題數)`（`--min-dry-run` 預設 `4`）。
5. 若 `pack.active_signals` 非空，則 `card.signal_alerts` 不得為空。
6. `trap_radar` 每筆陷阱必須提供至少 1 筆 `evidence_qids`，且皆須真實存在於 `pack` 中。
7. `noise_questions` 內的 `question_id` 必須真實存在於 `pack` 中，且不可與 `dry_run` 重疊。
8. `decision_tree` 卡型的 `mermaid_tree` 至少須包含 2 條有向分支（`-->` / `-.->` / `==>`），且不得含 HTML 標籤。
