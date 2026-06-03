"""NVIDIA Portfolio Radar — Claude 投资逻辑评分

对每家公司, 喂关键数据给 claude -p, 输出:
- thesis_intact_score: 0-100, "英伟达投资逻辑是否还成立"
- direction: bullish / neutral / bearish
- confidence: high / medium / low
- key_catalyst: 一句话最近最重要催化剂
- key_risk: 一句话最大风险
- claude_summary: 3 行内中文综合判断
"""
import json
import math
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw_data.json"
OUT = ROOT / "data.json"

CLAUDE_BIN = "/Users/long/.local/bin/claude"
TIMEOUT_SEC = 120


PROMPT_TPL = """你是 NVIDIA 生态投资分析师, 专门跟踪 NVIDIA 投资的美股上市公司。基于下面这家公司的数据, 输出严格 JSON 评分。

公司: {name} ({ticker})
NVIDIA 投资类型: {investment_type}
NVIDIA 投资逻辑 (原始): {thesis}
首次披露: {first_disclosed}
投资金额 (USD): {investment_amount_usd}
行业分类: {sector}

当前股价: ${price}
市值: ${mkt_cap_b:.1f}B
营收 (TTM): ${rev_ttm_b:.2f}B
营收增速 YoY: {rev_growth_pct}%
毛利率: {gross_margin_pct}%
PE (forward): {pe_fwd}
PS (TTM): {ps}

多时段股价表现:
{perf_str}

分析师共识:
  目标价均值: {target_mean}
  评级: {recommendation}
  覆盖人数: {analyst_count}

下次财报: {next_earnings}

业务简介 (英文): {biz_summary}

请输出严格 JSON (无任何额外文本, 不要 markdown 代码块), 字段:
- thesis_intact_score: 0-100 整数, "NVIDIA 当初投资这家的逻辑现在是否仍成立"
- direction: "bullish" / "neutral" / "bearish"
- confidence: "high" / "medium" / "low"
- key_catalyst: 中文一句话 (≤50 字), 最近最重要的正面催化剂
- key_risk: 中文一句话 (≤50 字), 最大风险点
- claude_summary: 中文 (60-100 字), 综合判断 + 给龙哥的建议方向"""


def render_prompt(c: dict) -> str:
    perf = c.get("performance") or {}
    perf_lines = []
    for label in ["1D", "1W", "1M", "3M", "6M", "1Y", "3Y", "since_invested"]:
        v = perf.get(label)
        if v is not None:
            sign = "+" if v >= 0 else ""
            perf_lines.append(f"  {label}: {sign}{v}%")
    perf_str = "\n".join(perf_lines) if perf_lines else "  (数据不足)"

    def fmt(v, default="?", fmt_str=":,.1f"):
        if v is None:
            return default
        if isinstance(v, (int, float)):
            return format(v, fmt_str)
        return str(v)

    mkt_cap = c.get("market_cap") or 0
    rev = c.get("revenue_ttm") or 0
    rev_growth = c.get("rev_growth_yoy")
    gross_margin = c.get("gross_margin")

    return PROMPT_TPL.format(
        name=c.get("name") or c["ticker"],
        ticker=c["ticker"],
        investment_type=c.get("investment_type") or "?",
        thesis=c.get("thesis") or "?",
        first_disclosed=c.get("first_disclosed") or "?",
        investment_amount_usd=c.get("investment_amount_usd") or "?",
        sector=c.get("sector") or "?",
        price=c.get("price") or "?",
        mkt_cap_b=mkt_cap / 1e9 if mkt_cap else 0,
        rev_ttm_b=rev / 1e9 if rev else 0,
        rev_growth_pct=f"{rev_growth*100:.1f}" if rev_growth is not None else "?",
        gross_margin_pct=f"{gross_margin*100:.1f}" if gross_margin is not None else "?",
        pe_fwd=fmt(c.get("pe_forward"), fmt_str=".1f"),
        ps=fmt(c.get("ps_ratio"), fmt_str=".1f"),
        perf_str=perf_str,
        target_mean=fmt(c.get("target_mean"), fmt_str=".2f"),
        recommendation=c.get("recommendation") or "?",
        analyst_count=c.get("analyst_count") or "?",
        next_earnings=c.get("next_earnings") or "?",
        biz_summary=(c.get("business_summary") or "")[:300],
    )


def score_one(c: dict) -> dict:
    prompt = render_prompt(c)
    try:
        r = subprocess.run(
            [CLAUDE_BIN, "-p", prompt],
            capture_output=True, text=True, timeout=TIMEOUT_SEC,
        )
        out = r.stdout.strip()
        if "```" in out:
            for b in out.split("```"):
                b = b.strip()
                if b.startswith("json"):
                    b = b[4:].strip()
                if b.startswith("{"):
                    out = b
                    break
        s = json.loads(out)
        return {
            "thesis_intact_score": int(s.get("thesis_intact_score", 50)),
            "direction": str(s.get("direction", "neutral")),
            "confidence": str(s.get("confidence", "low")),
            "key_catalyst": str(s.get("key_catalyst", "")),
            "key_risk": str(s.get("key_risk", "")),
            "claude_summary": str(s.get("claude_summary", "")),
            "_ok": True,
        }
    except subprocess.TimeoutExpired:
        return {"_ok": False, "_err": "timeout"}
    except json.JSONDecodeError as e:
        return {"_ok": False, "_err": f"json_decode: {e}", "_raw": out[:300] if 'out' in dir() else ''}
    except Exception as e:
        return {"_ok": False, "_err": f"{type(e).__name__}: {str(e)[:200]}"}


def main():
    if not RAW.exists():
        print(f"❌ {RAW} 不存在, 先跑 fetch_data.py")
        return
    raw = json.loads(RAW.read_text())
    companies = raw["companies"]
    print(f"[score] {len(companies)} 家待评分")

    scored = []
    t0 = time.time()
    for i, c in enumerate(companies, 1):
        elapsed = time.time() - t0
        eta = (elapsed / i) * (len(companies) - i) if i > 0 else 0
        print(f"  [{i}/{len(companies)}] {c['ticker']} (累计 {elapsed:.0f}s, ETA {eta:.0f}s)")
        s = score_one(c)
        c["score"] = s
        scored.append(c)

    ok_n = sum(1 for c in scored if c["score"].get("_ok"))
    print(f"\n[score] 完成: {ok_n}/{len(scored)} 成功, 耗时 {time.time()-t0:.0f}s")

    out = {
        **{k: v for k, v in raw.items() if k != "companies"},
        "scored_at": datetime.now(timezone.utc).isoformat(),
        "scored_ok": ok_n,
        "companies": scored,
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=2, allow_nan=False))
    print(f"✅ 写入 {OUT}")


if __name__ == "__main__":
    main()
