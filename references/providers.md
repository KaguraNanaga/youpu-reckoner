# Provider API 速查

核心分析默认无需 API key：UCDP 可下载公开版本化 CSV，能源可走 FRED 或 EIA bulk，
人道数据可走 UNHCR/HDX/GDELT，美洲热异常可走 NOAA HMS。EIA v2、NASA FIRMS、
UCDP JSON API 和 ReliefWeb 只是可选增强；YahooPriceProvider 和 YFinanceProvider 需要
`pip install yfinance`。访问限制、替代关系和适用范围见
[`data-sources.md`](data-sources.md)。

## 首次运行凭据向导

先查看状态；输出只显示来源和是否已配置，不显示值：

```bash
python3 scripts/setup_credentials.py --status
```

只有确实需要某个增强端点时，才在用户自己的本机终端运行向导。可只配置一个来源：

```bash
python3 scripts/setup_credentials.py
python3 scripts/setup_credentials.py --source firms
```

默认配置文件为 `~/.config/youpu-reckoner/credentials.json`，权限为 `0600`。可用
`YOUPU_RECKONER_CONFIG_PATH` 更改位置。解析优先级为：构造函数显式参数、环境变量、
本机配置文件。

| 用途 | 环境变量 | 是否为秘密 |
|---|---|---|
| EIA API key | `YOUPU_RECKONER_EIA_KEY` | 是 |
| NASA FIRMS MAP_KEY | `YOUPU_RECKONER_FIRMS_KEY` | 是 |
| ReliefWeb approved appname | `YOUPU_RECKONER_RELIEFWEB_APPNAME` | 否 |
| UCDP access token | `YOUPU_RECKONER_UCDP_TOKEN` | 是 |
| SEC EDGAR contact email | `YOUPU_RECKONER_SEC_EMAIL` | 否 |

不要在聊天、代码、提交记录或日志中粘贴 secret。状态中的“未配置”均为可选项，
不代表 skill 不可用。替代顺序为：UCDP 公共 CSV → token API；FRED/EIA bulk → EIA v2；
UNHCR/HDX/GDELT → ReliefWeb；NOAA HMS（仅美洲覆盖）→ FIRMS（全球）。

```python
from youpu_reckoner import (
    PolymarketProvider, PolymarketEventQuery,
    KalshiProvider, KalshiMarketQuery,
    YahooPriceProvider, PriceHistoryQuery,   # pip install yfinance
    DeribitProvider, DeribitFuturesCurveQuery, DeribitOptionChainQuery,
    USTreasuryProvider, YieldCurveQuery, ExchangeRateQuery,
    FredProvider, FredSeriesQuery,
    BlsProvider, BlsSeriesQuery,
    EurostatProvider, EurostatQuery,
    UcdpProvider, UcdpCountryYearQuery,
    EiaBulkProvider, EiaBulkSeriesQuery,
    EiaProvider, EiaQuery,
    OfacProvider, OfacListQuery,
    EcbProvider, EcbSeriesQuery,
    NewYorkFedProvider, NewYorkFedRateQuery, NewYorkFedRepoQuery,
    UnComtradeProvider, UnComtradeQuery,
    FirmsProvider, FirmsAreaQuery,
    NoaaHmsProvider, NoaaHmsFireQuery,
    GdeltProvider, GdeltDocQuery,
    UnhcrProvider, UnhcrPopulationQuery,
    HdxProvider, HdxDatasetQuery,
    ReliefWebProvider, ReliefWebReportQuery,
    WebSearchProvider,
    CftcCotProvider, CftcCotQuery,
    CoinGeckoProvider, CoinGeckoPriceQuery, CoinGeckoMarketQuery,
    EdgarProvider, EdgarInsiderQuery, EdgarSearchQuery,
    BisProvider, BisRateQuery, BisCreditGapQuery,
    WorldBankProvider, WorldBankQuery,
    YFinanceProvider, OptionsChainQuery,      # pip install yfinance
    FearGreedProvider,
    CMEFedWatchProvider,
)
```

## PolymarketProvider

预测市场。搜索事件合约，获取原始市场报价和 orderbook；报价需经过相关历史校准后才能称为概率估计。

