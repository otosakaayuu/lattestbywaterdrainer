# Holla Bitches
> thx me latter by otosakayuu

A free, static dashboard for world news, markets and macro, rebuilt automatically by GitHub Actions.

**Live:** https://otosakaayuu.github.io/lattestbywaterdrainer/

## What is inside
| Tab | Contents |
|---|---|
| Today | Price cards, lead story, prediction odds, story timelines, news map, all news |
| Markets | Hyperliquid heatmap and line charts, Kalshi and Polymarket board, screener, exchange prices |
| Macro | Asset bias from FRED indicators, yield curve, Bitcoin vs M2 |
| Outlook | Market regime, asset class view, Fear and Greed, ETF trading value, on-chain data |

## How it works
`build.py` collects feeds and data, then writes a static site to `public/`.
`.github/workflows/deploy.yml` runs it on every push and hourly, and publishes to GitHub Pages.
Live panels are fetched by the visitor's browser.

## Run it locally
    pip install -r requirements.txt
    python build.py
    python -m http.server -d public 8000

## Set up your own copy
1. Fork or upload these files to a public repository.
2. Open **Settings > Pages** and set **Source** to **GitHub Actions**.
3. Open **Actions**, choose **Update situs**, then **Run workflow**.

## Data sources
Publisher RSS feeds (BBC, Al Jazeera, The Guardian, NYT, NPR, DW, CNBC, Federal Reserve, ECB and more), FRED, Yahoo Finance, Hyperliquid, Kalshi, Polymarket, Binance, OKX, Bybit, Coinbase, DexScreener, DefiLlama, CoinGecko, mempool.space, alternative.me and world-atlas.

## Limits
- News tone, topic notes, asset bias and market regime are simple rules, not forecasts.
- Some sources are unofficial or rate limited and can fail. Some may be blocked on certain networks.
- Headlines and excerpts belong to their publishers.
- Nothing here is investment advice If you lose your money, go fuck yourself, it’s on you.
