import MetaTrader5 as mt5
from flask import Flask, request, jsonify
import sys

app = Flask(__name__)

import time

# MT5 Path (Adjust if your installation folder is different)
MT5_PATH = "C:\\Program Files\\FBS MetaTrader 5\\terminal64.exe"

# Initialize MT5 with retries
connected = False
for i in range(5):
    # 1. Try to connect to an already running instance
    if mt5.initialize():
        connected = True
        print("Successfully connected to existing MetaTrader 5 instance")
        break
    
    # 2. If no instance found, try to launch it (only on the first few attempts)
    print(f"Connection attempt {i+1} failed, trying to launch MT5...")
    if mt5.initialize(path=MT5_PATH, portable=True):
        connected = True
        print("Successfully launched and connected to MetaTrader 5")
        break
    
    print(f"mt5.initialize() failed, error code =", mt5.last_error())
    time.sleep(3)

if not connected:
    print("MT5 initialization failed after 5 attempts.")
    sys.exit()

@app.route('/', methods=['GET'])
def index():
    return jsonify({"status": "bridge running", "mt5_connected": True})

@app.route('/positions', methods=['GET'])
def get_positions():
    positions = mt5.positions_get()
    if positions is None:
        return jsonify([])
    
    result = []
    for p in positions:
        result.append({
            "ticker": p.symbol,
            "id": p.ticket,
            "time": p.time,
            "time_msc": getattr(p, 'time_msc', 0),
            "type": "buy" if p.type == mt5.ORDER_TYPE_BUY else "sell",
            "volume": p.volume,
            "price_open": p.price_open,
            "price_current": p.price_current,
            "sl": p.sl,
            "tp": p.tp,
            "profit": p.profit
        })
    return jsonify(result)

@app.route('/symbols', methods=['GET'])
def get_symbols():
    symbols = mt5.symbols_get()
    if symbols is None:
        return jsonify([])
    
    result = []
    for s in symbols:
        result.append({
            "name": s.name,
            "digits": s.digits,
            "point": s.point,
            "trade_contract_size": s.trade_contract_size,
            "volume_min": s.volume_min,
            "volume_max": s.volume_max,
            "volume_step": s.volume_step,
        })
    return jsonify(result)

@app.route('/order', methods=['POST'])
def place_order():
    data = request.json
    symbol = data.get('symbol')
    order_type = data.get('type') # 'buy' or 'sell'
    volume = float(data.get('volume'))
    price = float(data.get('price'))
    sl = float(data.get('sl', 0))
    tp = float(data.get('tp', 0))
    
    request_dict = {
        "action": mt5.TRADE_ACTION_DEAL,
        "symbol": symbol,
        "volume": volume,
        "type": mt5.ORDER_TYPE_BUY if order_type == 'buy' else mt5.ORDER_TYPE_SELL,
        "price": price,
        "sl": sl,
        "tp": tp,
        "magic": 123456,
        "comment": "Nawwa Scalper Terminal",
        "type_time": mt5.ORDER_TIME_GTC,
        "type_filling": mt5.ORDER_FILLING_IOC,
    }
    
    result = mt5.order_send(request_dict)
    if result.retcode != mt5.TRADE_RETCODE_DONE:
        return jsonify({"success": False, "error": result.comment}), 400
    
    return jsonify({"success": True, "order_id": result.order})

@app.route('/account_info', methods=['GET'])
def get_account_info():
    account_info = mt5.account_info()
    if account_info is None:
        return jsonify({"error": "Failed to get account info"}), 400
    
    return jsonify({
        "balance": account_info.balance,
        "equity": account_info.equity,
        "margin": account_info.margin,
        "margin_free": account_info.margin_free,
        "profit": account_info.profit,
        "credit": account_info.credit,
        "currency": account_info.currency,
        "leverage": account_info.leverage
    })

@app.route('/history_deals', methods=['GET'])
def get_history_deals():
    # Get parameters from query string
    from_date = request.args.get('from_date')  # Format: "2000-01-01"
    to_date = request.args.get('to_date')      # Format: "2024-01-14"
    
    if not from_date or not to_date:
        return jsonify({"error": "from_date and to_date required"}), 400
    
    from datetime import datetime
    from_dt = datetime.strptime(from_date, "%Y-%m-%d")
    to_dt = datetime.strptime(to_date, "%Y-%m-%d")
    
    deals = mt5.history_deals_get(from_dt, to_dt)
    if deals is None:
        return jsonify([])
    
    result = []
    for d in deals:
        result.append({
            "ticket": d.ticket,
            "order": d.order,
            "time": d.time,
            "type": d.type,
            "entry": d.entry,
            "position_id": d.position_id,
            "volume": d.volume,
            "price": d.price,
            "commission": d.commission,
            "swap": d.swap,
            "profit": d.profit,
            "symbol": d.symbol,
            "comment": d.comment,
            "magic": d.magic
        })
    return jsonify(result)

@app.route('/ohlc', methods=['GET'])
def get_ohlc():
    # Get parameters
    symbol = request.args.get('symbol')
    timeframe = request.args.get('timeframe', 'M15')  # e.g., M1, M5, M15, H1, D1
    from_date = request.args.get('from_date')
    to_date = request.args.get('to_date')
    
    if not symbol or not from_date or not to_date:
        return jsonify({"error": "symbol, from_date, and to_date required"}), 400
    
    # Map timeframe string to MT5 constant
    timeframe_map = {
        'M1': mt5.TIMEFRAME_M1,
        'M5': mt5.TIMEFRAME_M5,
        'M15': mt5.TIMEFRAME_M15,
        'M30': mt5.TIMEFRAME_M30,
        'H1': mt5.TIMEFRAME_H1,
        'H4': mt5.TIMEFRAME_H4,
        'D1': mt5.TIMEFRAME_D1
    }
    
    tf = timeframe_map.get(timeframe)
    if tf is None:
        return jsonify({"error": f"Invalid timeframe: {timeframe}"}), 400
    
    from datetime import datetime
    from_dt = datetime.strptime(from_date, "%Y-%m-%d %H:%M:%S")
    to_dt = datetime.strptime(to_date, "%Y-%m-%d %H:%M:%S")
    
    rates = mt5.copy_rates_range(symbol, tf, from_dt, to_dt)
    print(f"DEBUG: Raw rates from MT5: {rates}", file=sys.stderr)
    if rates is None:
        return jsonify([])
    
    result = []
    for r in rates:
        print(f"DEBUG: Processing rate: time={r['time']}, open={r['open']}, high={r['high']}, low={r['low']}, close={r['close']}", file=sys.stderr)
        result.append({
            "time": int(r['time']),
            "open": float(r['open']),
            "high": float(r['high']),
            "low": float(r['low']),
            "close": float(r['close']),
            "tick_volume": int(r['tick_volume']),
            "spread": int(r['spread']),
            "real_volume": int(r['real_volume'])
        })
    return jsonify(result)

@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok", "mt5_connected": True})

if __name__ == "__main__":
    # In Wine, we usually use localhost
    app.run(host='127.0.0.1', port=9001)
