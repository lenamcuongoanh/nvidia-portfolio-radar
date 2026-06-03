"""NVIDIA Portfolio Radar — 站点生成器

读 data.json, 生成:
- index.html (汇总看板)
- c/{TICKER}.html (每家详情页)
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from html import escape as e

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data.json"
INDEX_HTML = ROOT / "index.html"
COMPANIES_DIR = ROOT / "c"


def fmt_mc(n):
    if not n:
        return "—"
    if n >= 1e12:
        return f"${n/1e12:.2f}T"
    if n >= 1e9:
        return f"${n/1e9:.1f}B"
    return f"${n/1e6:.0f}M"


def fmt_pct(v, signed=True):
    if v is None:
        return "<span class='dim'>—</span>"
    cls = "pos" if v >= 0 else "neg"
    sign = "+" if signed and v >= 0 else ""
    return f"<span class='{cls}'>{sign}{v:.1f}%</span>"


def dir_class(d):
    return {"bullish": "tag-bull", "bearish": "tag-bear", "neutral": "tag-neutral"}.get(d, "tag-neutral")


def dir_label(d):
    return {"bullish": "看多", "bearish": "看空", "neutral": "中性"}.get(d, "中性")


def conf_label(c):
    return {"high": "高", "medium": "中", "low": "低"}.get(c, "?")


def itype_label(t):
    return {
        "equity_13f": "13F 持仓",
        "strategic_announced": "战略宣告",
        "exited": "已退出",
        "strategic_partner": "战略伙伴",
    }.get(t, t or "?")


def itype_color(t):
    return {
        "equity_13f": "tag-13f",
        "strategic_announced": "tag-strategic",
        "exited": "tag-exited",
        "strategic_partner": "tag-partner",
    }.get(t, "")


# ---------- INDEX ----------

INDEX_HEAD = """<!doctype html>
<html lang="zh-cn">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>🟢 NVIDIA 投资雷达 — 持仓与战略关系全景</title>
<link rel="stylesheet" href="styles.css" />
</head>
<body>
<header>
  <div class="title-line">
    <h1>🟢 NVIDIA 投资雷达</h1>
    <span class="subtitle">{universe_size} 家美股上市公司 · 持仓 + 战略 + Claude 评分</span>
  </div>
  <div class="meta">
    <span id="meta-time"></span>
    <span class="dim"> · 仅供研究, 不构成投资建议</span>
  </div>
</header>
"""

INDEX_NAV = """<nav class="anchor-nav">
  <a href="#dashboard">📊 汇总看板</a>
  <a href="#performance">📈 表现排行</a>
  <a href="#sectors">🏷 行业分布</a>
  <a href="#earnings">📅 财报日历</a>
  <a href="#table">📋 全持仓表格</a>
