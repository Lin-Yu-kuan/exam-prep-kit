---
name: exam-forecast
category: exam
category_label: 公職 / 考試
summary: 國考選擇題／混合題拆題、跨考外溢量化、修法／實務／時事變動訊號融合、嚴格歷史盲測與 A/B/C 考點預測
description: >-
  協助臺灣國家考試（高普考、地方特考、司特、初等考、專技及國營等）選擇題及申論＋測驗混合卷科目進行「考科體質初始化 → 拆題結構化 → 細顆粒考點標註 → 跨考外溢與新修法／憲判字／時事趨勢訊號融合 → 嚴格歷史盲測（Backtesting）→ 考前 A/B/C 分級猜題報告」。
  當使用者要求「拆解選擇題考古題」、「猜題／預測考點」、「分析跨考外溢趨勢」、「跑歷史盲測驗證命中率」時使用。
  純申論題擬答請改用 essay-solver；系統化念通單一主題請銜接 knowledge-map-learning。
repository: https://github.com/Lin-Yu-kuan/mySkill
---

# 選擇題拆題與考點預測（Exam Forecast）

將歷屆選擇題（及「甲、申論＋乙、測驗」混合卷測驗題）考古題從單純「檔案盤點」推進至**可量化、可盲測驗證、附帶完整證據鏈**的考前預測管線，並自動銜接知識地圖學習與解題決策卡閉環。

---

## 核心邊界與儲存安全原則

1. **使用者資料嚴禁寫入插件目錄（採一科一資料夾隔離）**：
   - 本技能資料夾（`skills/exam-forecast/`）僅存放程式碼、預設權重、體質範本與內建分類範本。
   - 考生的原始 ZIP/PDF、設定檔、中繼 JSON 與輸出報告一律放在外部 `--work-dir`；未指定 `--work-dir` 時，自動依 `--subject` 與 `--target-exam` 建立獨立考科資料夾：`<base-dir>/<科目名稱>_<目標考試>/`（`--base-dir` 未給時依序讀取環境變數 `EXAM_FORECAST_ROOT` 或 `~/.gemini/exam-forecast-runs/`）。
   - 標準考科資料夾結構：
     - `config/`（`profile.json`、`taxonomy.json`、`weights.json`，CLI 會自動優先偵測載入）
     - `raw/`（原始 ZIP 與 `extracted/`）
     - `upstream_analysis/`、`structured/`、`signals/`、`outputs/`、`playbook/`
2. **單一通用引擎＋考科體質設定檔（100% 向後相容）**：
   - 嚴禁為不同考科複製或修改插件 Python 腳本；換考科時透過 `init-subject` 建立 `<work-dir>/config/profile.json` 切換考試篩選、混合卷切分、題數偵測與介面術語（支援 `law_mcq`、`theory_mcq`、`mixed_mcq`、`passage_quant_mcq` 四大體質範本）。
   - 未建立 `profile.json` 的既有舊工作目錄，會自動保留原始四等行政法預設行為，完全向後相容。
3. **雙軌擷取零硬耦合**：
   - `ingest` 會自動偵測本機是否安裝 `analyze-exam-subject`；若已安裝則以唯讀子行程呼叫，**若未安裝則自動降級為內建 `pypdf` 盤點與擷取**，在任何環境皆可開箱執行。
4. **個人備考檔案讀取（非侵入式）**：
   - 啟動時靜默檢查 `~/.gemini/exam-prep-profile.md`；若已存在，自動對齊考生的目標考試類別與科目，不重複提問已知項目。
5. **先盲測、再猜題（防未來資料洩漏）**：
   - 外部修法、憲法法庭判決、大法庭裁定或政策時事訊號必須附 `published_date` 與官方來源 URL；跑歷史盲測時強制帶入 `--as-of YYYY-MM-DD` 截止日過濾，杜絕事後諸葛。

---

## 標準作業流程（8 步驟）

所有腳本統一由單一入口執行，無須設定 `PYTHONPATH`：
```powershell
python "<技能目錄>/scripts/cli.py" <command> ...
```

### 0. 新考科初始化（`init-subject`，初次建立非預設考科時執行）
依考科性質挑選對應體質（`law_mcq` 全選擇法科、`theory_mcq` 學理文科、`mixed_mcq` 三等申論＋測驗混合卷、`passage_quant_mcq` 題組／計算科），一鍵生成 `config/profile.json` 與 `config/weights.json`：
```powershell
python "<技能目錄>/scripts/cli.py" init-subject --subject "行政學" --target-exam "高考三級" --archetype mixed_mcq
```
- 初始化後，可依實際外溢考試組合微調 `<work-dir>/config/profile.json` 內的 `ingestion.spillover_groups` 與 `exclude_keywords`。

