

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))) # This inserts /home/brian/Downloads/TRADER

from dash import Dash, html, dcc, Output, Input, State, dash_table, exceptions, ctx
import dash_bootstrap_components as dbc
from atj.projects.account_dashboard.mt5_bridge_client import MT5BridgeClient, TIMEFRAME_M15, TIMEFRAME_M1, TIMEFRAME_M5, TIMEFRAME_M30, TIMEFRAME_H1, TIMEFRAME_H4, TIMEFRAME_D1
from datetime import datetime, timedelta
import pandas as pd
import plotly.express as px
import plotly.io as pio
import plotly.graph_objects as go
import subprocess

from atj.projects.atj_trading_legacy.backtester import create_price_fig, get_ohlc_history
from atj.projects.atj_trading_legacy.mt5_trade_utils import get_positions



pio.templates.default = "plotly_dark"
pd.set_option('display.width', None)

mt5 = MT5BridgeClient()
mt5.initialize()

app = Dash(__name__, external_stylesheets=[dbc.themes.DARKLY], suppress_callback_exceptions=True)

navbar = dbc.NavbarSimple(
    children=[
        dbc.NavItem(dbc.NavLink("Dashboard", href="/", id="nav-dashboard")),
        dbc.NavItem(dbc.NavLink("Bots", href="/bots", id="nav-bots")),
        dbc.NavItem(dbc.NavLink("Analysis", href="/analysis", id="nav-analysis")),
    ],
    brand="Account Dashboard",
    brand_href="/",
    color="dark",
    dark=True,
)


def bots_layout():
    return html.Div([
        html.H2("Bots"),
        html.Div(id='bots-status'),
    ])


def analysis_layout():
    timeframe_options = [
        {"label": "M1", "value": TIMEFRAME_M1},
        {"label": "M5", "value": TIMEFRAME_M5},
        {"label": "M15", "value": TIMEFRAME_M15},
        {"label": "M30", "value": TIMEFRAME_M30},
        {"label": "H1", "value": TIMEFRAME_H1},
        {"label": "H4", "value": TIMEFRAME_H4},
        {"label": "D1", "value": TIMEFRAME_D1},
    ]

    return html.Div([
        html.H2("Analysis"),
        dbc.Row([
            dbc.Col([
                dbc.Label("Symbol"),
                dcc.Input(id='analysis-symbol', type='text', value='US100', style={'width': '100%'}),
            ], width=4),
            dbc.Col([
                dbc.Label("Timeframe"),
                dcc.Dropdown(id='analysis-timeframe', options=timeframe_options, value=TIMEFRAME_M15, clearable=False),
            ], width=4),
            dbc.Col([
                dbc.Label("Lookback (hours)"),
                dcc.Input(id='analysis-hours', type='number', value=72, min=1, max=2000, step=1, style={'width': '100%'}),
            ], width=4),
        ]),
        html.Br(),
        dcc.Graph(id='analysis-ohlc-graph'),
    ])


def dashboard_layout():
    return html.Div([
        html.H1('Account Dashboard'),
        html.Hr(),
        html.Div(id='dashboard-stats'),
        html.Br(),
        dbc.Row([
            dbc.Col([dcc.Graph(id='pnl-graph')]),
        ]),
        dcc.Graph(id='trade-graph', style={'display': 'none'}),
        html.Br(),
        html.H2('Open Trades'),
        dash_table.DataTable(
            id='open-trades-table',
            data=[],
            columns=[],
            style_cell={'background-color': '#111111'},
            page_size=20,
            row_selectable='single',
            cell_selectable=False,
            selected_rows=[],
        ),
        html.Br(),
        html.H2('Closed Trades'),
        dash_table.DataTable(
            id='closed-trades-table',
            data=[],
            columns=[],
            style_cell={'background-color': '#111111'},
            page_size=20,
            row_selectable='single',
            cell_selectable=False,
            selected_rows=[],
        ),
    ])


app.layout = html.Div([
    dcc.Location(id='url'),
    navbar,
    dcc.Interval(id='interval', interval=5000, n_intervals=0),
    dcc.Store(id='store-selected-trade'),
    dcc.Store(id='store-realtime-pnl'),
    dcc.Store(id='store-realtime-equity'),
    html.Div(id='store-output'),
    html.Div(dashboard_layout(), id='dashboard-page'),
    html.Div(bots_layout(), id='bots-page', style={'display': 'none'}),
    html.Div(analysis_layout(), id='analysis-page', style={'display': 'none'}),
], style={'margin-left': '5%', 'margin-right': '5%', 'margin-top': '20px'})


