[English](README.en.md) | **中文**

<div align="center">

# 有谱 Reckoner

**有依据的判断，白纸黑字的验证（Forecast on the record）**

一个敢对答案的预测工具。应不应验，都白纸黑字。

<img src="docs/images/share-card-taiwan.png" width="420" alt="有谱 Reckoner 百世界分享卡演示：100 个平行的观察期里，约 4–8 个会越过门槛">

<sub>界面演示 · 使用测试固件生成，不代表当前台海风险研判</sub>

</div>

---

## 它不做什么

问它“未来六个月台海会不会打起来”，它**不会**回你一个 3.27%。

常见的预测工具往往走向两个极端：一种把预测市场报价直接叫作“概率”；另一种让模型吐出一个
精确数字，再配上几段貌似合理的解释。两者的共同问题是：**数字来路不清，事后也很少对账。**

## 它做什么

面对同一个问题，有谱 Reckoner 会：

1. **先定义问题**——“打起来”究竟指全面进攻、武力封锁，还是有限冲突？它建立宽/基准/窄
   口径，并明确地区、观察期、事件类型、判定阈值、发生规则和不计入项；
2. **翻历史**——构建带分子、分母、纳入规则、时期和适用性限制的参考类，不把相似故事冒充
   同分布样本；
3. **摆证据**——官方评估、物理活动、金融定价、结构脆弱性与可选市场报价逐条列出方向、序数
   强度、对立解释和证伪条件；相关信号按共同因子去重，不许一件事投三张票；
4. **给区间**——例如 4%–8%，而不是伪精确点值。区间带来源、许可状态、假设、敏感性和完整
   理由链；缺少必要口径时，对象在代码层就无法构造；
5. **告诉你接下来核对什么**——哪些可观察信号应上调或下调判断，让新闻流变成可复查的清单；
6. **经授权后存档**——个人审计日志默认关闭。只有你明确同意，判断才写入追加式哈希链台账；
   它不是物理上删不掉，而是任何事后改写都能被完整性校验发现。

<div align="center">

<img src="docs/images/report-hero.png" width="820" alt="有谱 Reckoner 报告首屏演示：左侧结论与改判条件，右侧可导出的百世界分享卡">

<sub>报告首屏演示 · 使用测试固件生成，不代表当前台海风险研判</sub>

</div>

判语和 10×10 百世界点阵由区间确定性生成：措辞查表，不许渲染层即兴。分享卡是纯 SVG，可在
浏览器中导出 PNG；精确观察期、事件口径、“未经校准”徽章、报告指纹和免责声明都在图片内部，
转发时不会与判断分离。监测指标留在完整 HTML 档案中，不塞进分享图里截断展示。

## 和其他预测工具的区别

| | 常见预测工具 | 有谱 Reckoner |
|---|---|---|
| 输出 | 一个精确数字 | 一个署名区间，或诚实的“无法估计” |
| 数字来源 | 市场报价 ≈ 概率，或模型直接输出 | 分析师区间，强制披露来源、假设与许可状态 |
| 过程 | 黑盒 | 玻璃盒：证据、假设、对立解释、证伪条件全部摊开 |
| 事后 | 对的转发，错的沉默 | 经授权写入可验证台账，应不应验都能回查 |
| 拒答 | 很少 | `abstain` 是一等公民的合法输出 |

四个生命周期状态贯穿产品语言：**开始研判 → 落子并记录 → 等待应验 → 应验复盘**。这不是
装饰性文案：没写入台账的报告不许称“落子”，未裁定的预测不许称“应验”。

## 快速开始

把这句话直接交给支持 GitHub skill 安装的 Agent：

```text
请安装并使用这个 skill：https://github.com/KaguraNanaga/youpu-reckoner
```

或者手动安装到 Codex：

```bash
git clone https://github.com/KaguraNanaga/youpu-reckoner.git ~/.codex/skills/youpu-reckoner
```

安装后重新打开 Codex，或新建一个任务：

