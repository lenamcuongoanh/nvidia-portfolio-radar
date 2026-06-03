"""NVIDIA Portfolio Radar — 数据采集

从 universe.json 读取目标公司列表, 用 yfinance 拉:
- 当前价 / 市值 / 估值倍数
- 5 年历史日线 (用于详情页图表)
- 多时段表现 (1D/1W/1M/3M/6M/1Y/3Y/since first_disclosed)
- 基本面: 营收 / 增速 / 毛利 / 现金 / 负债
- 下次财报日 + 共识 EPS
- 同期对照: NVDA / SPY / 行业 ETF

输出: raw_data.json
"""
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yfinance as yf  # type: ignore

ROOT = Path(__file__).resolve().parent
UNIVERSE_PATH = ROOT / "universe.json"
RAW_PATH = ROOT / "raw_data.json"

BENCHMARKS = ["NVDA", "SPY"]
SECTOR_ETFS = {
    "Semiconductors": "SOXX",
    "AI Infrastructure": "SMH",
    "Software": "IGV",
    "Optical Networking": "SOXX",
    "Telecom Equipment": "IYZ",
    "Materials": "XLB",
    "Biotech AI": "IBB",
    "Conversational AI": "BOTZ",
    "Robotics": "BOTZ",
    "Medical AI": "IBB",
    "Connectivity Chips": "SOXX",
    "Data Center REIT": "VNQ",
    "Data Center Infrastructure": "XLU",
    "Enterprise Storage": "IGV",
    "Networking": "IGV",
    "Foundry": "SOXX",
}


def _safe_float(v):
    if v is None:
        return None
    try:
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except (TypeError, ValueError):
        return None


def fetch_one(ticker, first_disclosed):
    """每家公司富化"""
    print(f"  {ticker}: ", end="", flush=True)
    out = {"ticker": ticker}
    try:
        tk = yf.Ticker(ticker)

        # 基本信息
        info = tk.info or {}
        out["name"] = info.get("longName") or info.get("shortName")
        out["sector"] = info.get("sector")
        out["industry"] = info.get("industry")
        out["market_cap"] = _safe_float(info.get("marketCap"))
        out["enterprise_value"] = _safe_float(info.get("enterpriseValue"))
        out["pe_forward"] = _safe_float(info.get("forwardPE"))
        out["pe_trailing"] = _safe_float(info.get("trailingPE"))
        out["ps_ratio"] = _safe_float(info.get("priceToSalesTrailing12Months"))
        out["revenue_ttm"] = _safe_float(info.get("totalRevenue"))
        out["rev_growth_yoy"] = _safe_float(info.get("revenueGrowth"))
        out["gross_margin"] = _safe_float(info.get("grossMargins"))
        out["op_margin"] = _safe_float(info.get("operatingMargins"))
        out["cash"] = _safe_float(info.get("totalCash"))
        out["debt"] = _safe_float(info.get("totalDebt"))
        out["short_pct_float"] = _safe_float(info.get("shortPercentOfFloat"))
        out["beta"] = _safe_float(info.get("beta"))
        out["website"] = info.get("website")
        out["business_summary"] = (info.get("longBusinessSummary") or "")[:500]

        # 历史日线 (5 年)
        hist = tk.history(period="5y")
        if hist is not None and len(hist) > 0:
            closes = hist["Close"].tolist()
            dates = [d.strftime("%Y-%m-%d") for d in hist.index]
            volumes = [int(v) for v in hist["Volume"].tolist()]
            # 简化: 周采样保存 (5y * 252 = 1260 天太大, 周采样 ~260 点)
            sampled_idx = list(range(0, len(closes), 5))
            out["price_history"] = [
                {"d": dates[i], "c": round(closes[i], 2), "v": volumes[i]}
                for i in sampled_idx
            ]
            # 最新一天单独存
            last_close = closes[-1]
            out["price"] = round(last_close, 2)
            out["price_at"] = dates[-1]

            # 多时段表现
            perf = {}
            for label, days in [("1D", 1), ("1W", 5), ("1M", 21), ("3M", 63), ("6M", 126), ("1Y", 252), ("3Y", 756), ("5Y", 1260)]:
                if len(closes) > days:
                    perf[label] = round((closes[-1] / closes[-1 - days] - 1) * 100, 2)
                else:
                    perf[label] = None
            # since_first_disclosed
            if first_disclosed:
                anchor_date = None
                # parse "2026-Q1" => 2026-01-01, "2026-03" => 2026-03-01
                try:
                    if "Q" in first_disclosed:
                        y, q = first_disclosed.split("-Q")
                        m = {"1": "01", "2": "04", "3": "07", "4": "10"}.get(q, "01")
                        anchor_date = f"{y}-{m}-01"
                    else:
                        anchor_date = first_disclosed + "-01" if first_disclosed.count("-") == 1 else first_disclosed
                except Exception:
                    pass
                if anchor_date:
                    # 找日期 >= anchor_date 的第一个 close
                    for i, d in enumerate(dates):
                        if d >= anchor_date:
                            perf["since_invested"] = round((closes[-1] / closes[i] - 1) * 100, 2)
                            break
            out["performance"] = perf

        # 财报日历
        try:
            cal = tk.calendar
            if cal is not None and isinstance(cal, dict):
                ed = cal.get("Earnings Date")
                if ed and len(ed) > 0:
                    d0 = ed[0]
                    if hasattr(d0, "strftime"):
                        out["next_earnings"] = d0.strftime("%Y-%m-%d")
                eps_avg = cal.get("Earnings Average")
                if eps_avg is not None:
                    out["eps_consensus"] = _safe_float(eps_avg)
        except Exception:
            pass

        # 分析师目标价
        try:
            out["target_mean"] = _safe_float(info.get("targetMeanPrice"))
            out["target_high"] = _safe_float(info.get("targetHighPrice"))
            out["target_low"] = _safe_float(info.get("targetLowPrice"))
            out["recommendation"] = info.get("recommendationKey")
            out["analyst_count"] = info.get("numberOfAnalystOpinions")
        except Exception:
            pass

        print("✓")
    except Exception as e:
        print(f"✗ {type(e).__name__}: {str(e)[:80]}")
        out["_error"] = str(e)[:200]
    return out