```python
p = PolymarketProvider()

# 搜索事件（slug_contains 很模糊，搜到后要按标题关键词二次过滤）
events = p.list_events(PolymarketEventQuery(
    slug_contains="russia",    # 模糊搜索
    limit=20,                  # 返回条数
    active=True,               # 仅活跃事件
    closed=False,              # 排除已关闭
))
# 返回 list[PolymarketEvent]
# event.title, event.slug, event.volume, event.markets
# market.question, market.yes_quote, market.outcomes
# market.yes_quote_basis  # outcome_price; preserve separately from bid/ask
# market.fees_enabled, market.fee_schedule
# fee_schedule.rate/.exponent/.taker_only/.rebate_rate/.complete
# yes_probability remains a backward-compatible alias; treat it as a raw quote.

# 按 slug 精确获取单个事件
event = p.get_event("russia-x-ukraine-ceasefire-by-march-31-2026")
# 返回 PolymarketEvent | None

# 获取 orderbook（需要 token_id，从 market.outcomes[i].token_id 获取）
book = p.get_order_book(token_id="...")
# book.best_bid, book.best_ask, book.spread
```

费用必须按市场读取。只有 `fees_enabled is False`，或 `fee_schedule_complete is True` 时，
才能把费用参数标为已知。计算平台费用时使用
`contracts * rate * (price * (1-price)) ** exponent`，并保存抓取时间与原始快照；不要从
类别名称硬编码费率或指数。Builder fee 是另一项按 notional 计算的附加费用。

## KalshiProvider

美国监管的事件合约市场。按 series/event ticker 组织。

```python
k = KalshiProvider()

# 列出市场（按 series_ticker 过滤）
markets = k.list_markets(KalshiMarketQuery(series_ticker="KXFED", limit=10))
# 返回 list[KalshiMarket]
# market.ticker, market.title, market.yes_quote, market.volume
# yes_probability remains a backward-compatible alias; treat it as a raw quote.

# 单个市场详情
market = k.get_market("KXFED-27APR-T4.25")

# 事件（包含多个阶梯式市场）
event = k.get_event("KXFED-27APR")
# event.markets -> 该事件下所有市场

# Orderbook
book = k.get_order_book("KXFED-27APR-T4.25", depth=10)
# book.best_yes_ask, book.best_no_ask
```

## YahooPriceProvider

全球价格历史。股票、ETF、外汇、商品、指数。**需要 `pip install yfinance`。**

```python
yahoo = YahooPriceProvider()

hist = yahoo.get_history(PriceHistoryQuery(
    symbol="GC=F",       # 见 symbols.md
    interval="m",        # d=日线 w=周线 m=月线
    limit=12,            # 最近 N 根 bar
))
# 返回 PriceHistory
# hist.bars -> list[PriceBar]
# bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume
# hist.latest -> 最新 bar
# hist.earliest -> 最早 bar
```

**符号命名规则（Yahoo Finance）：**
- 美股/ETF: `SPY`, `LMT`, `CCJ`, `ITA`
- 外汇: `EURUSD=X`, `USDJPY=X`, `USDCHF=X`
- 商品期货: `HG=F`, `NG=F`, `ZW=F`, `CL=F`, `BZ=F`
- 贵金属: `GC=F`（黄金）, `SI=F`（白银）
- 欧洲股票: `RHM.DE`, `BA.L`

## DeribitProvider

加密衍生品。期货 term structure、期权链、orderbook。

```python
d = DeribitProvider()

# 期货 term structure（contango/backwardation = 市场情绪）
ts = d.get_futures_term_structure(DeribitFuturesCurveQuery(currency="BTC"))
# ts.points -> list[DeribitFutureTermPoint]
# point.instrument_name, point.mark_price, point.basis_vs_perpetual, point.annualized_basis_vs_perpetual
# ts.perpetual() -> 永续合约数据

# 期权链（隐含波动率 = 市场预期波动范围）
chain = d.get_option_chain(DeribitOptionChainQuery(
    currency="BTC",
    expiration_label="27MAR26",  # 可选，不填取最近到期
))
# chain.strikes, chain.underlying_price, chain.atm_strike()

# Orderbook
book = d.get_order_book("BTC-PERPETUAL", depth=5)
# book.best_bid, book.best_ask, book.spread, book.mark_price, book.index_price
```