```text
使用 $youpu-reckoner 分析：未来六个月发生全球经济衰退的可能性。
```

其他 Agent 可把目标路径替换成其文档规定的 skills 目录。仅安装 Python 包：

```bash
python3 -m pip install "git+https://github.com/KaguraNanaga/youpu-reckoner.git"
```

核心分析**无需 API key**。每次分析可在 `.md` 旁生成同名、自包含、无外链的 `.html`。可选本地
报告索引只绑定 `127.0.0.1`：

```bash
python3 scripts/serve_reports.py path/to/reports
```

## 为什么不直接给一个数？

因为那个看似“能用”的数字，要么是别人的报价——里面混有风险溢价、费用、流动性与准入噪音；
要么是尚无资格声明的猜测。本工具把说话资格分成四级：

| 等级 | 可以说什么 |
|---|---|
| `calibrated_probability` | 仅当存在同领域、样本外且通过门槛的 `CalibrationArtifact`；手填样本量和 ECE 不能解锁 |
| `market_quote_only` | 只转述市场报价及其限制，不称为物理概率 |
| `directional_only` | 只判断风险方向或情景一致性，不给百分比 |
| `abstain` | 说明为什么问题尚不可结算或证据无法识别概率 |

分析师区间走独立许可通道（`AnalystEstimate` + `AnalystPermit`），未经校准就明确标记
`permitted_unvalidated`。情景路径是判断脚手架，不是计算器：代码不存在把路径区间合成为总概率
的函数，证据强度也不会被偷换成数字权重。市场报价与历史基准率的差，只是待解释的现象，不
自动等于投资机会。

## 诚实的限制

本仓库不内置足够大的已结算历史库。在特定领域、期限、平台和模型版本积累并通过样本外验证前，
多数市场声称仍应停在 `market_quote_only`，多数分析师区间仍标记 `permitted_unvalidated`。
**这是诚实的限制，不是用主观修正填掉的空白。** 这个工具有没有预测力，最终只能由台账和时间
回答。

它也不会下单、建议仓位或杠杆；决策层只做 paper analysis，且只有在用户明确询问合约或交易时
才加载。未获授权时，它不会把你的问题写入个人审计日志；长期研究用固定市场面板与个人日志严格
隔离。

## 出身

