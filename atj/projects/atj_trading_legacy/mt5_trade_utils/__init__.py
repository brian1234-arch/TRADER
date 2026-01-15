
import pandas as pd
import requests

# function to send a market order
def send_market_order(mt5_bridge_client, symbol, volume, order_type, price, sl=0.0, tp=0.0, comment=''):
    
    payload = {
        "symbol": symbol,
        "type": order_type, # 'buy' or 'sell'
        "volume": volume,
        "price": price,
        "sl": sl,
        "tp": tp,
        "comment": comment # Add comment as it's useful for tracking
    }
    
    response = requests.post(f"{mt5_bridge_client.bridge_url}/order", json=payload)
    
    if response.status_code == 200:
        return response.json()
    else:
        print(f"Error placing order: {response.text}")
        return None


def close_position(mt5_bridge_client, position, comment=''):
    # The bridge /order endpoint can be used to close positions by sending a reverse order.
    # However, the bridge code doesn't explicitly expose a /close_position endpoint.
    # For now, this function will remain unimplemented or require a direct call to the /order endpoint
    # with appropriate reverse order parameters. This is a placeholder for future implementation.
    print(f"Warning: close_position not fully implemented for MT5BridgeClient. Position ticket: {position['ticket']}")
    return None


def close_all_positions(mt5_bridge_client, magic=None):
    # This will require fetching positions via the bridge and then sending close orders for each.
    # The bridge doesn't have a /close_all_positions endpoint directly.
    # This is a placeholder for future implementation.
    print("Warning: close_all_positions not fully implemented for MT5BridgeClient.")
    return None


def modify_sl_tp(mt5_bridge_client, ticket, stop_loss, take_profit):
    # This requires a specific endpoint in the bridge that accepts SL/TP modification.
    # The current bridge code doesn't expose a /modify_sltp endpoint directly.
    # This is a placeholder for future implementation.
    print(f"Warning: modify_sl_tp not fully implemented for MT5BridgeClient. Ticket: {ticket}")
    return None


def get_positions(mt5_bridge_client, magic=None):
    positions = mt5_bridge_client.positions_get()
    if positions:
        # Convert SimpleNamespace objects to dictionaries
        positions_df = pd.DataFrame([vars(p) for p in positions])
        
        if magic and 'magic' in positions_df.columns:
            positions_df = positions_df[positions_df['magic'] == magic]

        return positions_df

    else:
        return pd.DataFrame(columns=['ticket', 'time', 'time_msc', 'time_update', 'time_update_msc', 'type',
                                     'magic', 'identifier', 'reason', 'volume', 'price_open', 'sl', 'tp',
                                     'price_current', 'swap', 'profit', 'symbol', 'comment', 'external_id'])
