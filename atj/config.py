# Please go to README.md to set up config.py

mt5_credentials = {
    'login': 103964004,
    'password': '(Ab9sD<0',
    'server': 'FBS-Demo',
    'exe_path': '/home/brian/.wine/dosdevices/c:/Program Files/FBS MetaTrader 5/terminal64.exe'
}


def initialize_mt5():
    from atj.projects.account_dashboard.mt5_bridge_client import MT5BridgeClient
    
    mt5 = MT5BridgeClient()
    if not mt5.initialize():
        raise ConnectionError("Failed to connect to MT5 bridge")
    return mt5