@app.callback(
    Output('dashboard-page', 'style'),
    Output('bots-page', 'style'),
    Output('analysis-page', 'style'),
    Input('url', 'pathname'),
)
def route_page(pathname):
    hide = {'display': 'none'}
    show = {'display': 'block'}
    if pathname == '/bots':
        return hide, show, hide
    if pathname == '/analysis':
        return hide, hide, show
    return show, hide, hide


@app.callback(
    Output('dashboard-stats', 'children'),
    Output('pnl-graph', 'figure'),
    Output('trade-graph', 'figure'),
    Output('store-realtime-pnl', 'data'),
    Output('store-realtime-equity', 'data'),
    Output('open-trades-table', 'data'),
    Output('open-trades-table', 'columns'),
    Output('open-trades-table', 'selected_rows'),
    Output('closed-trades-table', 'data'),
    Output('closed-trades-table', 'columns'),
    Output('closed-trades-table', 'selected_rows'),
    Input('interval', 'n_intervals'),
    Input('store-selected-trade', 'data'),
    Input('store-realtime-pnl', 'data'),
    Input('store-realtime-equity', 'data'),
    State('url', 'pathname'),
)
def update_dashboard(n_intervals, selected_trade, realtime_pnl_store, realtime_equity_store, pathname):
    if pathname != '/':
        raise exceptions.PreventUpdate

    type_dict = {0: 'buy', 1: 'sell', 2: 'deposit'}

    open_selected_rows = []
    closed_selected_rows = []
    if selected_trade:
        if selected_trade['type_row'] == 'opened':
            open_selected_rows = [selected_trade['row_id']]
        elif selected_trade['type_row'] == 'closed':
            closed_selected_rows = [selected_trade['row_id']]


    deals = mt5.history_deals_get(datetime(2000, 1, 1), datetime.now() + timedelta(hours=3))
    if not deals or len(deals) == 0:
        deals_df = pd.DataFrame()
        deals_df_in = pd.DataFrame()
        deals_df_out = pd.DataFrame()
        trades_df = pd.DataFrame()
        out_deals = pd.DataFrame()
    else:
        # Convert SimpleNamespace objects to dictionaries
        deals_dict = [vars(d) for d in deals]
        deals_df = pd.DataFrame(deals_dict)
        if 'time' in deals_df.columns:
            deals_df['time'] = pd.to_datetime(deals_df['time'], unit='s')
            deals_df['date'] = deals_df['time'].dt.date
        else:
            deals_df['date'] = pd.NaT

        if 'entry' in deals_df.columns:
            in_cols = ['position_id', 'time', 'symbol', 'type', 'commission', 'price', 'magic']
            deals_df_in = deals_df[deals_df['entry'] == 0][in_cols] if len(deals_df[deals_df['entry'] == 0]) > 0 else pd.DataFrame(columns=in_cols)

            out_cols = ['position_id', 'time', 'volume', 'price', 'commission', 'swap', 'profit', 'comment']
            deals_df_out = deals_df[deals_df['entry'] == 1][out_cols] if len(deals_df[deals_df['entry'] == 1]) > 0 else pd.DataFrame(columns=out_cols)
        else:
            deals_df_in = pd.DataFrame()
            deals_df_out = pd.DataFrame()

    if len(deals_df_in) > 0 and len(deals_df_out) > 0:
        trades_df = deals_df_in.merge(deals_df_out, on='position_id', suffixes=['_in', '_out'])
        trades_df = trades_df.rename(columns={'time_in': 'open_time', 'time_out': 'close_time',
                                              'price_in': 'open_price', 'price_out': 'close_price',
                                              'type': 'order_type'})

        trades_df['commission'] = trades_df['commission_in'] + trades_df['commission_out']

        trades_df = trades_df[['position_id', 'symbol', 'open_time', 'open_price', 'order_type', 'volume',
                               'close_time', 'close_price', 'swap', 'commission', 'profit']]
        trades_df['order_type'] = trades_df['order_type'].apply(lambda x: type_dict.get(x, 'unknown'))
        if 'open_time' in trades_df.columns:
            trades_df = trades_df.sort_values('open_time', ascending=False)
    else:
        trades_df = pd.DataFrame(columns=['position_id', 'symbol', 'open_time', 'open_price', 'order_type', 'volume',
                                         'close_time', 'close_price', 'swap', 'commission', 'profit'])

    if 'entry' in deals_df.columns and len(deals_df[deals_df['entry'] == 1]) > 0:
        out_deals = deals_df[deals_df['entry'] == 1].copy()
        out_deals['pnl'] = out_deals['profit'].cumsum()
        out_deals_by_date = out_deals.groupby('date', as_index=False)['pnl'].last()
    else:
        out_deals_by_date = pd.DataFrame(columns=['date', 'pnl'])

    # Real-time equity series
    if not isinstance(realtime_equity_store, dict):
        realtime_equity_store = {'t': [], 'equity': []}
    if 't' not in realtime_equity_store or 'equity' not in realtime_equity_store:
        realtime_equity_store = {'t': [], 'equity': []}

    closed_table_data = trades_df.to_dict('records')
    closed_table_columns = [{"name": i, "id": i} for i in trades_df.columns]

    open_trades_df = get_positions(mt5)
    if len(open_trades_df) > 0:
        if 'time_msc' in open_trades_df.columns and open_trades_df['time_msc'].fillna(0).astype('int64').max() > 0:
            open_trades_df['time'] = pd.to_datetime(open_trades_df['time_msc'], unit='ms')
        elif 'time' in open_trades_df.columns:
            open_trades_df['time'] = pd.to_datetime(open_trades_df['time'], unit='s')
        if 'type' in open_trades_df.columns:
            open_trades_df['type'] = open_trades_df['type'].apply(lambda x: type_dict.get(x, 'unknown'))
        if 'time' in open_trades_df.columns:
            open_trades_df = open_trades_df.sort_values('time', ascending=False)

    open_table_data = open_trades_df.to_dict('records')
    open_table_columns = [{"name": i, "id": i} for i in open_trades_df.columns]

    account_info = mt5.account_info()
    if not account_info:
        empty_fig = px.line(title='')
        return (
            html.Div("Could not retrieve account info."),
            empty_fig,
            empty_fig,
            realtime_pnl_store,
            realtime_equity_store,
            open_table_data,
            open_table_columns,
            open_selected_rows,
            closed_table_data,
            closed_table_columns,
            closed_selected_rows,
        )


    balance = account_info.balance
    equity = account_info.equity
    floating_pnl = round(equity - balance, 2)

    now_ts = datetime.now().isoformat(timespec='seconds')
    realtime_equity_store['t'] = (realtime_equity_store.get('t') or []) + [now_ts]
    realtime_equity_store['equity'] = (realtime_equity_store.get('equity') or []) + [equity]
    realtime_equity_store['t'] = realtime_equity_store['t'][-500:]
    realtime_equity_store['equity'] = realtime_equity_store['equity'][-500:]

    equity_series_df = pd.DataFrame({'time': realtime_equity_store['t'], 'equity': realtime_equity_store['equity']})
    pnl_fig = px.line(equity_series_df, x='time', y='equity', title='Real-time Equity', height=500)

    # Keep legacy store in sync for older client sessions
    if not isinstance(realtime_pnl_store, dict):
        realtime_pnl_store = {'t': [], 'pnl': []}
    if 't' not in realtime_pnl_store or 'pnl' not in realtime_pnl_store:
        realtime_pnl_store = {'t': [], 'pnl': []}
    realtime_pnl_store['t'] = realtime_equity_store['t']
    realtime_pnl_store['pnl'] = realtime_equity_store['equity']

    trade_fig = px.line(title='')
    
    # Calculate YTD profit
    if len(deals_df) > 0 and 'type' in deals_df.columns and 'profit' in deals_df.columns:
        deposits = deals_df[deals_df['type'] == 2]['profit'].sum() if len(deals_df[deals_df['type'] == 2]) > 0 else 0
        ytd_profit = round(equity - deposits, 2)
    else:
        ytd_profit = round(equity - balance, 2)

    floating_pnl_color = 'green' if floating_pnl >= 0 else 'red'
    ytd_profit_color = 'green' if ytd_profit >= 0 else 'red'

    stats_row = dbc.Row([
        dbc.Col(html.Div([html.H4('Floating PnL'), html.H3(floating_pnl, style={'color': floating_pnl_color})]),
                style={'text-align': 'center'}),
        dbc.Col(html.Div([html.H4('Balance'), html.H3(balance)]), style={'text-align': 'center'}),
        dbc.Col(html.Div([html.H4('Equity'), html.H3(equity)]), style={'text-align': 'center'}),
        dbc.Col(html.Div([html.H4('YTD Profit'), html.H3(ytd_profit, style={'color': ytd_profit_color})]),
                style={'text-align': 'center'}),
    ], style={'margin-left': '5%', 'margin-right': '5%', 'padding-top': '10px'})

    stats_box = html.Div([stats_row], style={'height': '100px', 'width': '100%', 'background-color': '#111111'})

    return (
        stats_box,
        pnl_fig,
        trade_fig,
        realtime_pnl_store,
        realtime_equity_store,
        open_table_data,
        open_table_columns,
        open_selected_rows,
        closed_table_data,
        closed_table_columns,
        closed_selected_rows,
    )


