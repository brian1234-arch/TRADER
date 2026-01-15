import pandas as pd
from datetime import datetime, timedelta
from atj.projects.account_dashboard.mt5_bridge_client import MT5BridgeClient, TIMEFRAME_H1

from mt5_credentials import login, password, server

symbol = 'USTEC'
timeframe = TIMEFRAME_H1
mt5 = MT5BridgeClient()


def get_sma():
    candle = mt5.copy_rates_from_pos(symbol, timeframe, 1, 100)
    candle_df = pd.DataFrame(candle)

    sma_10 = candle_df.tail(10)['close'].mean()
    sma_100 = candle_df['close'].mean()

    return sma_10, sma_100


if __name__ == '__main__':
    # initialize MT5 bridge client
    if not mt5.initialize():
        raise ConnectionError("Failed to connect to MT5 bridge")

    sma_10, sma_100 = get_sma()
    print(sma_10, sma_100)

