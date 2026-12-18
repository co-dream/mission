# 雙席盲審

一般 review 只讀，唔批改動。獨立指無參與實作嘅另一席，同模型仍要講明。單模型只可按已批要求自評或另開已批獨立席，必要條件不齊就 BLOCKED。多人 Panel 暫未開放。以下係嚴格跨家族選項，兩席各自用原生工具，無自動啟動器。

1. 先核對各宿主原生可選模型、登入、可用工具、餘額、授權、可讀本輪原生日誌及資料邊界。先定固定 cases、contracts、去識別化目標、成品範圍、用量、返修、退出及橋接方法。跨平台須先開 Hybrid，再明確批准當次跨平台、資料及兩個主持會話。唔准由安裝推斷可用。只有一邊可用就停，唔自行降級。
2. 在新派工 plan 設 independent=true，limits 見 verification.md。learning.candidates 只列本地主持平台嘅實作候選。跨平台另設 learning.cross_host 及 hybrid_approved 為 true。確認真實資格先加入下例。相同宿主用 bridge=null，仍要求兩個已識別家族。審查者須同實作者及其主持模型家族不同。每個原生 ID 必須可追到同一工作目錄。

    "blind":{"goal":"重複提交只出一張收據","host":"cc","model":"claude-test","bridge":"批准嘅橋接名稱","available":true,"permitted":true,"budget_ok":true,"quota_ok":true,"tools":true}

3. 按 execution.md 登記兩席真實事件。每次 delivered 必附 --native-log，最終文字須含 TICKET/輪次/角色/檔案SHA256，角色 builder 或 reviewer。另核對原生身份及實檔，CLI 未能取得證明時停。原生回應如無法帶指紋亦停。跨平台 reviewer.parent 填另一邊真實主持 ID，另交 id=bridge 收據。主持者須人工核對批准橋接及實際資料流。
4. B 通過後執行 mission.py packet DIR --pin PIN。只交輸出及隔離成品，先查有冇作者、成本、路徑、歷史意見或秘密，會洩漏就停。唔交 verification 或主持結論。呢個係流程隔離，無法證明審查者未看過其他資料。
5. 登記 reviewer started。先交獨立首稿 JSON，含 reviewer、version、round、ticket、checks（每個 case 對應重現證據文字）及 issues 陣列。原生訊息附 TICKET/輪次/draft/首稿SHA256。用 mission.py draft DIR --pin PIN --file FIRST --native-log LOG 鎖定後先公開 B 證據。用 check 嘅具名摘要轉交 passed、skipped、failed，唔好靠位置猜。保留首稿檔。發現問題就重現、返修再驗或停止，唔改首稿，唔以投票推翻異議。
6. 同一席按 verification.md 交最終 review，加 draft_sha256。登記 reviewer delivered，再 review、[challenge](challenge.md)、finish。只有 finish 驗明兩邊模型後可以報跨家族流程隔離。模型相同、家族未知、回傳缺漏或證據有變都唔通過。全部日誌只限獲准任務。測試樣本唔可當真實實戰。
