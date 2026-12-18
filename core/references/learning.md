# Mission 2.4 自動學習、調度及收據

查詢、唯讀、未批准或已停止時唔建立學習紀錄、改 pin、上網評測或搜尋全域日誌。

1. 獲批寫入後將 learning 按 [欄位](learning-fields.md) 放入 plan。project 用項目絕對路徑，host 跟入口，model、effort 無證據填 unknown。runtime 寫平台、工具、適配版本。public_data 預設 false，離線及敏感工作禁用。
2. lock 後讀 advice.json，最多三張經驗卡。Candidate 只供假設，優先 Verified、Mature，Recheck 唔自動用。建議不可擴權或跳驗。ADVICE BLOCKED 查原因，缺必要席就停。
3. retry --reason 用 topic 加冒號，勿記秘密。按 verification.md 交脫敏報告。預設 off 不建成本收據，on-demand 按需估價，detailed 即時計。額度、來源、身份照核。每輪最多12條有效筆記，重複 sync 不重計。LESSON SKIPPED 略過無效筆記。LEARNING BLOCKED 唔改驗收，修正後用 sync 同原 pin、原報告補記。可續用 pause，終止用 fail、blocked 或 stop。

L0 事實、L1 新問題、L2 多次驗證、L3 核心提案。一般成功無新發現唔建卡。經驗只供建議，唔可自改 Skill、規則、排名或權限。
