# 資料格式契約（Schema Specification）

所有檔案使用 UTF-8 編碼的 JSON。

## 1. 細顆粒考點分類表（`taxonomy.json`）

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
      "keywords": ["行政處分", "一般處分", "多階段行政處分", "觀念通知"]
    }
  ]
}
```

- 建議顆粒度控制在 **35～60 個細顆粒考點**（法條群／核心理論級別）；太粗（例如「行政處分」）會年年命中失去區辨力，太細（每條法條獨立成類）會導致樣本過稀。
- `statutes` 支援帶條號精確比對（如 `行政程序法第92條`，高權重）或純法規名稱比對（如 `公務員懲戒法`）。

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
