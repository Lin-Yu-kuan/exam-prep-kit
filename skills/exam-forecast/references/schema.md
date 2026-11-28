# 資料格式契約（Schema Specification）

所有檔案使用 UTF-8 編碼的 JSON。

## 0. 考科體質設定檔（`config/profile.json`）

透過 `cli.py init-subject` 自動生成，或手動建立於 `<工作目錄>/config/profile.json`（未填欄位自動繼承對應 `archetype` 範本）：

```json
{
  "schema_version": 1,
  "archetype": "mixed_mcq",
  "subject": "行政學",
  "target_exam": "高考三級",
  "ingestion": {
    "target_keywords": ["高等考試三級", "高考三級", "高考"],
    "target_match_mode": "any",
    "target_group_label": "高考三級",
    "sub_target_overrides": [],
    "spillover_groups": [
      {"keywords": ["地方", "三等"], "match_mode": "all", "exam_group": "地特三等"},
      {"keywords": ["普通考試", "普考"], "match_mode": "any", "exam_group": "普考"}
    ],
    "exclude_keywords": []
  },
  "parsing": {
    "expected_questions": "auto",
    "mixed_paper_mode": "auto",
    "enable_passage_inheritance": true,
    "flag_visual_or_formula_gaps": true,
    "extra_statute_names": []
  },
  "terminology": {
    "signal_label": "近期變動與時事趨勢",
    "signal_card_label": "C 型｜變動／時事紅燈卡",
    "signal_card_short": "變動紅燈"
  }
}
```

- `archetype` 支援：`law_mcq`（全選擇法科）、`theory_mcq`（學理文科）、`mixed_mcq`（申論＋測驗混合卷）、`passage_quant_mcq`（題組／計算科）。
- `expected_questions: "auto"` 會依各試卷官方答案表最大題號獨立判斷（支援 25 / 40 / 50 / 80 題混合並存）。

## 1. 細顆粒考點分類表（`config/taxonomy.json`）

```json
{
  "schema_version": 1,
  "subject": "行政法概要（全選擇題）",
  "target_exam": "地方特考四等・一般民政",
  "topics": [
    {
      "topic_id": "APA-02",
      "domain": "行政程序與行為",
      "label": "行政處分之要件與類型",
      "statutes": ["行政程序法第92條", "行政程序法第96條"],
      "core_keywords": ["多階段行政處分", "對物一般處分"],
      "keywords": ["行政處分", "一般處分", "觀念通知"],
      "negative_keywords": ["私經濟行政"],
      "preferred_card_type": "decision_tree"
    }
  ]
}
```

- 建議顆粒度控制在 **35～60 個細顆粒考點**（法條群／核心理論級別）；太粗（例如「行政處分」）會年年命中失去區辨力，太細（每條法條獨立成類）會導致樣本過稀。
- `statutes` 支援帶條號精確比對（如 `行政程序法第92條`，`+4.0`）或純法規名稱比對（如 `公務員懲戒法`，`+2.5`），且 `parse-mcq` 會自動把此欄位內的所有法規名稱動態注入擷取正規表達式。
- `core_keywords`（選填，推薦用於無條文之學理／商管考科）：命中題幹或題組文得 `+3.5`（直接達 `high` 信心門檻），命中選項得 `+2.0`。
- `negative_keywords`（選填）：命中扣 `-2.0` 分，避免近似概念誤歸類。
- `preferred_card_type`（選填）：`decision_tree`、`matrix_card` 或 `signal_alert`，供下游 `mcq-playbook` 優先採用。

## 2. 外部變動訊號庫（`change_signals.json`）

```json
{
  "schema_version": 1,
  "signals": [
    {
      "signal_id": "SIG-2025-ORG",
      "type": "statute_amendment | constitutional_judgment | grand_chamber",
      "title": "地方制度法部分條文修正公布",
      "published_date": "2025-12-03",
      "effective_date": "2025-12-05",
      "mapped_topic_ids": ["ORG-04", "CSL-01"],
      "mapped_articles": ["地方制度法"],
      "weight_hint": 1.2,
      "source_url": "https://www.moi.gov.tw/"
    }
  ]
}
```

- `published_date` 必須為 `YYYY-MM-DD` 格式；執行 `backtest` 或 `forecast` 時，`--as-of` 會嚴格過濾掉 `published_date > as_of` 的訊號，確保不發生未來資料洩漏。

## 3. AI 人工覆核補齊檔（`ai_overrides.json`）

```json
{
  "schema_version": 1,
  "overrides": [
    {
      "question_id": "114_地特四等_Q38",
      "primary_topic": "FOI-01",
      "secondary_topics": [],
      "reason": "政府資訊公開法與隱私資訊分離遮蔽"
    }
  ]
}
```

- 由 `annotate` 產出的 `low_conf_batch.json` 僅包含低信心與未命中題目，宿主 AI 審閱後將結果寫入 `ai_overrides.json` 再重跑 `annotate` 即可無損合併。

## 4. 考前擬真單選練習題（`practice_quiz_<year>.json`）

```json
{
  "schema_version": 1,
  "questions": [
    {
      "id": 1,
      "tags": ["ORG-04", "CSL-01"],
      "source": "114 年 12 月地方制度法修正",
      "question": "依現行《地方制度法》規定，關於民選地方行政首長依法停職期間之薪給，下列何者正確？",
      "options": [
        {"key": "A", "text": "選項A"},
        {"key": "B", "text": "選項B"},
        {"key": "C", "text": "選項C"},
        {"key": "D", "text": "選項D"}
      ],
      "answer": "B",
      "explanation": "詳細解析說明。"
    }
  ]
}
```

- 存於 `<工作目錄>/outputs/practice_quiz_<target_year>.json`，由 `cli.py forecast` 或 `cli.py render-html` 自動讀入並嵌入互動式 HTML 儀表板之「考前擬真單選實戰」頁籤。