@app.callback(
    Output('bots-status', 'children'),
    Input('interval', 'n_intervals'),
    State('url', 'pathname'),
)
def update_bots_status(n_intervals, pathname):
    if pathname != '/bots':
        raise exceptions.PreventUpdate

    patterns = [
        'atj/projects/trading_bots/',
        'us100_momentum_bot.py',
        'breakout_bot.py',
        'de40_breakout_tradingbot.py',
    ]

    cmd = "pgrep -af 'python.*(trading_bots|us100_momentum_bot.py|breakout_bot.py|de40_breakout_tradingbot.py)' || true"
    try:
        out = subprocess.check_output(cmd, shell=True, text=True)
    except Exception:
        out = ""

    rows = []
    for line in (out or "").splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) != 2:
            continue
        pid, command = parts
        rows.append({"pid": pid, "command": command})

    if not rows:
        return html.Div("No bot processes detected.")

    df = pd.DataFrame(rows)
    return dash_table.DataTable(
        data=df.to_dict('records'),
        columns=[{"name": i, "id": i} for i in df.columns],
        style_cell={'background-color': '#111111', 'whiteSpace': 'normal', 'height': 'auto'},
        page_size=20,
    )


@app.callback(
    Output('analysis-ohlc-graph', 'figure'),
    Input('interval', 'n_intervals'),
    Input('analysis-symbol', 'value'),
    Input('analysis-timeframe', 'value'),
    Input('analysis-hours', 'value'),
    State('url', 'pathname'),
)
def update_analysis_chart(n_intervals, symbol, timeframe, hours, pathname):
    if pathname != '/analysis':
        raise exceptions.PreventUpdate

    if not symbol:
        return px.line(title='OHLC')

    try:
        hours = int(hours) if hours else 72
    except Exception:
        hours = 72

    end_dt = datetime.now()
    start_dt = end_dt - timedelta(hours=hours)

    rates = mt5.copy_rates_range(symbol, timeframe, start_dt, end_dt)
    if rates is None or len(rates) == 0:
        return px.line(title=f'OHLC (No data) - {symbol}')

    df = pd.DataFrame(rates)
    if 'time' in df.columns:
        df['time'] = pd.to_datetime(df['time'], unit='s')
    else:
        return px.line(title=f'OHLC (Invalid data) - {symbol}')

    fig = go.Figure(data=[go.Candlestick(
        x=df['time'],
        open=df['open'],
        high=df['high'],
        low=df['low'],
        close=df['close'],
    )])
    fig.update_layout(
        title=f"{symbol} OHLC",
        height=650,
        xaxis_rangeslider_visible=False,
        template='plotly_dark'
    )
    return fig