</nav>
"""


def build_index(data: dict) -> str:
    companies = data["companies"]
    gen_at = data.get("generated_at", "")[:19].replace("T", " ")

    # 聚合指标
    n_13f = sum(1 for c in companies if c.get("investment_type") == "equity_13f")
    n_strat = sum(1 for c in companies if c.get("investment_type") == "strategic_announced")
    n_exit = sum(1 for c in companies if c.get("investment_type") == "exited")
    n_partner = sum(1 for c in companies if c.get("investment_type") == "strategic_partner")
    total_known_amount = sum((c.get("investment_amount_usd") or 0) for c in companies)

    # 行业分布
    sectors = {}
    for c in companies:
        s = c.get("sector") or "Other"
        sectors[s] = sectors.get(s, 0) + 1
    sectors_sorted = sorted(sectors.items(), key=lambda x: -x[1])

    # 表现排行 (since_invested 优先, 没有就用 1Y)
    perf_sorted = sorted(
        [c for c in companies if c.get("performance")],
        key=lambda c: -(c["performance"].get("since_invested") or c["performance"].get("1Y") or -1000),
    )

    # 财报日历
    earnings_upcoming = sorted(
        [c for c in companies if c.get("next_earnings")],
        key=lambda c: c.get("next_earnings"),
    )[:15]

    parts = []
    parts.append(INDEX_HEAD.format(universe_size=len(companies)))
    parts.append(INDEX_NAV)
    parts.append('<main>')

    # ---- Section: Dashboard ----
    parts.append('<section id="dashboard" class="card-grid">')
    parts.append(f'''
      <div class="stat-card">
        <div class="stat-label">监测公司总数</div>
        <div class="stat-value">{len(companies)}</div>
        <div class="stat-sub">13F={n_13f} · 战略宣告={n_strat} · 战略伙伴={n_partner} · 已退={n_exit}</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">公开披露投资总额</div>
        <div class="stat-value">{fmt_mc(total_known_amount)}+</div>
        <div class="stat-sub">含 OpenAI $30B 之外的美股部分</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">数据更新</div>
        <div class="stat-value" style="font-size:14px">{e(gen_at)}</div>
        <div class="stat-sub">UTC · launchd 每天 06:30 刷新</div>
      </div>
    ''')
    parts.append('</section>')

    # ---- Section: Performance ----
    parts.append('<section id="performance">')
    parts.append('<h2>📈 表现排行 (按"自 NVIDIA 首次披露以来"涨幅)</h2>')
    parts.append('<div class="perf-grid">')
    for c in perf_sorted[:9]:
        p = c["performance"]
        since = p.get("since_invested")
        y1 = p.get("1Y")
        parts.append(f'''
          <a href="c/{e(c["ticker"])}.html" class="perf-card">
            <div class="perf-tk">{e(c["ticker"])}</div>
            <div class="perf-name">{e(c.get("name") or "")}</div>
            <div class="perf-stat"><span class="perf-label">自投资</span> {fmt_pct(since)}</div>
            <div class="perf-stat"><span class="perf-label">1Y</span> {fmt_pct(y1)}</div>
            <div class="perf-itype tag {itype_color(c.get("investment_type"))}">{itype_label(c.get("investment_type"))}</div>
          </a>
        ''')
    parts.append('</div>')
    parts.append('</section>')

    # ---- Section: Sectors ----
    parts.append('<section id="sectors">')
    parts.append('<h2>🏷 行业分布</h2>')
    parts.append('<div class="sector-row">')
    max_n = sectors_sorted[0][1] if sectors_sorted else 1
    for s, n in sectors_sorted:
        bar_pct = int(n / max_n * 100)
        parts.append(f'''
          <div class="sector-item">
            <div class="sector-name">{e(s)}</div>
            <div class="sector-bar"><span style="width:{bar_pct}%"></span></div>
            <div class="sector-n">{n}</div>
          </div>
        ''')
    parts.append('</div>')
    parts.append('</section>')

    # ---- Section: Earnings ----
    parts.append('<section id="earnings">')
    parts.append('<h2>📅 财报日历 (未来 15 家最近)</h2>')
    parts.append('<table class="mini-table"><thead><tr><th>财报日</th><th>代码</th><th>公司</th><th>共识 EPS</th><th>距今</th></tr></thead><tbody>')
    today = datetime.now(timezone.utc).date()
    for c in earnings_upcoming:
        try:
            d = datetime.strptime(c["next_earnings"], "%Y-%m-%d").date()
            days = (d - today).days
            day_str = f"{days} 天后" if days >= 0 else f"{-days} 天前"
        except Exception:
            day_str = ""
        eps = c.get("eps_consensus")
        parts.append(f'''
          <tr>
            <td>{e(c["next_earnings"])}</td>
            <td><a href="c/{e(c["ticker"])}.html">{e(c["ticker"])}</a></td>
            <td>{e(c.get("name") or "")}</td>
            <td>{f"${eps:.2f}" if eps is not None else "—"}</td>
            <td>{e(day_str)}</td>
          </tr>
        ''')
    parts.append('</tbody></table>')
    parts.append('</section>')

    # ---- Section: Full Table ----
    parts.append('<section id="table">')
    parts.append('<h2>📋 全持仓表格</h2>')
    parts.append('''
      <div class="filter-bar">
        <label>类型: <select id="f-type"><option value="all">全部</option>
          <option value="equity_13f">13F持仓</option>
          <option value="strategic_announced">战略宣告</option>
          <option value="strategic_partner">战略伙伴</option>
          <option value="exited">已退出</option>
        </select></label>
        <label>方向: <select id="f-dir"><option value="all">全部</option>
          <option value="bullish">看多</option>
          <option value="neutral">中性</option>
          <option value="bearish">看空</option>
        </select></label>
        <label>关键字: <input id="f-q" type="text" placeholder="代码/名称/行业" /></label>
      </div>
    ''')
    parts.append('<div class="table-wrap"><table id="grid"><thead><tr>')
    headers = [
        ("代码", "ticker"), ("公司", "name"), ("类型", "investment_type"), ("行业", "sector"),
        ("价格", "price"), ("市值", "market_cap"),
        ("1D", "perf_1d"), ("1M", "perf_1m"), ("3M", "perf_3m"), ("自投资", "perf_since"),
        ("评分", "score"), ("方向", "direction"), ("置信", "confidence"),
        ("Claude 综合判断", "summary"),
    ]
    for label, key in headers:
        parts.append(f'<th data-sort="{key}">{e(label)}</th>')
    parts.append('</tr></thead><tbody id="grid-body">')
    for c in companies:
        s = c.get("score") or {}
        if not s.get("_ok"):
            continue
        perf = c.get("performance") or {}
        parts.append(f'''
          <tr data-type="{e(c.get("investment_type") or "")}" data-direction="{e(s.get("direction") or "")}" data-search="{e((c.get("ticker") + " " + (c.get("name") or "") + " " + (c.get("sector") or "")).lower())}">
            <td class="symbol"><a href="c/{e(c["ticker"])}.html">{e(c["ticker"])}</a></td>
            <td>{e(c.get("name") or "")}</td>
            <td><span class="tag {itype_color(c.get("investment_type"))}">{itype_label(c.get("investment_type"))}</span></td>
            <td>{e(c.get("sector") or "—")}</td>
            <td class="num">${e(str(c.get("price") or "—"))}</td>
            <td class="num">{fmt_mc(c.get("market_cap"))}</td>
            <td class="num">{fmt_pct(perf.get("1D"))}</td>
            <td class="num">{fmt_pct(perf.get("1M"))}</td>
            <td class="num">{fmt_pct(perf.get("3M"))}</td>
            <td class="num">{fmt_pct(perf.get("since_invested"))}</td>
            <td class="num score-cell"><span class="score-bar"><span style="width:{s.get("thesis_intact_score", 0)}%"></span></span>{s.get("thesis_intact_score", 0)}</td>
            <td><span class="tag {dir_class(s.get("direction"))}">{e(dir_label(s.get("direction")))}</span></td>
            <td>{e(conf_label(s.get("confidence")))}</td>
            <td class="summary">{e(s.get("claude_summary", "")[:120])}</td>
          </tr>
        ''')
    parts.append('</tbody></table></div>')
    parts.append('</section>')

    parts.append('</main>')
    parts.append('<footer><span>NVIDIA 投资雷达 · launchd 自动刷新 · 仅供研究</span><span class="dim">© web-demos</span></footer>')
    parts.append('''<script>
(function(){
  const fType = document.getElementById("f-type");
  const fDir = document.getElementById("f-dir");
  const fQ = document.getElementById("f-q");
  const rows = Array.from(document.querySelectorAll("#grid-body tr"));
  const apply = () => {
    const t = fType.value, d = fDir.value, q = fQ.value.trim().toLowerCase();
    rows.forEach(r => {
      const okT = t === "all" || r.dataset.type === t;
      const okD = d === "all" || r.dataset.direction === d;
      const okQ = !q || r.dataset.search.includes(q);
      r.style.display = (okT && okD && okQ) ? "" : "none";
    });
  };
  fType.addEventListener("change", apply);
  fDir.addEventListener("change", apply);
  fQ.addEventListener("input", apply);
  // 简单排序
  document.querySelectorAll("th[data-sort]").forEach(th => {
    th.style.cursor = "pointer";
    let asc = false;
    th.addEventListener("click", () => {
      const i = Array.from(th.parentNode.children).indexOf(th);
      const sorted = rows.slice().sort((a, b) => {
        const av = a.children[i].innerText.replace(/[$,%+]/g, "").trim();
        const bv = b.children[i].innerText.replace(/[$,%+]/g, "").trim();
        const na = parseFloat(av), nb = parseFloat(bv);
        if (!isNaN(na) && !isNaN(nb)) return asc ? na - nb : nb - na;
        return asc ? av.localeCompare(bv) : bv.localeCompare(av);
      });
      asc = !asc;
      const tb = document.getElementById("grid-body");
      sorted.forEach(r => tb.appendChild(r));
    });
  });
})();
</script>''')
    parts.append('</body></html>')
    return "".join(parts)


# ---------- COMPANY DETAIL ----------

DETAIL_TPL = """<!doctype html>
<html lang="zh-cn">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{ticker} {name} — NVIDIA 投资雷达</title>
<link rel="stylesheet" href="../styles.css" />
<script src="https://unpkg.com/lightweight-charts@4.1.3/dist/lightweight-charts.standalone.production.js"></script>
</head>
<body class="detail">
<header>
  <div class="title-line">
    <h1>📡 <a href="../index.html" class="home-link">NVIDIA 投资雷达</a> · {ticker}</h1>
    <span class="subtitle">{name} · {sector}</span>
  </div>
  <div class="meta">
    <span class="tag {itype_color}">{itype_label}</span>
    <span class="dim">首次披露 {first_disclosed}</span>
    {amount_str}
  </div>