## USTreasuryProvider

美国国债收益率曲线 + 财政部汇率数据。

```python
t = USTreasuryProvider()

# 收益率曲线
snapshots = t.list_yield_curve(YieldCurveQuery(
    year=2026,
    curve_kind="nominal",   # nominal | real | bill | long_term
))
# 返回 list[YieldCurveSnapshot]，按日期排列
# snap.date, snap.points -> list[YieldPoint]
# point.tenor ("1M", "3M", "2Y", "10Y", "30Y"), point.value (百分比)

# 快捷方法
snap = t.latest_yield_curve(YieldCurveQuery(year=2026, curve_kind="nominal"))
y10 = snap.yield_for("10Y")  # -> float | None
spread = snap.spread("10Y", "2Y")  # -> float | None (百分比差)

# 盈亏平衡通胀 = nominal - real
nominal = t.latest_yield_curve(YieldCurveQuery(year=2026, curve_kind="nominal"))
real = t.latest_yield_curve(YieldCurveQuery(year=2026, curve_kind="real"))
breakeven_10y = nominal.yield_for("10Y") - real.yield_for("10Y")

# 汇率
rates = t.list_exchange_rates(ExchangeRateQuery(country=("China", "Japan")))
# 返回 list[ExchangeRateRecord]
# record.country, record.currency, record.exchange_rate
```

## FredProvider

圣路易斯联储 FRED 官方图表 CSV。无需 key，适合信用利差、金融压力和宏观时间序列。
它返回的是历史观测，不是预测。

```python
fred = FredProvider()
hy = fred.get_series(FredSeriesQuery(
    series_id="BAMLH0A0HYM2",  # US high-yield option-adjusted spread
    start_date="2025-01-01",
))
# hy.observations -> tuple[FredObservation, ...]
# observation.date, observation.value
```

常用系列：`BAMLH0A0HYM2`（高收益债 OAS）、`NFCI`（芝加哥联储金融条件）、
`STLFSI4`（圣路易斯联储金融压力）、`VIXCLS`（VIX 日收盘）、
`T10Y2Y`（10Y-2Y 利差）。检查 FRED 系列页面的来源、单位和版权说明。

## BlsProvider

美国劳工统计局 Public Data API v1。无需注册的单系列接口适合取得最近 CPI、就业和工资事实。

```python
bls = BlsProvider()
cpi = bls.get_series(BlsSeriesQuery("CUSR0000SA0", latest_only=True))
# cpi.observations -> tuple[BlsObservation, ...]
# point.year, point.period, point.value, point.latest, point.footnotes
```

常用系列：`CUSR0000SA0`（季调 CPI-U）、`LNS14000000`（失业率）、
`CES0000000001`（非农就业）、`CES0500000003`（私营非农平均时薪）。保留初值、修订值
和发布时间，避免前视偏差。

## EurostatProvider

Eurostat 免费 Statistics API。必须用筛选条件和 `last_time_period` 控制查询规模。

```python
eurostat = EurostatProvider()
hicp = eurostat.get_dataset(EurostatQuery(
    dataset_code="prc_hicp_manr",
    filters={"geo": "EA20", "coicop": "CP00", "unit": "RCH_A"},
    last_time_period=6,
))
# result.observations[i].coordinates, .labels, .value
```

Eurostat 只保留数据库的最新版本，不提供完整 vintage 历史；实时预测回测必须自行保存快照。

## UcdpProvider

Uppsala Conflict Data Program 的版本化冲突历史。默认下载公开 ZIP/CSV 并在本地筛选，
不需要 token；配置 token 后自动改用服务端过滤的 JSON API。它适合建立冲突基准率，
不是实时战争预言器。

```python
ucdp = UcdpProvider()  # no key; public versioned download
history = ucdp.get_country_years(UcdpCountryYearQuery(
    countries=("Ukraine", "Russia"),
    years=(2020, 2021, 2022, 2023, 2024, 2025),
    version="26.1",
))
# record.state_based, record.intrastate, record.interstate
# record.non_state, record.one_sided
# history.access_mode == "public_download" or "api"
```

## EiaBulkProvider 与 EiaProvider

