#!/usr/bin/env python3
import sys
sys.path.insert(0, '/home/brian/Downloads/nawwa_scalper_terminal-main/atj')

from atj.projects.account_dashboard.mt5_bridge_client import MT5BridgeClient

print("Testing MT5 Bridge Client...")
print("1. Import successful!")

print("2. Initializing...")
mt5 = MT5BridgeClient()
result = mt5.initialize()
print(f"   Initialize result: {result}")

print("3. Getting account info...")
account = mt5.account_info()
if account:
    print(f"   Balance: {account.balance}")
    print(f"   Equity: {account.equity}")
else:
    print("   Account info: None")

print("4. Getting positions...")
positions = mt5.positions_get()
print(f"   Positions: {positions}")

print("\nWrapper test complete!")
