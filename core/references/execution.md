# 原生執行
舊 pin 跟舊協議。事前鎖位置、權限、失敗處理、費用及席位。plan.execution 填 runner=worker 或 host，inputs 列項目相對路徑對 SHA256，鎖規格、測試及 driver，排除預期改動。
worker 在同一環境預檢，不可代填。host 必另批，要求同名 local tests contract、target≥1，全部具名測試要跑。僅支援 Python 平面檔。改位置要按 [恢復](recovery.md) 另鎖新段，繼承額度。

    {"runner":"host","inputs":{"suite.py":"<sha256>"},"host":{"approved":true,"authorization":"<原文>","entry":"suite.py","case":"suite","tests":["empty","replay"],"timeout":30}}

init 後在指定環境 preflight --runner worker 或 host，核 Python 子程序、目錄、輸入及臨時讀寫。15 分鐘過期重做同位置預檢，毋須重派。失敗或未知就停。

## 原生回報
child --file event.json 填 pin、round、ticket、parent、agent、role（builder/reviewer）、status、evidence 原生來源。started 後明確中斷填 interrupted，核原父子 ID、目的、版本及預檢先 resumed。只限確認退出填 failed。遲交須同席同輪同碼。實際交付填 delivered，加 echo 原碼及 sha256（成品或完整 review JSON），reviewer 欄用子 ID。ID 衝突即停。換覆核席見 [恢復](recovery.md)。
--native-log 按序交已批 JSONL。Codex 空 wait、Gemini 父 SUCCESS、逾時或工具啟動均不能當交付或退出。Claude 要同一完成通知。reported 仍要讀原文核實，禁虛構回傳。恢復 gate 不會重派，未核實退出唔可 retry。工具中斷不扣返修，改版要 retry，換 builder 須批准。
## 主持驗收
submit 交 UTF-8 JSON（平面 .py 名對源碼）。先審全部程式及鎖定 driver，僅可信已批內容用 host-run --reviewed 成品雜湊。臨時目錄唔隔離網絡或磁碟，不可信就用已批沙盒或停。
Python -I -B，匯入同目錄須明加路徑。stdout 只出具名 JSON 如 {"empty":{"ok":true}}。exit 0、全部執行、不可跳過。失敗留 B 及收據，成功用本輪 host_result.observed 驗證，其他 case 依 contracts.md，仍要 C 及 finish。
Claude 先讀 [交付](claude-recovery.md)。host-run、challenge、salvage 啟動即記次，非有限值或壞 UTF-8 算失敗。中斷 check 保留證據，只可按批准 retry 或停，不可同輪重跑，salvage 每任務一次。
