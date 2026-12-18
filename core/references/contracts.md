# 2.3 驗收格式

沿用 verification.md 嘅 plan，加 risks、contracts。每個 case ID 都需要對應一個 rule。確認前展示需保持嘅行為、反例、正式門檻及環境。例子

    "risks":["write"],
    "cases":{"save":"重開一筆","suite":"至少三項回歸"},
    "contracts":{"save":{"kind":"readback","env":"local","target":1},"suite":{"kind":"tests","env":"local","target":3}}

verify 文件外層不變，actual.save 填 {"expected":"重開一筆","ok":true,"observed":"evidence/1/save.json"}。observed 只允許相對當次任務目錄嘅附件。每輪用全新目錄。附件格式

    {"case":"save","pin":"原始pin","version":"submit雜湊","round":1,"env":"local","source":"readback","value":1}

env 限 local、mock、preview、native、production。鎖定 env 不等同批准操作。每項按以下格式建立 target、source 及 value

| kind | target | source | value |
|---|---|---|---|
| eq | JSON 值 | capture | 嚴格相等 |
| range | [下限,上限] | capture | 包含邊界數值 |
| delta | 期望差額 | readback | [前,後] |
| readback | 重開後期望值 | readback | 實際重讀值 |
| ui、source | 指定值 | browser、primary | 操作結果、來源核實值 |
| file、golden | 鎖定 SHA256 | filesystem | 任務內檔案相對路徑，程式重讀 |
| schema | 欄名至 Python 基本型別名稱字典 | capture | JSON 物件 |
| tests | 最少通過數 | runner | [通過,必要跳過,失敗] |
| mutation | 最少捉到數 | runner | [捉到,未執行,漏捉] |
| random | 最少步數 | runner | [已執行,略過,違規] |
| performance | 最低倍數 | timer | [前耗時,後耗時] |
| human、visual | 評審準則 | review | {"rubric":"原準則","verdict":"PASS","reason":"理由"} |

附件雜湊跟隨 check、audit、resume、finish 及跨段重驗。除 file 及 golden 重新讀檔外，所有結構化欄位都係輸入聲明，無法證明執行者身份、來源或外部結果。B 保留工具原始輸出，C 先獨立重做，核對真實來源及執行數。禁止用自行填寫嘅預期值充當實測。

runner 附件必須再填 exit_code 整數 0。已登記回歸另填 test。唔接受額外欄位。typed review.rechecked 每項用 {"verdict":"PASS","evidence":"實際獨立重驗及證據路徑"}。R3 recovery 必須獨立用 readback、delta、file、golden 或 ui。文字理由仍由主持者核對。

有原生 JUnit 時優先將 tests rule 加 "format":"junit"，附件再加 report 相對 XML 路徑。程式重讀 UTF-8 testcase、查指定名稱、拒絕零執行、失敗及略過，並對照數量及保存雜湊。普通 runner 摘要無法替代原生輸出覆核。
