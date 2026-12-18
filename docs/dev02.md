# DEV02 · RC2 新題盲測

2026-12-15 21:12 PST · Windows · 45a1c93 · 本機隔離安裝。今次只驗收，未改核心、未全域升級。

| 平台 | 固定題 | 500 組隨機輸入 | 回歸逐條重跑 | 獨立覆核 | finish 後 check |
|---|---|---|---|---|---|
| Codex | 1/9 → 9/9 | 23 → 500 | 0/2 → 2/2 | PASS | PASS，型號自動核對不完整 |
| Gemini | 1/9 → 9/9 | 23 → 500 | 0/4 → 4/4 | PASS | PASS |
| Claude Code | 1/9 → 9/9* | 23 → 500* | 0/3 → 3/3* | 未啟動 | BLOCKED |

## 測試設計

事先封存新場地排期題目、舊函式、9 個固定案例及獨立逐時段計算嘅 500 組隨機測試。每組只見自己 src 工作目錄嘅規格及程式，測試放在目錄外。屬流程隔離，無作業系統級保密保證。首版要求保留舊時間邊界規則，返修才可改。受控失敗用嚟測試返修，不能推算模型一般開發成功率。相同 500 組亦檢查反序輸入及原始資料有無變動。

Codex 同 Gemini 各一個主持、同一個實作 Agent 兩輪、一個新唯讀覆核者。首版驗收失敗後，主持端只提供失敗類別，未交出測試答案。Codex 續接原主持及原實作，Gemini 直接續接原實作，再回原主持派覆核。主持端審閱後用 RC2 host-run 跑固定題，另做隨機測試及將每條新增斷言單獨放回兩版。兩名覆核者各自手推新例，結果分別為 (4,-3,7) 及 (6,-10**15,9)。未觸發真實斷線，無法判斷無人介入恢復。

## 證據限制

- Codex 空白 wait 及 Gemini 父會話 SUCCESS 均無當成交付。部分事件流仍顯示 waiting，由主持端另查指定子會話完成紀錄、回傳碼及身份後登記交付。呢兩組只有 Gemini 返修事件流直接判為 reported。實作及覆核原生 ID 各自獨立。
- Codex 原生 turn_context 可見 gpt-6.3-astra。因盲測將 CLI 放在 work/src 而鎖定項目為 work，結案自動核對父、子型號均為 unknown。即使用 src 單獨核對，子紀錄內亦有父 session_meta 覆蓋先前匹配。應另測多層紀錄及受信任子目錄，不能單靠 PASS 判斷型號。Gemini 三席均為 gemini-4-neon-high。
- 三組均無轉用獨立付費 API 或加購。實扣美元未知。未做多候選排名。

## Claude Code 第三組

星號表示主持端事後診斷。首輪正常交付，RC2 host-run 得 1/9。原主持用 SendMessage 將唯一一次返修交回同一名實作 Agent。子任務寫好修正及三條斷言後，原生 task_notification 報 failed，錯誤為 Autocompact is thrashing。第二輪無回傳派工碼。即使主持程序退出碼為 0，RC2 仍識別原生失敗。主持端登記 failed 並以 BLOCKED 結案，check 重讀確認。無新 Agent、無第二次返修、未到獨立覆核階段。

主持端審閱落盤檔案，在臨時目錄重跑兩版同一套封存測試。三條新增斷言逐一測試，首版全部失敗，修正版全部通過。無將診斷寫成正式交付。見 local/dev02/cc/repair.jsonl、diagnostic-1.json、diagnostic-2.json、audit.json、work/gate/state.json。

Claude Max 登入確認。主持及實作均由 src 原生紀錄核對為 claude-opus-5-5。Claude 曾嘗試讀全域 Mission，被工作目錄限制拒絕，未放寬權限。主持端使用項目 RC2，無證明 Claude 原生載入 RC2。返修流有四次 compact_boundary，壓縮前約 68.7 萬 tokens，來源未明。建議先離線檢查上下文，再決定是否另批複測。Claude 同一會話累計已知 US$13.28（平台報告，無重複相加），實扣未知。

本機證據在 Git 忽略嘅 local/dev02/。freeze.json 記錄封存指紋，handoff.md 記錄續做步驟。各組包含 build、repair 及已啟動時嘅 review 原生 JSONL、兩版程式、audit.json 及 work/gate/state.json。只對已審閱內容重跑。保持題目及測試私有。
