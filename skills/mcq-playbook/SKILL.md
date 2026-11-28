---
name: mcq-playbook
category: exam
category_label: 公職 / 考試
summary: 國考選擇題考點自適應解題卡（決策樹／對照矩陣／變動紅燈卡）、誘答陷阱雷達、真題 Dry-Run 回測與離線 HTML 互動手冊
description: >-
  將 exam-forecast 產出的考點預測（forecast_*.json）、已標註題庫（mcq_annotated.json）與變動訊號（change_signals.json），
  轉化為考場實戰用的「考點自適應解題卡（Adaptive Playbook）」。依考點體質自動分流為「A 型：決策樹卡」、「B 型：對照矩陣／數字卡」或「C 型：新法／變動紅燈卡」，
  萃取歷屆錯誤選項誘答陷阱、執行真題 Dry-Run 回測驗證，並編譯為可離線查詢與自測的 Markdown 及單頁互動式 HTML 手冊。
  當使用者要求「建立選擇題解題決策樹」、「整理考點速殺卡／誘答陷阱」、「把預測報告轉成選答規則或實戰手冊」時使用。
  拆題與考點預測請使用 exam-forecast；申論題擬答請改用 essay-solver；觀念從零深度研讀請銜接 knowledge-map-learning。
repository: https://github.com/Lin-Yu-kuan/mySkill
---

# 選擇題考點自適應解題卡（MCQ Playbook）

將 `exam-forecast` 回答的「**會考什麼（What）**」，推進到考場實戰的「**怎麼秒殺選對、怎麼避開陷阱（How）**」。

---

## 核心原則與儲存安全邊界

1. **使用者資料嚴禁寫入插件目錄**：
   - 本技能資料夾（`skills/mcq-playbook/`）僅存放程式碼、規格文件與單元測試。
   - 所有拆包檔案（`packs/`）、解題卡 JSON（`cards/`）與手冊產出（`playbook_handbook.md` / `.html`），一律寫入外部 `--out-dir`（未指定時預設 `<work-dir>/playbook`）。
2. **不強迫所有考點都畫決策樹（先分流、再產卡）**：
   - 每個考點依題目體質分流為三種卡型，確保考場好記、不硬湊流程圖：
     - **A 型 `decision_tree`（決策樹卡）**：適合「行為定性、權限歸屬、救濟途徑、要件篩選」或「多步驟計算 SOP／因果推導（如經濟學供需移動、會計分錄步驟）」類考點。產出 3–5 層精簡 Mermaid 流程圖（可附速查補充表）。
     - **B 型 `matrix_card`（對照矩陣／數字卡）**：適合「期間數字、組織員額、列舉要件、學派比較、公式與彈性係數對照」類考點。產出高對比速查矩陣＋數字／字眼偷換雷達，不硬畫樹狀圖。
     - **C 型 `signal_alert`（新法／變動紅燈卡）**：適合「C 級黑馬」或受 `change_signals.json`（法科新修法／憲判字／大法庭裁定，或非法律科之政策趨勢／公報變動）強烈影響之考點。強制列出舊觀念／舊題失效警示與最新結論對照（手冊會依 `profile.json` 自動切換標題語境）。
3. **先回測、再交付（Truth-Grounded Dry-Run）**：
   - 每張卡必須針對該考點的實戰驗證題（外溢題或最新年份真題）逐題走一遍選答路徑，由 Python `validate` 腳本核對官方標準答案；正確率未達門檻（預設 `>= 85%`）或漏掉 `active_signals` 警訊者，禁止通過編譯。
4. **小批次與平行分批原則**：
   - 宿主 AI 每次只撰寫 **2–5 個考點** 的解題卡；若一次處理超過 6 個考點，優先切分為多個 **3–5 考點的平行子代理批次**同步產卡，最後統一彙整驗證，避免單次對話塞入過多考點導致品質滑坡。

---

## 標準作業流程（5 步驟）

所有腳本統一由單一入口執行，僅使用 Python 標準函式庫（無須第三方套件）：
```powershell
python "<技能目錄>/scripts/cli.py" <command> ...
```

### 1. 抽出考點真題包（`extract-pack`）
讀取 `exam-forecast` 的單一考科工作目錄（例如 `<base-dir>/<科目名稱>_<目標考試>/`，同時支援扁平結構與 `outputs/structured/signals` 子目錄結構），未指定 `--out-dir` 時會自動寫入 `<科目資料夾>/playbook/`：
```powershell
python "<技能目錄>/scripts/cli.py" extract-pack --work-dir "<exam-forecast 考科資料夾>" --tiers "A,B" --top 12
```
- 亦可指定特定考點試行或補做：
  ```powershell
  python "<技能目錄>/scripts/cli.py" extract-pack --work-dir "<exam-forecast 工作目錄>" --out-dir "<work-dir>/playbook" --topics "ORG-02,APA-11,ORG-04"
  ```
