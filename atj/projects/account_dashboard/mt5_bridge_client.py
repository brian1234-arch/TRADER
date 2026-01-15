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
    
    def symbols_get(self):
        """Get available symbols"""
        response = requests.get(f"{self.bridge_url}/symbols")
        if response.status_code == 200:
            symbols = response.json()
            from types import SimpleNamespace
            return [SimpleNamespace(**s) for s in symbols]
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
            arr = np.array([(r['time'], r['open'], r['high'], r['low'], r['close'], r['tick_volume'], r['spread'], r['real_volume']) for r in rates], dtype=dtype)
            return arr
        return None
    
    def copy_rates_from_pos(self, symbol: str, timeframe, start_pos: int, count: int):
        """Get OHLC data from position (mimics mt5.copy_rates_from_pos)"""
        from datetime import timedelta
        
        # Map timeframe constant to minutes per bar
        timeframe_minutes = {
            1: 1,      # M1
            5: 5,      # M5
            15: 15,    # M15
            30: 30,    # M30
            16385: 60, # H1
            16388: 240, # H4
            16408: 1440 # D1
        }
        minutes_per_bar = timeframe_minutes.get(timeframe, 15)
        
        # Calculate date range: get 'count' bars ending at 'start_pos' bars ago
        # For simplicity, we'll get a range that should contain enough bars
        # We need count bars, so we need at least count * minutes_per_bar minutes
        total_minutes = count * minutes_per_bar
        to_date = datetime.now()
        from_date = to_date - timedelta(minutes=total_minutes * 2)  # Get extra to ensure we have enough
        
        # Get rates using copy_rates_range
        rates = self.copy_rates_range(symbol, timeframe, from_date, to_date)
        if rates is None or len(rates) == 0:
            return None
        
        # Slice to get the requested bars (from start_pos, count bars)
        # MT5's copy_rates_from_pos: start_pos=0 means current bar, start_pos=1 means previous bar
        # We need to reverse the array to match MT5 behavior (most recent last)
        rates_list = list(rates)
        rates_list.reverse()  # Most recent first
        
        # Get the slice: from start_pos to start_pos+count
        if start_pos >= len(rates_list):
            return None
        
        end_pos = min(start_pos + count, len(rates_list))
        selected_rates = rates_list[start_pos:end_pos]
        
        # Convert back to numpy array
        import numpy as np
        dtype = [('time', 'i8'), ('open', 'f8'), ('high', 'f8'), ('low', 'f8'),
                 ('close', 'f8'), ('tick_volume', 'i8'), ('spread', 'i4'), ('real_volume', 'i8')]
        arr = np.array([(r['time'], r['open'], r['high'], r['low'], r['close'], r['tick_volume'], r['spread'], r['real_volume']) for r in selected_rates], dtype=dtype)
        return arr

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
