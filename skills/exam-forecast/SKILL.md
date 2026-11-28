---
name: exam-forecast
category: exam
category_label: 公職 / 考試
summary: 國考全選擇題拆題、跨考外溢量化、修法／實務變動訊號融合、嚴格歷史盲測與 A/B/C 考點預測
description: >-
  協助臺灣國家考試（高普考、地方特考、司特、初等考等）全選擇題科目進行「拆題結構化 → 細顆粒考點標註 → 跨考外溢與新修法／憲判字訊號融合 → 嚴格歷史盲測（Backtesting）→ 考前 A/B/C 分級猜題報告」。
  當使用者要求「拆解選擇題考古題」、「猜題／預測考點」、「分析跨考外溢趨勢」、「跑歷史盲測驗證命中率」時使用。
  純申論題擬答請改用 essay-solver；系統化念通單一主題請銜接 knowledge-map-learning。
repository: https://github.com/Lin-Yu-kuan/mySkill
---

# 選擇題拆題與考點預測（Exam Forecast）

將歷屆選擇題考古題從單純「檔案盤點」推進至**可量化、可盲測驗證、附帶完整證據鏈**的考前預測管線，並自動銜接知識地圖學習閉環。

---

## 核心邊界與儲存安全原則

1. **使用者資料嚴禁寫入插件目錄（採一科一資料夾隔離）**：
   - 本技能資料夾（`skills/exam-forecast/`）僅存放程式碼、預設權重與內建分類範本。
   - 考生的原始 ZIP/PDF、中繼 JSON 與輸出報告一律放在外部 `--work-dir`；未指定 `--work-dir` 時，自動依 `--subject` 與 `--target-exam` 建立獨立考科資料夾：`<base-dir>/<科目名稱>_<目標考試>/`（`--base-dir` 未給時依序讀取環境變數 `EXAM_FORECAST_ROOT` 或 `~/.gemini/exam-forecast-runs/`，例如可將 `EXAM_FORECAST_ROOT` 設為 `D:\develop\AI\exam-forecast-mvp\subjects`）。
   - 標準考科資料夾結構：
     - `config/`（選用：`taxonomy.json`、`weights.json`，CLI 會自動優先偵測載入）
     - `raw/`（原始 ZIP 與 `extracted/`）
     - `upstream_analysis/`、`structured/`、`signals/`、`outputs/`、`playbook/`
2. **雙軌擷取零硬耦合**：
   - `ingest` 會自動偵測本機是否安裝 `analyze-exam-subject`；若已安裝則以唯讀子行程呼叫，**若未安裝則自動降級為內建 `pypdf` 盤點與擷取**，在任何環境皆可開箱執行。
3. **個人備考檔案讀取（非侵入式）**：
   - 啟動時靜默檢查 `~/.gemini/exam-prep-profile.md`；若已存在，自動對齊考生的目標考試類別與科目，不重複提問已知項目。
4. **先盲測、再猜題（防未來資料洩漏）**：
   - 外部修法、憲法法庭判決與最高行政法院大法庭裁定必須附 `published_date` 與官方來源 URL；跑歷史盲測時強制帶入 `--as-of YYYY-MM-DD` 截止日過濾，杜絕事後諸葛。

---

## 標準作業流程（7 步驟）

所有腳本統一由單一入口執行，無須設定 `PYTHONPATH`：
```powershell
python "<技能目錄>/scripts/cli.py" <command> ...
```

### 1. 取得原始試題 ZIP / PDF
- 請使用者提供本機考古題 ZIP／PDF 資料夾（勿直接修改原始檔；`ingest` 會複製或解壓至 `--work-dir`）。
- 若使用者尚未下載（例如使用 `exam-crawler`），提醒以下兩個實戰關鍵：
  - **地方特考**：考選部官方名稱為「特種考試地方政府公務人員考試」，搜尋關鍵字請用 `地方` 而非「地方特考」。
  - **同年度外溢池（以四等行政法為例）**：12 月地特前同年度考過的同級全選擇題——**身障四等（4月）、普考（7月）、司特四等法警／執行員（8月，⚠️ 排除書記官申論）、原民四等（9月）**——構成最強的同年度熱點外溢訊號。

### 2. 盤點與文字擷取（`ingest`）
```powershell
python "<技能目錄>/scripts/cli.py" ingest --raw-dir "<ZIP或PDF資料夾>" --work-dir "<工作目錄>" --target-keyword "地方"
```
- 自動完成 ZIP 解壓、SHA-256 去重、排除申論／三等／書記官等非選擇題試卷，並輸出 `inventory.json`、`selection.json` 與 `extraction.json`。

