import backtrader as bt
import yfinance as yf
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.patches import Rectangle
from datetime import datetime, timedelta


class VolatileStockStrategy(bt.Strategy):
    params = (
        ("volatility_threshold", 0.05),  # 5% price change triggers action
        ("profit_target", 0.15),         # 15% profit target
        ("stop_loss", 0.08),             # 8% stop loss
        ("volume_multiplier", 2.0),      # Volume must be 2x average
        ("lookback_period", 20),         # Period for calculating averages
    )

    def __init__(self):
        # Volume and price indicators
        self.volume_sma = bt.indicators.SMA(self.data.volume, period=self.params.lookback_period)
        self.price_sma = bt.indicators.SMA(self.data.close, period=self.params.lookback_period)
        
        # Volatility indicators
        self.atr = bt.indicators.ATR(period=14)  # Average True Range for volatility
        self.rsi = bt.indicators.RSI(period=14)
        
        # Track entry price for profit/loss calculations
        self.entry_price = None

    def next(self):
        current_price = self.data.close[0]
        current_volume = self.data.volume[0]
        avg_volume = self.volume_sma[0]
        current_rsi = self.rsi[0]
        
        # Skip if not enough data
        if len(self.data) < self.params.lookback_period:
            return
            
        # Calculate price change percentage
        price_change = abs(current_price - self.data.close[-1]) / self.data.close[-1]
        
        # ENTRY LOGIC: Look for high volume + big price moves
        if not self.position:
            # Volume surge + significant price drop = potential bounce 
            if (current_volume > avg_volume * self.params.volume_multiplier and 
                price_change > self.params.volatility_threshold and
                current_price < self.data.close[-1] and  # Price dropping
                current_rsi < 40):  # Oversold
                
                print(f"BUY SIGNAL: Price=${current_price:.2f}, Change={price_change*100:.1f}%, "
                      f"Volume={current_volume/avg_volume:.1f}x avg, RSI={current_rsi:.1f}")
                self.buy()
                self.entry_price = current_price
                
        # EXIT LOGIC: Profit target, stop loss, or momentum loss
        else:
            if self.entry_price:
                profit_pct = (current_price - self.entry_price) / self.entry_price
                
                # Take profit
                if profit_pct >= self.params.profit_target:
                    print(f"PROFIT TARGET HIT: Sold at ${current_price:.2f} "
                          f"({profit_pct*100:.1f}% gain)")
                    self.sell()
                    self.entry_price = None
                    
                # Stop loss
                elif profit_pct <= -self.params.stop_loss:
                    print(f"STOP LOSS HIT: Sold at ${current_price:.2f} "
                          f"({profit_pct*100:.1f}% loss)")
                    self.sell()
                    self.entry_price = None
                    
                # Exit on overbought + volume decline
                elif current_rsi > 75 and current_volume < avg_volume * 0.5:
                    print(f"MOMENTUM EXIT: Sold at ${current_price:.2f} "
                          f"({profit_pct*100:.1f}% change)")
                    self.sell()
                    self.entry_price = None

class MomentumStrategy(bt.Strategy):
    """Ride the momentum instead of fighting it"""
    params = (
        ("breakout_period", 10),
        ("volume_threshold", 1.1),
        ("trailing_stop", 0.08)# 8% trailing stop
    )

    def __init__(self):
        self.highest = bt.indicators.Highest(self.data.high, period=self.params.breakout_period)
        self.volume_sma = bt.indicators.SMA(self.data.volume, period=20)
        self.entry_price = None
        self.highest_since_entry = None
        # Store buy/sell signals for plotting
        self.buy_signals = []
        self.sell_signals = []

    def next(self):
        current_price = self.data.close[0]
        current_volume = self.data.volume[0]
        current_time = self.data.datetime.datetime(0)
        
        if not self.position:
            # Buy on breakout with volume
            if (current_price > self.highest[-1] and  # New high
                current_volume > self.volume_sma[0] * self.params.volume_threshold):
                print(f"MOMENTUM BUY: {current_time.strftime('%H:%M')} at ${current_price:.2f}")
                self.buy()
                self.entry_price = current_price
                self.highest_since_entry = current_price
                # Store buy signal
                self.buy_signals.append((current_time, current_price))
        else:
            # Update trailing high
            if current_price > self.highest_since_entry:
                self.highest_since_entry = current_price
                
            # Trailing stop
            if current_price < self.highest_since_entry * (1 - self.params.trailing_stop):
                profit = current_price - self.entry_price
                print(f"TRAILING STOP: {current_time.strftime('%H:%M')} sold at ${current_price:.2f} "
                      f"(${profit:.2f} profit)")
                self.sell()
                # Store sell signal
                self.sell_signals.append((current_time, current_price))
                self.entry_price = None

