import sys
import os

# Add the project root to the system path to allow importing 'atj'
current_script_path = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_script_path, "../../../../")) # This should point to /home/brian/Downloads/TRADER
sys.path.insert(0, project_root)

from atj.projects.account_dashboard.mt5_bridge_client import MT5BridgeClient, TIMEFRAME_H1
from time import sleep
import pandas as pd
from datetime import datetime, time, timedelta, timezone
import pytz

from atj.mt5_credentials import login, password, server
from atj.projects.atj_trading_legacy.mt5_trade_utils import send_market_order, close_all_positions, get_positions

"""
1) Wait for the 16:00 candle to close (1H timeframe)
2) Check whether the candle is bullish or bearish
3) Open a trade in the same direction
4) Set Stop Loss to last candle min/max
4) We close the trade at 22:55

--
Optional
1) Trailing SL using SMA/EMA
"""

symbol = 'USTEC'
timeframe = TIMEFRAME_H1
volume_nominal = 10000
magic = 1

tz = pytz.timezone('EET')

candle_close_start = 16

update_interval_seconds = 1


def resolve_symbol(mt5_bridge_client):
    symbols = mt5_bridge_client.symbols_get() or []
    if not symbols:
        return symbol

    candidates = ["USTEC", "US100", "NAS", "NASDAQ"]
    for s in symbols:
        name = getattr(s, 'name', '')
        upper = name.upper()
        if any(c in upper for c in candidates):
            return name

    return symbol


def get_last_candle(mt5_bridge_client):
    to_time = datetime.now(timezone.utc)
    from_time = to_time - timedelta(hours=2) # Get last 2 hours to ensure at least one H1 candle is returned

    rates = mt5_bridge_client.copy_rates_range(symbol, timeframe, from_time, to_time)

    if rates is not None and len(rates) > 0:
        candle_df = pd.DataFrame(rates)
        candle_df['time'] = pd.to_datetime(candle_df['time'], unit='s')
        candle_df['hour'] = candle_df['time'].dt.hour
        return candle_df.iloc[-1] # Get the very last candle
    return None


def get_candle_type(candle):
    if candle['close'] > candle['open']:
        return 'bullish candle'
    elif candle['close'] < candle['open']:
        return 'bearish candle'

def has_closed_trades(mt5_bridge_client):
    # Make start_dt and end_dt timezone-aware (UTC is good for bridge client)
    start_dt = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    end_dt = datetime.now(timezone.utc) + timedelta(days=1)

    deals = mt5_bridge_client.history_deals_get(start_dt, end_dt)

    if deals:
        return True
    else:
        return False


def get_sma(mt5_bridge_client):
    to_time = datetime.now(timezone.utc)
    from_time = to_time - timedelta(hours=300) # Get enough data for 100 H1 candles

    rates = mt5_bridge_client.copy_rates_range(symbol, timeframe, from_time, to_time)

    if rates is not None and len(rates) > 0:
        candle_df = pd.DataFrame(rates)
        candle_df['time'] = pd.to_datetime(candle_df['time'], unit='s')

        # Ensure we have at least 100 candles
        if len(candle_df) >= 100:
            sma_10 = candle_df.tail(10)['close'].mean()
            sma_100 = candle_df.tail(100)['close'].mean() # Use tail(100) to get the last 100 candles
            return sma_10, sma_100
        else:
            print(f"Warning: Not enough data for SMA calculation. Found {len(candle_df)} candles, need 100.")
            return None, None
    return None, None


if __name__ == '__main__':
    mt5_bridge_client = MT5BridgeClient()
    if not mt5_bridge_client.initialize():
        print("❌ Failed to connect to MT5 Bridge!")
        sys.exit(1)
    print("✅ Connected to MT5 Bridge successfully!")

    symbol = resolve_symbol(mt5_bridge_client)
    print(f"Using symbol: {symbol}")

    trading_allowed = True
    while trading_allowed:
        print(datetime.now(), '|', 'US100 Momentum Bot is running')

        # strategy logic
        candle = get_last_candle(mt5_bridge_client)
        if candle is None:
            print("Could not get last candle, skipping iteration.")
            sleep(update_interval_seconds)
            continue

        candle_type = get_candle_type(candle)
        open_positions = get_positions(mt5_bridge_client, magic=magic)

        sma_10, sma_100 = get_sma(mt5_bridge_client)

        # Handle case where SMA calculation might fail
        if sma_10 is None or sma_100 is None:
            print("Could not calculate SMAs, skipping iteration.")
            sleep(update_interval_seconds)
            continue

        if candle['hour'] == candle_close_start and open_positions.empty and not has_closed_trades(mt5_bridge_client):

            volume = volume_nominal / candle['close']
            volume = round(volume, 2)
            if volume >= 2:
                print('volume too high')
                exit()

            # buy positions
            if candle_type == 'bullish candle' and sma_10 > sma_100:
                res = send_market_order(mt5_bridge_client, symbol, volume, 'buy', price=candle['close'], sl=candle['low'],
                                        comment='US100 Momentum Bot')
                print(res)

            # sell positions
            elif candle_type == 'bearish candle' and sma_10 < sma_100:
                res = send_market_order(mt5_bridge_client, symbol, volume, 'sell', price=candle['close'], sl=candle['high'],
                                        comment='US100 Momentum Bot')
                print(res)

        # close trades before market close
        if datetime.now(tz).time() >= time(22, 55, 0):
            # The close_all_positions function in mt5_trade_utils is not fully implemented
            # for the MT5BridgeClient yet. This will need to be addressed or handled differently.
            print("Warning: close_all_positions is not fully implemented for MT5BridgeClient. Manual intervention may be needed.")
            # For now, I'll call it with the client, but it will print a warning.
            close_all_positions(mt5_bridge_client, 'all', magic=magic)


        sleep(update_interval_seconds)