### 3. 選擇題結構化拆題與答案配對（`parse-mcq`）
```powershell
python "<技能目錄>/scripts/cli.py" parse-mcq --work-dir "<工作目錄>"
```
- 自動正規化考選部 PDF 常見 PUA 選項字元（`\ue18c`～`\ue18f` → `(A)`～`(D)`），切分題幹與四選項，以 `layout` 模式解析官方答案表與 `__m1_`／備註更正答案，並以正則抽取顯式法條、釋字、憲判字與大法庭字號。
- 檢查輸出的 `validation_issue_count`；若有試卷非 50 題或缺答案，明確向使用者揭露異常檔名與題號，不靜默略過。

### 4. 細顆粒考點標註＋AI 覆核補齊（`annotate`）
- **行政法概要（全選擇題）**：預設套用內建 `templates/taxonomy_admin_law.json`（47 項法條級細顆粒考點）。
- **其他全選擇題考科**（如法學大意、政治學概要、民法概要等）：先依 [schema.md](references/schema.md) 規格由宿主 AI 為該科建立 35–60 項細顆粒分類表存於 `<工作目錄>/taxonomy.json`，再以 `--taxonomy` 傳入。
- 執行規則標註後，檢查產出的 `<工作目錄>/low_conf_batch.json`，由宿主 AI 審閱低信心／未命中題目並寫入 `<工作目錄>/ai_overrides.json`，再重跑一次 `annotate` 使未歸類率降至 **3% 以下（理想為 0%）**：
```powershell
python "<技能目錄>/scripts/cli.py" annotate --work-dir "<工作目錄>"
```

### 5. 查證並建立外部變動訊號庫（`change_signals.json`）
- 使用搜尋或官方資料庫查證考前 18–24 個月內的重要修法（如全國法規資料庫）、憲法法庭判決（`憲判字`）與最高法院／最高行政法院大法庭裁定。
- 依 [schema.md](references/schema.md) 寫入 `<工作目錄>/change_signals.json`（每筆強制填寫精確 `published_date`、映射 `topic_ids` 與官方 `source_url`，查不到不得編造）。

### 6. 嚴格歷史盲測驗證（`backtest`）
```powershell
python "<技能目錄>/scripts/cli.py" backtest --work-dir "<工作目錄>" --train-years "108,109,110,111,112,113" --test-year 114 --spillover-years "114" --as-of "2025-11-30" --subject "行政法概要" --target-exam "地方特考四等"
```
- 產出 `backtest_<test_year>_report.md`，對比**多因子模型**與**純歷年高頻 Baseline** 的 `Recall@10 / 15 / 20 / 25` 與 `Lift`，並誠實列出靠外溢／變動訊號救回的題目及漏網題。
- 預設權重（`templates/weights_default.json`：`freq=0.65, cycle=0.0, spillover=0.25, change=0.10`）係針對四等全選擇題核心盤高度穩定之特性校準；若某考科盲測顯示模型顯著落後 Baseline，應先調整權重或訊號品質並揭露消融結果。

### 7. 產出正式猜題報告（`forecast`）與互動式 HTML 儀表板
```powershell
python "<技能目錄>/scripts/cli.py" forecast --work-dir "<工作目錄>" --train-years "108,109,110,111,112,113,114" --spillover-years "114" --target-year 115 --as-of "YYYY-MM-DD" --subject "行政法概要" --target-exam "地方特考四等"
```
- 預設同時產出 `outputs/forecast_<target_year>_report.md` 與確定性編譯的 `outputs/forecast_<target_year>_report.html`（含深／淺色模式、70/20/10 策略條、`localStorage` 複習勾選進度、總分排行榜與 A/B/C 分頁篩選）：
  - **A 級（必守核心盤，建議 70% 時間）**
  - **B 級（高潛力年度熱點，建議 20% 時間）**
  - **C 級（新修法／新判決黑馬防突襲，建議 10% 時間）**
  - **實測成本與可行性帳本**
- 由宿主 AI 針對報告中的 B／C 級強訊號考點，依 [schema.md](references/schema.md) 規格產出 **5 題擬真單選練習題＋解析**（明確標示為練習題而非歷屆真題）寫入 `outputs/practice_quiz_<target_year>.json`，再執行 `render-html` 將互動測驗頁籤嵌入最終 HTML 儀表板：
```powershell
python "<技能目錄>/scripts/cli.py" render-html --work-dir "<工作目錄>" --subject "行政法概要" --target-exam "地方特考四等" --target-year 115
```
- **無縫銜接**：報告交付後，主動詢問考生想先攻克哪幾個 A／B 級弱點考點：
  - 若想將 A／B／C 級考點轉化為**考場秒殺決策樹、速查對照矩陣、誘答陷阱雷達與離線互動手冊**，直接銜接 `/mcq-playbook`；
  - 若想從頭系統化念通單一觀念與法理脈絡，則銜接 `/knowledge-map-learning` 展開深度知識地圖學習！