### 1. 取得原始試題 ZIP / PDF（詳見標準 SOP）
- 請使用者提供本機考古題 ZIP／PDF 資料夾（勿直接修改原始檔；`ingest` 會複製或解壓至 `--work-dir`）。
- 若使用者尚未下載，或需確認目標考科的同年度外溢考試清單與下載參數，**務必先讀取 [download_and_spillover_sop.md](references/download_and_spillover_sop.md)**，依其中規範於 [`exam-crawler`](https://exam-crawler-fpzztbmsmk5szzqla3w5p4.streamlit.app/) 分兩批下載（`batch_a_<目標>_<起迄年>.zip` ＋ `batch_b_spillover_<最新年>.zip`）、選擇「模式 C（平鋪）」＋「試題與測驗／更正答案」，落地至 `<work-dir>/raw/` 後完成 `zipfile.testzip()` 檢查並對齊 `config/profile.json` 的 `spillover_groups`：
  - **地方特考**：考選部官方名稱為「特種考試地方政府公務人員考試」，搜尋關鍵字請用 `地方` 而非「地方特考」。
  - **同年度外溢池**：依考科與等別設定於 `profile.json`（例如四等行政法可用身障四等、普考、司特四等法警／執行員［排除書記官申論］、原民四等；四等行政學可納身障四等、普考、原民四等、退除役四等、外交四等；高考三級可納地特三等、身障／原民／退除役三等）。

### 2. 盤點與文字擷取（`ingest`）
```powershell
python "<技能目錄>/scripts/cli.py" ingest --raw-dir "<ZIP或PDF資料夾>" --work-dir "<工作目錄>"
```
- 自動完成 ZIP 解壓、SHA-256 去重、依 `profile.json`（或 `--target-keyword`）篩選目標卷與外溢池，並輸出 `inventory.json`、`selection.json` 與 `extraction.json`。

### 3. 選擇題結構化拆題與答案配對（`parse-mcq`）
```powershell
python "<技能目錄>/scripts/cli.py" parse-mcq --work-dir "<工作目錄>"
```
- 自動正規化考選部 PDF 常見 PUA 選項字元（`\ue18c`～`\ue18f` → `(A)`～`(D)`），若遇「甲、申論題部分／乙、測驗題部分」混合卷會自動切取測驗題區段，並依官方答案表自動推斷每卷題數（25／40／50／80 題混放皆可）。
- 支援題組共用題幹（`請依下文回答第 X 至 Y 題`）自動繼承至 `passage_context`、從 `taxonomy.json` 動態注入該科特別法法條正規表達式，並對含「如下圖／如附表」或空白選項的題目寫入 `warnings`。
- 檢查輸出的 `validation_issue_count`；若有缺題、缺答案或圖表缺字告警，明確向使用者揭露異常檔名與題號，不靜默略過。

### 4. 細顆粒考點標註＋AI 覆核補齊（`annotate`）
- **行政法概要（全選擇題）**：預設套用內建 `templates/taxonomy_admin_law.json`（47 項法條級細顆粒考點）。
- **其他考科**（如法學緒論、憲法、行政學、政治學、經濟學等）：先依 [schema.md](references/schema.md) 規格由宿主 AI 為該科建立 35–60 項細顆粒分類表存於 `<工作目錄>/config/taxonomy.json`（學理與商管考科建議填寫 `core_keywords` 與 `negative_keywords` 提升規則命中率）。
- 執行規則標註後，檢查產出的 `<工作目錄>/structured/low_conf_batch.json`，由宿主 AI 審閱低信心／未命中題目並寫入 `<工作目錄>/structured/ai_overrides.json`，再重跑一次 `annotate` 使未歸類率降至 **3% 以下（理想為 0%）**：
```powershell
python "<技能目錄>/scripts/cli.py" annotate --work-dir "<工作目錄>"
```

### 5. 查證並建立外部變動訊號庫（`change_signals.json`）
- 依考科體質查證考前 18–24 個月內的重要變動（法科：新修法、憲判字、大法庭裁定；學理／商管科：重大政策白皮書、組織改造、公報準則修訂與新興議題）。
- 依 [schema.md](references/schema.md) 寫入 `<工作目錄>/signals/change_signals.json`（每筆強制填寫精確 `published_date`、映射 `topic_ids` 與官方 `source_url`，查不到不得編造）。

### 6. 嚴格歷史盲測驗證（`backtest`）
```powershell
python "<技能目錄>/scripts/cli.py" backtest --work-dir "<工作目錄>" --train-years "108,109,110,111,112,113" --test-year 114 --spillover-years "114" --as-of "2025-11-30"
```
- 產出 `backtest_<test_year>_report.md`，對比**多因子模型**與**純歷年高頻 Baseline** 的 `Recall@10 / 15 / 20 / 25` 與 `Lift`，並誠實列出靠外溢／變動訊號救回的題目及漏網題。
- `law_mcq` 預設套用 `weights_default.json`（`freq=0.65, cycle=0.0, spillover=0.25, change=0.10`）；非法律科體質（`theory_mcq`／`mixed_mcq`／`passage_quant_mcq`）預設套用 `weights_theory.json`（`freq=0.60, cycle=0.15, spillover=0.20, change=0.05`）。若某考科盲測顯示模型落後 Baseline，應先調整 `<work-dir>/config/weights.json` 並揭露消融結果。

### 7. 產出正式猜題報告（`forecast`）與互動式 HTML 儀表板
```powershell
python "<技能目錄>/scripts/cli.py" forecast --work-dir "<工作目錄>" --train-years "108,109,110,111,112,113,114" --spillover-years "114" --target-year 115 --as-of "YYYY-MM-DD"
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

---

## 例外出口：超出預設考制與題源範圍

當使用者的考試制度、題型結構或題目來源與本插件預設差異過大（例如非公開試題、特殊實作／口試、國外考制或網站無法取得試題）時：

1. **誠實說明邊界**：用一句話指出哪個環節不適用，不硬套不合身的自動化流程或捏造數據。
2. **將決定權交給使用者**（不預先替使用者設計重構方案）：
   - 詢問使用者要「**直接改用手動貼題／大綱模式繼續**」，還是「**針對這個考試重新調整／客製化專屬流程**」。
3. **隔離提醒**：若使用者選擇重構或客製化，改在使用者本機外部目錄或個人本地 skill 副本中建立，**避免直接覆寫插件原始目錄**（以免日後更新插件時遺失設定）。
