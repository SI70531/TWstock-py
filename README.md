# TWstock-py

The core of [TWstock](https://si70531.github.io/TWstock/) rewritten in Python with Streamlit, for the Python course final group project.
For research and learning only; not investment advice.

## Pages

| Page | What it does |
| --- | --- |
| 總覽 (Overview) | TAIEX and TPEx with six-month charts, institutional investors' daily net buy/sell, top gainers / losers / volume of listed stocks |
| 股票 (Watchlists) | Five watchlists 自選1–自選5: add and remove stocks, latest close and change, open a stock |
| 個股分析 (Stock) | Candlestick chart with MA5 / MA20 / MA60 and Bollinger Bands, volume, MACD / KD / RSI / bias, PE / yield / PB, institutional investors |
| 選股 (Screener) | Filter listed stocks by PE, dividend yield, PB, volume, price, daily change and industry; export CSV |
| 報酬預測模型 (Return model) | The final project: feature selection, walk-forward cross validation, six ML / DL models, decile long-short backtest, model stock picks |

Not ported from the original site: animations, the intro, live intraday quotes, LINE / Telegram notifications and the text-analysis features.

## Final project (course topic 4-(1))

Predict next-month stock returns (`y = return`) from the other columns (`x`) of the teacher's dataset
[2000-2023 Taiwan stock monthly data](https://www.kaggle.com/datasets/chadchiu/2000-2023-taiwan-stock-monthly-data)
(`rank_port_ml_lagclose10_2000-2023.pickle`, read with `pd.read_pickle`).

1. **Split by time**: train on years up to 2018, test on 2019 onward (no look-ahead).
2. **Feature selection** on the training set only: F-test, mutual information, Lasso coefficients or random-forest importance; keep the top k.
3. **Walk-forward cross validation**: the training months are cut into consecutive blocks; each fold trains on the past and validates on the next block.
4. **Models**: linear regression, Ridge, Lasso, random forest, gradient boosting, neural network (MLP).
5. **Scores**: R², MSE, direction accuracy and IC (monthly rank correlation between predicted and actual returns).
6. **Backtest**: each month sort stocks into 10 groups by predicted return; long the top group, short the bottom group.

The same code (`twstock/ml.py`) runs in three places:

- the 報酬預測模型 page of the app,
- `python ml/train.py --data <pickle>` (prints tables, saves CSV and PNG to `ml/output/`),
- the Colab notebook `ml/final_project.ipynb` (downloads the dataset with `kagglehub`).

## Run

```bash
pip install -r requirements.txt
streamlit run app.py
```

Put the dataset in `data/` (it is not committed) or upload it on the 報酬預測模型 page.

## Data

TWSE open API (day quotes, PE / yield / PB of listed stocks) and FinMind (daily prices of any stock or index, stock list, institutional investors).
FinMind works without a token with a request limit; set the environment variable `FINMIND_TOKEN` for more requests.
When data cannot be read, the page says 讀不到 with the reason; it never shows old or made-up numbers.

## Layout

```
app.py                 navigation
views/                 one file per page
twstock/data.py        data loading (no Streamlit, also usable in Colab)
twstock/indicators.py  MA, EMA, RSI, MACD, KD, Bollinger Bands, bias (ported from the original site)
twstock/ml.py          the final-project pipeline
twstock/ui.py          caching, formats and colours for the pages
twstock/watchlist.py   the five watchlists (data/watchlists.json)
ml/train.py            command-line version of the model page
ml/final_project.ipynb Colab notebook
tests/                 offline tests of every page and of the pipeline
```

## Tests

```bash
python tests/test_app.py
```

The tests replace the data sources with stand-in data so they run offline; the app itself never uses it.
