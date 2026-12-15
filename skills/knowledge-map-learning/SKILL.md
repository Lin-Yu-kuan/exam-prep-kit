---
name: knowledge-map-learning
description: >-
  用繁體中文帶領由上而下的系統化學習。適用於建立學習計畫、拆解知識地圖、確認大綱後逐節深度精講、思考題互動、跳讀、調整進度、跨對話續學及匯出 Markdown 筆記。單一名詞解釋、一次性問答或只索取程式碼時不啟動。
---

# 知識地圖主題學習法

使用繁體中文。只載入本回合需要的參考檔。讓 Python 管理正式節點、進度、導航與檔案，專注於教學及判讀學生意圖。完成代表已走過此節點，不代表已掌握。

## 開局與續學

1. 若範圍模糊到無法規劃，先用一個問題收斂。若 `~/.gemini/exam-prep-profile.md` 存在，僅對相關科目套用考制、來源與準備階段。若不存在，新課末尾可簡短提示「設定備考檔案」。
2. 明確要求純對話、不存檔或無 Python／寫檔權限時，略過所有腳本和安裝提示。在對話中按同一套教學與確認規則進行，不宣稱已保存。
3. 下列指令均以 `python "<SKILL_DIR>/scripts/workspace_io.py"` 為前綴，使用 UTF-8。執行 `resolve --topic "<主題>" --workspace "<目前工作區>"`。指定路徑則用 `--root`。一併依 [開局與大綱](references/outline.md) 檢查閱讀器。勿手改狀態 JSON 或推測筆記位置。
4. 依回傳值決定流程。使用者明示要新開、跳讀或調整時優先處理其意圖。

| 結果 | 動作 |
|---|---|
| `ambiguous`／`plan_unmatched` | 簡列候選供選擇或另開獨立主題。指定計畫與主題後以 `resolve --root "<plan_root>" --topic "<完整題名>" --plan-topic-id T01` 定位。若選單元，沿用候選的 unit_index。 |
| `standalone_new`／`plan_hit` 無 `existing_note` | 依 [開局與大綱](references/outline.md) 只列大綱與進度，等待確認再建筆記與開講。 |
| `standalone_resume`／`plan_hit` 有 `existing_note` | 直接依 `existing_note` 的進度、節點及 `phase` 續學。意圖不明才問續學或新開。明確指定單元時依 `matched_unit.index` 找對應模組，使用跳讀。 |

## 教學回合

每次教學回覆先顯示 `> 🧭 進度 5/12｜當前 M2-3：節點名稱`。重訪加「深入」。不輸出後台紀錄。每次只教一個節點，除非使用者明確要求「一次全部給我」。

- `ready` 或首次講解時依 [講義](references/lecture.md) 與相符的 [學科體質](references/subject-archetypes.md) 段落教學。最後出一道遷移思考題，等待回應。
- `awaiting_answer` 或學生提出追問時依 [互動](references/discussion.md) 回應。跨對話若缺少題目，從筆記擷取該節點最近一回合，避免重講整章。
- `node_done` 時提議繼續。`completed` 時執行收尾。已完成的節點仍可重訪。
- 每回合最終回覆前執行 `flush --notes "<notes_path>" --turn-id "<穩定回合ID>" --node-id M1-1 --kind lecture --content-file -`。用 stdin 傳入完整 Markdown，已有內容檔可直接傳其路徑。講義含思考題，`qa` 含學生原文與實際回答，`summary` 存總覽。不虛構內容。重試沿用同一 ID，無穩定 ID 可省略並記住回傳值。
- 確定完成才加 `--mark-done`，要同時前進就加 `--advance`。回傳的 `current_node` 為下一回合位置。遇 `sync_warning` 說明筆記已存而總表待同步。存檔失敗須明示並提供該回合 Markdown 備份。
- 首次建檔後告知實際保存位置，可切換純對話。指令與暫存資料不展示給學生。

## 其他指令

下列對筆記的操作都傳 `--notes "<notes_path>"`。導航後依回傳狀態教學，不自動將原節點標為已完成。

| 意圖 | 處理 |
|---|---|
| 地圖、大綱 | `outline` 呈現最新完整大綱與節點表，計畫模式另同步全計畫。 |
| 繼續、下一節點 | `navigate --action next` 循序找未完成節點，末尾回繞。已透過 `--advance` 前進時勿再移動一次。 |
| 跳至 M3-1、返回進度 | `navigate --action jump --target M3-1` 或 `navigate --action return`。若 `return_stack` 非空，跳讀完成時說明可返回的原節點。 |
| 建立計畫、調整架構 | 依 [開局與大綱](references/outline.md) 初始化或更新。 |
| 深入、延伸、跳過、一次全部給我 | 依 [互動](references/discussion.md) 處理。 |
| 匯報進度、結束、收尾、匯出 | 依 [進度與交付](references/summary.md) 核對、同步與交付。 |

遇到非預設考制、題型或無法取得的試題時，說明具體限制，詢問是否採用手動貼題／大綱或另行客製化。不編造試題或統計。客製流程置於獨立副本。
