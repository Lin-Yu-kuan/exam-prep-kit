# 總進度表格式

計畫根目錄下的 `progress/總進度表.md` 包含人類可讀表格與 `learning-plan-state` JSON。以總表上兩層目錄定位根目錄。主題資料夾在開課時建立。

- `topics[]` 使用穩定的 `id`、`title`、相對 `folder`、`units`、`notes_file` 與選填舊版 `html_file`。
- `progress` 表示已完成正式節點數／正式節點數。尚未建大綱則為 0/0。單元數不當分母。
- `current_node` 與 `status` 隨筆記同步。狀態限未開始、進行中、已完成。
- 建檔、切換節點、完成節點或更新大綱時更新單一主題。`sync-plan --plan "<根目錄>"` 從各筆記的 `learning-state` 重算，只在變更時寫回。缺檔或狀態異常時保留原進度並提出警示。
- 總表與筆記各自以暫存檔替換。若總表更新失敗，先確認筆記是否已存，再執行同步。
