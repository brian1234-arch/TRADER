import sys
import os

# Add the project root to the system path to allow importing 'atj'
current_script_path = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_script_path, "../../../../"))
sys.path.insert(0, project_root)

from datetime import datetime, timedelta

import argparse
import pandas as pd

from atj.projects.account_dashboard.mt5_bridge_client import (
    MT5BridgeClient,
    TIMEFRAME_M15,
    TIMEFRAME_M1,
    TIMEFRAME_M5,
    TIMEFRAME_M30,
    TIMEFRAME_H1,
    TIMEFRAME_H4,
    TIMEFRAME_D1,
)

from atj.projects.atj_trading_legacy.backtester import Backtester


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--symbol", default="US100")
    p.add_argument("--timeframe", type=int, default=TIMEFRAME_M15)
    p.add_argument("--start", default=None, help="YYYY-MM-DD")
    p.add_argument("--end", default=None, help="YYYY-MM-DD")
    p.add_argument("--starting-balance", type=float, default=10000)
    p.add_argument("--volume", type=float, default=0.1)
    p.add_argument("--commission", type=float, default=0.0)
    p.add_argument("--ema-fast", type=int, default=9)
    p.add_argument("--ema-slow", type=int, default=21)
    p.add_argument("--swing-left", type=int, default=3)
    p.add_argument("--swing-right", type=int, default=3)
    p.add_argument("--lookback-days", type=int, default=90, help="Used only if --start/--end not provided")
    return p.parse_args()


def timeframe_minutes(tf: int) -> int:
    return {
        TIMEFRAME_M1: 1,
        TIMEFRAME_M5: 5,
        TIMEFRAME_M15: 15,
        TIMEFRAME_M30: 30,
        TIMEFRAME_H1: 60,
        TIMEFRAME_H4: 240,
        TIMEFRAME_D1: 1440,
    }.get(tf, 15)


def get_history(mt5: MT5BridgeClient, symbol: str, tf: int, start: datetime, end: datetime) -> pd.DataFrame:
    rates = mt5.copy_rates_range(symbol, tf, start, end)
    if rates is None or len(rates) == 0:
        return pd.DataFrame()
    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df[["time", "open", "high", "low", "close"]].sort_values("time")


def compute_swings(df: pd.DataFrame, left: int, right: int):
    # Mark swing highs/lows without lookahead in later usage by shifting.
    # Swing definition uses a symmetric window; in backtest we only use swings after they are fully formed.
    n = len(df)
    swing_low = [False] * n
    swing_high = [False] * n

    for i in range(left, n - right):
        window = df.iloc[i - left:i + right + 1]
        if df.iloc[i]["low"] == window["low"].min():
            swing_low[i] = True
        if df.iloc[i]["high"] == window["high"].max():
            swing_high[i] = True

    df = df.copy()
    df["swing_low"] = swing_low
    df["swing_high"] = swing_high

    df["swing_low_price"] = df["low"].where(df["swing_low"], pd.NA)
    df["swing_high_price"] = df["high"].where(df["swing_high"], pd.NA)

    # These are the last CONFIRMED swings at the time of decision.
    # We shift by (right) bars to model the fact you only know a swing after the right-side bars print.
    df["last_swing_low"] = df["swing_low_price"].ffill().shift(right)
    df["last_swing_high"] = df["swing_high_price"].ffill().shift(right)

    return df


def prepare_dataset(df: pd.DataFrame, ema_fast: int, ema_slow: int, left: int, right: int) -> pd.DataFrame:
    df = df.copy()
    df["ema_fast"] = df["close"].ewm(span=ema_fast, adjust=False).mean()
    df["ema_slow"] = df["close"].ewm(span=ema_slow, adjust=False).mean()

    df = compute_swings(df, left, right)

    # Signal happens at bar open i based on crossover that completed on bar close i-1.
    # So at bar i, compare ema values of i-1 and i-2.
    cross_up = (df["ema_fast"].shift(2) <= df["ema_slow"].shift(2)) & (df["ema_fast"].shift(1) > df["ema_slow"].shift(1))
    cross_down = (df["ema_fast"].shift(2) >= df["ema_slow"].shift(2)) & (df["ema_fast"].shift(1) < df["ema_slow"].shift(1))

    df["entry_signal"] = pd.NA
    df.loc[cross_up, "entry_signal"] = "buy"
    df.loc[cross_down, "entry_signal"] = "sell"

    # For exits on opposite crossover
    df["exit_signal"] = pd.NA
    df.loc[cross_up, "exit_signal"] = "buy"
    df.loc[cross_down, "exit_signal"] = "sell"

    df = df.dropna(subset=["ema_fast", "ema_slow"]).reset_index(drop=True)
    return df


