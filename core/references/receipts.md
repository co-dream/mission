# Level 1 事實及成本
依序列 parent、worker、review、bridge（如有）及舊席。source_id 用真實 session、agentId 或 thread ID，合併仍列來源及 included_in，缺項 complete=false。off 仍核對身份及額度。

    {"cause":"environment","verified_model":false,
     "usage":[{"id":"parent","models":["unknown"],"kind":"unknown"},
              {"id":"worker-A","source_id":"session-example","models":["claude-opus-5-5"],"kind":"reported","usd":"5.457312"}],
     "complete":false,
     "lessons":[{"topic":"python-runtime","common":true,"dependency":"runtime","verdict":"worked"},
                {"topic":"boundary-check","problem":"漏咗臨界值","remedy":"測上限前後各一個輸入","dependency":"both","verdict":"worked","challenged":true}]}

- 主對話、所有工作者、覆核、返修及前段用量都要列入當次完整範圍，唔加其他任務。只可用本輪有權讀嘅收據。用 python -X utf8 -B scripts/billing.py trace $trace 讀單一 CLI JSONL，輸出嘅 id 可改 parent 或 worker-A，但保留 source_id。Claude total_cost_usd 屬 reported，未必實扣。平台冇提供美元金額就將平台費用標 unknown。按 [成本指引](cost.md) 另列 OpenRouter 估算，唔自動更新價目。估算只用同版本同服務嘅已核對單價，分開快取、輸出、推理及其他收費並保留計算證據。唔用 Priors 平均成本估自己張單。
- 一個獨立收費範圍一個 id，同來源只列一次。已包喺 parent 嘅子席保留 models，同行加 included_in 值 parent，唔另外加錢。實際扣款用 billed，平台估值用 reported，自行計算用 estimated。全部角色同收費範圍已齊先可以 complete=true。缺主對話、最後回覆或其他收費項時只報已知部分，缺資料唔准填 0。唔存在平台賬單讀取權限就如實報告，唔讀用戶其他對話。可單獨執行 python -X utf8 -B scripts/billing.py $report。
- cause 為 none、model、tool、environment、workflow、input 或 unknown。只喺有證據由單一已核實模型負責評分結果時 verified_model=true。若非原主模型，另填 actual 完整 host、model、effort、runtime。混合任務唔將整體成績歸功於單一席，個別測試按獨立樣本記。
- 只喺有新發現時檢視曾失敗又解決、重複步驟、有效簡化及反例，選有重用價值嘅內容。共用經驗只准 common=true 及內建 python-runtime、sandbox-read、cache-drift、profile、worker-proof、missing-cost。其他只限原項目，topic 用中性短碼，problem、remedy 只可寫脫敏技術摘要。禁止原文、客戶、檔案路徑、憑證、個人資料及秘密，未能安全摘要就省略。唔保存原始理由到共用庫。
- dependency 用 model、runtime 或 both。verdict 用 observed、worked、counter、obsolete；後兩者要有反證或已核實失效。只有真係測過反例先可 challenged=true。報告要有對應本機證據。一次任務同一做法只計一次，唔拆分同一工作刷分。
