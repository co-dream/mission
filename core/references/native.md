# 原生派工

RC7.3 · Codex CLI 0.177.4 的 errored 只證明出錯。即使錯誤文字吻合票據，亦無法證明原席已停止。保留原席及已存證據，暫停或停止任務。Codex 不支援自動替補。已登記 errored 嘅同輪同票據席位，不可省略日誌或只交後段紀錄去恢復、交付或結案。status 可查角色與 ID。舊換席紀錄可能令後續段 audit 或 check 受阻。不可用 failed、空 wait、中斷或自行拼接 shutdown 代替正式退出證據。舊 Codex 換席紀錄若阻止接續，保留原檔另作覆核。Claude、Gemini 按原規則。

先讀 [執行](execution.md) 及 [候選](learning-fields.md)。learning.dispatch=true，只列原生可用席。Gemini self 如實標單一可用。離線用 local=true、public_data=false，禁 hosts auto。Claude 用 Write 分開寫 JSON，每次一條命令，被拒即停。
RC7.1 Claude 主持非盲派工要求 Claude 原生回執，實作候選只可列 cc。即使已批准 Hybrid，混入 Codex 或 Gemini 都會在 init 拒絕。舊計劃 lock、返修及升級換席亦會檢查將要派出嘅席位。跨平台盲審按 review.md 另行核實。

預檢後 lock 核 advice、DISPATCH 及 selected。brief 要求原碼回傳，勿寫入成品。submit 加 --ticket，返修必換碼。盲審及新非盲 Claude 必交 --native-log。Claude 非盲獨立席鎖 reviewer_model，兩角色對 SubagentHandback、工具、模型、回執及完整指紋，結案再驗。指紋必須單獨回傳。
finish --report 按 [用量](receipts.md) 列齊父、子、覆核及舊席真實 ID。混合成績 verified_model=false。衝突或欠強制證據即停。容許缺證只標 unknown，不可宣稱已核實模型。
