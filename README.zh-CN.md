# Mission 2.4.0

[繁體中文](README.zh-HK.md) · [简体中文](README.zh-CN.md) · [English](README.md)

Mission 是供 Codex、Claude Code 和 Antigravity 使用的 Skill。你在对话中说明要完成的工作，Mission 会列出修改范围、验收条件和停止条件。你确认方案后，它才执行，并在交付时列出结果、证据和未完成的项目。

> **写在前面**：Mission 是向 [Lauren Tan（`@poteto`）](https://github.com/poteto) 和她的 [pstack](https://github.com/cursor/plugins/tree/main/pstack) 致敬而写的作品——她对结构化 AI 工作流的设计给了我很大启发。我本身并非专业软件工程师，这个 Skill 是在日常使用 AI 时边试边摸索做出来的，难免有不够专业或不够完善的地方，望大家多多包涵；也非常欢迎试用后提 Issue 指正或交流。

[开始使用](#start) · [设置模型](#models) · [命令表](#commands) · [工作流程](#workflow) · [设置与恢复](#settings) · [MIT](LICENSE)

![Mission v2.4.0 工作架构与流程图](https://github.com/co-dream/mission/releases/download/v2.4.0/mission-architecture-x.png)

<a id="start"></a>
## 开始使用

已安装的话，开一个新对话，输入下表的说明命令。每个平台只需要安装一次。

| 平台 | 设置代号 | 对话命令 | 完整名称 |
|---|---|---|---|
| Codex | `codex` | `$mission help` | `$codex-mission` |
| Claude Code | `cc` | `/mission help` | `/cc-mission` |
| Antigravity (Gemini) | `gemini` | `/mission help` | `/gemini-mission` |

**第一次使用**　准备 Python 3.10 或以上版本，登录要用的平台。如果已有源代码，直接在包含 `VERSION` 的目录执行最后两行。

```sh
git clone https://github.com/co-dream/mission.git
cd mission
python -B installer/install.py doctor
python -B installer/install.py setup
```

`doctor` 检查安装位置及已管理的文件。`setup` 每次设置一个平台。选择平台和模式，核对路径后才确认。遇到旧链接或自行修改的文件时先停止，保留原文件。详见[安装步骤](INSTALL.md)。

**第一个任务**　以下对话示例使用 Codex。Claude Code 和 Antigravity 请把 `$mission` 换成 `/mission`。在终端执行的 Python 命令不用加这个前缀。

> $mission plan 检查预约表。相邻的时段可以合并，相隔一分钟的时段要分开。先列出测试方法，暂时不要修改文件。

`plan` 只交方案。要开始执行，请另行提出执行要求，核对最新方案、可用额度和数据范围，再于下一轮确认。

<a id="models"></a>
## 一个模型或多个模型怎样设置？

先用 `$mission config` 看目前设置，再用 `$mission models` 查看本次可派工的模型。**平台**是你开启对话的工具。**模型**负责处理工作。**Agent** 是获派工作的独立席位，多个席位可能使用同一个模型。

| 使用情况 | 模式 | 可以控制什么 |
|---|---|---|
| 只用当前对话的模型 | `single` | 不派子 Agent。需要独立复核但无人可复核时，任务会停下。 |
| 同一平台有多个模型 | `smart` | 默认模式。按需要从本平台可用的候选者中选择，不保证同时使用多个模型。 |
| 指定同一平台的执行模型 | `manual` | 固定执行模型和推理强度。指定人选不可用就停止。 |
| 例如 Codex 实现，Claude 复核 | `hybrid` | 允许提出跨平台分工。每次仍要核对连接方式及取得批准。 |

**直接在对话中设置**　只用一个模型时，可以输入“$mission config 请把当前平台设为 Single，保存前先列出改动”。同一平台有多个模型时，把 Single 换成 Smart。批准后再次输入 `$mission config`，检查 `mode`。首次安装后请打开新对话。

### 在终端设置

在项目根目录执行符合你需求的命令。以下以 `codex` 为例。使用 Claude Code 时换成 `cc`，使用 Antigravity 时换成 `gemini`。各平台分开保存设置。

**只用一个模型**　例如只让目前模型检查一个函数。

```sh
python -B core/scripts/preferences.py codex --mode single
```

**同平台多模型**　让 Mission 按可用工具、权限、额度和偏好选择。以下命令也可用来取消跨平台模式。

```sh
python -B core/scripts/preferences.py codex --mode smart --preference balanced
```

**指定执行模型**　将 `gpt-example` 和 `low` 换成 `models` 列出的可用值。`codex` 在这一行出现两次，两处必须是同一平台。这个设置不会更换主持对话的模型。

```sh
python -B core/scripts/preferences.py codex --mode manual --manual codex/gpt-example/low
```

**跨平台复核**　先分别安装并登录两个平台。以下示例为两边启用 Hybrid。你也可以在各自的对话使用 `hybrid on`。

```sh
python -B core/scripts/preferences.py codex --mode hybrid
python -B core/scripts/preferences.py cc --mode hybrid
```

> $mission 请由 Codex 实现，Claude 独立盲审。只传匿名规格、程序和验收摘要。每边最多一个主持及一个子 Agent，原席可返修一次。先列出传输内容与额度，等我确认。

跨平台需要可信的传输方式，例如主持人核对后手动转交。Mission 不会自动登录另一个平台或购买额度。没有可用通道、模型身份证明或足够权限时，严格盲审会停止。用 `hybrid off` 返回 Smart。详见[跨平台设置](docs/hybrid.md)和[模型选择](docs/model-routing.md)。

<a id="commands"></a>
## 对话命令表

将下列命令接在平台前缀后面，例如 `$mission help models`。这些是对话要求。任务不明确时，请附上任务目录或识别码。

| 命令 | 用途和限制 |
|---|---|
| `help` · `help topics` · `help commands` | 显示入门说明、主题或命令清单。用 `help recovery` 查中断处理。 |
| `plan` | 列出方案及验收条件，暂不执行。 |
| `lite` · `full` · `research` · `strategy` · `investigate` 或 `investigation` | 指定下节的工作模式。也可以直接描述目标。 |
| `status` · `audit` | 前者查看最后进度、角色和 Agent ID。后者核对任务记录及证据。 |
| `pause` · `resume` · `stop` | 暂停并保留进度、核对后继续、终止任务。停止不会撤销已完成的修改。 |
| `review` | 只检查指定成品，列出问题和证据。需要修正时另行批准。 |
| `config` · `models` | 查看目前平台设置及可用人选。 |
| `hybrid on` · `hybrid off` | 提出启用跨平台模式或返回 Smart 的设置变更。 |
| `learning` | 附上任务目录查看本机经验及建议。 |
| `evolve` | 要求盘点、找出重复内容或比较版本。只交改善建议，保留原文件。 |
| `benchmark` | 先定题目、评分方法、模型和预算，获批后才评测。 |
| `cost` · `cost-status` · `cost-update` | 查看费用记录、离线检查价目、手动下载一次 OpenRouter 价目。只会在明确要求 `cost-update` 时更新。 |
| `doctor` · `setup` | 检查安装或设置一个平台。登录及模型额度要另外确认。 |
| `update Mission` · `uninstall` | 更新或移除受管理的安装。保留备份编号以便恢复。 |

例如用 `$mission help models` 查看模型说明。可查阅的主题如下。

`start` · `modes` · `progress` · `models` · `review` · `evolve` · `cost` · `learning` · `recovery` · `privacy` · `settings` · `pstack` · `advanced` · `faq`

用 `$mission evolve audit` 盘点源代码、`$mission evolve simplify` 查找重复内容、`$mission evolve compare` 比较版本。新模型发布时，Mission 不会自动改写自身。

<a id="workflow"></a>
## 五种工作模式怎样验收？

模型设置决定由谁处理。工作模式决定交付什么、怎样验证和谁要复核。

| 模式 | 适用工作 | 验收重点 |
|---|---|---|
| `lite` | 局部、容易还原的修改 | 测试正常、异常及原有行为。低风险可注明自查。 |
| `full` | 跨功能修改、数据写入、权限变更 | 测试整合、重试及恢复，交由独立人员复核。 |
| `research` | 查证数据或数字 | 重开来源、核对日期和计算基准，再由另一人重算。 |
| `strategy` | 比较方案 | 用相同准则比较，改变假设，请另一人为落选方案提出理据。 |
| `investigate` | 追查故障原因 | 重现问题，排除其他原因。只批准查因时不修改程序。 |

**例子**　两笔预约分别在 09:30 结束和 09:31 开始。验收时要确认中间一分钟仍然可用。若程序把它们合并，即使程序正常退出，这项验收也失败。

1. **实现**　确认范围、正反例和停止条件后才开始。返修默认为零次。可以事前批准最多五次，跨阶段累计。
2. **验证**　保留每一版，分开记录通过、跳过及失败的测试。改动成品后重新验证及复核。
3. **复核**　严格跨模型盲审要求不同模型家族。复核人先看匿名成品及验收要求，锁定首稿后才看原测试结果。盲审及最高风险 R3 任务还要用另一套测试找反例。

`PASS` 表示指定范围通过。`FAIL` 表示未达标。`BLOCKED` 表示欠缺必要条件。`NEEDS DECISION` 表示等待你决定。详见[盲审程序](core/references/review.md)。

### Mission 如何配合 pstack？

[Lauren Tan 的 pstack](https://github.com/cursor/plugins/tree/main/pstack) 提供工程工作流程。Mission 按任务选用，例如用 `how` 追查现有流程、`blast-radius` 找受影响的功能、`tdd` 先写可重现问题的测试。Strategy 可以直接比较选项。

在本机验收的 pstack 0.15.51 中，Mission 登记了 60 个独立 Skill 中的 17 个。五种模式直接提及 9 个，另有 1 个用于返修、7 个列入兼容及后备对照。实际使用情况以任务记录为准。

[架构与流程图（英文）](docs/architecture.md) · [工作流程与 24 个模块](docs/pstack-workflows.md) · [安装 pstack](INSTALL.md#pstack) · [后备流程](core/references/fallback.md)

<a id="settings"></a>
## 设置与恢复

在项目目录执行第一行查看设置，第二行列出可用参数。设置保存在 `~/.mission` 或 `MISSION_HOME` 指定的目录。改动前请备份。

```sh
python -B core/scripts/preferences.py codex
python -B core/scripts/preferences.py --help
```

| 参数 | 选项和作用 |
|---|---|
| `--preference` | `balanced` 平衡、`economy` 节省用量、`quality` 质量优先、`custom` 自定义。自定义时加 `--weights 55 15 10 10 10`，依次为能力、熟悉度、稳定性、速度及成本，总和须为 100。 |
| `--pstack` | 指定单独下载的 pstack 目录，详见[安装步骤](INSTALL.md#pstack)。 |
| `--pstack-mode` | `auto` 默认，可按兼容结果改用内置流程。`strict` 遇不兼容就停。`builtin` 用内置流程。指定必须用 pstack 时仍须通过兼容检查。 |
| `--cost-display` | 新设置默认 `off`。`on-demand` 按要求估算，`detailed` 完成后显示。旧值 `always` 仍受支持。估算和平台实扣分开，数据不足会标示未知。 |
| `--learning` · `--no-learning` | 开启或关闭本地学习。默认开启，核心规则的修改须另行批准。 |
| `--share` · `--public-data` · `--updates` | 分别控制跨项目共享、外部公开评测数据及更新检查。默认关闭。用 `--no-share`、`--no-public-data`、`--no-updates` 关闭。 |

**中断后**　先用 `status`，再用 `audit` 核对证据。Codex 的 `errored` 不能证明原席已退出。该席本轮不能继续交付，请保留证据并暂停或停止。Mission 不会自动换人，也不保证关机后继续执行。

**更新后需要还原**　受管理的安装可用 `python -B installer/install.py restore codex --backup BACKUP_ID`。替换平台和备份编号。详见[安装与维护](INSTALL.md#maintenance)。卸载会保留设置和学习数据。

[隐私与安全](SECURITY.md) · [成本](core/references/cost.md) · [故障排查](docs/troubleshooting.md) · [版本记录](CHANGELOG.md) · [贡献](CONTRIBUTING.md)

[第一个任务](docs/getting-started.md) · [本地学习](docs/self-learning.md) · [评测限制](benchmarks/README.md)

## 许可证

Mission 采用 [MIT 许可证](LICENSE)。版权所有 © 2026 co-dream。pstack 是独立项目，按[其许可条款](https://github.com/cursor/plugins/blob/main/pstack/LICENSE)使用。
