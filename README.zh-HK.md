# Mission 2.4.0

[繁體中文](README.zh-HK.md) · [简体中文](README.zh-CN.md) · [English](README.md)

Mission 是供 Codex、Claude Code 和 Antigravity 使用的 Skill。你在對話中說明要完成的工作，Mission 會列出修改範圍、驗收條件和停止條件。你確認方案後，它才執行，並在交付時列出結果、證據和未完成的項目。

> **寫在前面**：Mission 係向 [Lauren Tan（`@poteto`）](https://github.com/poteto) 同佢嘅 [pstack](https://github.com/cursor/plugins/tree/main/pstack) 致敬而寫嘅作品——佢對結構化 AI 工作流嘅設計啟發咗我好多。我本身唔係專業軟件工程師，呢個 Skill 係自己日常用 AI 邊試邊摸索砌出嚟，一定有唔夠專業或者未盡完善嘅地方，望大家多多見諒；亦非常歡迎試用後開 Issue 指正或交流。

[開始使用](#start) · [設定模型](#models) · [指令表](#commands) · [工作流程](#workflow) · [設定與復原](#settings) · [MIT](LICENSE)

![Mission v2.4.0 工作架構與流程圖](https://github.com/co-dream/mission/releases/download/v2.4.0/mission-architecture-x.png)

<a id="start"></a>
## 開始使用

已安裝的話，開一個新對話，輸入下表的說明指令。每個平台只需要安裝一次。

| 平台 | 設定代號 | 對話指令 | 完整名稱 |
|---|---|---|---|
| Codex | `codex` | `$mission help` | `$codex-mission` |
| Claude Code | `cc` | `/mission help` | `/cc-mission` |
| Antigravity (Gemini) | `gemini` | `/mission help` | `/gemini-mission` |

**第一次使用**　準備 Python 3.10 或以上版本，登入要用的平台。如果已有原始碼，直接在包含 `VERSION` 的目錄執行最後兩行。

```sh
git clone https://github.com/co-dream/mission.git
cd mission
python -B installer/install.py doctor
python -B installer/install.py setup
```

`doctor` 檢查安裝位置及已管理的檔案。`setup` 每次設定一個平台。選擇平台和模式，核對路徑後才確認。遇到舊連結或自行修改的檔案時先停止，保留原檔。詳見[安裝步驟](INSTALL.md)。

**第一個任務**　以下對話範例使用 Codex。Claude Code 和 Antigravity 請把 `$mission` 換成 `/mission`。在終端機執行的 Python 指令不用加這個前綴。

> $mission plan 檢查預約表。相鄰的時段可以合併，相隔一分鐘的時段要分開。先列出測試方法，暫時不要修改檔案。

`plan` 只交方案。要開始執行，請另行提出執行要求，核對最新方案、可用額度和資料範圍，再於下一輪確認。

<a id="models"></a>
## 一個模型或多個模型怎樣設定？

先用 `$mission config` 看目前設定，再用 `$mission models` 查看本次可派工的模型。**平台**是你開啟對話的工具。**模型**負責處理工作。**Agent** 是獲派工作的獨立席位，多個席位可能使用同一個模型。

| 使用情況 | 模式 | 可以控制甚麼 |
|---|---|---|
| 只用目前對話的模型 | `single` | 不派子 Agent。需要獨立覆核但無人可覆核時，任務會停下。 |
| 同一平台有多個模型 | `smart` | 預設模式。按需要從本平台可用的候選者中選擇，不保證同時使用多個模型。 |
| 指定同一平台的實作模型 | `manual` | 固定實作人選和推理強度。指定人選不可用就停止。 |
| 例如 Codex 實作，Claude 覆核 | `hybrid` | 允許提出跨平台分工。每次仍要核對連接方式及取得批准。 |

**直接在對話設定**　只用一個模型時，可以輸入「$mission config 請把目前平台設為 Single，儲存前先列出改動」。同平台有多個模型就把 Single 換成 Smart。批准後再用 `$mission config` 核對 `mode`。首次安裝後請開新對話。

### 在終端機設定

在專案根目錄選一個情況執行。以下以 `codex` 為例。使用 Claude Code 時換成 `cc`，使用 Antigravity 時換成 `gemini`。各平台分開儲存設定。

**只用一個模型**　例如只讓目前模型檢查一個函式。

```sh
python -B core/scripts/preferences.py codex --mode single
```

**同平台多模型**　讓 Mission 按可用工具、權限、額度和偏好選擇。以下指令也可用來取消跨平台模式。

```sh
python -B core/scripts/preferences.py codex --mode smart --preference balanced
```

**指定實作模型**　將 `gpt-example` 和 `low` 換成 `models` 列出的可用值。`codex` 在這一行出現兩次，兩處必須是同一平台。這個設定不會更換主持對話的模型。

```sh
python -B core/scripts/preferences.py codex --mode manual --manual codex/gpt-example/low
```

**跨平台覆核**　先分別安裝並登入兩個平台。以下範例為兩邊啟用 Hybrid。你也可以在各自的對話使用 `hybrid on`。

```sh
python -B core/scripts/preferences.py codex --mode hybrid
python -B core/scripts/preferences.py cc --mode hybrid
```

> $mission 請由 Codex 實作，Claude 獨立盲審。只傳匿名規格、程式和驗收摘要。每邊最多一個主持及一個子 Agent，原席可返修一次。先列出傳送內容與額度，等我確認。

跨平台需要可信的傳送方式，例如主持人核對後手動轉交。Mission 不會自動登入另一個平台或購買額度。沒有可用通道、模型身分證明或足夠權限時，嚴格盲審會停止。用 `hybrid off` 返回 Smart。詳見[跨平台設定](docs/hybrid.md)和[模型選擇](docs/model-routing.md)。

<a id="commands"></a>
## 對話指令表

將下列指令接在平台前綴後面，例如 `$mission help models`。這些是對話要求。任務不明確時，請附上任務目錄或識別碼。

| 指令 | 用途和限制 |
|---|---|
| `help` · `help topics` · `help commands` | 顯示入門說明、主題或指令清單。用 `help recovery` 查中斷處理。 |
| `plan` | 列出方案及驗收條件，暫不執行。 |
| `lite` · `full` · `research` · `strategy` · `investigate` 或 `investigation` | 指定下節的工作模式。也可以直接描述目標。 |
| `status` · `audit` | 前者查看最後進度、角色和 Agent ID。後者核對任務紀錄及證據。 |
| `pause` · `resume` · `stop` | 暫停並保留進度、核對後繼續、終止任務。停止不會撤銷已完成的修改。 |
| `review` | 只檢查指定成品，列出問題和證據。需要修正時另行批准。 |
| `config` · `models` | 查看目前平台設定及可用人選。 |
| `hybrid on` · `hybrid off` | 提出啟用跨平台模式或返回 Smart 的設定變更。 |
| `learning` | 附上任務目錄查看本機經驗及建議。 |
| `evolve` | 要求盤點、找出重複內容或比較版本。只交改善建議，保留原檔。 |
| `benchmark` | 先定題目、評分方法、模型和預算，獲批後才評測。 |
| `cost` · `cost-status` · `cost-update` | 查看收據、離線檢查價目、手動下載一次 OpenRouter 價目。只會在明確要求 `cost-update` 時更新。 |
| `doctor` · `setup` | 檢查安裝或設定一個平台。登入及模型額度要另外確認。 |
| `update Mission` · `uninstall` | 更新或移除受管理的安裝。保留備份編號以便復原。 |

例如用 `$mission help models` 查看模型說明。可查閱的主題如下。

`start` · `modes` · `progress` · `models` · `review` · `evolve` · `cost` · `learning` · `recovery` · `privacy` · `settings` · `pstack` · `advanced` · `faq`

用 `$mission evolve audit` 盤點原始碼、`$mission evolve simplify` 找出重複內容、`$mission evolve compare` 比較版本。新模型推出時，Mission 不會自動改寫自己。

<a id="workflow"></a>
## 五種工作模式怎樣驗收？

模型設定決定由誰處理。工作模式決定交付甚麼、怎樣驗證和誰要覆核。

| 模式 | 適用工作 | 驗收重點 |
|---|---|---|
| `lite` | 局部、容易還原的修改 | 測試正常、異常及原有行為。低風險可註明自查。 |
| `full` | 跨功能修改、資料寫入、權限變更 | 測試整合、重試及復原，交由獨立人員覆核。 |
| `research` | 查證資料或數字 | 重開來源、核對日期和計算基準，再由另一人重算。 |
| `strategy` | 比較方案 | 用相同準則比較，改變假設，請另一人為落選方案提出理據。 |
| `investigate` | 追查故障原因 | 重現問題，排除其他原因。只批准查因時不修改程式。 |

**例子**　兩筆預約分別在 09:30 結束和 09:31 開始。驗收時要確認中間一分鐘仍然可用。若程式把它們合併，即使程式正常退出，這項驗收也失敗。

1. **實作**　確認範圍、正反例和停止條件後才開始。返修預設為零次。可以事前批准最多五次，跨階段累計。
2. **驗證**　保留每一版，分開記錄通過、跳過及失敗的測試。改動成品後重新驗證及覆核。
3. **覆核**　嚴格跨模型盲審要求不同模型家族。覆核者先看匿名成品及驗收要求，鎖定首稿後才看原測試結果。盲審及最高風險 R3 任務還要用另一套測試找反例。

`PASS` 表示指定範圍通過。`FAIL` 表示未達標。`BLOCKED` 表示欠缺必要條件。`NEEDS DECISION` 表示等待你決定。詳見[盲審程序](core/references/review.md)。

### Mission 如何配合 pstack？

[Lauren Tan 的 pstack](https://github.com/cursor/plugins/tree/main/pstack) 提供工程工作流程。Mission 按任務選用，例如用 `how` 追查現有流程、`blast-radius` 找受影響的功能、`tdd` 先寫可重現問題的測試。Strategy 可以直接比較選項。

在本機驗收的 pstack 0.15.51 中，Mission 登記了 60 個獨立 Skill 中的 17 個。五種模式直接提及 9 個，另有 1 個用於返修、7 個列入相容及後備對照。實際使用情況以任務紀錄為準。

[架構與流程圖（英文）](docs/architecture.md) · [工作流程與 24 個模組](docs/pstack-workflows.md) · [安裝 pstack](INSTALL.md#pstack) · [後備流程](core/references/fallback.md)

<a id="settings"></a>
## 設定與復原

在專案目錄執行第一行查看設定，第二行列出可用參數。設定儲存在 `~/.mission` 或 `MISSION_HOME` 指定的目錄。改動前請備份。

```sh
python -B core/scripts/preferences.py codex
python -B core/scripts/preferences.py --help
```

| 參數 | 選項和作用 |
|---|---|
| `--preference` | `balanced` 平衡、`economy` 節省用量、`quality` 質素優先、`custom` 自訂。自訂時加 `--weights 55 15 10 10 10`，依次為能力、熟悉度、穩定性、速度及成本，總和須為 100。 |
| `--pstack` | 指定獨立下載的 pstack 目錄，詳見[安裝步驟](INSTALL.md#pstack)。 |
| `--pstack-mode` | `auto` 預設，可按相容結果改用內置流程。`strict` 遇不相容就停。`builtin` 用內置流程。指定必須用 pstack 時仍須通過相容檢查。 |
| `--cost-display` | 新設定預設 `off`。`on-demand` 按要求估算，`detailed` 完成後顯示。舊值 `always` 仍受支援。估算和平台實扣分開，資料不足會標示未知。 |
| `--learning` · `--no-learning` | 開啟或關閉本機學習。預設開啟，核心規則的修改須另行批准。 |
| `--share` · `--public-data` · `--updates` | 分別控制跨專案共享、外部公開評測資料及更新檢查。預設關閉。用 `--no-share`、`--no-public-data`、`--no-updates` 關閉。 |

**中斷後**　先用 `status`，再用 `audit` 核對證據。Codex 的 `errored` 不能證明原席已退出。該席本輪不能繼續交付，請保留證據並暫停或停止。Mission 不會自動換人，也不保證關機後繼續執行。

**更新後需要還原**　受管理的安裝可用 `python -B installer/install.py restore codex --backup BACKUP_ID`。替換平台和備份編號。詳見[安裝與維護](INSTALL.md#maintenance)。解除安裝會保留設定和學習資料。

[私隱與安全](SECURITY.md) · [成本](core/references/cost.md) · [疑難排解](docs/troubleshooting.md) · [版本紀錄](CHANGELOG.md) · [貢獻](CONTRIBUTING.md)

[第一個任務](docs/getting-started.md) · [本機學習](docs/self-learning.md) · [評測限制](benchmarks/README.md)

## 授權

Mission 採用 [MIT 授權](LICENSE)。版權所有 © 2026 co-dream。pstack 是獨立專案，按[其授權條款](https://github.com/cursor/plugins/blob/main/pstack/LICENSE)使用。