</header>

<main class="detail-main">

<section class="detail-hero">
  <div class="hero-left">
    <div class="hero-price">${price}</div>
    <div class="hero-changes">
      {hero_changes}
    </div>
  </div>
  <div class="hero-right">
    <div class="kv"><span>市值</span><span>{mkt_cap}</span></div>
    <div class="kv"><span>营收 (TTM)</span><span>{rev_ttm}</span></div>
    <div class="kv"><span>营收增速</span><span>{rev_growth}</span></div>
    <div class="kv"><span>毛利率</span><span>{gross_margin}</span></div>
    <div class="kv"><span>PE (forward)</span><span>{pe_fwd}</span></div>
    <div class="kv"><span>PS</span><span>{ps}</span></div>
    <div class="kv"><span>分析师目标价</span><span>{target_mean}</span></div>
    <div class="kv"><span>下次财报</span><span>{next_earnings}</span></div>
  </div>
</section>

<section class="detail-chart">
  <h2>📈 5 年股价 · 周采样 · 叠加 NVDA / SPY</h2>
  <div id="chart-container" style="height:360px;background:var(--bg-elev);border:1px solid var(--border);border-radius:8px"></div>
  <div class="chart-legend">
    <span class="leg leg-self">{ticker}</span>
    <span class="leg leg-nvda">NVDA</span>
    <span class="leg leg-spy">SPY</span>
    {anchor_marker}
  </div>