def main():
    universe = json.loads(UNIVERSE_PATH.read_text())
    companies_meta = universe["companies"]
    print(f"[fetch] 拉 {len(companies_meta)} 家公司 + {len(BENCHMARKS)} 基准...")

    enriched = []
    for meta in companies_meta:
        data = fetch_one(meta["ticker"], meta.get("first_disclosed"))
        # 合并 universe 元数据
        data = {**meta, **data}  # data 字段覆盖, 但保留 thesis/investment_type 等
        # 但 universe 的 sector 是我们手填的, 比 yfinance 的更适合分类, 留 universe 的
        if meta.get("sector"):
            data["sector"] = meta["sector"]
        enriched.append(data)

    print(f"[fetch] 拉基准 {BENCHMARKS}...")
    benchmarks_data = {}
    for b in BENCHMARKS:
        try:
            tk = yf.Ticker(b)
            hist = tk.history(period="5y")
            if hist is not None and len(hist) > 0:
                closes = hist["Close"].tolist()
                dates = [d.strftime("%Y-%m-%d") for d in hist.index]
                sampled_idx = list(range(0, len(closes), 5))
                benchmarks_data[b] = [
                    {"d": dates[i], "c": round(closes[i], 2)}
                    for i in sampled_idx
                ]
                print(f"  {b}: ✓ {len(sampled_idx)} 点")
        except Exception as e:
            print(f"  {b}: ✗ {e}")

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "universe_size": len(enriched),
        "benchmarks": benchmarks_data,
        "companies": enriched,
    }
    RAW_PATH.write_text(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False))
    print(f"\n✅ 写入 {RAW_PATH} ({len(enriched)} 家)")


if __name__ == "__main__":
    main()