优先用 FRED 获取常用 EIA 镜像系列；需要详细原始系列时使用无需 key 的 EIA bulk。
bulk ZIP 可能很大，先用 `list_datasets()` 选数据集，并尽量设置持久 `cache_dir`。Provider
默认先检查 Content-Length、流式下载并拒绝超过 100,000,000 bytes 的文件，防止一次调用
占满内存或磁盘。只有用户明确接受体积后才设置 `allow_large_downloads=True`；优先改用 FRED
镜像或 EIA v2 小查询。只有需要小响应、服务端 facets/filter 时才申请 key 使用 EIA Open
Data v2。

```python
bulk = EiaBulkProvider(cache_dir="./eia-cache")
datasets = bulk.list_datasets()
series = bulk.get_series(EiaBulkSeriesQuery(
    dataset_id="PET", series_id="PET.WCESTUS1.W",
))

eia = EiaProvider(api_key="...")
result = eia.get_data(EiaQuery(
    route="electricity/retail-sales",
    data_fields=("price",),
    facets={"stateid": "CO", "sectorid": "RES"},
    frequency="monthly",
    length=12,
))
# result.total, result.date_format, result.frequency, result.records
```

## OfacProvider

OFAC 当前 SDN 或 Consolidated XML。用于核实官方制裁名单和 program tag，不提供历史
变更序列，也不把制裁动作换算为事件概率。默认使用系统 `curl`，因为 SLS 在部分
Python/OpenSSL 环境会提前关闭 TLS 握手。

```python
ofac = OfacProvider()
entries = ofac.get_list(OfacListQuery(
    list_name="sdn", program="RUSSIA-EO14024", search="bank", limit=20
))
# entries.published_date, entries.entries[i].uid/.full_name/.programs

# 保存两个完整快照（不要加 limit），然后按稳定 UID 比较：
from youpu_reckoner import diff_ofac_lists
changes = diff_ofac_lists(previous_snapshot, entries)
# changes.added, changes.removed, changes.program_changes
```

## EcbProvider

ECB Data Portal 的 SDMX CSV 接口。`flow_ref` 和 `key` 必须使用对应 dataflow 的维度顺序。

```python
ecb = EcbProvider()
fx = ecb.get_series(EcbSeriesQuery(
    flow_ref="EXR", key="D.USD.EUR.SP00.A", last_n_observations=10
))
# observation.time_period, observation.value, observation.dimensions
```

## NewYorkFedProvider

纽约联储官方 Markets Data：参考利率分布、SOFR 成交量，以及 repo/reverse-repo 操作。

```python
nyfed = NewYorkFedProvider()
sofr = nyfed.get_reference_rates(NewYorkFedRateQuery("sofr", count=10))
repos = nyfed.get_repo_operations(NewYorkFedRepoQuery("all", "all", count=10))
# rate.percent_rate, rate.volume_billions, percentile fields
# operation.total_submitted, operation.total_accepted, counterparties
```

## UnComtradeProvider

UN Comtrade 无 key 的 public preview。适合验证查询和小规模结构性分析；大规模研究应申请
免费 subscription key，并处理分类版本、估算标记、修订和报告滞后。

```python
trade = UnComtradeProvider().get_preview(UnComtradeQuery(
    reporter_code=156, period="2023", flow_code="X",
    partner_code=0, commodity_code="TOTAL",
))
# record.primary_value, record.net_weight, record.is_reported/.is_aggregate
```

## FirmsProvider

全球查询使用 NASA FIRMS Area API，需要免费 MAP_KEY。只查美洲且 NOAA HMS 覆盖完整时，
优先使用无需 key 的 `NoaaHmsProvider`。两者返回的都是检测结果，不含起因、责任方或
军事属性判断。

```python
noaa = NoaaHmsProvider()
regional = noaa.get_fire_points(NoaaHmsFireQuery(
    date="2026-07-19", area="-110,30,-90,50",
))
# 只有 regional.coverage_complete 为 True 且 regional.truncated 为 False，
# 才能声称区域被完整覆盖

firms = FirmsProvider(map_key="...")
detections = firms.get_area(FirmsAreaQuery(
    source="VIIRS_NOAA20_NRT", area="30,20,50,40", day_range=3
))
# detection.latitude/.longitude/.acquisition_date/.confidence/.fire_radiative_power
```