</section>

<section class="detail-claude">
  <h2>🤖 Claude 投资逻辑评分</h2>
  <div class="claude-card">
    <div class="claude-row">
      <div class="claude-big">{thesis_score}<span style="font-size:14px">/100</span></div>
      <div class="claude-tags">
        <span class="tag {dir_cls}">{dir_label}</span>
        <span class="conf">置信 {conf_label}</span>
      </div>
    </div>
    <div class="claude-summary"><strong>综合判断:</strong> {claude_summary}</div>
    <div class="claude-row claude-cr">
      <div><span class="cr-label">🟢 关键催化剂</span>{key_catalyst}</div>
      <div><span class="cr-label">🔴 关键风险</span>{key_risk}</div>
    </div>
  </div>
</section>

<section class="detail-thesis">
  <h2>🎯 NVIDIA 投资逻辑 (原始)</h2>
  <p class="thesis-text">{thesis_text}</p>
</section>

<section class="detail-biz">
  <h2>🏢 公司业务 (英文摘要)</h2>
  <p class="biz-text">{biz_summary}</p>
  {website_link}
</section>

</main>
<footer><a href="../index.html" class="home-link">← 返回看板</a><span class="dim">仅供研究, 不构成投资建议</span></footer>

<script>
const seriesData = {chart_data_json};
const anchorIdx = {anchor_idx};

