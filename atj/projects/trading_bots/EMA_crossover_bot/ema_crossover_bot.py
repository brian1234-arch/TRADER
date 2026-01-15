import sys
import os

# Add the project root to the system path to allow importing 'atj'
current_script_path = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_script_path, "../../../../"))
sys.path.insert(0, project_root)

from time import sleep
from datetime import datetime, timezone, timedelta

import pandas as pd

from atj.projects.account_dashboard.mt5_bridge_client import (
    MT5BridgeClient,
    TIMEFRAME_M15,
)
from atj.projects.atj_trading_legacy.mt5_trade_utils import send_market_order, get_positions


symbol = "US100"
timeframe = TIMEFRAME_M15

ema_fast_period = 9
ema_slow_period = 21

volume = 0.1

update_interval_seconds = 2
lookback_bars = 250

swing_left = 3
swing_right = 3


def fetch_ohlc(mt5_bridge_client: MT5BridgeClient) -> pd.DataFrame:
    end_dt = datetime.now(timezone.utc)

    # Rough conversion to hours for the bridge's copy_rates_range.
    # We add extra buffer to ensure we get at least lookback_bars.
    minutes_per_bar = 15
    hours = int((lookback_bars * minutes_per_bar) / 60) + 24
    start_dt = end_dt - timedelta(hours=hours)

    rates = mt5_bridge_client.copy_rates_range(symbol, timeframe, start_dt, end_dt)
    if rates is None or len(rates) == 0:
        return pd.DataFrame()

    df = pd.DataFrame(rates)
    if "time" in df.columns:
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df


def add_ema_features(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty or "close" not in df.columns:
        return df

    df = df.copy()
    df["ema_fast"] = df["close"].ewm(span=ema_fast_period, adjust=False).mean()
    df["ema_slow"] = df["close"].ewm(span=ema_slow_period, adjust=False).mean()
    return df


def get_crossover_signal(df: pd.DataFrame):
    # Use last *closed* candle for signal stability.
    if df is None or df.empty:
        return None, None

    if len(df) < max(ema_fast_period, ema_slow_period) + 3:
        return None, None

    # Ensure sorted
    df = df.sort_values("time")

    # last closed candle is -2 (assuming the last row may be the forming candle)
    prev_row = df.iloc[-3]
    curr_row = df.iloc[-2]

    prev_fast = prev_row["ema_fast"]
    prev_slow = prev_row["ema_slow"]
    curr_fast = curr_row["ema_fast"]
    curr_slow = curr_row["ema_slow"]

    if pd.isna(prev_fast) or pd.isna(prev_slow) or pd.isna(curr_fast) or pd.isna(curr_slow):
        return None, None

    if prev_fast <= prev_slow and curr_fast > curr_slow:
        return "buy", curr_row["time"]

    if prev_fast >= prev_slow and curr_fast < curr_slow:
        return "sell", curr_row["time"]

    return None, curr_row["time"]


def _find_swings(df: pd.DataFrame):
    if df is None or df.empty:
        return [], []
    if not all(c in df.columns for c in ['high', 'low']):
        return [], []

    lows_idx = []
    highs_idx = []

    n = len(df)
    for i in range(swing_left, n - swing_right):
        window = df.iloc[i - swing_left:i + swing_right + 1]
        low = df.iloc[i]['low']
        high = df.iloc[i]['high']

        if pd.notna(low) and low == window['low'].min():
            lows_idx.append(i)
        if pd.notna(high) and high == window['high'].max():
            highs_idx.append(i)

    return lows_idx, highs_idx


def _last_swing_before(df: pd.DataFrame, indices, candle_time, kind: str):
    if not indices:
        return None
    if 'time' not in df.columns:
        return None

    eligible = []
    for i in indices:
        try:
            if df.iloc[i]['time'] < candle_time:
                eligible.append(i)
        except Exception:
            continue

    if not eligible:
        return None

    idx = eligible[-1]
    if kind == 'low':
        return float(df.iloc[idx]['low'])
    if kind == 'high':
        return float(df.iloc[idx]['high'])
    return None


def compute_sl_tp(df: pd.DataFrame, signal: str, candle_time, entry_price: float):
    if df is None or df.empty:
        return 0.0, 0.0

    df = df.sort_values('time').reset_index(drop=True)
    lows_idx, highs_idx = _find_swings(df)

    last_swing_low = _last_swing_before(df, lows_idx, candle_time, 'low')
    last_swing_high = _last_swing_before(df, highs_idx, candle_time, 'high')

    sl = 0.0
    tp = 0.0

    if signal == 'buy':
        if last_swing_low is not None and last_swing_low < entry_price:
            sl = last_swing_low
        if last_swing_high is not None and last_swing_high > entry_price:
            tp = last_swing_high

    elif signal == 'sell':
        if last_swing_high is not None and last_swing_high > entry_price:
            sl = last_swing_high
        if last_swing_low is not None and last_swing_low < entry_price:
            tp = last_swing_low

    return sl, tp


def main():
    mt5 = MT5BridgeClient()
    if not mt5.initialize():
        print("❌ Failed to connect to MT5 Bridge")
        sys.exit(1)

    print("✅ Connected to MT5 Bridge")
    print(f"EMA crossover bot running: symbol={symbol} timeframe={timeframe} EMA({ema_fast_period}/{ema_slow_period})")

    last_signal_candle_time = None

    while True:
        try:
            df = fetch_ohlc(mt5)
            if df.empty:
                print(datetime.now(), "|", "No OHLC data, retrying")
                sleep(update_interval_seconds)
                continue

            df = add_ema_features(df)
            signal, candle_time = get_crossover_signal(df)

            if candle_time is None:
                sleep(update_interval_seconds)
                continue

            if last_signal_candle_time is not None and candle_time <= last_signal_candle_time:
                sleep(update_interval_seconds)
                continue

            positions_df = get_positions(mt5)
            if not positions_df.empty and "symbol" in positions_df.columns:
                open_on_symbol = positions_df[positions_df["symbol"] == symbol]
            else:
                open_on_symbol = pd.DataFrame()

            if signal and open_on_symbol.empty:
                last_close = float(df.sort_values("time").iloc[-2]["close"])
                sl, tp = compute_sl_tp(df, signal, candle_time, last_close)
                if sl == 0.0 or tp == 0.0:
                    print(datetime.now(), "|", f"Signal={signal} candle_time={candle_time} price={last_close} (no valid swing SL/TP found, skipping)")
                    last_signal_candle_time = candle_time
                    sleep(update_interval_seconds)
                    continue

                print(datetime.now(), "|", f"Signal={signal} candle_time={candle_time} price={last_close} sl={sl} tp={tp}")

                res = send_market_order(
                    mt5,
                    symbol=symbol,
                    volume=volume,
                    order_type=signal,
                    price=last_close,
                    sl=sl,
                    tp=tp,
                    comment=f"EMA({ema_fast_period}/{ema_slow_period}) Crossover",
                )
                print("order_result:", res)

                last_signal_candle_time = candle_time
            else:
                last_signal_candle_time = candle_time

            sleep(update_interval_seconds)

        except KeyboardInterrupt:
            print("Stopping bot")
            return
        except Exception as e:
            print("Error:", e)
            sleep(update_interval_seconds)


if __name__ == "__main__":
    main()
