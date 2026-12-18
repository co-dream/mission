# Mission 2.4.0 點樣用 pstack？

**pstack 0.15.51 有 60 個獨立 Skill。Mission 登記 17 個，當中 9 個喺五個工作模式直接點名，1 個用於共用返修，7 個只列入相容及後備對照。餘下 43 個未登記。**

以 2026-12-18 PST 嘅本機版本為準。呢頁描述規則同觸發條件。一次任務實際用過邊個 Skill，要查該次操作紀錄。下文用上游短名，例如 `how` 對應 Codex `$pstack-how`、Claude Code `/pstack:how`、Gemini `/how`。

[五個模式](#modes) · [後備對照](#fallback) · [43 個未登記項目](#outside) · [24 個程式模組](#modules) · [覆查方式](#check)

## 由需求到交付

```mermaid
flowchart TD
  Q{交付物係咩？} -->|只問問題| D[Direct 直接回答]
  Q -->|要執行| P[選模式、評風險、定正反例及驗收條件]
  P --> U{方案已確認？}
  U -->|未| N[NEEDS DECISION]
  U -->|已確認| H[核對所需 Skill、權限、工具及額度]
  H -->|缺必要能力| X[BLOCKED]
  H -->|可按約定執行| A[A 實作或分析]
  A --> B[B 實測或核實]
  B --> C[C 覆核及反證]
  C -->|符合要求| F[按需要做 challenge 再交付]
  C -->|有錯且仍可返修| A
  C -->|返修用盡仍失敗| E[FAIL]
```

按[最終交付物](../core/references/routing.md)揀模式。Critical 沿用原模式加 R3 要求。Smart、Single、Manual、Hybrid 控制派工，唔會增加第六個工作模式。需要獨立覆核但欠合資格人選就停。盲審或 R3 要預先鎖定反證測試，覆核後再執行。詳見[契約](../core/references/core.md)、[風險](../core/references/risk.md)、[驗收](../core/references/verification.md)及[派工](../core/references/dispatch.md)。

<a id="modes"></a>
## 五個模式逐步睇

表內代碼格式係模式直接點名嘅 pstack 項目。「按需」及「獲批」表示有條件先用。原則類 Skill 提供判斷方法，引用原則本身唔足以證明已執行工具。

| 模式及用途 | A 做出候選結果 | B 驗證 | C 覆核與交付 |
|---|---|---|---|
| [Lite](../core/references/modes/lite.md) · 局部可逆修改 | 按需用 `how` 追入口、`blast-radius` 搵受影響功能。指定 TDD 或 bug 可低成本重現先用 `tdd`。 | 實測正常、錯誤、重設同舊行為。 | 低風險可另揀反例自查並註明。按風險或要求獨立覆核。交付試用及還原步驟。 |
| [Full](../core/references/modes/full.md) · 跨模組或持久化 | `architect` 比較設計。多個可行方案兼獲准並行先考慮 `arena`。用 `blast-radius` 查依賴，再拆步實作，符合條件先用 `tdd`。 | 原生建置、整合、回歸及實際操作。按需要測重試、並發、權限及復原。 | 獨立審查者用 `interrogate` 搵可重現反例。列版本、證據、缺口及還原方法。 |
| [Research](../core/references/modes/research.md) · 查證事實 | 列可推翻嘅假設，搜集原始資料並記錄來源、日期及限制。 | 重開來源、去重，按 `principle-explain-the-number` 核對分母、期間、地域、定義及偏差，再重算。 | 另一人獨立重算及搵最強反證。分開事實、推論、未知。 |
| [Strategy](../core/references/modes/strategy.md) · 比較決策 | 全段無直接點名 pstack。列可行選項，包括維持現狀及延後。 | 用同一標準改動敏感假設，搵出排序逆轉嘅臨界值。 | 獨立覆核者為落選方案辯護。交付首選、最小試行及停止條件。 |
| [Investigation](../core/references/modes/investigation.md) · 追查原因 | 先確認症狀，用 `how` 追現況、`why` 查歷史，列競爭假設。 | 控制變數，搵第一次偏離預期嘅位置。分開關聯同因果。 | 用另一個解釋挑戰結果。只獲批查因就交付證據及未知。另獲批修復先按 `principle-fix-root-causes` 轉 Lite 或 Full。 |

**例子**　用戶話「連按兩次，點解會多咗張訂單？」Investigation 先追按鈕、請求同寫入紀錄。如果只見到兩個請求，仍要查實際寫入幾次。查因授權到此為止。若另獲批改跨模組寫入邏輯，就轉 Full，比較防重設計，測連按、超時重試及重開，再由獨立審查者嘗試重現重複訂單。

**跨模式返修**　同一方法失敗兩次，停用該方法，按 `principle-attack-the-premise` 找出兩次嘗試共用嘅假設，換一個可以區分原因嘅實驗。錯結果返 A，漏測補反例再驗 B，改版重跑 B、C。返修預設 0 次，按批准總額跨段累計，最多 5 次。見[恢復規則](../core/references/recovery.md)。

Full 另提到 prototype、code-review，Investigation 提到 analytics、cro，Strategy 提到 pricing、offers、marketing-council。呢啲都唔計入 17 項。模擬反方亦唔代替獨立覆核。

<a id="fallback"></a>
## 另外 7 項喺邊度用？

以下項目喺 [hosts.py](../core/scripts/hosts.py) 有登記，[後備表](../core/references/fallback.md) 有列用途。五個模式同共用返修均無指定啟動時機，唔應該將佢哋畫成每次必經步驟。

| 已登記項目 | Mission 後備做法 |
|---|---|
| `in-your-own-words`、`reframe` | 重述目標、釐清歧義、確認範圍。 |
| `poteto-mode`、`figure-it-out`、`show-me-your-work` | 逐段鎖定版本，記錄分支、決定及重現指令。 |
| `principle-guard-the-context-window`、`principle-outcome-oriented-execution` | 保留交接摘要，寫明指標、停止條件及驗收證據。 |

[相容檢查](../core/scripts/compat.py) 會比對平台、布局、版本、入口名及 SKILL.md 雜湊。auto 不相容時可披露差異後用內置流程，strict 會阻擋依賴項，builtin 跳過上游。指定必須用上游而未能使用時，三種設定都要停。相容唔代表已登入、有額度或獲准派工。

<a id="outside"></a>
## 43 個未登記嘅獨立 Skill

以下係上游名稱減去 Mission 固定清單。即使其他 Skill 間接引用、用戶單獨啟用，或者 Mission 自己有近似做法，都唔會改變呢個差集。

| 分組 | 完整名稱 |
|---|---|
| 一般入口 A–P（13） | `automate-me`、`benchmark-checklist`、`bro`、`correct`、`create-formal-verification-skill`、`create-verification-skill`、`ketchup`、`ketchup-video`、`maintain-formal-verification-skill`、`maintain-verification-skill`、`make-bot-ui`、`no-comments`、`no-prose` |
| 一般入口 R–U（10） | `recall`、`reflect`、`setup-pstack`、`sharpen`、`statechart`、`swarm`、`teach`、`technical-writing`、`typescript-best-practices`、`unslop` |
| 原則 B–L（8） | `poteto-help`、`principle-boundary-discipline`、`principle-build-the-lever`、`principle-encode-lessons-in-structure`、`principle-exhaust-the-design-space`、`principle-experience-first`、`principle-foundational-thinking`、`principle-laziness-protocol` |
| 原則 M–P（6） | `principle-make-operations-idempotent`、`principle-migrate-callers-then-delete-legacy-apis`、`principle-minimize-reader-load`、`principle-model-the-domain`、`principle-never-block-on-the-human`、`principle-prove-it-works` |
| 原則 R–T（6） | `principle-redesign-from-first-principles`、`principle-separate-before-serializing-shared-state`、`principle-sequence-verifiable-units`、`principle-subtract-before-you-add`、`principle-test-behavior-not-implementation`、`principle-type-system-discipline` |

兩個容易混淆嘅例子。Mission 自有[狀態圖規則](../core/references/statechart.md)，唔等於調用 pstack 的 `statechart`。更新程式檢查 Gemini 的 `pstack-swarm` 路徑，亦唔表示派工會啟動 `swarm`。

**點解 Codex 會數到 44 個？** Codex adapter 1.2.1 有 61 個入口，當中 `pstack-sharpen` 同 `pstack-sharpie-rewrite-prompt-only-never-execute` 嘅 original 都係 `sharpen`。所以未登記入口有 44 個，按上游名稱去重後係 43 個。Claude Code 同 Gemini 各有 60 個入口，Gemini 的 `pstack-swarm` 按 `swarm` 計。

<a id="modules"></a>
## 24 個 Python 模組同 pstack 嘅關係

工作模式由 Markdown 指引主持人按條件讀取 Skill。以下首六個模組有明文提及 pstack，其餘 18 個負責 Mission 自身工作，未見直接指定 pstack Skill。表內按責任分組，同行唔代表先後次序。

| 原始碼 | 責任 |
|---|---|
| [hosts.py](../core/scripts/hosts.py) | 列固定 17 項，定位各平台入口及版本。 |
| [compat.py](../core/scripts/compat.py) | 核對 manifest，回報 compatible、builtin 或 blocked。 |
| [preferences.py](../core/scripts/preferences.py) | 讀取上游路徑及後備設定。 |
| [ranking.py](../core/scripts/ranking.py) | 缺可比較證據時保留合資格候選嘅 pstack 偏好次序。 |
| [release.py](../core/scripts/release.py) | 處理上游更新候選、快照及回退。Codex 更新交由 adapter 維護者。 |
| [help.py](../core/scripts/help.py) | 解釋相容選項。 |
| [mission.py](../core/scripts/mission.py)、[storage.py](../core/scripts/storage.py) | 控制任務階段、紀錄、鎖定及保存。 |
| [features.py](../core/scripts/features.py)、[regression.py](../core/scripts/regression.py)、[explore.py](../core/scripts/explore.py) | 查影響範圍及狀態圖、登記回歸、生成隔離測試操作。 |
| [execution.py](../core/scripts/execution.py)、[handback.py](../core/scripts/handback.py)、[identity.py](../core/scripts/identity.py)、[native_events.py](../core/scripts/native_events.py)、[context_guard.py](../core/scripts/context_guard.py) | 核對派工、交回結果、身份、退出事件及 Claude 會話。 |
| [evidence.py](../core/scripts/evidence.py)、[blind.py](../core/scripts/blind.py)、[challenge.py](../core/scripts/challenge.py) | 核實驗收合約、雙席盲審及反證。 |
| [coach.py](../core/scripts/coach.py)、[quality.py](../core/scripts/quality.py)、[evolve.py](../core/scripts/evolve.py) | 整理本機經驗、質素樣本及版本清單。 |
| [prices.py](../core/scripts/prices.py)、[billing.py](../core/scripts/billing.py) | 估算參考成本及核對用量收據。 |

<a id="check"></a>
## 維護者點樣覆查？

1. 以 Mission 2.4.0 原始碼 `1f55a9d` 同 [pstack 固定版本](https://github.com/cursor/plugins/tree/c6a1d764ee9eb0308ee099e17c04e566c76128b9/pstack) 為基準。從 [Codex](../core/compat/codex.json)、[Claude Code](../core/compat/cc.json)、[Gemini](../core/compat/gemini.json) 讀取 routes 鍵，確認全部等於 hosts.py 的 references()。2.4.0 用固定清單，單改說明文字唔會新增依賴。
2. 喺 repo 根目錄按已安裝平台執行以下唯讀檢查。今次三個平台都回報 compatible。檢查只覆蓋 17 個登記入口，未逐一執行全部工作流。

```sh
python -X utf8 -B core/scripts/compat.py codex --required
python -X utf8 -B core/scripts/compat.py cc --required
python -X utf8 -B core/scripts/compat.py gemini --required
```

3. 以下 Python 範例適用於原生 Codex 布局。讀取 adapter 清單，核對磁碟入口，再重算差集。其他平台可對照各自安裝根目錄嘅 `skills/*/SKILL.md`。

```python
import json
import os
from pathlib import Path

skills = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")) / "skills"
index = skills / "pstack-poteto-mode/references/codex/UPSTREAM.json"
entries = json.loads(index.read_text(encoding="utf-8"))["entries"]
assert {p.parent.name for p in skills.glob("pstack-*/SKILL.md")} == {e["name"] for e in entries}
upstream = {e["original"] for e in entries}
manifest = Path("core/compat/codex.json")
registered = set(json.loads(manifest.read_text(encoding="utf-8"))["routes"])
assert registered <= upstream
print(len(entries), len(upstream), len(registered), len(upstream - registered))
print(*sorted(upstream - registered), sep="\n")
```

4. 對照 [modes](../core/references/modes)、[recovery.md](../core/references/recovery.md) 同 [fallback.md](../core/references/fallback.md)，逐項核對階段及條件。若新版改名或拆分入口，先更新名稱映射再計數。
