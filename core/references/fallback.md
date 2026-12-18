# pstack 大改時點做

設定由 preferences.py H --pstack-mode auto、strict 或 builtin 控制。改用戶設定要先獲批。auto 遇缺件、版本、別名、入口內容或布局改變會退回 Mission。strict 會阻止依賴項。builtin 完全跳過上游。用戶指定上游時三者均不能擅自替代。只准用已授權原生能力。後備不保證同等工具、評審或自動化。

|原用途|Mission 自行處理|
|---|---|
|in-your-own-words、reframe|重述目標及歧義，按 core.md 確認|
|architect、blast-radius、how、why|由入口追到寫入，核對依賴、歷史及 feature-map.md|
|arena、interrogate、tdd|先固定失敗例及期望，重現後再驗，獨立席按 review.md|
|poteto-mode、figure-it-out、show-me-your-work|逐段 lock，記版本、分支、決定與重現指令|
|principle-attack-the-premise、principle-fix-root-causes|找反例及最短失敗序列，保留回歸測試，守返修上限|
|principle-explain-the-number、principle-guard-the-context-window、principle-outcome-oriented-execution|列指標分母、交接摘要、停止條件，按 verification.md 核證|

## 接回新版

1. 保留舊版及 core/compat/H.json。獨立副本檢查官方變更及遞迴引用，列出保留、改名、拆合、移除、權限差異。入口雜湊只覆蓋 SKILL.md。手動核對下游及實際工具。執行中途變版先 pause。
2. 相同布局改名可用 aliases.json 例如 {"architect":"design"}。執行 python -B scripts/compat.py H --candidate --aliases aliases.json 只輸出候選。無改名省略 --aliases。人工逐項對照輸入輸出、額度、失敗及撤銷。拆合或布局變更先留 builtin，另行審批修改 adapter。
3. 審閱後喺測試副本用 --manifest 候選檔 --required，比對舊新 17 項、缺件、改名、越界、回退，跑原測試及同題驗收。候選不可自批。經批准先更換對應 manifest，保留舊檔同舊上游一對回退。唔將上游直接複製入核心。
4. hosts.py H routes 及 doctor 維持嚴格原布局診斷。check 查公開 GitHub，auto 只限已開 updates 且允許網絡時每日檢查，靜默唔代表最新。升級按平台原有管理器另批。Mission 回退與 pstack 回退分開。
