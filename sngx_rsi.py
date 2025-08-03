import backtrader as bt
import yfinance as yf
import pandas as pd
from datetime import datetime, timedelta

class DayTradingStrategy(bt.Strategy):
    params = (
        ("rsi_period", 14),
        ("rsi_overbought", 70),
        ("rsi_oversold", 30),
        ("short_ma", 5),   # 5-minute moving average
        ("long_ma", 20),   # 20-minute moving average
    )

    def __init__(self):
        self.rsi = bt.indicators.RSI_SMA(self.data.close, period=self.params.rsi_period)
        self.short_ma = bt.indicators.SMA(self.data.close, period=self.params.short_ma)
        self.long_ma = bt.indicators.SMA(self.data.close, period=self.params.long_ma)

    def next(self):
        current_rsi = self.rsi[0]
        current_price = self.data.close[0]
        
        # Day trading logic: Buy when short MA crosses above long MA and RSI < 70
        if (self.short_ma[0] > self.long_ma[0] and 
            self.short_ma[-1] <= self.long_ma[-1] and 
            current_rsi < self.params.rsi_overbought and 
            not self.position):
            print(f"BUY: Price=${current_price:.2f}, RSI={current_rsi:.2f}")
            self.buy()
            
        # Sell when short MA crosses below long MA or RSI > 70
        elif ((self.short_ma[0] < self.long_ma[0] and 
               self.short_ma[-1] >= self.long_ma[-1]) or
              current_rsi > self.params.rsi_overbought) and self.position:
            print(f"SELL: Price=${current_price:.2f}, RSI={current_rsi:.2f}")
            self.sell()

def get_intraday_data(ticker, date):
    """Get minute-by-minute data for a specific day"""
    try:
        # Get data for the specific date
        end_date = datetime.strptime(date, "%Y-%m-%d") + timedelta(days=1)
        data = yf.download(ticker, 
                          start=date, 
                          end=end_date.strftime("%Y-%m-%d"),
                          interval="1m")
        
        if data.empty:
            print(f"No data found for {ticker} on {date}")
            return None
            
        # Remove timezone and clean columns
        if data.index.tz is not None:
            data.index = data.index.tz_localize(None)
            
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.droplevel(1)
            
        data = data.dropna()
        
        print(f"Loaded {len(data)} minutes of data for {ticker} on {date}")
        print(f"Time range: {data.index[0]} to {data.index[-1]}")
        print(f"Price range: ${data['Low'].min():.2f} - ${data['High'].max():.2f}")
        
        return data
        
    except Exception as e:
        print(f"Error fetching data: {e}")
        return None

def run_day_trading_backtest():
    cerebro = bt.Cerebro()
    cerebro.addstrategy(DayTradingStrategy)

    # Get SNGX data for July 31, 2025 (Note: this is a future date!)
    date = "2025-07-31"
    data = get_intraday_data("SNGX", date)
    
    if data is None:
        print("Unable to get data. Trying a recent date instead...")
        # Try a recent date
        recent_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        data = get_intraday_data("SNGX", recent_date)
        
    if data is None:
        print("No data available. Using AAPL as example...")
        recent_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        data = get_intraday_data("AAPL", recent_date)
    
    if data is not None:
        cerebro.adddata(bt.feeds.PandasData(dataname=data))
        cerebro.broker.set_cash(10000)
        cerebro.addsizer(bt.sizers.FixedSize, stake=100)  # More shares for day trading

        print(f"\nStarting Day Trading Session")
        print(f"Starting Portfolio Value: ${cerebro.broker.getvalue()}")
        
        cerebro.run()
        
        print(f"Final Portfolio Value: ${cerebro.broker.getvalue()}")
        profit = cerebro.broker.getvalue() - 10000
        print(f"Day Trading P&L: ${profit:.2f}")
        print(f"Return: {(profit/10000)*100:.2f}%")
        
        # Plot the results
        try:
            print("\nGenerating charts...")
            cerebro.plot(style='candlestick', volume=False, iplot=False)
        except Exception as e:
            print(f"Plotting failed: {e}")
            print("Strategy executed successfully, but plotting is unavailable.")
    else:
        print("Could not load any data for backtesting.")

if __name__ == "__main__":
    run_day_trading_backtest()