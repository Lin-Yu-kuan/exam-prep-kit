# 專案級學習計畫總進度表格式規範 (`progress/總進度表.md`)

本檔案為「學習計畫（Learning Plan）」的**單一全域進度索引**，位於學習計畫根目錄的 `progress/總進度表.md`。
由人類可讀的 Markdown 進度總表，以及供 AI 跨對話精準解析與原子更新的 `learning-plan-state` JSON 區塊組成。

---

## 標準範本

````markdown
# <學習計畫名稱> — 總進度表

> 最後更新：`<YYYY-MM-DD HH:MM>`

## 主題進度總覽

| 編號 | 主題名稱 | 資料夾 | 狀態 | 進度 | 目前節點 | 筆記／手冊 |
|---|---|---|---|---|---|---|
| T01 | 主題一名稱 | `01_主題資料夾/` | 未開始 | 0/5 | - | 尚未建立 |
| T02 | 主題二名稱 | `02_主題資料夾/` | 進行中 | 2/6 | M1-3 | [筆記](../02_主題資料夾/主題二名稱.md) |
| T03 | 主題三名稱 | `03_主題資料夾/` | 已完成 | 5/5 | M1-5 | [筆記](../03_主題資料夾/主題三名稱.md) / [手冊](../03_主題資料夾/主題三名稱-Interactive-Notes.html) |

```learning-plan-state
{
  "schema_version": "1.0",
  "plan_title": "<學習計畫名稱>",
  "quick_ref_folder": "99_實戰速查與腳本",
  "updated_at": "<ISO-8601>",
  "topics": [
    {
      "id": "T01",
      "title": "主題一名稱",
      "folder": "01_主題資料夾",
      "notes_file": "",
      "html_file": "",
      "status": "未開始",
      "progress": "0/5",
      "current_node": "",
      "units": [
        "單元 1-1 名稱",
        "單元 1-2 名稱"
      ]
    }
  ]
}
```
````

---

## 欄位說明與更新規則

1. **`status` 僅允許三種狀態**：`未開始`、`進行中`、`已完成`。
2. **`progress` 格式**：`<已完成節點數>/<該主題總節點數>`（與主題 `.md` 內的 `learning-state` 同步）。
3. **`units` 陣列**：記錄該主題底下的單元名稱與關鍵字，供「主題 vs. 單元」自動判別路由比對使用。
4. **原子更新與自動維護**：本檔案由 `scripts/workspace_io.py` 統一維護（`init-plan` / `init-note` / `flush` / `sync-plan`），以暫存檔原子替換並同步更新上方 Markdown 表格與下方 `learning-plan-state` JSON，確保人類與機器讀取一致。
5. **可攜性與延遲建夾（Lazy Creation）**：
   - 不寫死絕對路徑 `plan_root`（舊檔若含 `plan_root` 僅作向後相容忽略）；執行期一律以 `progress/總進度表.md` 上層目錄動態計算根目錄，方便搬移或跨電腦同步。
   - 初始化學習計畫時僅建立 `progress/總進度表.md`，實際開始某主題時才建立該主題資料夾（避免空資料夾墓園）。
6. **事件驅動同步時機**（由 `workspace_io.py` 自動觸發，避免每回合不必要寫入）：
   - 新建某個主題的 `.md` 筆記時（`未開始` ➔ `進行中`）
   - 該主題有任一節點標記為 `已完成` 時（更新 `progress` 與 `current_node`）
   - 第三階段編譯匯出 `-Interactive-Notes.html` 時（補上 `html_file` 連結與 `已完成`）
   - 使用者主動要求 `結束` 或 `匯報進度` 時