## UnhcrProvider 与 HdxProvider

UNHCR 提供结构化的难民、寻求庇护者、无国籍者和境内流离失所人口；HDX 用来发现
公开人道数据集及下载资源。两者均无需 key。位移规模和数据集数量是后果/背景指标，
不能直接解释成冲突发生概率。

```python
population = UnhcrProvider().get_population(UnhcrPopulationQuery(
    year_from=2024, year_to=2025, origin="UKR", limit=100,
))

catalog = HdxProvider().search_datasets(HdxDatasetQuery(
    "Ukraine displacement", rows=10,
))
# 检查 dataset.license_title、last_modified、resources 和发布组织
```

## GdeltProvider

GDELT DOC 2.0 的文章检索和 `timelinevolraw` 报道强度。媒体量不是事件发生率。

```python
gdelt = GdeltProvider()
articles = gdelt.get_articles(GdeltDocQuery("Ukraine", timespan="1d"))
timeline = gdelt.get_timeline(GdeltDocQuery("Ukraine", timespan="1d"))
# articles.articles; timeline.series[i].points
```

## ReliefWebProvider

ReliefWeb v2 的编辑策展人道主义报告。自 2025-11 起必须使用预先批准的 `appname`。
由于申请入口可能不可用，它只能是可选增强；默认用 UNHCR/HDX 的结构化数据和 GDELT
的媒体发现，不得因 ReliefWeb 未注册而中止分析。

```python
reliefweb = ReliefWebProvider(app_name="your-approved-app")
reports = reliefweb.get_reports(ReliefWebReportQuery(text="Sudan", limit=20))
# report.title/.url/.countries/.sources/.disasters
```

## WebSearchProvider

网页搜索 + 页面抓取。DuckDuckGo HTML 搜索，零 API key。仅在没有官方 API、结构化
公共数据或稳定下载源时作为最后手段；HTML 结构漂移、限流和 CAPTCHA 都可能使结果
不完整或不可复现。

```python
web = WebSearchProvider()

# 搜索（返回摘要列表）
result = web.search("VIX index current level")
# 返回 WebSearchResult
# result.snippets -> tuple[WebSearchSnippet, ...]
# snippet.title, snippet.url, snippet.snippet
# result.text() -> 渲染为可读文本块

# 也可传 WebSearchQuery 控制结果数
from youpu_reckoner import WebSearchQuery
result = web.search(WebSearchQuery(query="US high yield OAS spread", max_results=3))

# 抓取页面正文
page = web.fetch_page("https://example.com/article")
# 返回 WebPageContent
# page.title, page.text, page.truncated
# 默认截断 8000 字符，可通过 WebPageQuery(url=..., max_chars=16000) 调整
```

## CftcCotProvider

CFTC 持仓报告。按报告交易者类别展示期货仓位；类别不等于“聪明钱”，仓位也可能反映套保、做市或跨期交易。

```python
cftc = CftcCotProvider()

# 拉取最近 COT 报告
reports = cftc.list_reports(CftcCotQuery(commodity_name="GOLD", limit=4))
# 返回 list[CftcCotReport]
# report.report_date, report.commodity, report.market_name
# report.mm_long, report.mm_short, report.mm_spread  (Managed Money)
# report.prod_long, report.prod_short                 (Producer/Merchant)
# report.swap_long, report.swap_short, report.swap_spread (Swap Dealer)
# report.open_interest
# report.mm_net  -> mm_long - mm_short (净投机仓位)
# report.prod_net -> prod_long - prod_short (净商业仓位)

# 不传 commodity_name 则返回所有商品的最新报告
reports = cftc.list_reports(CftcCotQuery(limit=20))
```

**常用 commodity_name：** `"GOLD"`, `"CRUDE OIL"`, `"NATURAL GAS"`, `"COPPER"`, `"S&P 500"`, `"WHEAT"`, `"CORN"`, `"SOYBEANS"`, `"EURO FX"`, `"JAPANESE YEN"`

## CoinGeckoProvider

加密货币现货数据。价格、市值、BTC dominance。

