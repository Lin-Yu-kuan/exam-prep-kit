# 國考備考實戰套件（exam-prep-kit）

專為 **Antigravity** 打造的考生端備考插件，將「個人化備考設定」、「選擇題拆題與考點預測」、「選擇題考點自適應解題卡」、「系統化輸入（知識地圖主題學習法）」、「考場標準輸出（申論題實戰解題）」與「國文作文雙軌實戰教練與動態趨勢儀表板」整合成單一開關。平時工作或寫程式時可以一鍵關閉，專心備考時一鍵開啟。

---

## 包含技能與分工

| 技能名稱 | 定位 | 核心功能 |
| :--- | :--- | :--- |
| **`exam-onboarding`** | **前置端：個人化設定** | 透過快速訪談記錄你的考試類別、考科清單與備考階段，自動整理各科建議權威資料來源與申論答題方向，並將個人檔案獨立保存於插件外。 |
| **`exam-forecast`** | **情報端：選擇題拆題與考點預測** | 將國考全選擇題歷屆試卷拆解為題幹／四選項／答案結構，結合「同年度跨考外溢池」與「最新修法／憲判字／大法庭裁定」，先跑防洩漏歷史盲測再產出 A／B／C 分級猜題報告。 |
| **`mcq-playbook`** | **實戰端：選擇題解題決策卡** | 讀取 `exam-forecast` 產出，依考點體質分流為「決策樹／對照矩陣／新法紅燈卡」，歸納歷屆錯誤選項誘答陷阱、執行真題 Dry-Run 回測驗證，並編譯為可自測的離線 HTML 手冊。 |
| **`knowledge-map-learning`** | **輸入端：觀念建構** | 以由上而下（Top-Down）視角建立知識脈絡骨架、四層認識論深度講義、逐回合即時筆記落盤（防止長對話失憶），並可一鍵編譯成離線 HTML 互動手冊。 |
| **`essay-solver`** | **輸出端：申論實戰** | 協助臺灣國家考試、國營事業與專技申論題解題，提供考科判讀、標準四板塊輸出（國考擬答、解題架構與關鍵理由、引述與參考出處、常見失分提醒）與既有答案修訂。 |
| **`chinese-essay-coach`** | **共同科目：國文作文雙軌教練** | 專攻 112 新制短文＋長文雙軌組裝、Part C 雙題防撞檢核、18 則一魚多吃素材與 6 則個人插槽模板、練習稿批改，並內建收錄 107–115 年 319 題的離線互動式《[國考國文作文完全攻略手冊](skills/chinese-essay-coach/README.md)》。 |

---

## 安裝方式（Antigravity）

### 方式一：一鍵自動安裝／更新（推薦，免裝 Git）

腳本會自動下載最新版套件、安裝至 Antigravity 全域插件目錄，並協助檢查選擇題 PDF 解析所需的 `pypdf` 環境。日後想更新只要再貼一次同一行指令即可，個人設定不會被洗掉。

* **Windows（PowerShell）**：按下鍵盤 `Win` 鍵搜尋並打開 **PowerShell**，貼上以下指令按 `Enter`：
  ```powershell
  irm https://raw.githubusercontent.com/Lin-Yu-kuan/exam-prep-kit/main/install.ps1 | iex
  ```
* **macOS / Linux（終端機 Terminal）**：打開終端機貼上以下指令按 `Enter`：
  ```bash
  curl -fsSL https://raw.githubusercontent.com/Lin-Yu-kuan/exam-prep-kit/main/install.sh | bash
  ```

### 方式二：手動下載安裝