- 會自動依 `forecast_*.json` 排序拆出每個考點的 `packs/<topic_id>.json`（切分 `history_questions` 與 `validation_questions`、附上 `active_signals` 與 `suggested_card_type`）與總表 `packs/manifest.json`。

### 2. 小批次體質分流與 AI 產卡（每次 2–3 題包）
依序讀取 `<out-dir>/packs/<topic_id>.json` 全文，嚴格依照 [references/card_schema.md](references/card_schema.md) 規格產出 `<out-dir>/cards/<topic_id>.json`：
1. **確認卡型（Triage）**：評估 `suggested_card_type` 是否合適，決定 `decision_tree`、`matrix_card` 或 `signal_alert`，並寫明 `triage_reason`。
2. **提煉觸發詞與核心規則**：
   - `decision_tree`：繪製 3–5 層 `flowchart TD`（含括號或特殊字元之節點文字務必加雙引號 `id["文字 (補充)"]`，**禁止使用 `<br>` 等 HTML 標籤**）。
   - `matrix_card`：設計高對比 `quick_matrix`（欄位精準、含法條依據或數字口訣）。
   - `signal_alert`（或任何帶有 `active_signals` 的考點）：必須填寫 `signal_alerts`，明確標出「舊題失效警示」與「現行新制結論」。
3. **歸納誘答陷阱雷達（`trap_radar`）**：從歷屆錯誤選項提煉至少 2 條命題老師常見偷換手法，附上實際真題題號（`evidence_qids`）。
4. **標註標註雜訊（`noise_questions`）**：若發現因關鍵字誤判而歸錯考點的題目，誠實列於 `noise_questions`，不要硬塞規則去迎合錯標題。
5. **執行真題 Dry-Run（`dry_run`）**：針對 `validation_questions`（若題數少於 3 題則補充最新 `history_questions`）逐題推導 `path_taken` 與 `predicted_answer`。

### 3. 程式化嚴格品質守門驗證（`validate`）
```powershell
python "<技能目錄>/scripts/cli.py" validate --out-dir "<work-dir>/playbook" --min-accuracy 0.85 --min-dry-run 4
```
- 驗證 JSON Schema、Mermaid 潔淨度與至少 2 條分支邊、`active_signals` 覆蓋完整性、`trap_radar.evidence_qids` 真實存在於題包、`noise_questions` 不可與 `dry_run` 重疊、最低 Dry-Run 覆蓋題數（預設至少 `min(4, 非雜訊驗證題數)`）、`official_answer` 是否與題庫標準答案完全一致，以及 `dry_run` 正確率是否達標（任一項失敗回傳非零退出碼）。
- 若未通過，必須修正至全數過關才可執行 `build`。

### 4. 編譯 Markdown 與離線互動式 HTML 手冊（`build`）
```powershell
python "<技能目錄>/scripts/cli.py" build --out-dir "<work-dir>/playbook" --subject "行政法概要" --target-exam "115年地方特考四等"
```
- 產出：
  - `<out-dir>/playbook_handbook.md`：含總覽索引、Mermaid 流程圖、陷阱雷達表與回測紀錄。
  - `<out-dir>/playbook_handbook.html`：暖紙編輯風單頁互動手冊（支援深色模式切換、A/B/C 級與卡型篩選、各考點「已複習」進度勾選與「只看未複習」、關鍵字即時搜尋、Mermaid 圖表渲染、**自測隱藏答案模式**與列印友善樣式）。

### 5. 學習閉環銜接
- 若考生發現特定考點的「選答規則能看懂，但背後法理／體系仍不熟」，主動建議針對該單一考點切換 `/knowledge-map-learning` 進行深度觀念打底。

---

## 例外出口：超出預設考制與題源範圍

當使用者的考試制度、題型結構或題目來源與本插件預設差異過大（例如非公開試題、特殊實作／口試、國外考制或網站無法取得試題）時：

1. **誠實說明邊界**：用一句話指出哪個環節不適用，不硬套不合身的自動化流程或捏造數據。
2. **將決定權交給使用者**（不預先替使用者設計重構方案）：
   - 詢問使用者要「**直接改用手動貼題／大綱模式繼續**」，還是「**針對這個考試重新調整／客製化專屬流程**」。
3. **隔離提醒**：若使用者選擇重構或客製化，改在使用者本機外部目錄或個人本地 skill 副本中建立，**避免直接覆寫插件原始目錄**（以免日後更新插件時遺失設定）。
