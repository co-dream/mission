# 2.3 · 先判斷風險

在原本一輪方案列出直接、間接影響、可還原性、外部副作用、歷史錯誤及可取得證據。確認後將所有適用 risks 放入 plan，以最高級為準。程式只認已登記風險，主持人及覆核者必須核對實際範圍。新增風險改變已批條件就重新確認。唯讀任務只在對話使用相同原則。

| 等級 | risks | 最低要求 |
|---|---|---|
| R0 | text | 直接對照固定文字 |
| R1 | local | 正常、反例、原有行為，按需實測 |
| R2 | integration、external、write 或 Full | 獨立覆核、tests、實際結果，寫入加回讀 |
| R3 | core、permission、payment、migration | 加 mutation、recovery case、隔離故障測試，付款及遷移加回讀 |

唔削弱原有模式要求。外部環境不可用就列 BLOCKED，不可改用 mock 當真。舊任務沿用原協議，status 提供 protocol。未有 contracts 嘅低風險短格式只接受 observed 同預期逐字相同，僅屬文字比對。不可用於行為、資料寫入或測試結果。細任務唔讀無關指引。
