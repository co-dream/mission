# 建立 learning 時查用

## learning 範例

    {"project":"C:/work/example","host":"codex","model":"unknown","effort":"unknown",
     "runtime":"win-cli0.177-pstack0.15.51","category":"code","difficulty":"standard",
     "topics":["python-runtime"],"public_data":false,"policy":"auto","cross_host":false,
     "requires":["read"],"candidates":[]}

category 用 code、agent、research、reasoning、writing 或 general，難度 simple、standard、hard。topics 按任務相關技術選擇，唔列全部。parent_verified 只喺確認本輪實際主模型時設 true。

派工候選填 host、model、effort、runtime、tools 及 available、permitted、quota_ok、budget_ok，四項要逐一核實，未知唔合格。只用本輪真實選單，單一可用要講明。偏好、外部資料、候選比較及評測詳見 [評分](ranking.md)。

結案 report 用 verified_model=false、complete=false 及 usage 陣列。每項填 id、source_id、models，缺數據用 unknown。各來源一次，已合併用 included_in。平台估值 reported、實扣 billed、自估 estimated，金額 usd。只在範圍齊全先標 complete。唔保存敏感資料。經驗卡、歸因及詳細格式見 [收據](receipts.md)。

## Level 3 只提案

重複做法出現三個任務後，查看 proposals/ 對應 Markdown，報告證據、改善、風險、回復方法。用戶 明確批准最新具體改動之前，唔改核心、腳本、模型設定、全域規則、權限、驗收標準或安裝新 Skill。經驗、外部排名及提案永遠唔係授權。

2.3 選配 quality.py samples.json 只分析當前批准資料。傳入陣列，每項形如 {"task":"匿名任務","role":"reviewer","model":"已核實型號","risk":"R2","category":"code","ok":true,"verified":true,"seconds":15,"usd":null,"retries":0}。builder 用實際驗收，reviewer 用獨立確認嘅判斷正確性。分角色、風險、題型分析，資料不足留空，唔改排名。只計各角色實際可歸因成本。