const chartEl = document.getElementById("chart-container");
const chart = LightweightCharts.createChart(chartEl, {{
  layout: {{ background: {{ type: "solid", color: "#131826" }}, textColor: "#cbd5e1" }},
  grid: {{ vertLines: {{ color: "#1f2737" }}, horzLines: {{ color: "#1f2737" }} }},
  rightPriceScale: {{ borderColor: "#1f2737" }},
  timeScale: {{ borderColor: "#1f2737", timeVisible: false }},
  crosshair: {{ mode: 1 }},
  width: chartEl.clientWidth,
  height: 360,
}});

const addSeries = (data, color, opts = {{}}) => {{
  if (!data || !data.length) return null;
  const s = chart.addLineSeries({{ color, lineWidth: 2, ...opts }});
  s.setData(data.map(p => ({{ time: p.d, value: p.c }})));
  return s;
}};

addSeries(seriesData.self, "#6ee7b7");

// Benchmarks 归一化到 self 的起点 (好看相对走势)
const normalize = (data, ref) => {{
  if (!data || !data.length || !ref || !ref.length) return [];
  const start = ref[0].c;
  const dstart = data[0].c;
  return data.map(p => ({{ d: p.d, c: p.c / dstart * start }}));
}};

addSeries(normalize(seriesData.nvda, seriesData.self), "#10b981", {{ lineStyle: 2 }});
addSeries(normalize(seriesData.spy, seriesData.self), "#94a3b8", {{ lineStyle: 2 }});

// 标记 NVIDIA 首次披露日
if (anchorIdx !== null && anchorIdx >= 0 && seriesData.self[anchorIdx]) {{
  const lineSeries = chart.addLineSeries({{ color: "#fbbf24", lineWidth: 1, priceLineVisible: false, lastValueVisible: false }});
  const p = seriesData.self[anchorIdx];
  lineSeries.setData([{{ time: p.d, value: p.c }}, {{ time: seriesData.self[seriesData.self.length-1].d, value: p.c }}]);
}}

chart.timeScale().fitContent();

