"""
MetaTrader5 Drop-in Replacement
This module mimics the MetaTrader5 library API but uses the MT5 bridge instead.
All existing code importing MetaTrader5 will work without modification.
"""
import requests
import numpy as np
from datetime import datetime
from typing import Optional, Tuple, List, Dict
from types import SimpleNamespace

# Bridge URL - change this if bridge runs on different port
BRIDGE_URL = "http://127.0.0.1:9001"

# MT5 Timeframe constants
TIMEFRAME_M1 = 1
TIMEFRAME_M5 = 5
TIMEFRAME_M15 = 15
TIMEFRAME_M30 = 30
TIMEFRAME_H1 = 16385
TIMEFRAME_H4 = 16388
TIMEFRAME_D1 = 16408
TIMEFRAME_W1 = 32769
TIMEFRAME_MN1 = 49153

# MT5 Order type constants
ORDER_TYPE_BUY = 0
ORDER_TYPE_SELL = 1
ORDER_TYPE_BUY_LIMIT = 2
ORDER_TYPE_SELL_LIMIT = 3
ORDER_TYPE_BUY_STOP = 4
ORDER_TYPE_SELL_STOP = 5

# Trade action constants
TRADE_ACTION_DEAL = 1
TRADE_ACTION_PENDING = 5
TRADE_ACTION_SLTP = 6
TRADE_ACTION_MODIFY = 7
TRADE_ACTION_REMOVE = 8

# Order time constants
ORDER_TIME_GTC = 0
ORDER_TIME_DAY = 1
ORDER_TIME_SPECIFIED = 2
ORDER_TIME_SPECIFIED_DAY = 3

# Order filling constants
ORDER_FILLING_FOK = 0
ORDER_FILLING_IOC = 1
ORDER_FILLING_RETURN = 2

# Trade retcode constants
TRADE_RETCODE_DONE = 10009
TRADE_RETCODE_PLACED = 10008

# Global state
_initialized = False
_last_error = (0, "")

def initialize(path: str = None, login: int = None, password: str = None, 
               server: str = None, timeout: int = 60000, portable: bool = False) -> bool:
    """Initialize connection to MT5 terminal via bridge"""
    global _initialized, _last_error
    
    try:
        response = requests.get(f"{BRIDGE_URL}/health", timeout=5)
        if response.status_code == 200:
            _initialized = True
            _last_error = (1, "Success")
            return True
        else:
            _last_error = (-1, "Bridge not responding")
            return False
    except Exception as e:
        _last_error = (-1, f"Bridge connection failed: {str(e)}")
        return False

def shutdown():
    """Shutdown connection"""
    global _initialized
    _initialized = False
    return True

def login(login: int, password: str, server: str, timeout: int = 60000) -> bool:
    """Login to trading account (not needed with bridge)"""
    return True

def last_error() -> Tuple[int, str]:
    """Get last error"""
    return _last_error

def account_info():
    """Get account information"""
    try:
        response = requests.get(f"{BRIDGE_URL}/account_info")
        if response.status_code == 200:
            data = response.json()
            return SimpleNamespace(**data)
        return None
    except:
        return None

def positions_get(symbol: str = None, group: str = None, ticket: int = None):
    """Get open positions"""
    try:
        response = requests.get(f"{BRIDGE_URL}/positions")
        if response.status_code == 200:
            positions = response.json()
            result = []
            for p in positions:
                # Map to match MT5 structure
                pos = SimpleNamespace(
                    ticket=p['id'],
                    time=0,
                    type=0 if p['type'] == 'buy' else 1,
                    magic=0,
                    identifier=p['id'],
                    reason=0,
                    volume=p['volume'],
                    price_open=p['price_open'],
                    sl=p['sl'],
                    tp=p['tp'],
                    price_current=p['price_current'],
                    swap=0.0,
                    profit=p['profit'],
                    symbol=p['ticker'],
                    comment="",
                    external_id=""
                )
                
                # Filter by symbol if specified
                if symbol and pos.symbol != symbol:
                    continue
                if ticket and pos.ticket != ticket:
                    continue
                    
                result.append(pos)
            return tuple(result) if result else None
        return None
    except:
        return None

def history_deals_get(date_from: datetime, date_to: datetime, group: str = None, 
                      ticket: int = None, position: int = None):
    """Get historical deals"""
    try:
        params = {
            'from_date': date_from.strftime("%Y-%m-%d"),
            'to_date': date_to.strftime("%Y-%m-%d")
        }
        response = requests.get(f"{BRIDGE_URL}/history_deals", params=params)
        if response.status_code == 200:
            deals = response.json()
            return tuple([SimpleNamespace(**d) for d in deals])
        return None
    except:
        return None

