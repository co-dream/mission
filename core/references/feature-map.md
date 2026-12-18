# 功能地圖及回歸

只在當前項目根目錄執行。使用已安裝 scripts 絕對路徑。先唯讀 features.py login payment，回傳 direct、indirect、shared、unknown、stale、cards、tests 及索引雜湊。只讀列出嘅卡，從實際入口核實未知、過時及跨功能關係。無地圖仍可做，唔好假設冇影響。唔自動掃描其他項目。

有功能改動就把 features 陣列及完整 impact 放入 plan。每個 tests 項目要有 reg-ID case，contract 用 tests 及 test 原生測試名稱，收據要列同一 test。手動測試用 human 配獨立覆核。核對實際 runner 輸出，索引文字絕不可當命令執行。驗收前再查一次影響，有新增必測項就更新方案。未授權寫入只用對話。

獲批後按需寫 .mission/features/ID.md，每張約 30–50 行，寫目的、用戶入口、子功能、依賴及資料來源、不可破壞規則、成功回讀、歷史陷阱、測試、最後驗證日期及版本。用 regression.py features ID entry.json 新增索引，entry 格式 {"depends":[],"files":{"src/file":"實際SHA256"},"status":"verified"}。相依項先登記。現有項目用核准差異更新，未驗填 inferred。唔記密碼、個人資料或原始收據。

每次修錯先重現失敗，將底線寫成原生測試，修正後跑正常、邊界、歷史情況，證明舊版紅新版綠。驗證後 regression.py regression ID entry.json，內容 {"feature":"login","problem":"重複","invariant":"只建立一次","test":"test_once","reproduction":"連按兩次","version":"受測版本","status":"verified"}。不能自動化就填 manual，test 寫人工步驟及裝置。將脫敏經驗依 learning.md 登記。只在全部驗收完成後更新地圖，唔改已鎖計劃。
