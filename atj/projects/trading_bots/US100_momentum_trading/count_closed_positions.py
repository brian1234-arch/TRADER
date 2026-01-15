import pandas as pd
from datetime import datetime, timedelta
from atj.projects.account_dashboard.mt5_bridge_client import MT5BridgeClient

from mt5_credentials import login, password, server

mt5 = MT5BridgeClient()


def num_closed_trades():
    start_dt = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    print('today', start_dt)
    end_dt = datetime.now() + timedelta(days=1)
    print('now', end_dt)

    deals = mt5.history_deals_get(start_dt, end_dt)
    print(deals)

    return len(deals)


if __name__ == '__main__':
    # initialize MT5 bridge client
    if not mt5.initialize():
        raise ConnectionError("Failed to connect to MT5 bridge")

    closed_trades = num_closed_trades()
    print(closed_trades)