def run_backtest(symbol: str, tf: int, start: datetime, end: datetime, volume: float, commission: float,
                starting_balance: float, ema_fast: int, ema_slow: int, swing_left: int, swing_right: int):
    mt5 = MT5BridgeClient()
    if not mt5.initialize():
        raise RuntimeError("Failed to connect to MT5 bridge")

    ohlc = get_history(mt5, symbol, tf, start, end)
    if ohlc.empty:
        raise RuntimeError("No OHLC returned from bridge for given range")

    ohlc = prepare_dataset(ohlc, ema_fast, ema_slow, swing_left, swing_right)

    bt = Backtester()
    bt.set_starting_balance(starting_balance, currency="USD")
    bt.set_exchange_rate(1)
    bt.set_commission(commission)

    bt.set_historical_data(ohlc)

    def on_bar(data, trades, orders):
        # Close on opposite crossover
        open_trades = trades[trades["state"] == "open"]
        for idx in open_trades.index:
            t = open_trades.loc[idx]
            exit_sig = data.get("exit_signal")
            if pd.isna(exit_sig):
                exit_sig = None
            if exit_sig in ["buy", "sell"] and exit_sig != t["order_type"]:
                orders.close_trade(t)

        # Only 1 position at a time
        if len(open_trades) > 0:
            return

        sig = data.get("entry_signal")
        if pd.isna(sig):
            sig = None
        if sig not in ["buy", "sell"]:
            return

        entry = float(data["open"])  # Backtester uses bar open for fills

        last_swing_low = data.get("last_swing_low")
        last_swing_high = data.get("last_swing_high")

        sl = 0
        tp = 0

        if sig == "buy":
            if pd.notna(last_swing_low) and float(last_swing_low) < entry:
                sl = float(last_swing_low)
            if pd.notna(last_swing_high) and float(last_swing_high) > entry:
                tp = float(last_swing_high)

        if sig == "sell":
            if pd.notna(last_swing_high) and float(last_swing_high) > entry:
                sl = float(last_swing_high)
            if pd.notna(last_swing_low) and float(last_swing_low) < entry:
                tp = float(last_swing_low)

        if sl == 0 or tp == 0:
            return

        orders.open_trade(symbol, volume, sig, sl=sl, tp=tp, info={"ema_fast": ema_fast, "ema_slow": ema_slow})

    bt.set_on_bar(on_bar)
    trades = bt.run_backtest()
    return ohlc, trades


def summarize(trades: pd.DataFrame):
    closed = trades[trades["state"] == "closed"].copy()
    if closed.empty:
        return {
            "trades": 0,
            "net": 0.0,
            "win_rate": 0.0,
            "max_drawdown": 0.0,
            "avg_win": 0.0,
            "avg_loss": 0.0,
        }

    net = float(closed["profit_net"].sum())
    wins = closed[closed["profit_net"] > 0]
    losses = closed[closed["profit_net"] < 0]

    win_rate = float(len(wins) / len(closed)) if len(closed) else 0.0
    avg_win = float(wins["profit_net"].mean()) if len(wins) else 0.0
    avg_loss = float(losses["profit_net"].mean()) if len(losses) else 0.0

    dd = closed["profit_cumulative"] - closed["profit_cumulative"].cummax()
    max_dd = float(dd.min()) if len(dd) else 0.0

    return {
        "trades": int(len(closed)),
        "net": round(net, 2),
        "win_rate": round(win_rate, 4),
        "max_drawdown": round(max_dd, 2),
        "avg_win": round(avg_win, 2),
        "avg_loss": round(avg_loss, 2),
    }


def main():
    args = parse_args()

    if args.start:
        start_dt = datetime.strptime(args.start, "%Y-%m-%d")
    else:
        start_dt = datetime.now() - timedelta(days=args.lookback_days)

    if args.end:
        end_dt = datetime.strptime(args.end, "%Y-%m-%d")
    else:
        end_dt = datetime.now()

    ohlc, trades = run_backtest(
        symbol=args.symbol,
        tf=args.timeframe,
        start=start_dt,
        end=end_dt,
        volume=args.volume,
        commission=args.commission,
        starting_balance=args.starting_balance,
        ema_fast=args.ema_fast,
        ema_slow=args.ema_slow,
        swing_left=args.swing_left,
        swing_right=args.swing_right,
    )

    summary = summarize(trades)

    print("=" * 60)
    print("EMA Crossover Backtest")
    print("=" * 60)
    print("symbol:", args.symbol)
    print("timeframe:", args.timeframe, f"({timeframe_minutes(args.timeframe)} min)")
    print("range:", start_dt, "->", end_dt)
    print("ema:", args.ema_fast, "/", args.ema_slow)
    print("swing:", f"L={args.swing_left} R={args.swing_right}")
    print("volume:", args.volume)
    print("commission:", args.commission)
    print("trades:", summary["trades"])
    print("net_profit:", summary["net"])
    print("win_rate:", summary["win_rate"])
    print("avg_win:", summary["avg_win"])
    print("avg_loss:", summary["avg_loss"])
    print("max_drawdown:", summary["max_drawdown"])

    # Show most recent closed trades
    cols = ["state", "symbol", "order_type", "volume", "open_time", "open_price", "close_time", "close_price", "sl", "tp", "profit_net"]
    existing_cols = [c for c in cols if c in trades.columns]
    print("\nLast 20 trades:")
    print(trades.tail(20)[existing_cols].to_string(index=False))


if __name__ == "__main__":
    main()