本项目源自 [komako-workshop 的原始项目](https://github.com/komako-workshop/digital-oracle)，
并保留 MIT 许可归属。后续架构把核心对象从“合约”改为“问题”，也不再把有效
市场假说当作默认前提：**没有人保证市场是对的，所以每一种概率声称都要出示资格。** 此后项目
经过多轮跨模型评审与真实使用反馈，逐步加入问题口径、参考类、证据去重、分析师许可、日志、
校准和呈现层门控。

名字里的“谱”，既是“心里有谱”的谱，也是棋谱、家谱的谱——成体系、可回查的记录。
Reckoner 取自 *dead reckoning*（看不见地标时依据已有信息推算位置）与 *day of reckoning*
（对账之日）。预测有谱，答案入谱。

## 技术细节

<details>
<summary><b>三层架构与门控</b></summary>

| 层 | 输出 | 硬门槛 |
|---|---|---|
| L1 证据 | 参考类、官方/物理/金融/结构信号与可选市场报价 | 来源、方向、序数强度、对立解释、证伪条件与因子去重 |
| L2 分析师 | 带来源的合理区间、假设、敏感性、反例与许可状态 | `AnalystEstimate` + `AnalystPermit` |
| L3 决策（按需） | YES/NO 现金流、盈亏平衡、全区间收益下界和不交易区 | 仅在明确合约/交易请求下使用可执行价格、费用和深度 |

执行质量不混入概率可信度；手续费和资金成本改变收益门槛，不伪装成概率修正。多口径数字通过
`ScopeJudgment` 披露并强制宽 ≥ 基准 ≥ 窄；散文中的裸区间不进入任何渲染产物。YES/NO 同时
稳健为正会转入套利检查，而不是默认选边。

</details>

<details>
<summary><b>模块清单</b></summary>

- `youpu_reckoner.targets`：自然语言问题、宽/基准/窄口径、精确观察期、地区、事件类型、阈值与发生规则
- `youpu_reckoner.signals`：八类证据通道、序数强度、因子去重、定性情景路径与默认报告
- `youpu_reckoner.presentation`：百世界点阵、确定性判语、纯 SVG 分享卡、自包含 HTML、原生 PNG 导出
- `youpu_reckoner.assessment`：信息/结算/执行/校准四维门槛，结论等级与可交易性分离
- `youpu_reckoner.snapshots`：不可变原始快照、请求/响应哈希、原子写入和离线回放
- `youpu_reckoner.forecast_log`：SQLite 追加式事件日志、哈希链、审计/面板双通道
- `youpu_reckoner.panel`：首次、+24h、T-180/90/30/7/1 与每日开放市场采样计划
- `youpu_reckoner.calibration`：Brier/log loss、Wilson 区间、聚类 bootstrap、sharpness 与样本外 artifact
- `youpu_reckoner.bounds`：overround、触价深度套利检查、Fréchet 界、嵌套单调性与合约等价检查
- `youpu_reckoner.costs`：带时间戳的 Kalshi/Polymarket/静态费率、结算与资金成本现金流
- `youpu_reckoner.estimate` / `decision`：可审计分析师区间与全区间纸面收益分析

</details>

<details>
<summary><b>数据源（27+ Provider，免 Key 优先）</b></summary>

Polymarket、Kalshi、FRED、BLS、Eurostat、UCDP、EIA/EIA bulk、OFAC、ECB、纽约联储、
UN Comtrade、UNHCR、HDX、NOAA HMS、NASA FIRMS、GDELT、ReliefWeb、Stooq、Yahoo Finance、
Deribit、美国财政部、CFTC、CoinGecko、SEC EDGAR、BIS、World Bank、CNN Fear & Greed、
CME FedWatch。

Provider 只负责取数和规范化，不证明预测有效；来源多不等于独立投票。增强数据源凭据通过本地
向导配置，不回显并以 `0600` 保存：

```bash
python3 scripts/setup_credentials.py --status
```

详见 [`references/providers.md`](references/providers.md) 与
[`references/data-sources.md`](references/data-sources.md)。

</details>

<details>
<summary><b>台账与校准闭环</b></summary>

```bash
python3 scripts/sample_market_panel.py --config panel.json --ledger forecasts.sqlite --dry-run
python3 scripts/resolve_forecasts.py --ledger forecasts.sqlite --resolutions resolutions.csv
python3 scripts/export_forecast_log.py --ledger forecasts.sqlite --output-dir export
python3 scripts/evaluate_forecasts.py export/evaluation.csv --split-date 2026-01-01
```

固定日期评估产出带数据哈希、切分哈希、模型版本、校准总体和 bootstrap 置信区间的 artifact。
默认发布门槛：样本外、至少 100 个独立事件、聚类 ECE 上界 ≤5pp，且相对冻结基准的 Brier
skill 置信下界 >0。

</details>

深读协议：[`SKILL.md`](SKILL.md) ·
[`references/contract-audit.md`](references/contract-audit.md)（仅显式合约意图加载） ·
[`references/methodology.md`](references/methodology.md) ·
[`references/evaluation.md`](references/evaluation.md) ·
[`references/decision-and-ledger.md`](references/decision-and-ledger.md)

## 测试

```bash
python3 -m unittest discover -s tests
```

[`evals/behavioral_cases.json`](evals/behavioral_cases.json) 固化结论门控与台海、衰退、极端天气、
霍尔木兹和能源危机的 question-first 回归；[`evals/trigger_cases.json`](evals/trigger_cases.json)
覆盖宏观/合约路由与不应触发的场景。

## License

MIT © 2026 komako-workshop — see [LICENSE](LICENSE).
