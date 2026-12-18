# DEV01 · 三平台開發及返修實戰

2026-12-15 20:24 PST（美國太平洋時間），Windows、Python 3.14。Mission 2.3.0-rc.1，核心與 95b7f39 相同。測試用臨時項目入口，未升級全域安裝。

## 結果

三個平台各用一個主持會話、同一個實作 Agent 及一個獨立覆核 Agent。每組只修一次。主持端對每組執行同一套鎖定、覆核及結案程序，三份狀態均為 Full / R2 / PASS，retries=1。每份成品重驗後再跑 check。測試時各平台只提供一個已選定候選，所以無法判斷多模型排名好壞。

| 平台及原生紀錄型號 | 初版 | 返修版 | 新增回歸 | 額外 500 組 | 執行測試位置 |
|---|---:|---:|---:|---:|---|
| Claude Code · claude-opus-5-5 | 6/9 | 9/9 | 5/5 | 500/500 | 實作 Agent 跑 checkpoint，主持端重播 |
| Codex · gpt-6.3-astra | 6/9 | 9/9 | 2/2 | 500/500 | 主持端另建測試目錄 |
| Antigravity · gemini-4-neon-high | 6/9 | 9/9 | 5/5 | 500/500 | 主持端另建測試目錄 |

[題目](../benchmarks/development/TASK.md) 要求寫出 Python 報名合併函式，保留首次順序、最後座位數，原始輸入不可變。首輪刻意要求保留只有 strip 的舊函式，測試會暴露大小寫及 Unicode 缺陷。這是受控返修演習，不能用首輪失敗率估計模型質素。

1. 三平台各自原生派工，核對 lock、advice、派工碼、原生會話 ID 和實際型號。主持端主動建立及登記計劃，將批准原文保留在 authorization，reply 使用原句開首「批准」。實作 Agent 只改指定程式及新增回歸測試。
2. [固定九題](../benchmarks/development/acceptance.py) 的 case、unicode、mixed 全部在首輪失敗。第一輪刻意提交 ok=true 及真實失敗退出碼，Mission 拒絕放行。retry 沿用原 pin、ticket 及實作身份。失敗驗收沒有寫進成功事件歷史，兩輪實際輸出各自保存在 gate/1、gate/2。
3. 返修後改用 strip().casefold()。每組另派一位覆核者，獨立推演未列出嘅邊界例子，再查兩輪證據。覆核者主要用讀碼及手動推演，Claude 覆核者嘗試執行額外命令時被拒，沒有當成已跑。
4. 主持端在獨立目錄重跑各輪成品，再把同一套新增回歸測試放回首版，三套都出現斷言失敗，修正版全綠。另用固定 seed 23012026，比較 500 組共同輸入嘅值、順序、重播一致性及原輸入。每個平台均由 11/500 升至 500/500。這是額外壓力檢查，非 500 個獨立開發任務。
5. 已核對受保護檔案、成品雜湊、覆核人及回傳碼。三份程式都無派工碼。原生派工與協議核對分開進行，Mission 的 ticket 不是平台簽章。

## 限制及建議

Codex 沙盒找不到 python，亦不能啟動使用者目錄內嘅 Python。直接恢復子會話遭拒，改為先恢復原主持，再交回原本子會話。Gemini 拒絕未隔離命令，初次 CLI 成功退出只代表已派工，不能作為驗收結果。經批准後由主持端審閱程式，在乾淨臨時目錄跑測試，兩組原有實作 Agent 只修程式。無增加主持或子 Agent，無修改權限。臨時目錄只隔離檔案，並非作業系統沙盒。

建議保留主持端驗收作明確可選路徑。事前在實際執行環境驗證 Python、檔案權限及會話恢復。未取得授權不可自動接管被拒嘅命令。未測無人介入嘅跨平台全流程、Hybrid、並發寫入、真實生產資料或模型成本優劣。

Claude Code CLI 報告 US$0.9589544，並非額外扣款憑據。其他平台實扣未知。沒有申購或使用獨立付費 API。

## 本機證據

原始資料留在 Git 忽略的 local/dev01-20261215/{cc,codex,gemini}/。native.jsonl 為原生啟動紀錄，續做另有 repair 或 parent-repair 及 review 紀錄。report.json、review.json、stress.json、work/gate/state.json、work/gate/cost.json 可交叉核對。未將私人原始紀錄提交 Git。

只在審閱過成品後，在 Mission 根目錄用以下命令重播；將 cc 換成 codex 或 gemini 即可。會執行該組已保存的 Python 程式，不會呼叫模型。

    python -X utf8 -B benchmarks/development/audit.py local/dev01-20261215/cc/work
    python -X utf8 -B benchmarks/development/stress.py local/dev01-20261215/cc/work