@app.callback(
    Output('store-selected-trade', 'data'),
    Input('open-trades-table', 'selected_rows'),
    State('open-trades-table', 'data'),
    Input('closed-trades-table', 'selected_rows'),
    State('closed-trades-table', 'data')
)
def save_open_trade_data(open_trade_row, open_data, closed_trade_row, closed_data):

    if len(ctx.triggered) == 2:
        raise exceptions.PreventUpdate

    if ctx.triggered[0]['prop_id'] == 'open-trades-table.selected_rows':
        open_trade = open_data[open_trade_row[0]]
        open_trade['type_row'] = 'opened'
        open_trade['row_id'] = open_trade_row[0]
        return open_trade
    elif ctx.triggered[0]['prop_id'] == 'closed-trades-table.selected_rows':
        closed_trade = closed_data[closed_trade_row[0]]
        closed_trade['type_row'] = 'closed'
        closed_trade['row_id'] = closed_trade_row[0]
        return closed_trade


@app.callback(
    Output('store-output', 'children'),
    Input('store-selected-trade', 'data')
)
def show_store_output(data):
    return [str(data)]


def create_trade_chart(trade_data):

    if not trade_data:
        return px.line(height=500, title='Trade Chart')

    if trade_data['type_row'] == 'opened':
        ticket = trade_data['ticket']
        symbol = trade_data['symbol']
        volume = trade_data['volume']
        order_type = trade_data['type']
        open_time = trade_data['time']
        open_price = trade_data['price_open']
        close_time = datetime.now()
        close_price = trade_data['price_current']
        sl = trade_data['sl']
        tp = trade_data['tp']

        open_time = pd.to_datetime(open_time)
        close_time = pd.to_datetime(close_time)

        start_dt = open_time - timedelta(hours=3)
        end_dt = close_time + timedelta(hours=3)

        ohlc = get_ohlc_history(mt5, symbol, TIMEFRAME_M15, start_dt, end_dt)

        trades_fig = create_price_fig(ohlc, title=f"{symbol} - {str(ticket)}", height=500)

        trades_fig.add_hline(y=close_price, line_width=1, line_dash="solid", line_color="white")

        trades_fig.add_hline(y=open_price, line_width=1, line_dash="dashdot", line_color="yellow")

        if sl != 0.0:
            trades_fig.add_hline(y=sl, line_width=1, line_dash="dashdot", line_color="red")
            trades_fig.add_annotation(x=open_time, y=sl, text='sl', font=dict(size=17),
                                      showarrow=False, yshift=20)
        if tp != 0.0:
            trades_fig.add_hline(y=tp, line_width=1, line_dash="dashdot", line_color="red")
            trades_fig.add_annotation(x=open_time, y=tp, text='tp', font=dict(size=17),
                                      showarrow=False, yshift=20)

        ann_text = f"{order_type} {str(volume)}"
        trades_fig.add_annotation(x=open_time, y=open_price,
                                  text=ann_text,
                                  font=dict(size=17),
                                  showarrow=False,
                                  yshift=20)

        if order_type == 'buy':
            rect_color = 'green' if close_price >= open_price else 'red'
        elif order_type == 'sell':
            rect_color = 'red' if close_price >= open_price else 'green'

        trades_fig.add_shape(type="rect",
                             x0=start_dt, y0=open_price, x1=end_dt, y1=close_price,
                             line=dict(
                                 color=rect_color,
                                 width=1,
                             ),
                             fillcolor=rect_color,
                             opacity=0.2,
                             )

        trades_fig.add_vline(x=open_time, line_color='white', line_width=1, line_dash='dash', opacity=0.4)

    elif trade_data['type_row'] == 'closed':
        ticket = trade_data['position_id']
        symbol = trade_data['symbol']
        volume = trade_data['volume']
        order_type = trade_data['order_type']
        open_time = trade_data['open_time']
        open_price = trade_data['open_price']
        close_time = trade_data['close_time']
        close_price = trade_data['close_price']
        profit = trade_data['profit']
        sl = 0.0
        tp = 0.0

        open_time = pd.to_datetime(open_time)
        close_time = pd.to_datetime(close_time)

        line_color = 'green' if profit >= 0 else 'red'

        start_dt = open_time - timedelta(hours=3)
        end_dt = close_time + timedelta(hours=3)
        ohlc = get_ohlc_history(mt5, symbol, TIMEFRAME_M15, start_dt, end_dt)
        trades_fig = create_price_fig(ohlc, title=f"{symbol} - {str(ticket)}", height=500)

        trades_fig.add_shape(type="line",
                          x0=open_time, y0=open_price, x1=close_time, y1=close_price,
                          line=dict(
                              color=line_color,
                              width=2,
                              dash="dashdot"))

    return trades_fig


if __name__ == '__main__':
    app.run(port=8021)