1. 點擊 GitHub 頁面右上角 **Code → Download ZIP**（或取得整個 `exam-prep-kit` 資料夾）並解壓縮。
2. 將資料夾放到本機 Antigravity 的全域插件目錄（並確認資料夾名稱為 `exam-prep-kit`）：
   * **Windows**：`C:\Users\<你的使用者名稱>\.gemini\config\plugins\exam-prep-kit\`
   * **macOS / Linux**：`~/.gemini/config/plugins/exam-prep-kit/`

> **免重啟即刻啟用**：放入或一鍵安裝完成後，Antigravity 會自動偵測載入。你也可以隨時到 **Customizations** 頁面一鍵開啟或關閉本插件。  
> **個人設定保存位置**：使用 `exam-onboarding` 建立的個人備考檔案會存在插件外部的 `~/.gemini/exam-prep-profile.md`。日後覆蓋更新本插件時，你的考科清單與個人偏好不會被洗掉。

---

## 推薦備考工作流（抓題 → 設定 → 猜題定位 → 輸入 → 輸出閉環）

0. **（選用）一鍵打包歷屆考古題 ZIP**
   * 若懶得在考選部官網逐年手動點選下載，可先使用免費網頁工具「[國考考古題一鍵打包下載器](https://exam-crawler-fpzztbmsmk5szzqla3w5p4.streamlit.app/)」快速打包目標考科與同年同級跨考試卷。
1. **先完成個人化初始化（`/exam-onboarding`，首次使用或換階段時）**
   * 輸入「幫我設定我的個人備考檔案」，告訴 AI 你的考試類別與準備科目，系統會建立 `exam-profile` 並產出各科權威資料來源與答題方向清單。
2. **用考古題定位高價值戰區（`/exam-forecast`，針對選擇題考科）**
   * 提供歷屆試題 ZIP／PDF 資料夾（可搭配同年同級跨考試卷），系統會結構化拆題、進行嚴格時間盲測驗證命中率，產出 **A 級核心盤／B 級外溢熱點／C 級新法黑馬** 複習清單。
3. **把預測考點轉成實戰選答決策卡（`/mcq-playbook`，針對選擇題考科）**
   * 讀取 `exam-forecast` 產出後，依考點體質分流製作決策樹、速查矩陣或新法紅燈卡，並完成真題 Dry-Run 回測與離線 HTML 自測手冊。
4. **接著把弱點章節念通（`/knowledge-map-learning`）**
   * 直接把 `exam-forecast` 抓出的高機率考點交給知識地圖（例如：「請用知識地圖帶我系統化學習行政法中的行政處分概念」）。
   * 跟著大綱逐節點推進、用課後思考題檢核理解；最後輸入 `匯出`，產出可搜尋、可列印 PDF 的 HTML 互動手冊。
5. **最後練習考場輸出（`/essay-solver`）**
   * 貼上歷屆申論題，AI 會自動對齊你的考科背景產出標準擬答與失分提醒；自己寫完練習題後，也可以直接貼上草稿請 AI 逐段批改與修訂。
6. **共同科目國文作文快速穩拿高分（`/chinese-essay-coach`）**
   * 面對 112 新制廢公文後的「短文＋長文」雙題組，可直接請 AI 依雙軌架構拆題組裝或批改練習稿；也能直接打開離線互動式 [`guokao_essay_handbook.html`](skills/chinese-essay-coach/assets/guokao_essay_handbook.html) 速查時間配比、近 7 年命題趨勢與一魚多吃素材庫，考前 10 分鐘一頁定心。

---

## 常用指令速查表

### 選擇題預測（`exam-forecast`）
| CLI 命令 | 作用 |
| :--- | :--- |
| `init-subject --subject <科名> --target-exam <考試> --archetype <體質>` | 初始化跨科工作區（支援 `law_mcq`、`theory_mcq`、`mixed_mcq`、`passage_quant_mcq`） |
| `ingest --raw-dir <路徑> --work-dir <目錄>` | 解壓 ZIP／盤點 PDF／文字擷取（依 `profile.json` 歸類目標卷與外溢池，支援混卷與降級內建 `pypdf`） |
| `parse-mcq --work-dir <目錄>` | 切分選擇題（自動剝離甲部申論、動態偵測 25/40/50 題與題組繼承）、配對答案與動態法條抽取 |
| `annotate --work-dir <目錄>` | 依細顆粒分類表（法條＋核心概念詞）標註考點並輸出 `low_conf_batch.json` 供 AI 覆核補齊 |
| `backtest --work-dir <目錄> ...` | 指定 `--as-of` 截止日跑嚴格歷史盲測，對照純高頻 Baseline |
| `forecast --work-dir <目錄> ...` | 產出 A／B／C 分級考點預測報告（`.md` 與互動式 `.html` 儀表板）與成本帳本 |
| `render-html --work-dir <目錄> ...` | 依 `forecast_*.json` 與 `practice_quiz_*.json` 重新編譯互動式 HTML 儀表板 |

### 選擇題解題卡（`mcq-playbook`）
| CLI 命令 | 作用 |
| :--- | :--- |
| `extract-pack --work-dir <目錄> --out-dir <輸出目錄>` | 依預測報告切出各考點真題包（含歷史題／驗證題與變動訊號） |
| `validate --out-dir <輸出目錄>` | 嚴格品質守門：檢核 Schema、Mermaid 分支、證據題號真實性與 Dry-Run 覆蓋率 |
| `build --out-dir <輸出目錄>` | 編譯 `playbook_handbook.md` 與支援自測／深色模式／複習進度的 `playbook_handbook.html` |

### 知識地圖（`knowledge-map-learning`）
| 指令 | 作用 |
| :--- | :--- |
| `地圖` ／ `大綱` | 重新顯示完整知識脈絡大綱與目前各節點進度 |
| `繼續` ／ `下一節點` | 推進至下一個尚未完成的學習節點 |
| `跳至 M1-2` | 跳轉至指定節點（系統會自動記住原本進度） |
| `返回進度` | 跳讀結束後回到原本的學習錨點 |
| `深入` ／ `延伸` | 針對當前節點深挖實戰邊界或理論細節 |
| `調整架構` | 增刪模組或節點，並保留已學習進度 |
| `一次全部給我` | 切換精簡總覽模式，一次輸出各節點重點與思考題 |
| `結束` ／ `匯出` | 強制補存最新進度並編譯離線 HTML 互動手冊 |

### 申論解題（`essay-solver`）
| 用法 | 作用 |
| :--- | :--- |
| 直接貼題目 | 預設輸出完整四板塊（擬答、架構與理由、出處、失分提醒） |
| 加上 `只給擬答` / `考場版` | 只輸出精鍊考場手寫格式擬答（保留必要基準說明） |
| 加上 `只列架構` | 先快速確認解題脈絡與層次，不展開全文 |
| 貼上自己寫的草稿 | 針對既有答案進行修訂，保留正確論點並指出修正理由 |

### 國文作文教練（`chinese-essay-coach`）
| 用法 / CLI 命令 | 作用 |
| :--- | :--- |
| 貼上國文作文題目 | 自動判斷單篇長文或雙題組，對應 7 大母題並組裝雙軌結構＋雙題防撞檢核 |
| 貼上作文練習草稿 | 診斷切題度與慢熱開頭問題，並指定 `material-bank.md` 可替換段落案例 |
| `python skills/chinese-essay-coach/scripts/update_trends.py --build [--window 7]` | 重新編譯《國考國文作文完全攻略手冊》（HTML／MD）與近 7 年趨勢報告 |
| `python skills/chinese-essay-coach/scripts/update_trends.py --ingest <路徑>` | 匯入新年度考題 ZIP／PDF 資料夾並自動更新攻略手冊與題庫 |
| `python skills/chinese-essay-coach/scripts/update_trends.py --diff 115 114` | 比對兩個年度的國文作文母題與體裁佔比增減變化 |

---

## 環境說明

* **HTML 手冊匯出免裝套件**：`knowledge-map-learning` 內建的編譯腳本僅使用 Python 標準函式庫，不需要安裝任何第三方套件。
* **無 Python 環境也能用（知識地圖）**：若電腦未安裝 Python 或執行權限受限，知識地圖技能會自動降級由 AI 直接產出相同的互動式 HTML 手冊，不會報錯中斷。
* **選擇題 PDF 解析（`exam-forecast`）**：使用內建 PDF 解析需要 `pypdf>=6,<7`（`pip install pypdf`）；若本機同時裝有 `analyze-exam-subject` 技能，`exam-forecast` 會優先以唯讀子行程呼叫，未安裝時亦會自動降級使用 `pypdf` 獨立運作。
* **國文作文攻略手冊（`chinese-essay-coach`）**：[`guokao_essay_handbook.html`](skills/chinese-essay-coach/assets/guokao_essay_handbook.html) 為純單頁靜態 HTML，免安裝任何環境即可離線瀏覽與匯出 PDF／Notion；僅在使用 `--ingest` 匯入新年度 PDF 試題時需要 `pypdf`。
* **考生資料外部隔離**：`exam-forecast` 產生的題庫檔案、快取與報告預設保存於 `~/.gemini/exam-forecast-runs/`（或自訂 `--work-dir`），與 `exam-prep-profile.md` 皆獨立於插件目錄之外。