window.addEventListener("resize", () => {{
  chart.resize(chartEl.clientWidth, 360);
}});
</script>
</body></html>
"""


def build_detail(c: dict, benchmarks: dict) -> str:
    s = c.get("score") or {}
    perf = c.get("performance") or {}
    hist = c.get("price_history") or []

    # 4 个最重要时段
    hero_changes_parts = []
    for label_zh, key in [("1D", "1D"), ("1M", "1M"), ("3M", "3M"), ("自投资", "since_invested")]:
        v = perf.get(key)
        if v is not None:
            hero_changes_parts.append(f'<span class="hc-item"><span class="hc-label">{label_zh}</span> {fmt_pct(v)}</span>')
    hero_changes = "".join(hero_changes_parts) or '<span class="dim">数据不足</span>'

    # anchor index for the chart (when NVIDIA first disclosed)
    anchor_idx = -1
    first_disclosed = c.get("first_disclosed")
    if first_disclosed and hist:
        try:
            if "Q" in first_disclosed:
                y, q = first_disclosed.split("-Q")
                m = {"1": "01", "2": "04", "3": "07", "4": "10"}.get(q, "01")
                anchor = f"{y}-{m}-01"
            elif first_disclosed.count("-") == 1:
                anchor = first_disclosed + "-01"
            else:
                anchor = first_disclosed
            for i, p in enumerate(hist):
                if p["d"] >= anchor:
                    anchor_idx = i
                    break
        except Exception:
            anchor_idx = -1

    # Trim benchmarks to match dates
    nvda_full = benchmarks.get("NVDA") or []
    spy_full = benchmarks.get("SPY") or []
    if hist:
        start_date = hist[0]["d"]
        nvda_trimmed = [p for p in nvda_full if p["d"] >= start_date]
        spy_trimmed = [p for p in spy_full if p["d"] >= start_date]
    else:
        nvda_trimmed = []
        spy_trimmed = []

    chart_data = {
        "self": hist,
        "nvda": nvda_trimmed,
        "spy": spy_trimmed,
    }

    amount = c.get("investment_amount_usd")
    amount_str = f'<span class="dim"> · 投资金额 {fmt_mc(amount)}</span>' if amount else ""

    website = c.get("website")
    website_link = f'<p class="dim">官网: <a href="{e(website)}" target="_blank" rel="noopener">{e(website)}</a></p>' if website else ""

    anchor_marker = f'<span class="leg leg-anchor">NVIDIA 首次披露 ({e(first_disclosed)})</span>' if anchor_idx >= 0 else ""

    return DETAIL_TPL.format(
        ticker=e(c["ticker"]),
        name=e(c.get("name") or ""),
        sector=e(c.get("sector") or "—"),
        itype_color=itype_color(c.get("investment_type")),
        itype_label=itype_label(c.get("investment_type")),
        first_disclosed=e(c.get("first_disclosed") or "—"),
        amount_str=amount_str,
        price=e(str(c.get("price") or "—")),
        hero_changes=hero_changes,
        mkt_cap=fmt_mc(c.get("market_cap")),
        rev_ttm=fmt_mc(c.get("revenue_ttm")),
        rev_growth=fmt_pct(c.get("rev_growth_yoy") * 100 if c.get("rev_growth_yoy") is not None else None),
        gross_margin=fmt_pct(c.get("gross_margin") * 100 if c.get("gross_margin") is not None else None, signed=False),
        pe_fwd=f'{c.get("pe_forward"):.1f}' if c.get("pe_forward") else "—",
        ps=f'{c.get("ps_ratio"):.1f}' if c.get("ps_ratio") else "—",
        target_mean=f'${c.get("target_mean"):.2f}' if c.get("target_mean") else "—",
        next_earnings=e(c.get("next_earnings") or "—"),
        thesis_score=s.get("thesis_intact_score", "?"),
        dir_cls=dir_class(s.get("direction")),
        dir_label=dir_label(s.get("direction")),
        conf_label=conf_label(s.get("confidence")),
        claude_summary=e(s.get("claude_summary") or ""),
        key_catalyst=e(s.get("key_catalyst") or "—"),
        key_risk=e(s.get("key_risk") or "—"),
        thesis_text=e(c.get("thesis") or ""),
        biz_summary=e(c.get("business_summary") or ""),
        website_link=website_link,
        chart_data_json=json.dumps(chart_data, ensure_ascii=False),
        anchor_idx=anchor_idx if anchor_idx >= 0 else "null",
        anchor_marker=anchor_marker,
    )


def main():
    if not DATA.exists():
        print(f"❌ {DATA} 不存在")
        return
    data = json.loads(DATA.read_text())

    # Build index
    INDEX_HTML.write_text(build_index(data))
    print(f"✅ 写入 {INDEX_HTML}")

    # Build detail pages
    COMPANIES_DIR.mkdir(exist_ok=True)
    benchmarks = data.get("benchmarks", {})
    n = 0
    for c in data["companies"]:
        page = build_detail(c, benchmarks)
        (COMPANIES_DIR / f"{c['ticker']}.html").write_text(page)
        n += 1
    print(f"✅ 生成 {n} 个详情页 → {COMPANIES_DIR}/")


if __name__ == "__main__":
    main()
