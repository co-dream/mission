# Claude Code 單平台實戰複測 · DEV02

2026-12-15 21:40 PST · Windows · Mission 2.3.0-rc.3 e18da61 · PASS

沿用先前 DEV02 題目、舊函式、9 個固定案例、500 組隨機輸入及逐條回歸檢查，已核對檔案一致。首版按規格刻意保留舊邊界。使用原有 Claude Max 登入，三席原生紀錄均為 claude-opus-5-5。只開一個主持會話、一個實作 Agent，同一 Agent 經 SendMessage 返修一次，再由一個新唯讀 Agent 獨立覆核。無替補，未啟動其他平台。

| 指標 | RC2 原紀錄 | RC3 今次 |
|---|---|---|
| 原生工具數（其中 MCP） | 774（767） | 7（0） |
| 首輪及返修壓縮事件 | 1 + 4 | 0 + 0 |
| 返修通知及回傳碼 | failed，缺碼 | completed，吻合 |
| 獨立覆核 | 未啟動 | PASS |
| 結案重讀 | BLOCKED | PASS |
| CLI 累計已知美元 | 13.2782526 | 0.5087282 |

RC3 只在今次 CLI 套用 context_guard.local_args()，主持直接讀取項目 SKILL.md。啟動、返修、覆核均無壓縮或權限拒絕。主持審閱快照後執行測試，固定題 1/9 → 9/9，隨機輸入 23/500 → 500/500。新增四條斷言逐條放回首版全部失敗，返修版全部通過。覆核者手推負時間交接及分段同峰，主持另行執行得到相同 (4, -5, 10)。RC3 原生事件三次均判 reported，finish 後再跑 check 確認 PASS。

今次係同題單次複測。CLI 參數及技能載入方式同時改變，未分離個別因素。無法推算其他任務成功率或固定節省比例。CLI 數字按同一會話累計最高值計算，實際訂閱扣款未知。未驗證非預期斷線自動恢復或全域安裝。

本機私有證據留於 local/dev02-rc3/cc/，包括 build.jsonl、repair.jsonl、review.jsonl、audit.json、usage.json 及 work/gate/state.json。原有 [RC2 結果](dev02.md) 保留，參閱 [RC3 離線驗收](rc3.md)。