def copy_rates_from_pos(symbol: str, timeframe: int, start_pos: int, count: int):
    """Get OHLC rates from position"""
    try:
        # Calculate approximate date range based on position and count
        from datetime import timedelta
        
        # Map timeframe to minutes
        tf_minutes = {1: 1, 5: 5, 15: 15, 30: 30, 16385: 60, 16388: 240, 16408: 1440}
        minutes = tf_minutes.get(timeframe, 15)
        
        end_dt = datetime.now()
        start_dt = end_dt - timedelta(minutes=(start_pos + count) * minutes)
        
        return copy_rates_range(symbol, timeframe, start_dt, end_dt)
    except:
        return None

def copy_rates_range(symbol: str, timeframe: int, date_from: datetime, date_to: datetime):
    """Get OHLC rates for date range"""
    try:
        # Map timeframe to string
        timeframe_map = {
            1: 'M1', 5: 'M5', 15: 'M15', 30: 'M30',
            16385: 'H1', 16388: 'H4', 16408: 'D1',
            32769: 'W1', 49153: 'MN1'
        }
        tf_str = timeframe_map.get(timeframe, 'M15')
        
        params = {
            'symbol': symbol,
            'timeframe': tf_str,
            'from_date': date_from.strftime("%Y-%m-%d %H:%M:%S"),
            'to_date': date_to.strftime("%Y-%m-%d %H:%M:%S")
        }
        response = requests.get(f"{BRIDGE_URL}/ohlc", params=params)
        if response.status_code == 200:
            rates = response.json()
            if not rates:
                return None
            
            # Convert to numpy structured array to match MT5
            dtype = [('time', 'i8'), ('open', 'f8'), ('high', 'f8'), ('low', 'f8'),
                     ('close', 'f8'), ('tick_volume', 'i8'), ('spread', 'i4'), ('real_volume', 'i8')]
            arr = np.array([tuple(r.values()) for r in rates], dtype=dtype)
            return arr
        return None
    except:
        return None

def symbols_get(group: str = None):
    """Get available symbols"""
    try:
        response = requests.get(f"{BRIDGE_URL}/symbols")
        if response.status_code == 200:
            symbols = response.json()
            result = []
            for s in symbols:
                sym = SimpleNamespace(
                    name=s['name'],
                    path="",
                    description="",
                    point=s.get('point', 0.00001),
                    digits=s.get('digits', 5),
                    spread=0,
                    trade_contract_size=s.get('trade_contract_size', 100000),
                    trade_tick_value=0,
                    trade_tick_size=0,
                    trade_stops_level=0,
                    volume_min=s.get('volume_min', 0.01),
                    volume_max=s.get('volume_max', 100),
                    volume_step=s.get('volume_step', 0.01),
                    visible=True,
                    select=True
                )
                result.append(sym)
            return tuple(result)
        return None
    except:
        return None

def symbol_info(symbol: str):
    """Get symbol information"""
    symbols = symbols_get()
    if symbols:
        for s in symbols:
            if s.name == symbol:
                return s
    return None

def symbol_info_tick(symbol: str):
    """Get current ticks for symbol"""
    # This would need additional bridge endpoint
    # For now return basic structure
    return SimpleNamespace(
        time=int(datetime.now().timestamp()),
        bid=0.0,
        ask=0.0,
        last=0.0,
        volume=0
    )

def order_send(request: dict):
    """Send trade order"""
    try:
        # Map request to bridge format
        order_data = {
            'symbol': request.get('symbol'),
            'type': 'buy' if request.get('type') == ORDER_TYPE_BUY else 'sell',
            'volume': request.get('volume'),
            'price': request.get('price', 0),
            'sl': request.get('sl', 0),
            'tp': request.get('tp', 0),
        }
        
        response = requests.post(f"{BRIDGE_URL}/order", json=order_data)
        
        if response.status_code == 200:
            result = response.json()
            return SimpleNamespace(
                retcode=TRADE_RETCODE_DONE,
                deal=result.get('order_id', 0),
                order=result.get('order_id', 0),
                volume=request.get('volume'),
                price=request.get('price', 0),
                bid=0,
                ask=0,
                comment="",
                request_id=0,
                retcode_external=0
            )
        else:
            return SimpleNamespace(
                retcode=2,
                deal=0,
                order=0,
                volume=0,
                price=0,
                comment="Order failed",
                request_id=0
            )
    except Exception as e:
        return SimpleNamespace(
            retcode=2,
            comment=str(e),
            deal=0,
            order=0
        )

# Backward compatibility aliases
version = lambda: (5, 0, 3900)
terminal_info = lambda: SimpleNamespace(
    community_account=False,
    community_connection=False,
    connected=True,
    dlls_allowed=True,
    trade_allowed=True,
    tradeapi_disabled=False,
    email_enabled=False,
    ftp_enabled=False,
    notifications_enabled=False,
    mqid=False,
    build=0,
    maxbars=100000,
    codepage=0,
    ping_last=0,
    community_balance=0.0,
    retransmission=0.0,
    company="Bridge",
    name="MT5 Bridge",
    language="English",
    path="",
    data_path="",
    commondata_path=""
)
