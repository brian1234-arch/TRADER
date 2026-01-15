import sys
import os

# Add the project root to the system path to allow importing 'atj'
current_script_path = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(current_script_path, "../../../../"))
sys.path.insert(0, project_root)

import argparse
from datetime import datetime, timedelta

import pandas as pd

from atj.projects.account_dashboard.mt5_bridge_client import (
    MT5BridgeClient,
    TIMEFRAME_M15,
)

from atj.projects.trading_bots.EMA_crossover_bot.backtest_ema_crossover import run_backtest, summarize


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--timeframe", type=int, default=TIMEFRAME_M15)
    p.add_argument("--lookback-days", type=int, default=120)
    p.add_argument("--start", default=None, help="YYYY-MM-DD")
    p.add_argument("--end", default=None, help="YYYY-MM-DD")
    p.add_argument("--volume", type=float, default=0.1)
    p.add_argument("--commission", type=float, default=0.0)
    p.add_argument("--starting-balance", type=float, default=10000)
    p.add_argument("--ema-fast", type=int, default=9)
    p.add_argument("--ema-slow", type=int, default=21)
    p.add_argument("--swing-left", type=int, default=3)
    p.add_argument("--swing-right", type=int, default=3)
    p.add_argument("--max-symbols", type=int, default=50)
    p.add_argument("--output", default="ema_9_21_multi_results.csv")
    return p.parse_args()


def _pick_symbols(available: list[str]) -> list[str]:
    avail_upper = {s.upper(): s for s in available}

    majors = [
        "EURUSD",
        "GBPUSD",
        "USDJPY",
        "USDCHF",
        "USDCAD",
        "AUDUSD",
        "NZDUSD",
    ]

    indices_keywords = [
        "US100",
        "NAS",
        "NASDAQ",
        "USTEC",
        "US30",
        "DJ",
        "DOW",
        "DE40",
        "GER40",
        "DAX",
        "UK100",
        "FTSE",
        "JP225",
        "NIKKEI",
        "SPX500",
        "US500",
        "SP500",
    ]

    selected: list[str] = []

    # Exact major matches first
    for m in majors:
        if m in avail_upper:
            selected.append(avail_upper[m])

    # Then keyword matches for indices
    for s in available:
        upper = s.upper()
        if any(k in upper for k in indices_keywords):
            if s not in selected:
                selected.append(s)

    return selected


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

    mt5 = MT5BridgeClient()
    if not mt5.initialize():
        raise RuntimeError("Failed to connect to MT5 bridge")

    symbols = mt5.symbols_get() or []
    available = [getattr(s, 'name', '') for s in symbols if getattr(s, 'name', '')]

    selected = _pick_symbols(available)
    selected = selected[: max(1, args.max_symbols)]

    if not selected:
        raise RuntimeError("No symbols matched majors/indices selection on this account")

    rows = []

    for i, symbol in enumerate(selected, start=1):
        print("=" * 60)
        print(f"[{i}/{len(selected)}] Backtesting {symbol}")
        try:
            _, trades = run_backtest(
                symbol=symbol,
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
            s = summarize(trades)
            s["symbol"] = symbol
            rows.append(s)
            print("summary:", s)
        except Exception as e:
            rows.append({
                "symbol": symbol,
                "trades": 0,
                "net": 0.0,
                "win_rate": 0.0,
                "max_drawdown": 0.0,
                "avg_win": 0.0,
                "avg_loss": 0.0,
                "error": str(e),
            })
            print("error:", e)

    df = pd.DataFrame(rows)
    # Order columns
    cols = ["symbol", "trades", "net", "win_rate", "max_drawdown", "avg_win", "avg_loss", "error"]
    for c in cols:
        if c not in df.columns:
            df[c] = None
    df = df[cols]

    df = df.sort_values(["net", "trades"], ascending=[False, False])
    df.to_csv(args.output, index=False)

    print("\n" + "=" * 60)
    print("Ranked results (top 30):")
    print("=" * 60)
    print(df.head(30).to_string(index=False))
    print(f"\nSaved CSV: {args.output}")


if __name__ == "__main__":
    main()
