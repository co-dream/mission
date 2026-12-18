# 第三重反證

2.4.0-dev.2 起新 blind 或 R3 計劃必須加入 challenge。其他任務可選。舊 pin 照原流程，唔追認通過。主持人要先核對獨立測試嘅來源、可執行環境、反例、數值界線、預算、失敗處理及用戶授權。唔可將已公開嘅驗收重跑一次充數。RC7 新計劃拒絕同任何 execution.inputs 檔案 SHA256 相同嘅反證程式。改名無效，內容不同亦唔等於測試邏輯獨立，仍須核對反例。

## 開工前

1. 揀一項兩席都可能忽略嘅假設。例如大量重複、同 hash、時序逆轉、中途失敗、上限前後。用獨立算法、已知壞版本或固定種子作對照。性能優先量操作次數，計時另記環境及重複次數。
2. 預先審閱本機 Python 驗證程式。由主持保管，唔交畀實作者或盲審者。唔用成品提供嘅命令。將程式實際 SHA256 及全新 case 名鎖入 plan。以下例子嘅 comparisons 只適用於指定樣本。

    "challenge": {
      "approved": true, "authorization": "原有確認原文",
      "sha256": "<審閱過嘅獨立程式 SHA256>", "timeout": 10,
      "checks": {
        "comparisons": {"kind":"range","target":[0,45056]},
        "edges": {"kind":"random","target":100}
      }
    }

3. finish 提示 missing independent challenge 時，先按下方指令執行 challenge。顯示 failed or invalid 時，先查 check 同收據，按剩餘額度 retry 或 stop，唔重跑同一輪。CLI 摘要用 passed、skipped、failed，原始收據、audit 及測試程式沿用陣列。舊主持端曾將跳過計入失敗，舊摘要只反映當時記錄。
4. 驗證程式由 stdin 收取 submit 完整原始 bytes。stdout 只輸出一個 JSON 物件，例如 {"comparisons":2047,"edges":[100,0,0]}。必須逐一返回已鎖定項目。range 為含兩端有限數值、performance 為原值及新值、tests / random / mutation 為通過、略過、失敗數量。不可只交成功宣告。只保存脫敏數據，輸出上限 64 KiB，超時限制 1–300 秒。

## 覆核之後

review 通過會進入 CHALLENGE。重新審閱本輪成品，按實際授權執行以下指令。

    python -X utf8 -B scripts/mission.py challenge DIR --pin PIN --driver FILE --reviewed SUBMIT_SHA256

只在此明確動作執行，finish 唔會代跑。以 Python -X utf8 -I -B、精簡環境、臨時目錄執行核對過嘅程式。呢個環境無作業系統層隔離，不能阻止連網或讀取其他檔案。只執行獲批、已審閱嘅可信程式，唔可信成品要另用已授權沙盒。不可直接執行任意輸入。缺條件就停，唔好補填結果。

通過進 READY，finish 再核對版本、輪次、覆核、結果及收據。缺漏、失敗、逾時或發現反例就留喺 CHALLENGE，保留同輪唯一結果。要修改就按已批上限 retry，再做 A、B、C 及新一輪反證，冇額度就停止。檔案或執行授權不符時程式未啟動，先查原因。

程式可以驗證輸出格式、來源雜湊及數值，無法證明驗證程式誠實、反例有代表性或已覆蓋所有最壞情況。主持人要保留正反對照證據。

RC5 兩種測試共用 UTF-8、64 KiB JSON 上限及收據寫入。檢查內容仍須獨立。收據重讀及狀態快照完成後才清理暫存目錄。清理警告要檢查殘留檔案，唔好當作重新執行許可。只用已審閱、同步退出嘅 driver，唔准留低會修改成果嘅背景程序。暫存目錄唔係沙盒。

RC6 依提交內容 UTF-8 bytes 建立檔案，保留換行及 BOM，逐檔核對 SHA256。delta 按解析後數值嘅十進制表示作精確比較，唔會容許任意誤差。極高精度輸入應先轉最小整數單位，JSON 浮點解析可能已捨入。
