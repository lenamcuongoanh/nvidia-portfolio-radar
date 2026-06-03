# 🟢 NVIDIA 投资雷达

私人工具: 追踪 NVIDIA 投资的所有美股上市公司 (13F 持仓 + 战略宣告 + 战略伙伴), 用本地 `claude -p` 走 Claude Max 订阅给每家公司"投资逻辑是否仍成立"评分, 辅助投资决策。

## 数据流

```
universe.json (curated list)
        ↓
fetch_data.py (yfinance: 价格 + 5y历史 + 基本面 + 财报)
        ↓
    raw_data.json
        ↓
score.py (claude -p per company: thesis_score + direction + catalyst + risk)
        ↓
build_site.py
        ↓
index.html (汇总看板) + c/{TICKER}.html (每家详情页)
        ↓
git push → Vercel auto-deploy
```

## 包含的公司类型

- **equity_13f**: NVIDIA 法定 13F 季度披露的持仓
- **strategic_announced**: 公开宣布的直接战略投资 (未必在 13F)
- **strategic_partner**: 深度战略伙伴 (持股不确定但生态绑定)
- **exited**: 已退出 (历史参考)

## 文件

- `universe.json` — 公司列表 + 投资元数据 (人工 curated)
- `fetch_data.py` — yfinance 行情/基本面富化
- `score.py` — `claude -p` 评分
- `build_site.py` — 生成 index.html + c/*.html
- `run_daily.sh` — 每日 launchd 调度
- `styles.css` — 站点样式
- `data.json` — 评分后数据 (前端用)

## 本地跑

```bash
python3 -m pip install -r requirements.txt
python3 fetch_data.py  # 5-10 分钟
python3 score.py       # 20 家 × 7 秒 ≈ 2-3 分钟
python3 build_site.py
open index.html
```

## 限制

- 13F 披露有 45 天延迟, NVIDIA 自己宣布的投资可能更新更快
- yfinance 偶尔抽风, 某些字段缺失会用占位符
- Claude Max 5h/200prompts 配额限制, 20-30 家公司一轮足够
- 仅供研究, 不构成投资建议
