# TWstock-py

A Taiwan stock research website built entirely in Python with Streamlit.

**Website: https://si70531.github.io/TWstock-py/**
(Python runs in the browser with [stlite](https://github.com/whitphx/stlite); the first visit takes about 30 seconds to load.)
For research and learning only; not investment advice.

## Pages

| Page | What it does |
| --- | --- |
| 總覽 (Overview) | TAIEX and TPEx with six-month charts, institutional investors' daily net buy/sell, top gainers / losers / volume of listed stocks |
| 股票 (Watchlists) | Five watchlists: add and remove stocks, latest close and change, open a stock |
| 個股分析 (Stock) | Candlestick chart with MA5 / MA20 / MA60 and Bollinger Bands, volume, MACD / KD / RSI / bias, PE / yield / PB, institutional investors |
| 選股 (Screener) | Filter listed stocks by PE, dividend yield, PB, volume, price, daily change and industry; export CSV |
| 報酬預測模型 (Return model) | Predict next-month stock returns with machine learning: feature selection, walk-forward cross validation, six models, decile long-short backtest, model stock picks |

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

The same code (`twstock/ml.py`) runs in three places:

- the 報酬預測模型 page of the website,
- `python ml/train.py --data <pickle>` (prints tables, saves CSV and PNG to `ml/output/`),
- the Colab notebook `ml/final_project.ipynb` (downloads the dataset with `kagglehub`).

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

Put the dataset in `data/` (it is not committed) or upload it on the 報酬預測模型 page.
On the website, upload the dataset on that page; watchlists are kept in the browser.

## Data

TWSE open API (day quotes, PE / yield / PB of listed stocks) and FinMind (daily prices of any stock or index, stock list, institutional investors).
FinMind works without a token with a request limit; set the environment variable `FINMIND_TOKEN` for more requests.
When data cannot be read, the page says 讀不到 with the reason; it never shows old or made-up numbers.

## Layout

```
index.html             the website: loads the Python files below into the browser
app.py                 navigation
views/                 one file per page
twstock/data.py        data loading (no Streamlit, also usable in Colab)
twstock/indicators.py  MA, EMA, RSI, MACD, KD, Bollinger Bands, bias
twstock/ml.py          the return-model pipeline
twstock/ui.py          caching, formats and colours for the pages
twstock/watchlist.py   the five watchlists (data/watchlists.json)
ml/train.py            command-line version of the model page
ml/final_project.ipynb Colab notebook for the return model
notebooks/plotly_streamlit.ipynb  Colab notebook: Plotly and Streamlit from the basics to this website
tests/                 offline tests of every page and of the pipeline
```

## Tests

```bash
python tests/test_app.py
```

The tests replace the data sources with stand-in data so they run offline; the website itself never uses it.
