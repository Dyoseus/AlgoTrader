
import backtrader as bt
import yfinance as yf
import pandas as pd
from datetime import datetime

# Step 1: Create a simple RSI-based strategy
class RSIStrategy(bt.Strategy):
    params = (
        ("rsi_period", 14),
        ("rsi_overbought", 70),
        ("rsi_oversold", 30),
    )

    def __init__(self):
        self.rsi = bt.indicators.RSI_SMA(self.data.close, period=self.params.rsi_period)

    def next(self):
        if self.rsi < self.params.rsi_oversold and not self.position:
            self.buy()
        elif self.rsi > self.params.rsi_overbought and self.position:
            self.sell()

# Step 2: Fetch data using yfinance
def fetch_data(ticker, start, end):
    data = yf.download(ticker, start=start, end=end)
    data.index = data.index.tz_localize(None)  # Remove timezone for Backtrader
    return data

# Step 3: Run Backtrader engine
def run_backtest():
    cerebro = bt.Cerebro()
    cerebro.addstrategy(RSIStrategy)

    # Download data for AAPL from 2022 to 2023
    df = fetch_data("AAPL", start="2022-01-01", end="2023-01-01")
    
    # Fix MultiIndex columns from yfinance
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.droplevel(1)
    
    data = bt.feeds.PandasData(dataname=df)

    cerebro.adddata(data)
    cerebro.broker.set_cash(10000)
    cerebro.addsizer(bt.sizers.FixedSize, stake=10)

    print("Starting Portfolio Value:", cerebro.broker.getvalue())
    cerebro.run()
    print("Final Portfolio Value:", cerebro.broker.getvalue())

    try:
        cerebro.plot()
    except Exception as e:
        print(f"Plotting failed: {e}")

if __name__ == "__main__":
    run_backtest()
