# 驗收
先判 [風險](risk.md)。A 交付、B 逐項實測、C 覆核。Full、Research、Strategy 要獨立，其餘按風險。唯讀只喺對話記錄，註明未用程式核對。主持另核原文、身份、來源、圖片及真實執行。短字串限低風險逐字比對，其餘按 [合約](contracts.md)，複雜測試讀 [質素](test-quality.md)。

每段私人目錄單人寫入，唔提交或存秘密。UTF-8 plan 加 [learning](learning.md)、mode 小寫、agreement、reply 原文、approved（確認後先 true）、owner、scope、independent、cases 預期。max_retries 全程按批准 0–5，預設 0。限席或派工加 limits（parents、builders、reviewers、source、unit），跨段計不同 ID，人工核實金額及漏記呼叫。指定環境加 required_env 及全套 contracts，空白唔代表實機。轉段、暫停或返修前讀 [段落](segments.md)，要綁 previous，唔可重置額度。

用 scripts/mission.py，init DIR --plan FILE 後保存 DRAFT SHA256，其後每步加 DIR --pin SHA256。依序派工預檢、lock、submit --method METHOD --file 成品（每輪新名，派工加 --ticket）、verify --file checks、review --file review、finish --report report。blind 或 R3 必先鎖 [反證](challenge.md)，review 後 challenge 通過先 finish。

checks 同 review 填 pin、version（submit 雜湊）、round（由 1 起）。只填實證，附件另存，結案逐項核對，矛盾不可過關。
- checks 加 actual，每個 case 有 expected 原字串、observed 實測證據、ok 布林值。
- review 加 verification（verify 雜湊）、reviewer、independent、reproduction（重現證據）、unresolved（未解決項陣列）、verdict（只接受 PASS）、rechecked（逐項獨立核對，低風險自檢寫明自評）。