```python
cg = CoinGeckoProvider()

# 获取价格
prices = cg.get_prices(CoinGeckoPriceQuery(
    coin_ids=("bitcoin", "ethereum", "solana"),
    include_market_cap=True,
    include_24h_vol=True,
))
# 返回 list[CoinGeckoPrice]
# price.coin_id, price.price_usd, price.market_cap_usd
# price.volume_24h_usd, price.price_change_24h_pct

# 全球市场概览
g = cg.get_global()
# g.total_market_cap_usd, g.btc_dominance_pct, g.eth_dominance_pct
# g.market_cap_change_24h_pct, g.active_cryptocurrencies

# 市值排名列表
markets = cg.list_markets(CoinGeckoMarketQuery(per_page=10, page=1))
# 返回 list[CoinGeckoMarket]
# m.coin_id, m.symbol, m.name, m.current_price, m.market_cap
# m.market_cap_rank, m.total_volume, m.ath, m.atl
```

## EdgarProvider

SEC EDGAR 公告检索 + 内部人交易（Form 4）。

```python
edgar = EdgarProvider()

# 内部人交易（Form 4 减持/增持）
summary = edgar.get_insider_transactions(EdgarInsiderQuery(ticker="NVDA", limit=20))
# 返回 EdgarInsiderSummary
# summary.ticker, summary.company_name, summary.cik
# summary.total_form4_count
# summary.recent_form4s -> tuple[EdgarFiling, ...]
# filing.filing_date, filing.report_date, filing.accession_number

# 全文检索 SEC 公告
hits = edgar.search_filings(EdgarSearchQuery(
    query="artificial intelligence risk",
    forms="10-K",            # 可选：限定表格类型
    date_start="2025-01-01", # 可选
    date_end="2026-03-01",   # 可选
    limit=10,
))
# 返回 list[EdgarSearchHit]
# hit.entity_name, hit.file_date, hit.form_type, hit.description
```

## BisProvider

国际清算银行。央行政策利率 + 信贷/GDP 缺口。

```python
bis = BisProvider()

# 央行政策利率
rates = bis.get_policy_rates(BisRateQuery(
    countries=("US", "CN", "JP", "GB", "EU"),
    start_year=2020,
))
# 返回 list[BisPolicyRate]
# rate.country ("US"), rate.period ("2026-01"), rate.rate (5.5)

# 信贷/GDP 缺口（信用泡沫指标）
gaps = bis.get_credit_to_gdp(BisCreditGapQuery(
    countries=("US", "CN"),
    start_year=2015,
))
# 返回 list[BisCreditGap]
# gap.country, gap.period ("2025-Q3"), gap.gap_pct
# gap_pct > 10 = 信用过热警告（BIS 阈值）
```

**国家代码：** `"US"`, `"CN"`, `"JP"`, `"GB"`, `"EU"`, `"DE"`, `"KR"`, `"BR"`, `"IN"`, `"AU"`

## WorldBankProvider

世界银行。GDP、人口、贸易等发展指标。

```python
wb = WorldBankProvider()

# 获取指标数据
result = wb.get_indicator(WorldBankQuery(
    indicator="NY.GDP.MKTP.CD",  # GDP (current US$)
    countries=("US", "CN", "JP"),
    date_range="2015:2025",
    per_page=500,
))
# 返回 WorldBankResult
# result.indicator_id, result.indicator_name
# result.points -> tuple[WorldBankDataPoint, ...]
# point.country_code, point.country_name, point.date, point.value
# 注意：最新年份 value 可能为 None（数据尚未发布）
```

**常用指标 ID：**
- `NY.GDP.MKTP.CD` — GDP (current US$)
- `NY.GDP.MKTP.KD.ZG` — GDP growth (annual %)
- `FP.CPI.TOTL.ZG` — Inflation, consumer prices (annual %)
- `NE.TRD.GNFS.ZS` — Trade (% of GDP)
- `BN.CAB.XOKA.CD` — Current account balance (BoP, current US$)
- `SP.POP.TOTL` — Population, total

## YFinanceProvider

US 股票期权链 + Black-Scholes Greeks。**需要 `pip install yfinance`。**

