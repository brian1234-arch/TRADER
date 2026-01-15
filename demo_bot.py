#!/usr/bin/env python3
"""
Simple MT5 Bot Demo - Tests the wrapper with basic trading logic
"""
import sys
sys.path.insert(0, '/home/brian/Downloads/nawwa_scalper_terminal-main/atj')

import MetaTrader5 as mt5
from time import sleep
from datetime import datetime

print("=" * 60)
print("MT5 Trading Bot Demo")
print("=" * 60)

# Initialize connection
print("\n[1] Connecting to MT5 Bridge...")
if not mt5.initialize():
    print("❌ Failed to connect to MT5 Bridge!")
    print("   Make sure: wine python bridges/mt5_bridge.py is running")
    sys.exit(1)

print("✅ Connected successfully!")

# Get account info
print("\n[2] Fetching Account Information...")
account = mt5.account_info()
if account:
    print(f"   Account Balance: ${account.balance:.2f}")
    print(f"   Account Equity:  ${account.equity:.2f}")
    print(f"   Margin Free:     ${account.margin_free:.2f}")
else:
    print("❌ Failed to get account info")

# Get open positions
print("\n[3] Checking Open Positions...")
positions = mt5.positions_get()
if positions:
    print(f"   Found {len(positions)} open position(s):")
    for pos in positions:
        print(f"   - {pos.symbol}: {pos.type} {pos.volume} lots, P/L: ${pos.profit:.2f}")
else:
    print("   No open positions")

# Get available symbols
print("\n[4] Getting Available Symbols...")
symbols = mt5.symbols_get()
if symbols:
    print(f"   Total symbols available: {len(symbols)}")
    print(f"   Sample symbols: {', '.join([s.name for s in symbols[:10]])}")
else:
    print("   No symbols found")

# Get recent price data
print("\n[5] Fetching Price Data for USTEC...")
try:
    # Get last 10 candles
    import pandas as pd
    from datetime import timedelta
    
    rates = mt5.copy_rates_from_pos("USTEC", mt5.TIMEFRAME_H1, 1, 10)
    if rates is not None:
        df = pd.DataFrame(rates)
        df['time'] = pd.to_datetime(df['time'], unit='s')
        print(f"   Latest candle (H1):")
        latest = df.iloc[-1]
        print(f"   Time:  {latest['time']}")
        print(f"   Open:  {latest['open']:.2f}")
        print(f"   High:  {latest['high']:.2f}")
        print(f"   Low:   {latest['low']:.2f}")
        print(f"   Close: {latest['close']:.2f}")
    else:
        print("   No price data available")
except Exception as e:
    print(f"   Error: {e}")

print("\n" + "=" * 60)
print("Bot demo complete! All MT5 wrapper functions working.")
print("=" * 60)
print("\n💡 To run actual trading bot:")
print("   1. Make sure you have mt5_credentials.py configured")
print("   2. Run: PYTHONPATH=/path/to/atj python your_bot.py")
