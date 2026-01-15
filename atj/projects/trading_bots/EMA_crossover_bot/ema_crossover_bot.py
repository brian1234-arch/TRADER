import MetaTrader5 as mt5
import time
from datetime import datetime
import pytz

# Import the mt5_bridge to handle connection and trading operations
# Assuming mt5_bridge is in the same level as trading_bots, or accessible via sys.path
from atj.projects.trading_bots import mt5_bridge

# Strategy Parameters
SYMBOL = "US100"  # Example symbol, change as needed
TIMEFRAME = mt5.TIMEFRAME_M15  # Example timeframe
FAST_EMA_PERIOD = 12
SLOW_EMA_PERIOD = 26

def calculate_ema(prices, period):
    # This is a simplified EMA calculation for demonstration.
    # In a real bot, you might want to use a more robust library or MT5's iMA.
    if len(prices) < period:
        return None
    ema = [0.0] * len(prices)
    sma = sum(prices[:period]) / period
    ema[period - 1] = sma
    multiplier = 2 / (period + 1)
    for i in range(period, len(prices)):
        ema[i] = (prices[i] - ema[i-1]) * multiplier + ema[i-1]
    return ema[-1] # Return the latest EMA value

def trading_bot():
    if not mt5_bridge.initialize_mt5():
        print("Failed to initialize MT5, exiting.")
        return

    print(f"EMA Crossover Bot started for {SYMBOL} on {TIMEFRAME} timeframe.")

    while True:
        try:
            # Get latest rates
            rates = mt5.copy_rates_from_pos(SYMBOL, TIMEFRAME, 0, SLOW_EMA_PERIOD * 2) # Get enough data for both EMAs

            if rates is None or len(rates) == 0:
                print(f"No rates data for {SYMBOL}, waiting...")
                time.sleep(10)
                continue

            # Convert rates to a list of close prices
            close_prices = [rate.close for rate in rates]

            fast_ema = calculate_ema(close_prices, FAST_EMA_PERIOD)
            slow_ema = calculate_ema(close_prices, SLOW_EMA_PERIOD)

            if fast_ema is None or slow_ema is None:
                print("Not enough data to calculate EMAs, waiting...")
                time.sleep(10)
                continue

            print(f"Current Fast EMA ({FAST_EMA_PERIOD}): {fast_ema:.5f}")
            print(f"Current Slow EMA ({SLOW_EMA_PERIOD}): {slow_ema:.5f}")

            # Crossover logic (simplified for demonstration)
            # This needs to be more robust, potentially checking previous candle EMAs
            # to confirm a crossover.
            if fast_ema > slow_ema:
                print("Fast EMA is above Slow EMA - Potential Buy Signal")
                # Implement trade opening logic here
                # Example:
                # mt5_bridge.open_buy_order(SYMBOL, 0.1, "EMA Crossover Buy")
            elif fast_ema < slow_ema:
                print("Fast EMA is below Slow EMA - Potential Sell Signal")
                # Implement trade opening logic here
                # Example:
                # mt5_bridge.open_sell_order(SYMBOL, 0.1, "EMA Crossover Sell")
            else:
                print("No clear crossover signal.")

            # Add logic to manage open positions (e.g., close on reverse crossover)
            # Example:
            # positions = mt5.positions_get(symbol=SYMBOL)
            # if positions:
            #    for pos in positions:
            #        if pos.type == mt5.ORDER_TYPE_BUY and fast_ema < slow_ema:
            #            mt5_bridge.close_position(pos.ticket, pos.volume, "EMA Crossover Sell Close")
            #        elif pos.type == mt5.ORDER_TYPE_SELL and fast_ema > slow_ema:
            #            mt5_bridge.close_position(pos.ticket, pos.volume, "EMA Crossover Buy Close")

        except Exception as e:
            print(f"An error occurred: {e}")

        time.sleep(30) # Check every 30 seconds (adjust as needed)

if __name__ == "__main__":
    trading_bot()
