# TWstock-py

A Taiwan stock research website built entirely in Python with Streamlit and Plotly.
For research and learning only; not investment advice.

**Website: https://si70531.github.io/TWstock-py/**
(Python runs in the browser with [stlite](https://github.com/whitphx/stlite); the first visit takes about 30 seconds to load.)

## Pages

| Page | What it does |
| --- | --- |
| 總覽 Overview | TAIEX, TX futures, TPEx, TE futures and four US indices with charts; futures / spot spread; market chips temperature (institutional investors and margin); gainers, losers, volume leaders; watchlist heat map; attention and disposition stocks; market turnover |
| 產業 Industry | Sector heat map, strength ranking, rotation (5-day vs 20-day sector index returns), valuation by industry, members of one industry |
| 籌碼 Chips | Institutional investors (market history, per-stock rankings, 10-day buying / selling streaks); margin and short totals and rankings; securities lending; futures institutional open interest; option put/call ratio and open interest by strike |
| 股票 Stocks | Watchlists 自選1–自選5 and strong stocks; screener with presets and saved conditions; monthly revenue ranking; concept groups; rankings; ex-dividend calendar |
| 個股分析 Stock | Candlesticks with MA5 / MA20 / MA60 and Bollinger Bands, volume, MACD / KD / RSI / bias; valuation, margin, institutional investors; deep data (revenue, statements, EPS, dividends, chips, PE river chart, shareholding distribution); dividend fill days; comparison chart; announcements; warrants; research tools |
| 持股與損益 Holdings | Holdings entered by hand with P/L after selling costs, allocation, concentration, estimated dividends, comparison with 0050, P/L calendar, correlation / beta / stress test, position sizing; simulated trading with orders matched on daily bars |
| 分析 / 復盤 | Today's market review (breadth, distribution, strongest and weakest industries) |
| 市場日曆 Calendar | Holidays, ex-dividend days, investor conferences and the user's own events, as a list or a month grid |
| 市場 Markets | ETF list with units and premium history, futures quotes, US market overview |
| 研究室 Lab | Technical scenarios, strategy backtest with in / out-of-sample split, time machine (10,000 bootstrap replays), peer comparison, DCF sensitivity, trade journal with derived rules, event calendar, 12 research prompts filled with the stock's data |
| 報酬預測模型 Return model | Machine-learning prediction of next-month returns (below) |
| 設定 Settings | Up / down colours, trading costs, backup and restore |

Features that need a server (accounts, cross-device sync, live intraday quotes, AI notes, LINE / Telegram alerts)
are not included; their places say 讀不到 with the reason.

## Return model

Predicts next-month stock returns (`y = return`) from the other columns (`x`) of the
[2000-2023 Taiwan stock monthly data](https://www.kaggle.com/datasets/chadchiu/2000-2023-taiwan-stock-monthly-data)
(`rank_port_ml_lagclose10_2000-2023.pickle`, read with `pd.read_pickle`).

1. **Split by time**: train on years up to 2018, test on 2019 onward (no look-ahead).
2. **Feature selection** on the training set only: F-test, mutual information, Lasso coefficients or random-forest importance; keep the top k.
3. **Walk-forward cross validation**: the training months are cut into consecutive blocks; each fold trains on the past and validates on the next block.
4. **Models**: linear regression, Ridge, Lasso, random forest, gradient boosting, neural network (MLP).
5. **Scores**: R², MSE, direction accuracy and IC (monthly rank correlation between predicted and actual returns).
6. **Backtest**: each month sort stocks into 10 groups by predicted return; long the top group, short the bottom group.

The same code (`twstock/ml.py`) runs on the website, in `python ml/train.py --data <pickle>` and in the Colab notebook `ml/final_project.ipynb`.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

What you enter (watchlists, holdings, simulated trades, journal, events, settings) is saved in `data/` locally,
and in the browser's storage on the website.

## Data

- TWSE daily reports (`www.twse.com.tw/rwd`): day quotes, PE / yield / PB, institutional investors, margin, lending,
  ex-dividend, attention / disposition stocks, holidays, sector indices, turnover.
- FinMind: daily prices of stocks, indices, futures and options, US stocks, stock list, monthly revenue,
  financial statements, dividends, PER history, shareholding. Set `FINMIND_TOKEN` for a higher request limit.
- This repo's data branches, written by the Python jobs in `tools/` on GitHub Actions:
  `tools/otc_list.py` (OTC and emerging stocks, every 10 minutes during trading) → `data` branch;
  `tools/daily.py` (warrants, ETF NAV, TDCC shareholding, investor conferences, buybacks, announcements) → `daily` branch.

When data cannot be read, the page says 讀不到 with the reason; it never shows old or made-up numbers.

## Layout

```
index.html                  the website: loads the Python files below into the browser
app.py                      navigation
views/                      one file per page
twstock/data.py             data loading (no Streamlit, also usable in Colab)
twstock/indicators.py       MA, EMA, RSI, MACD, KD, Bollinger Bands, bias
twstock/lab.py              trading costs, backtest, scenarios, time machine, DCF, journal, risk, simulated trading
twstock/ml.py               the return-model pipeline
twstock/parts.py            page parts shared by 個股分析 and 研究室
twstock/prompts.py          the 12 research prompts
twstock/store.py            saved user data (data/ locally, browser storage on the website)
twstock/ui.py               caching, formats and colours for the pages
tools/                      GitHub Actions data jobs (daily.py, otc_list.py)
ml/                         command-line and Colab versions of the return model
notebooks/                  Colab notebook: Plotly and Streamlit from the basics to this website
tests/                      offline tests of every page and of the pipeline
```

## Tests

```bash
python tests/test_app.py
```

The tests replace the data sources with stand-in data so they run offline; the website itself never uses it.
