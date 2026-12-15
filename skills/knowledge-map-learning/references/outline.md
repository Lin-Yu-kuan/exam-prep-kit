# 開局與大綱

## 閱讀器

每次對話首次啟動存檔模式，執行 `python "<SKILL_DIR>/scripts/ensure_md_reader.py" check`。已安裝且選單已註冊就靜默通過。缺少時只詢問一次是否需要安裝或補註冊離線 Markdown 閱讀器，說明支援目錄、表格與公式。僅在明確同意後執行同腳本的 `install`。

## 建立計畫

僅在使用者要求時執行 `init-plan --title "<計畫>" --spec-file -`，需要自訂位置才帶 `--root`。stdin 傳 `{"topics":[{"id":"T01","title":"資料庫","units":["資料模型","索引","交易"]}]}`。既有計畫用 resolve 續學，禁止重建覆蓋。總表欄位見 [格式規範](project-plan-schema.md)。

## 新課確認

獨立筆記目錄累積大量檔案、模糊查詢變慢時，可執行 `index-notes --root "<根目錄>"` 建立或更新標題索引。僅索引 `learning-notes/`，檔案異動或新增時搜尋仍會讀取對應狀態。

- 依主題選學科體質，採用對應的學科順序與權威來源。學科分類為 `law` 法科、`social_mgmt` 社科管理、`quant_econ` 數理經濟、`stem_it` 理工資訊、`accounting_tax` 會計財稅、`clinical_humanities` 臨床人文，跨域用 `dynamic`。
- 計畫主題先列出 `plan_topics` 的 T01～Tn 總覽。每個預設單元獨立展開為一個模組，無單元或獨立主題時規劃 3～5 個模組，預設 5 個。每模組拆成 3～5 個可獨立講授的節點，說明概念間的因果與先後。避免把整門課壓入 M1。
- 只編寫一份 UTF-8 暫存規格，保留路徑至確認。下例僅示範欄位，實際需填完整大綱。每個模組第一節填入 `module`，其餘可省略。無需重寫 `outline_md`、狀態或表格。

```json
{"archetype":"stem_it","nodes":[
  {"id":"M1-1","module":"資料配置與查找","title":"陣列","value":"從連續配置推導隨機存取成本"},
  {"id":"M1-2","title":"鏈結串列","value":"比較插入與查找時的成本"}
]}
```

- `outline --spec-file "<暫存規格>"` 只預覽，回覆其 `markdown` 大綱與進度表，請使用者確認或調整。未確認前不建正式筆記、不開講。純對話則直接呈現 Markdown 階層大綱與 ID、名稱、核心價值、狀態四欄表。
- 確認後執行 `init-note --topic "<完整主題>" --root "<resolve 的 root 或 plan_root>" --spec-file "<同一規格>"`，計畫模式另加 `--plan-topic-id T01`。記住回傳路徑，從當前節點開講。用完清理本次暫存規格。

## 大綱變更

先取得舊大綱與 `outline_version`，只調整使用者指定範圍。舊 ID 不改，新增可用 M2-5a。提出變更供確認。確認後以完整新 nodes 執行 `update-outline --notes "<筆記>" --version <舊版號> --spec-file "<規格>"`。失效版本需重新讀取。舊講義保留，已刪節點不計入進度。不要用新 ID 代表既有節點，亦不可將舊 ID 挪作不同概念。
