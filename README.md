[English](README.en.md) | **中文**

# 有谱 Reckoner

**有依据的判断，白纸黑字的验证（Forecast on the record）**

有谱 Reckoner 是一个**从自然语言问题出发**的宏观与地缘风险预测 skill。用户不需要先找
Polymarket 合约；系统会先定义事件，建立历史参考类，整理官方、物理、金融、结构与事件
证据，再给出带来源、可修订的分析师区间、情景路径和监测条件。预测市场只是可选证据通道，
合约规则、盘口、费用和收益分析仅在用户明确询问合约或交易时加载。

Codex skill 名为 `$youpu-reckoner`，Python 包名为 `youpu_reckoner`。

## 安装

仓库地址：<https://github.com/KaguraNanaga/youpu-reckoner>

### 让 Agent 自动安装（推荐）

对于支持从 GitHub 安装 skill 的 Agent，直接把下面这句话复制给它：

```text
请安装并使用这个 skill：https://github.com/KaguraNanaga/youpu-reckoner
```

安装完成后，新开一个任务并调用：

```text
使用 $youpu-reckoner 分析：未来六个月发生全球经济衰退的可能性。
```

### 手动安装到 Codex

```bash
git clone https://github.com/KaguraNanaga/youpu-reckoner.git ~/.codex/skills/youpu-reckoner
```

完成后重新打开 Codex，或新建一个任务，再使用 `$youpu-reckoner`。如果设置了
`CODEX_HOME`，请将目标目录改为 `$CODEX_HOME/skills/youpu-reckoner`。

### 其他 Agent 或本地检出

如果 Agent 需要一个本地 skill 目录，把目标路径替换成该 Agent 文档规定的 skills 目录：

```bash
git clone https://github.com/KaguraNanaga/youpu-reckoner.git /path/to/your-agent/skills/youpu-reckoner
```

仅需使用 Python 包时：

```bash
python3 -m pip install "git+https://github.com/KaguraNanaga/youpu-reckoner.git"
```

核心分析无需 API key。需要 NASA FIRMS、EIA 等增强数据源时，可在仓库目录中运行：

```bash
python3 scripts/setup_credentials.py --status
python3 scripts/setup_credentials.py
```

## 产品语言

- **开始研判**：提出新问题或处理尚未入账的草稿。
- **落子并记录**：仅在用户明确授权个人审计日志且写入成功后使用。
- **等待应验**：已经记录、仍待最终结果或仍有争议的判断。
- **应验复盘**：结果裁定后的评分、校准与事后复盘。

这四个词对应真实生命周期，不能当装饰性文案：没有写入台账的报告不能称为“落子”，尚未
裁定的预测不能称为“应验”。

## 核心架构

系统把分析拆成三层，禁止混成一个神秘数字：

| 层 | 输出 | 硬门槛 |
|---|---|---|
| L1 证据 | 参考类、官方/物理/金融/结构信号与可选市场报价 | 来源、方向、序数强度、对立解释、证伪条件与因子去重 |
| L2 分析师 | 带来源的合理区间、假设、敏感性、反例与许可状态 | `AnalystEstimate` + `AnalystPermit` |
| L3 决策（按需） | YES/NO 现金流、盈亏平衡、全区间收益下界和不交易区 | 仅在明确合约/交易请求下使用可执行价格、费用和深度 |

一个流动性很好的市场不一定能准确测量目标事件；一个定义清楚的合约也不一定值得交易。
所以执行质量不会再被混入“概率可信度”，手续费和资金成本也不会被伪装成概率修正。

## 结论等级

| 等级 | 可以说什么 |
|---|---|
| `calibrated_probability` | 仅限相关、样本外且通过门槛的 `CalibrationArtifact`；原始报价必须另列 |
| `market_quote_only` | 只报告市场报价及其限制，不称为客观概率 |
| `directional_only` | 只判断风险方向或情景一致性，不给事件百分比 |
| `abstain` | 说明为什么目标不可结算或证据无法识别概率 |

分析师自己的数值必须是区间，中心值可省略；必须带参考类、来源版本、假设、敏感性、竞争
解释和反证条件。没有通过校准时只能标记 `permitted_unvalidated`，不能借格式严谨冒充模型已
有效。市场报价和历史基准率之间的差，只是待解释的描述性差距，不自动等于投资 edge。

## 已实现模块

- `youpu_reckoner.targets`：自然语言问题、宽/基准/窄口径、精确观察期、地区、事件类型、可验证
  阈值、发生规则和裁定依据。
- `youpu_reckoner.signals`：八类证据通道、序数强度、因子去重标签、定性情景路径与默认报告。
- `youpu_reckoner.presentation`：10×10 百世界点阵、确定性风险判语、纯 SVG 分享卡、自包含 HTML、
  原生浏览器 PNG 导出和同名报告写出。
- `youpu_reckoner.assessment`：信息、结算、执行、校准四维门槛；结论等级与可交易性分离。
- `youpu_reckoner.snapshots`：原始响应不可变快照、请求/响应哈希、原子写入和离线回放。
- `youpu_reckoner.forecast_log`：SQLite 追加式事件日志、哈希链、审计/固定面板双通道。
- `youpu_reckoner.panel`：首次、+24h、T-180/90/30/7/1 和每日开放市场采样计划。
- `youpu_reckoner.calibration`：状态覆盖、Brier/log loss、Wilson 区间、按事件族聚类 bootstrap、
  sharpness、校准斜率/截距、样本外 `CalibrationArtifact`。