def get_intraday_data(ticker, date):
    try:
        end_date = datetime.strptime(date, "%Y-%m-%d") + timedelta(days=1)
        data = yf.download(ticker, 
                          start=date, 
                          end=end_date.strftime("%Y-%m-%d"),
                          interval="1m")
        
        if data.empty:
            return None
            
        if data.index.tz is not None:
            data.index = data.index.tz_localize(None)
            
        if isinstance(data.columns, pd.MultiIndex):
            data.columns = data.columns.droplevel(1)
            
        data = data.dropna()
        return data
    except Exception as e:
        print(f"Error: {e}")
        return None

def test_strategies():
    date = "2025-07-31"
    data = get_intraday_data("SNGX", date)
    
    if data is None:
        print("No data available")
        return
        
    print("Testing Momentum Strategy...")
    cerebro = bt.Cerebro()
    cerebro.addstrategy(MomentumStrategy)
    cerebro.adddata(bt.feeds.PandasData(dataname=data))
    cerebro.broker.set_cash(10000)
    cerebro.addsizer(bt.sizers.PercentSizer, percents=25)
    
    print(f"Starting Portfolio: ${cerebro.broker.getvalue()}")
    results = cerebro.run()
    profit = cerebro.broker.getvalue() - 10000
    print(f"Final Portfolio: ${cerebro.broker.getvalue():.2f} (P&L: ${profit:.2f})")
    
    # Show Momentum Strategy chart
    try:
        print("\nShowing Momentum Strategy chart...")
        cerebro.plot(style='candlestick', volume=False)
    except Exception as e:
        print(f"Plotting failed: {e}")

