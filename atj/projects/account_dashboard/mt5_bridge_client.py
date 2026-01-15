"""
MT5 Bridge HTTP Client
Wrapper to communicate with the MT5 bridge instead of using MT5 library directly
"""
import requests
from datetime import datetime
from typing import List, Dict, Optional

class MT5BridgeClient:
    def __init__(self, bridge_url: str = "http://127.0.0.1:9001"):
        self.bridge_url = bridge_url
    
    def initialize(self):
        """Check if bridge is running"""
        try:
            response = requests.get(f"{self.bridge_url}/health", timeout=5)
            return response.status_code == 200
        except:
            return False
    
    def account_info(self):
        """Get account information"""
        response = requests.get(f"{self.bridge_url}/account_info")
        if response.status_code == 200:
            data = response.json()
            # Return a simple namespace object to mimic mt5.account_info()
            from types import SimpleNamespace
            return SimpleNamespace(**data)
        return None
    
    def history_deals_get(self, from_date: datetime, to_date: datetime):
        """Get historical deals"""
        params = {
            'from_date': from_date.strftime("%Y-%m-%d"),
            'to_date': to_date.strftime("%Y-%m-%d")
        }
        response = requests.get(f"{self.bridge_url}/history_deals", params=params)
        if response.status_code == 200:
            deals = response.json()
            # Convert to SimpleNamespace objects to mimic MT5 deal objects
            from types import SimpleNamespace
            return [SimpleNamespace(**d) for d in deals]
        return None
    
    def positions_get(self):
        """Get open positions"""
        response = requests.get(f"{self.bridge_url}/positions")
        if response.status_code == 200:
            positions = response.json()
            # Convert to SimpleNamespace objects
            from types import SimpleNamespace
            result = []
            for p in positions:
                # Map fields to match MT5 position structure
                pos = SimpleNamespace(
                    ticket=p['id'],
                    symbol=p['ticker'],
                    type=0 if p['type'] == 'buy' else 1,  # MT5 uses 0 for buy, 1 for sell
                    volume=p['volume'],
                    price_open=p['price_open'],
                    price_current=p['price_current'],
                    sl=p['sl'],
                    tp=p['tp'],
                    profit=p['profit'],
                    time=0  # Add time field if needed
                )
                result.append(pos)
            return tuple(result)
        return None
    
    def copy_rates_range(self, symbol: str, timeframe, from_date: datetime, to_date: datetime):
        """Get OHLC data"""
        # Map timeframe constant to string
        timeframe_map = {
            1: 'M1', 5: 'M5', 15: 'M15', 30: 'M30',
            16385: 'H1', 16388: 'H4', 16408: 'D1'
        }
        tf_str = timeframe_map.get(timeframe, 'M15')
        
        params = {
            'symbol': symbol,
            'timeframe': tf_str,
            'from_date': from_date.strftime("%Y-%m-%d %H:%M:%S"),
            'to_date': to_date.strftime("%Y-%m-%d %H:%M:%S")
        }
        response = requests.get(f"{self.bridge_url}/ohlc", params=params)
        if response.status_code == 200:
            rates = response.json()
            # Convert to numpy structured array to mimic MT5
            import numpy as np
            if not rates:
                return None
            dtype = [('time', 'i8'), ('open', 'f8'), ('high', 'f8'), ('low', 'f8'),
                     ('close', 'f8'), ('tick_volume', 'i8'), ('spread', 'i4'), ('real_volume', 'i8')]
            arr = np.array([tuple(r.values()) for r in rates], dtype=dtype)
            return arr
        return None

# MT5 timeframe constants (match MT5 library)
TIMEFRAME_M1 = 1
TIMEFRAME_M5 = 5
TIMEFRAME_M15 = 15
TIMEFRAME_M30 = 30
TIMEFRAME_H1 = 16385
TIMEFRAME_H4 = 16388
TIMEFRAME_D1 = 16408

ORDER_TYPE_BUY = 0
ORDER_TYPE_SELL = 1
