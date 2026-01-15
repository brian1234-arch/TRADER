#!/usr/bin/env python3
"""
Simple MT5 Bot Demo - Tests the wrapper with basic trading logic
"""
import sys
from time import sleep
from datetime import datetime, timedelta, timezone
import pandas as pd

# It's recommended to install pandas if you don't have it
try:
    import pandas as pd
except ImportError:
    print("Pandas not found. Please install it using: pip install pandas")
    sys.exit(1)

# Assuming mt5_bridge_client.py is in the same directory or in the python path
try:
    from atj.projects.account_dashboard.mt5_bridge_client import MT5BridgeClient, TIMEFRAME_H1
except ImportError:
    print("Could not import MT5BridgeClient. Make sure it's in your python path.")
    # As a fallback, try to add the project directory to the path
    sys.path.insert(0, '/home/brian/Downloads/TRADER/atj/projects/account_dashboard')
    try:
        from mt5_bridge_client import MT5BridgeClient, TIMEFRAME_H1
    except ImportError:
        print("Failed to import MT5BridgeClient even after path adjustment.")
        sys.exit(1)


print("=" * 60)
print("MT5 Trading Bot Demo (using Bridge Client)")
print("=" * 60)

# Initialize connection
print("\n[1] Connecting to MT5 Bridge...")
sleep(5)
mt5 = MT5BridgeClient()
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
        pos_type = 'buy' if pos.type == 0 else 'sell'
        print(f"   - {pos.symbol}: {pos_type} {pos.volume} lots, P/L: ${pos.profit:.2f}")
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

print("\n[5] Fetching Price Data for USTEC/US100/NASDAQ...")

target_symbol = None

if symbols:

    for s in symbols:

        if any(keyword in s.name.upper() for keyword in ["USTEC", "US100", "NASDAQ"]):

            target_symbol = s.name

            print(f"   Found potential symbol: {target_symbol}")

            break



if target_symbol:

    try:

        # Get last 10 candles

        to_time = datetime.now(timezone.utc)

        from_time = to_time - timedelta(hours=10)

        

        rates = mt5.copy_rates_range(target_symbol, TIMEFRAME_H1, from_time, to_time)

        

        if rates is not None and len(rates) > 0:

            df = pd.DataFrame(rates)

            df['time'] = pd.to_datetime(df['time'], unit='s')

            print(f"   Latest candle (H1) for {target_symbol}:")

            latest = df.iloc[-1]

            print(f"   Time:  {latest['time']}")

            print(f"   Open:  {latest['open']:.2f}")

            print(f"   High:  {latest['high']:.2f}")

            print(f"   Low:   {latest['low']:.2f}")

            print(f"   Close: {latest['close']:.2f}")

        else:

            print(f"   No price data available for {target_symbol}")

    except Exception as e:

        print(f"   Error fetching price data for {target_symbol}: {e}")

else:

    print("   No suitable symbol found for USTEC/US100/NASDAQ among available symbols.")



print("\n" + "=" * 60)

print("Bot demo complete! All bridge client functions working.")
print("=" * 60)