- `youpu_reckoner.bounds`：互斥完备集合的 overround、触价深度套利检查、Fréchet 界、嵌套事件
  单调性和跨合约定义等价检查。
- `youpu_reckoner.costs`：按时间记录的 Kalshi/Polymarket/静态费率、结算与资金成本现金流。
- `youpu_reckoner.estimate`：参考类、证据依赖、可审计理由、来源和分析师许可。
- `youpu_reckoner.decision`：基准率差距、YES/NO 全区间预期收益、maximin 下界和不交易区。

情景路径是判断脚手架，不是概率计算器。代码不提供把多个路径区间合成为目标概率的函数，
也不给证据分配数字权重。总区间必须作为带来源的 `AnalystEstimate` 直接披露。

多口径数字通过 `ScopeJudgment` 披露，并强制满足宽口径 ≥ 基准口径 ≥ 窄口径；散文中的裸区间
不会进入 Markdown、HTML 或 SVG。每次宏观分析可在 `.md` 旁生成同名离线 `.html`：桌面首屏左侧
解释结论与改判条件，右侧直接展示可导出的分享卡；窄屏则在结论之后、完整档案之前纵向展示卡片。
卡片保留精确观察期、地区、事件类型、可验证阈值、发生规则、判语、区间、10×10 百世界点阵、
许可状态、报告指纹和随图免责声明；事件口径必须完整换行，不得以省略号截断。改判指标留在
HTML 完整档案中。其后才是多口径区间仪、目标、证据、情景路径、触发与不确定性各节。可选
本地索引只绑定 `127.0.0.1`：

```bash
python3 scripts/serve_reports.py path/to/reports
```

生命周期投影不会被晚到快照覆盖，争议记录保持待跟进；YES/NO 同时稳健为正会转入套利检查，
而不是默认选择 YES。Polymarket 费用使用每个市场返回的 `rate + exponent + takerOnly` 曲线。

个人分析日志默认关闭，只有用户明确同意后才能以 `audit_enabled=True` 开启。固定市场面板用于
长期研究，与个人审计日志隔离。决策层只做 paper analysis，不下单、不建议 Kelly 或杠杆。

## 数据源

Provider 覆盖 Polymarket、Kalshi、FRED、BLS、Eurostat、UCDP、EIA/EIA bulk、OFAC、ECB、
纽约联储、UN Comtrade、UNHCR、HDX、NOAA HMS、NASA FIRMS、GDELT、ReliefWeb、Stooq、
Yahoo Finance、Deribit、美国财政部、CFTC、CoinGecko、SEC EDGAR、BIS、World Bank、CNN
Fear & Greed 和 CME FedWatch。

Provider 只负责取数和规范化，不证明预测有效。事件/人道/卫星/新闻源可以验证可观察事实，
不能因为来源多就当成独立“投票”。详见
[`references/providers.md`](references/providers.md) 和
[`references/data-sources.md`](references/data-sources.md)。

核心路径无需 API key。按需查看可选凭据：

```bash
python3 scripts/setup_credentials.py --status
python3 scripts/setup_credentials.py --source firms
```

不要把 secret 粘贴到对话或源码。向导不回显 secret，并以 `0600` 保存到本地凭据文件。优先
使用 UCDP 公共 CSV、FRED/EIA bulk、UNHCR、HDX、GDELT 和 NOAA HMS 等免 Key 路径。EIA
bulk 默认拒绝超过 100 MB 的下载，避免一次调用占用过多内存或磁盘；只有显式允许后才放宽。

## 研究日志与校准

```bash
python3 scripts/sample_market_panel.py --config panel.json --ledger forecasts.sqlite --dry-run
python3 scripts/resolve_forecasts.py --ledger forecasts.sqlite --resolutions resolutions.csv
python3 scripts/export_forecast_log.py --ledger forecasts.sqlite --output-dir export
python3 scripts/evaluate_forecasts.py export/evaluation.csv --split-date 2026-01-01
```

固定日期评估可以产生带数据哈希、切分哈希、模型版本、校准总体、独立事件数和 bootstrap 置信
区间的 artifact。默认发布门槛要求样本外、至少 100 个独立事件、ECE 上界不超过 5 个百分点，
且相对冻结基准的 Brier skill 下界大于零。手填的样本量和 ECE 标量不能解锁概率结论。

详细协议：

- [`SKILL.md`](SKILL.md)：完整执行流程和报告格式；
- [`references/contract-audit.md`](references/contract-audit.md)：仅在明确合约/交易意图时加载；
- [`references/methodology.md`](references/methodology.md)：证据、代理、合约逻辑与候选偏差；
- [`references/evaluation.md`](references/evaluation.md)：日志、切分、指标和校准 artifact；
- [`references/decision-and-ledger.md`](references/decision-and-ledger.md)：区间、现金流、决策和日志。

## 测试

```bash
python3 -m unittest discover -s tests
```

当前项目不内置足够大的已结算市场历史库。因此，即使工程管线已具备，在积累并通过特定领域、
期限、平台和模型版本的样本外验证以前，多数合约仍应保持 `market_quote_only`。这是诚实的限制，
不是需要用主观修正填掉的空白。

[`evals/behavioral_cases.json`](evals/behavioral_cases.json) 同时固化旧有合约门控和台海、衰退、
霍尔木兹、能源危机的 question-first 回归场景；[`evals/trigger_cases.json`](evals/trigger_cases.json)
覆盖宏观默认流、合约审计流以及不应触发的编程和闲聊请求。

## License

MIT © 2026 komako-workshop — see [LICENSE](LICENSE).