```python
yf = YFinanceProvider()

# 列出所有到期日
exps = yf.get_expirations("SPY")
# 返回 OptionsExpirations
# exps.ticker, exps.expirations -> tuple[str, ...]

# 获取期权链（自动计算 Greeks）
chain = yf.get_chain(OptionsChainQuery(
    ticker="SPY",
    expiration="2026-04-17",  # 不填则取最近到期日
    risk_free_rate=0.045,     # 无风险利率，默认 4.5%
    compute_greeks=True,      # 默认 True
))
# 返回 OptionsChain
# chain.ticker, chain.expiration, chain.underlying_price
# chain.calls -> tuple[OptionContract, ...]
# chain.puts  -> tuple[OptionContract, ...]

# OptionContract 字段：
# c.contract_symbol, c.option_type ("call"/"put"), c.expiration
# c.strike, c.last_price, c.bid, c.ask, c.mid
# c.volume, c.open_interest, c.implied_volatility, c.in_the_money
# c.greeks -> OptionGreeks | None
#   greeks.delta  (Black-Scholes 风险敏感度，不是现实世界 ITM 概率)
#   greeks.gamma  (delta 对标的价格的敏感度)
#   greeks.theta  (每日时间衰减)
#   greeks.vega   (IV 每变 1% 的价格变化)

# 便捷属性
chain.atm_strike                # ATM 行权价
chain.atm_call                  # ATM call 合约
chain.atm_put                   # ATM put 合约
chain.atm_iv                    # ATM 隐含波动率
chain.implied_move()            # 市场隐含波动幅度（ATM straddle / 标的价）
chain.put_call_volume_ratio     # 看跌/看涨成交量比
chain.put_call_oi_ratio         # 看跌/看涨持仓量比
chain.total_volume              # 总成交量
chain.total_open_interest       # 总持仓量
chain.max_pain()                # 最大痛点行权价

# 独立使用 Black-Scholes Greeks
from youpu_reckoner import black_scholes_greeks
g = black_scholes_greeks(S=150, K=145, T=0.1, r=0.045, sigma=0.25, option_type="call")
# g.delta, g.gamma, g.theta, g.vega
```

**分析约束：**
- delta 是给定模型和风险中性假设下的价格敏感度，不能直接当作现实概率。
- put/call ratio 会受到套保、价差组合和市场结构影响，不使用固定阈值直接下结论。
- `implied_move()` 是由期权价格导出的风险中性波动尺度，不是方向预测。
- 比较 IV 与同期限实现波动率时，必须使用样本外规则并计入波动率风险溢价。
- `max_pain` 只作为描述性统计；没有相关样本外证据时不赋予预测权重。
- IV skew 反映相对定价和风险溢价，不能唯一识别“恐惧”。

## FearGreedProvider

CNN Fear & Greed Index。7 个价格信号的加权合成，不是观点聚合。

```python
fg = FearGreedProvider()

snap = fg.get_index()
# 返回 FearGreedSnapshot
# snap.score          # 0-100 (0=Extreme Fear, 100=Extreme Greed)
# snap.rating         # "Extreme Fear", "Fear", "Neutral", "Greed", "Extreme Greed"
# snap.timestamp      # ISO timestamp
# snap.previous_close # 前一交易日收盘值
# snap.one_week_ago   # 一周前
# snap.one_month_ago  # 一个月前
# snap.one_year_ago   # 一年前
```

**7 个组成信号：** 股票价格动量（S&P 500 vs 125日均线）、股票价格强度（52周新高/新低）、股票价格波幅（VIX）、Put/Call期权比率、垃圾债需求（高收益vs投资级利差）、市场波动率（VIX偏离度）、避险需求（股票vs债券收益率差）

## CMEFedWatchProvider

CME FedWatch 利率期货隐含概率。从 30 天联邦基金利率期货价格推算。

```python
fw = CMEFedWatchProvider()

meetings = fw.get_probabilities()
# 返回 list[FedMeetingProbability]
# m.meeting_date          # e.g. "2026-05-07"
# m.current_target_low    # e.g. 4.25
# m.current_target_high   # e.g. 4.50
# m.probabilities         # tuple[FedRateProb, ...]
#   p.target_low, p.target_high  # e.g. 4.00, 4.25
#   p.probability                # 0.0 to 1.0
```

**注意：** CME endpoint 可能偶尔不可用。如果失败，可用 Kalshi `KXFED` 系列作为备选获取利率概率。