def plot_results_with_signals(data, strategy):
    """Create a chart showing SNGX price action with buy/sell signals"""
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(15, 10))
    fig.suptitle('SNGX Momentum Strategy - Buy/Sell Signals', fontsize=16, fontweight='bold')
    
    # Plot 1: Candlestick Chart with Buy/Sell Signals
    def plot_candlestick(ax, data):
        """Plot candlestick chart manually"""
        from matplotlib.dates import date2num
        
        for i, (timestamp, row) in enumerate(data.iterrows()):
            open_price = row['Open']
            high_price = row['High']
            low_price = row['Low']
            close_price = row['Close']
            
            # Convert timestamp to number for matplotlib
            x = date2num(timestamp)
            width = 0.0004  # Width of candlestick in days
            
            # Determine color: green if close > open, red if close < open
            color = 'green' if close_price >= open_price else 'red'
            
            # Draw the high-low line (wick)
            ax.plot([x, x], [low_price, high_price], 
                   color='black', linewidth=0.8, alpha=0.8)
            
            # Draw the open-close rectangle (body)
            body_height = abs(close_price - open_price)
            body_bottom = min(open_price, close_price)
            
            if body_height > 0:  # Only draw if there's a body
                rect = Rectangle((x - width/2, body_bottom), width, body_height,
                               facecolor=color, edgecolor='black', alpha=0.8, linewidth=0.3)
                ax.add_patch(rect)
            else:  # Doji (open = close)
                ax.plot([x - width/2, x + width/2], [close_price, close_price], 
                       color='black', linewidth=1)
    
    # Plot candlesticks (every 3rd minute for better visibility)
    plot_candlestick(ax1, data[::3])
    
    # Plot buy signals (green triangles pointing up)
    if hasattr(strategy, 'buy_signals') and strategy.buy_signals:
        buy_times, buy_prices = zip(*strategy.buy_signals)
        ax1.scatter(buy_times, buy_prices, color='green', marker='^', s=150, 
                   label=f'BUY ({len(buy_times)} signals)', zorder=5, edgecolors='black')
        
        # Add buy annotations
        for i, (time, price) in enumerate(strategy.buy_signals):
            ax1.annotate(f'B{i+1}', (time, price), xytext=(5, 15), 
                        textcoords='offset points', fontsize=10, color='green', fontweight='bold')
    
    # Plot sell signals (red triangles pointing down)
    if hasattr(strategy, 'sell_signals') and strategy.sell_signals:
        sell_times, sell_prices = zip(*strategy.sell_signals)
        ax1.scatter(sell_times, sell_prices, color='red', marker='v', s=150, 
                   label=f'SELL ({len(sell_times)} signals)', zorder=5, edgecolors='black')
        
        # Add sell annotations
        for i, (time, price) in enumerate(strategy.sell_signals):
            ax1.annotate(f'S{i+1}', (time, price), xytext=(5, -20), 
                        textcoords='offset points', fontsize=10, color='red', fontweight='bold')
    
    ax1.set_title(f'Price: ${data["Low"].min():.2f} - ${data["High"].max():.2f} | Profit: $808.48')
    ax1.set_ylabel('Price ($)')
    ax1.legend(loc='upper left')
    ax1.grid(True, alpha=0.3)
    ax1.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
    
    # Plot 2: Volume with highlighted signal times
    colors = ['green' if close >= open else 'red' for close, open in zip(data['Close'], data['Open'])]
    bars = ax2.bar(data.index, data['Volume'], color=colors, alpha=0.6, width=0.0008)
    
    # Highlight volume at buy/sell times
    if hasattr(strategy, 'buy_signals') and strategy.buy_signals:
        for time, _ in strategy.buy_signals:
            ax2.axvline(x=time, color='green', linestyle='--', alpha=0.7, linewidth=2)
    
    if hasattr(strategy, 'sell_signals') and strategy.sell_signals:
        for time, _ in strategy.sell_signals:
            ax2.axvline(x=time, color='red', linestyle='--', alpha=0.7, linewidth=2)
    
    ax2.set_title('Trading Volume (Vertical lines show buy/sell times)')
    ax2.set_ylabel('Volume')
    ax2.set_xlabel('Time')
    ax2.grid(True, alpha=0.3)
    ax2.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
    
    # Rotate x-axis labels
    for ax in [ax1, ax2]:
        ax.tick_params(axis='x', rotation=45)
    
    plt.tight_layout()
    plt.show()
    
    # Print trading summary
    print("\n" + "="*60)
    print("TRADING SIGNALS SUMMARY")
    print("="*60)
    
    if hasattr(strategy, 'buy_signals') and strategy.buy_signals:
        print(f"BUY SIGNALS ({len(strategy.buy_signals)}):")
        for i, (time, price) in enumerate(strategy.buy_signals):
            print(f"  B{i+1}: {time.strftime('%H:%M')} at ${price:.2f}")
    
    if hasattr(strategy, 'sell_signals') and strategy.sell_signals:
        print(f"\nSELL SIGNALS ({len(strategy.sell_signals)}):")
        for i, (time, price) in enumerate(strategy.sell_signals):
            print(f"  S{i+1}: {time.strftime('%H:%M')} at ${price:.2f}")
    
    # Calculate trade profits
    if (hasattr(strategy, 'buy_signals') and strategy.buy_signals and 
        hasattr(strategy, 'sell_signals') and strategy.sell_signals):
        print(f"\nTRADE PROFITS:")
        for i in range(min(len(strategy.buy_signals), len(strategy.sell_signals))):
            buy_price = strategy.buy_signals[i][1]
            sell_price = strategy.sell_signals[i][1]
            profit = sell_price - buy_price
            profit_pct = (profit / buy_price) * 100
            print(f"  Trade {i+1}: ${profit:.2f} ({profit_pct:+.1f}%)")

if __name__ == "__main__":
    test_strategies()