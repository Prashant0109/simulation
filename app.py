import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas_ta as ta
from datetime import datetime, timedelta
from database import (
    init_db, add_to_watchlist, remove_from_watchlist, get_watchlist,
    add_price_alert, get_active_alerts, check_and_trigger_alerts, delete_alert
)

init_db()

st.set_page_config(page_title="NSE Swing Trade Strategy", layout="wide")

st.title("🎯 NSE Swing Trade Identifier")
st.markdown("Identify swing trading opportunities in NSE stocks using technical indicators")

def get_nse_symbol(symbol):
    return f"{symbol}.NS"

def fetch_stock_data(symbol, period="6mo"):
    try:
        nse_symbol = get_nse_symbol(symbol)
        stock = yf.Ticker(nse_symbol)
        df = stock.history(period=period)
        if df.empty:
            return None
        return df
    except Exception as e:
        st.error(f"Error fetching data for {symbol}: {str(e)}")
        return None

def calculate_indicators(df):
    df = df.copy()
    
    df['EMA_9'] = ta.ema(df['Close'], length=9)
    df['EMA_21'] = ta.ema(df['Close'], length=21)
    df['SMA_50'] = ta.sma(df['Close'], length=50)
    df['SMA_200'] = ta.sma(df['Close'], length=200)
    
    df['RSI'] = ta.rsi(df['Close'], length=14)
    
    macd = ta.macd(df['Close'], fast=12, slow=26, signal=9)
    if macd is not None:
        df['MACD'] = macd['MACD_12_26_9']
        df['MACD_Signal'] = macd['MACDs_12_26_9']
        df['MACD_Hist'] = macd['MACDh_12_26_9']
    else:
        df['MACD'] = None
        df['MACD_Signal'] = None
        df['MACD_Hist'] = None
    
    bbands = ta.bbands(df['Close'], length=20, std=2)
    if bbands is not None and not bbands.empty:
        bb_cols = bbands.columns.tolist()
        bbu_col = [col for col in bb_cols if col.startswith('BBU_')]
        bbm_col = [col for col in bb_cols if col.startswith('BBM_')]
        bbl_col = [col for col in bb_cols if col.startswith('BBL_')]
        
        df['BB_Upper'] = bbands[bbu_col[0]] if bbu_col else None
        df['BB_Middle'] = bbands[bbm_col[0]] if bbm_col else None
        df['BB_Lower'] = bbands[bbl_col[0]] if bbl_col else None
    else:
        df['BB_Upper'] = None
        df['BB_Middle'] = None
        df['BB_Lower'] = None
    
    df['ATR'] = ta.atr(df['High'], df['Low'], df['Close'], length=14)
    
    return df

def find_support_resistance(df, lookback=20):
    levels = []
    
    for i in range(lookback, len(df) - lookback):
        if df['Low'].iloc[i] == min(df['Low'].iloc[i-lookback:i+lookback]):
            levels.append(('Support', df['Low'].iloc[i], df.index[i]))
        
        if df['High'].iloc[i] == max(df['High'].iloc[i-lookback:i+lookback]):
            levels.append(('Resistance', df['High'].iloc[i], df.index[i]))
    
    recent_levels = {}
    for level_type, price, date in levels[-10:]:
        if level_type not in recent_levels:
            recent_levels[level_type] = []
        recent_levels[level_type].append(price)
    
    return recent_levels

def detect_swing_signals(df):
    signals = []
    
    if len(df) < 2:
        return signals
    
    latest = df.iloc[-1]
    prev = df.iloc[-2]
    
    if pd.notna(latest['EMA_9']) and pd.notna(latest['EMA_21']):
        if prev['EMA_9'] <= prev['EMA_21'] and latest['EMA_9'] > latest['EMA_21']:
            signals.append(("BUY", "EMA 9/21 Bullish Crossover", "Strong"))
        elif prev['EMA_9'] >= prev['EMA_21'] and latest['EMA_9'] < latest['EMA_21']:
            signals.append(("SELL", "EMA 9/21 Bearish Crossover", "Strong"))
    
    if pd.notna(latest['RSI']):
        if latest['RSI'] < 30:
            signals.append(("BUY", f"RSI Oversold ({latest['RSI']:.1f})", "Medium"))
        elif latest['RSI'] > 70:
            signals.append(("SELL", f"RSI Overbought ({latest['RSI']:.1f})", "Medium"))
        elif 40 < latest['RSI'] < 60 and prev['RSI'] < 50 and latest['RSI'] > 50:
            signals.append(("BUY", "RSI Momentum Shift Up", "Weak"))
        elif 40 < latest['RSI'] < 60 and prev['RSI'] > 50 and latest['RSI'] < 50:
            signals.append(("SELL", "RSI Momentum Shift Down", "Weak"))
    
    if pd.notna(latest['MACD']) and pd.notna(latest['MACD_Signal']):
        if prev['MACD'] <= prev['MACD_Signal'] and latest['MACD'] > latest['MACD_Signal']:
            signals.append(("BUY", "MACD Bullish Crossover", "Strong"))
        elif prev['MACD'] >= prev['MACD_Signal'] and latest['MACD'] < latest['MACD_Signal']:
            signals.append(("SELL", "MACD Bearish Crossover", "Strong"))
    
    if pd.notna(latest['BB_Lower']) and pd.notna(latest['BB_Upper']):
        if latest['Close'] <= latest['BB_Lower']:
            signals.append(("BUY", "Price at Lower Bollinger Band", "Medium"))
        elif latest['Close'] >= latest['BB_Upper']:
            signals.append(("SELL", "Price at Upper Bollinger Band", "Medium"))
    
    if pd.notna(latest['SMA_50']) and pd.notna(latest['SMA_200']):
        if latest['Close'] > latest['SMA_50'] > latest['SMA_200']:
            signals.append(("BUY", "Golden Cross Formation", "Strong"))
        elif latest['Close'] < latest['SMA_50'] < latest['SMA_200']:
            signals.append(("SELL", "Death Cross Formation", "Strong"))
    
    return signals

def calculate_trade_recommendation(df, signals):
    buy_signals = [s for s in signals if s[0] == "BUY"]
    sell_signals = [s for s in signals if s[0] == "SELL"]
    
    strength_weights = {"Strong": 3, "Medium": 2, "Weak": 1}
    buy_score = sum(strength_weights[s[2]] for s in buy_signals)
    sell_score = sum(strength_weights[s[2]] for s in sell_signals)
    
    latest = df.iloc[-1]
    
    if buy_score > sell_score and buy_score >= 3:
        action = "🟢 BUY"
        confidence = min(buy_score * 10, 100)
        entry = latest['Close']
        stop_loss = entry - (2 * latest['ATR']) if pd.notna(latest['ATR']) else entry * 0.95
        target = entry + (3 * latest['ATR']) if pd.notna(latest['ATR']) else entry * 1.10
    elif sell_score > buy_score and sell_score >= 3:
        action = "🔴 SELL"
        confidence = min(sell_score * 10, 100)
        entry = latest['Close']
        stop_loss = entry + (2 * latest['ATR']) if pd.notna(latest['ATR']) else entry * 1.05
        target = entry - (3 * latest['ATR']) if pd.notna(latest['ATR']) else entry * 0.90
    else:
        action = "⚪ HOLD"
        confidence = 50
        entry = latest['Close']
        stop_loss = None
        target = None
    
    return {
        'action': action,
        'confidence': confidence,
        'entry': entry,
        'stop_loss': stop_loss,
        'target': target,
        'buy_score': buy_score,
        'sell_score': sell_score
    }

def run_backtest(df, initial_capital=100000):
    """Run backtest on historical data and return performance metrics"""
    trades = []
    capital = initial_capital
    position = None
    
    for i in range(50, len(df)):
        current_df = df.iloc[:i+1]
        signals = detect_swing_signals(current_df)
        recommendation = calculate_trade_recommendation(current_df, signals)
        
        current_price = df.iloc[i]['Close']
        current_date = df.index[i]
        
        if position is None:
            if recommendation['action'] == "🟢 BUY" and recommendation['confidence'] >= 60:
                position = {
                    'type': 'LONG',
                    'entry_price': current_price,
                    'entry_date': current_date,
                    'stop_loss': recommendation['stop_loss'],
                    'target': recommendation['target'],
                    'shares': int(capital * 0.2 / current_price)
                }
        
        elif position['type'] == 'LONG':
            hit_stop = current_price <= position['stop_loss'] if position['stop_loss'] else False
            hit_target = current_price >= position['target'] if position['target'] else False
            sell_signal = recommendation['action'] == "🔴 SELL"
            
            if hit_stop or hit_target or sell_signal:
                pnl = (current_price - position['entry_price']) * position['shares']
                pnl_pct = ((current_price - position['entry_price']) / position['entry_price']) * 100
                
                capital += pnl
                
                trades.append({
                    'entry_date': position['entry_date'],
                    'exit_date': current_date,
                    'type': position['type'],
                    'entry_price': position['entry_price'],
                    'exit_price': current_price,
                    'shares': position['shares'],
                    'pnl': pnl,
                    'pnl_pct': pnl_pct,
                    'exit_reason': 'Stop Loss' if hit_stop else ('Target' if hit_target else 'Signal')
                })
                
                position = None
    
    if position:
        current_price = df.iloc[-1]['Close']
        pnl = (current_price - position['entry_price']) * position['shares']
        pnl_pct = ((current_price - position['entry_price']) / position['entry_price']) * 100
        capital += pnl
        
        trades.append({
            'entry_date': position['entry_date'],
            'exit_date': df.index[-1],
            'type': position['type'],
            'entry_price': position['entry_price'],
            'exit_price': current_price,
            'shares': position['shares'],
            'pnl': pnl,
            'pnl_pct': pnl_pct,
            'exit_reason': 'Open'
        })
    
    if not trades:
        return None, None
    
    trades_df = pd.DataFrame(trades)
    
    winning_trades = trades_df[trades_df['pnl'] > 0]
    losing_trades = trades_df[trades_df['pnl'] < 0]
    
    metrics = {
        'total_trades': len(trades_df),
        'winning_trades': len(winning_trades),
        'losing_trades': len(losing_trades),
        'win_rate': (len(winning_trades) / len(trades_df) * 100) if len(trades_df) > 0 else 0,
        'total_pnl': trades_df['pnl'].sum(),
        'total_return_pct': ((capital - initial_capital) / initial_capital) * 100,
        'avg_win': winning_trades['pnl'].mean() if len(winning_trades) > 0 else 0,
        'avg_loss': losing_trades['pnl'].mean() if len(losing_trades) > 0 else 0,
        'largest_win': winning_trades['pnl'].max() if len(winning_trades) > 0 else 0,
        'largest_loss': losing_trades['pnl'].min() if len(losing_trades) > 0 else 0,
        'final_capital': capital,
        'initial_capital': initial_capital
    }
    
    return metrics, trades_df

def plot_stock_chart(df, symbol, support_resistance):
    fig = make_subplots(
        rows=4, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.03,
        row_heights=[0.5, 0.15, 0.15, 0.2],
        subplot_titles=(f'{symbol} - Price & Indicators', 'RSI', 'MACD', 'Volume')
    )
    
    fig.add_trace(
        go.Candlestick(
            x=df.index,
            open=df['Open'],
            high=df['High'],
            low=df['Low'],
            close=df['Close'],
            name='Price'
        ),
        row=1, col=1
    )
    
    fig.add_trace(go.Scatter(x=df.index, y=df['EMA_9'], name='EMA 9', line=dict(color='blue', width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['EMA_21'], name='EMA 21', line=dict(color='orange', width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['SMA_50'], name='SMA 50', line=dict(color='green', width=1)), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['SMA_200'], name='SMA 200', line=dict(color='red', width=1)), row=1, col=1)
    
    fig.add_trace(go.Scatter(x=df.index, y=df['BB_Upper'], name='BB Upper', line=dict(color='gray', width=1, dash='dash')), row=1, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['BB_Lower'], name='BB Lower', line=dict(color='gray', width=1, dash='dash'), fill='tonexty', fillcolor='rgba(128,128,128,0.1)'), row=1, col=1)
    
    if 'Support' in support_resistance:
        for level in support_resistance['Support'][-3:]:
            fig.add_hline(y=level, line_dash="dot", line_color="green", opacity=0.5, row=1, col=1)
    
    if 'Resistance' in support_resistance:
        for level in support_resistance['Resistance'][-3:]:
            fig.add_hline(y=level, line_dash="dot", line_color="red", opacity=0.5, row=1, col=1)
    
    fig.add_trace(go.Scatter(x=df.index, y=df['RSI'], name='RSI', line=dict(color='purple')), row=2, col=1)
    fig.add_hline(y=70, line_dash="dash", line_color="red", opacity=0.5, row=2, col=1)
    fig.add_hline(y=30, line_dash="dash", line_color="green", opacity=0.5, row=2, col=1)
    fig.add_hline(y=50, line_dash="dash", line_color="gray", opacity=0.3, row=2, col=1)
    
    fig.add_trace(go.Scatter(x=df.index, y=df['MACD'], name='MACD', line=dict(color='blue')), row=3, col=1)
    fig.add_trace(go.Scatter(x=df.index, y=df['MACD_Signal'], name='Signal', line=dict(color='orange')), row=3, col=1)
    fig.add_trace(go.Bar(x=df.index, y=df['MACD_Hist'], name='Histogram', marker_color='gray'), row=3, col=1)
    
    colors = ['red' if df['Close'].iloc[i] < df['Open'].iloc[i] else 'green' for i in range(len(df))]
    fig.add_trace(go.Bar(x=df.index, y=df['Volume'], name='Volume', marker_color=colors, opacity=0.5), row=4, col=1)
    
    fig.update_layout(
        height=900,
        showlegend=True,
        xaxis_rangeslider_visible=False,
        hovermode='x unified'
    )
    
    fig.update_xaxes(title_text="Date", row=4, col=1)
    fig.update_yaxes(title_text="Price (₹)", row=1, col=1)
    fig.update_yaxes(title_text="RSI", row=2, col=1)
    fig.update_yaxes(title_text="MACD", row=3, col=1)
    fig.update_yaxes(title_text="Volume", row=4, col=1)
    
    return fig

popular_nse_stocks = {
    "RELIANCE": "Reliance Industries",
    "TCS": "Tata Consultancy Services",
    "HDFCBANK": "HDFC Bank",
    "INFY": "Infosys",
    "ICICIBANK": "ICICI Bank",
    "HINDUNILVR": "Hindustan Unilever",
    "ITC": "ITC Limited",
    "SBIN": "State Bank of India",
    "BHARTIARTL": "Bharti Airtel",
    "KOTAKBANK": "Kotak Mahindra Bank",
    "LT": "Larsen & Toubro",
    "AXISBANK": "Axis Bank",
    "ASIANPAINT": "Asian Paints",
    "MARUTI": "Maruti Suzuki",
    "WIPRO": "Wipro",
    "TITAN": "Titan Company",
    "BAJFINANCE": "Bajaj Finance",
    "ULTRACEMCO": "UltraTech Cement",
    "NESTLEIND": "Nestle India",
    "SUNPHARMA": "Sun Pharmaceutical"
}

st.sidebar.header("📊 Configuration")

mode = st.sidebar.radio("Select Mode", ["Single Stock Analysis", "Multi-Stock Screener", "Backtest Strategy", "Watchlist & Alerts"])

if mode == "Single Stock Analysis":
    st.sidebar.subheader("Stock Selection")
    
    selection_mode = st.sidebar.radio("Select by", ["Popular Stocks", "Custom Symbol"])
    
    if selection_mode == "Popular Stocks":
        stock_name = st.sidebar.selectbox(
            "Choose a stock",
            options=list(popular_nse_stocks.keys()),
            format_func=lambda x: f"{x} - {popular_nse_stocks[x]}"
        )
        symbol = stock_name
    else:
        symbol = st.sidebar.text_input("Enter NSE Stock Symbol (without .NS)", "RELIANCE").upper()
    
    period = st.sidebar.selectbox(
        "Time Period",
        options=["1mo", "3mo", "6mo", "1y", "2y"],
        index=2
    )
    
    if st.sidebar.button("🔍 Analyze Stock", type="primary"):
        with st.spinner(f"Fetching data for {symbol}..."):
            df = fetch_stock_data(symbol, period)
            
            if df is not None and not df.empty:
                with st.spinner("Calculating indicators..."):
                    df = calculate_indicators(df)
                    support_resistance = find_support_resistance(df)
                    signals = detect_swing_signals(df)
                    recommendation = calculate_trade_recommendation(df, signals)
                
                col1, col2, col3, col4 = st.columns(4)
                
                with col1:
                    st.metric("Current Price", f"₹{df['Close'].iloc[-1]:.2f}")
                with col2:
                    change = ((df['Close'].iloc[-1] - df['Close'].iloc[-2]) / df['Close'].iloc[-2]) * 100
                    st.metric("Daily Change", f"{change:.2f}%")
                with col3:
                    st.metric("Recommendation", recommendation['action'])
                with col4:
                    st.metric("Confidence", f"{recommendation['confidence']:.0f}%")
                
                st.markdown("---")
                
                col_left, col_right = st.columns([2, 1])
                
                with col_left:
                    st.subheader("📈 Price Chart with Technical Indicators")
                    fig = plot_stock_chart(df, symbol, support_resistance)
                    st.plotly_chart(fig, use_container_width=True)
                
                with col_right:
                    st.subheader("🎯 Trade Signals")
                    
                    if signals:
                        for signal_type, reason, strength in signals:
                            emoji = "🟢" if signal_type == "BUY" else "🔴"
                            color = "green" if signal_type == "BUY" else "red"
                            st.markdown(f"{emoji} **{signal_type}** - {reason} ({strength})")
                    else:
                        st.info("No clear signals at the moment")
                    
                    st.markdown("---")
                    st.subheader("💼 Trade Setup")
                    
                    latest = df.iloc[-1]
                    
                    st.write(f"**Entry Price:** ₹{recommendation['entry']:.2f}")
                    
                    if recommendation['stop_loss']:
                        st.write(f"**Stop Loss:** ₹{recommendation['stop_loss']:.2f}")
                        risk = abs(recommendation['entry'] - recommendation['stop_loss'])
                        st.write(f"**Risk per share:** ₹{risk:.2f}")
                    
                    if recommendation['target']:
                        st.write(f"**Target:** ₹{recommendation['target']:.2f}")
                        reward = abs(recommendation['target'] - recommendation['entry'])
                        st.write(f"**Reward per share:** ₹{reward:.2f}")
                        
                        if recommendation['stop_loss']:
                            rr_ratio = reward / risk
                            st.write(f"**Risk:Reward Ratio:** 1:{rr_ratio:.2f}")
                    
                    st.markdown("---")
                    st.subheader("📊 Key Indicators")
                    
                    st.write(f"**RSI (14):** {latest['RSI']:.2f}")
                    st.write(f"**EMA 9:** ₹{latest['EMA_9']:.2f}")
                    st.write(f"**EMA 21:** ₹{latest['EMA_21']:.2f}")
                    st.write(f"**SMA 50:** ₹{latest['SMA_50']:.2f}")
                    st.write(f"**ATR (14):** ₹{latest['ATR']:.2f}")
                    
                    if 'Support' in support_resistance and support_resistance['Support']:
                        st.write(f"**Nearest Support:** ₹{max(support_resistance['Support']):.2f}")
                    
                    if 'Resistance' in support_resistance and support_resistance['Resistance']:
                        st.write(f"**Nearest Resistance:** ₹{min(support_resistance['Resistance']):.2f}")
            else:
                st.error(f"Could not fetch data for {symbol}. Please check the symbol and try again.")

elif mode == "Multi-Stock Screener":
    st.sidebar.subheader("Screening Options")
    
    stocks_to_screen = st.sidebar.multiselect(
        "Select stocks to screen",
        options=list(popular_nse_stocks.keys()),
        default=["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK"],
        format_func=lambda x: f"{x} - {popular_nse_stocks[x]}"
    )
    
    period = st.sidebar.selectbox(
        "Time Period",
        options=["1mo", "3mo", "6mo"],
        index=1
    )
    
    min_confidence = st.sidebar.slider("Minimum Confidence %", 0, 100, 50)
    
    signal_filter = st.sidebar.multiselect(
        "Show signals",
        options=["BUY", "SELL", "HOLD"],
        default=["BUY", "SELL"]
    )
    
    if st.sidebar.button("🔍 Screen Stocks", type="primary"):
        st.subheader("📊 Multi-Stock Screening Results")
        
        results = []
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        for idx, symbol in enumerate(stocks_to_screen):
            status_text.text(f"Analyzing {symbol}... ({idx+1}/{len(stocks_to_screen)})")
            
            df = fetch_stock_data(symbol, period)
            
            if df is not None and not df.empty:
                df = calculate_indicators(df)
                signals = detect_swing_signals(df)
                recommendation = calculate_trade_recommendation(df, signals)
                
                latest = df.iloc[-1]
                
                action_parts = recommendation['action'].split()
                action_symbol = action_parts[-1] if action_parts else "HOLD"
                if action_symbol in signal_filter and recommendation['confidence'] >= min_confidence:
                    results.append({
                        'Symbol': symbol,
                        'Name': popular_nse_stocks[symbol],
                        'Price': f"₹{latest['Close']:.2f}",
                        'Action': recommendation['action'],
                        'Confidence': f"{recommendation['confidence']:.0f}%",
                        'RSI': f"{latest['RSI']:.1f}",
                        'Signal Count': len(signals),
                        'Buy Score': recommendation['buy_score'],
                        'Sell Score': recommendation['sell_score']
                    })
            
            progress_bar.progress((idx + 1) / len(stocks_to_screen))
        
        status_text.text("Screening complete!")
        progress_bar.empty()
        
        if results:
            results_df = pd.DataFrame(results)
            results_df = results_df.sort_values('Confidence', ascending=False)
            
            st.dataframe(
                results_df,
                use_container_width=True,
                hide_index=True
            )
            
            st.success(f"Found {len(results)} trading opportunities matching your criteria!")
            
            st.markdown("---")
            st.subheader("📈 Top Opportunities")
            
            top_stocks = results_df.head(3)
            
            for idx, row in top_stocks.iterrows():
                with st.expander(f"{row['Symbol']} - {row['Name']} | {row['Action']} ({row['Confidence']})"):
                    df = fetch_stock_data(row['Symbol'], period)
                    if df is not None:
                        df = calculate_indicators(df)
                        support_resistance = find_support_resistance(df)
                        fig = plot_stock_chart(df, row['Symbol'], support_resistance)
                        st.plotly_chart(fig, use_container_width=True)
        else:
            st.warning("No stocks matched your screening criteria. Try adjusting the filters.")

else:
    st.sidebar.subheader("Backtest Configuration")
    
    selection_mode = st.sidebar.radio("Select by", ["Popular Stocks", "Custom Symbol"])
    
    if selection_mode == "Popular Stocks":
        stock_name = st.sidebar.selectbox(
            "Choose a stock",
            options=list(popular_nse_stocks.keys()),
            format_func=lambda x: f"{x} - {popular_nse_stocks[x]}"
        )
        symbol = stock_name
    else:
        symbol = st.sidebar.text_input("Enter NSE Stock Symbol (without .NS)", "RELIANCE").upper()
    
    period = st.sidebar.selectbox(
        "Backtest Period",
        options=["6mo", "1y", "2y", "5y"],
        index=2
    )
    
    initial_capital = st.sidebar.number_input(
        "Initial Capital (₹)",
        min_value=10000,
        max_value=10000000,
        value=100000,
        step=10000
    )
    
    if st.sidebar.button("🔬 Run Backtest", type="primary"):
        with st.spinner(f"Fetching historical data for {symbol}..."):
            df = fetch_stock_data(symbol, period)
            
            if df is not None and not df.empty:
                with st.spinner("Calculating indicators and running backtest..."):
                    df = calculate_indicators(df)
                    metrics, trades_df = run_backtest(df, initial_capital)
                
                if metrics and trades_df is not None:
                    st.subheader(f"📈 Backtest Results: {symbol}")
                    
                    col1, col2, col3, col4 = st.columns(4)
                    
                    with col1:
                        st.metric("Total Return", f"{metrics['total_return_pct']:.2f}%")
                    with col2:
                        st.metric("Win Rate", f"{metrics['win_rate']:.1f}%")
                    with col3:
                        st.metric("Total Trades", metrics['total_trades'])
                    with col4:
                        profit_color = "normal" if metrics['total_pnl'] >= 0 else "inverse"
                        st.metric("Total P&L", f"₹{metrics['total_pnl']:,.2f}", delta=f"{metrics['total_return_pct']:.2f}%")
                    
                    st.markdown("---")
                    
                    col_left, col_right = st.columns([3, 2])
                    
                    with col_left:
                        st.subheader("📊 Performance Metrics")
                        
                        perf_col1, perf_col2 = st.columns(2)
                        
                        with perf_col1:
                            st.write(f"**Initial Capital:** ₹{metrics['initial_capital']:,.0f}")
                            st.write(f"**Final Capital:** ₹{metrics['final_capital']:,.2f}")
                            st.write(f"**Winning Trades:** {metrics['winning_trades']}")
                            st.write(f"**Losing Trades:** {metrics['losing_trades']}")
                            st.write(f"**Average Win:** ₹{metrics['avg_win']:,.2f}")
                        
                        with perf_col2:
                            st.write(f"**Average Loss:** ₹{metrics['avg_loss']:,.2f}")
                            st.write(f"**Largest Win:** ₹{metrics['largest_win']:,.2f}")
                            st.write(f"**Largest Loss:** ₹{metrics['largest_loss']:,.2f}")
                            
                            if metrics['avg_loss'] != 0:
                                profit_factor = abs(metrics['avg_win'] * metrics['winning_trades'] / (metrics['avg_loss'] * metrics['losing_trades']))
                                st.write(f"**Profit Factor:** {profit_factor:.2f}")
                    
                    with col_right:
                        st.subheader("💰 Equity Curve")
                        
                        equity_curve = [initial_capital]
                        for _, trade in trades_df.iterrows():
                            equity_curve.append(equity_curve[-1] + trade['pnl'])
                        
                        equity_df = pd.DataFrame({
                            'Trade': range(len(equity_curve)),
                            'Equity': equity_curve
                        })
                        
                        equity_fig = go.Figure()
                        equity_fig.add_trace(go.Scatter(
                            x=equity_df['Trade'],
                            y=equity_df['Equity'],
                            mode='lines',
                            name='Equity',
                            line=dict(color='green' if metrics['total_pnl'] >= 0 else 'red', width=2),
                            fill='tozeroy'
                        ))
                        
                        equity_fig.update_layout(
                            height=300,
                            xaxis_title="Trade Number",
                            yaxis_title="Capital (₹)",
                            showlegend=False,
                            margin=dict(l=0, r=0, t=10, b=0)
                        )
                        
                        st.plotly_chart(equity_fig, use_container_width=True)
                    
                    st.markdown("---")
                    st.subheader("📝 Trade History")
                    
                    trades_display = trades_df.copy()
                    trades_display['entry_date'] = trades_display['entry_date'].dt.strftime('%Y-%m-%d')
                    trades_display['exit_date'] = trades_display['exit_date'].dt.strftime('%Y-%m-%d')
                    trades_display['entry_price'] = trades_display['entry_price'].apply(lambda x: f"₹{x:.2f}")
                    trades_display['exit_price'] = trades_display['exit_price'].apply(lambda x: f"₹{x:.2f}")
                    trades_display['pnl'] = trades_display['pnl'].apply(lambda x: f"₹{x:,.2f}")
                    trades_display['pnl_pct'] = trades_display['pnl_pct'].apply(lambda x: f"{x:.2f}%")
                    
                    trades_display = trades_display[[
                        'entry_date', 'exit_date', 'type', 'entry_price', 
                        'exit_price', 'shares', 'pnl', 'pnl_pct', 'exit_reason'
                    ]]
                    
                    trades_display.columns = [
                        'Entry Date', 'Exit Date', 'Type', 'Entry Price', 
                        'Exit Price', 'Shares', 'P&L', 'P&L %', 'Exit Reason'
                    ]
                    
                    st.dataframe(
                        trades_display,
                        use_container_width=True,
                        hide_index=True
                    )
                    
                    st.markdown("---")
                    st.subheader("📈 Price Chart with Trade Markers")
                    
                    support_resistance = find_support_resistance(df)
                    chart_fig = plot_stock_chart(df, symbol, support_resistance)
                    
                    for _, trade in trades_df.iterrows():
                        entry_date = trade['entry_date']
                        exit_date = trade['exit_date']
                        
                        if trade['pnl'] > 0:
                            marker_color = 'green'
                        else:
                            marker_color = 'red'
                        
                        chart_fig.add_trace(go.Scatter(
                            x=[entry_date],
                            y=[trade['entry_price']],
                            mode='markers',
                            marker=dict(symbol='triangle-up', size=12, color='blue'),
                            name='Entry',
                            showlegend=False
                        ), row=1, col=1)
                        
                        chart_fig.add_trace(go.Scatter(
                            x=[exit_date],
                            y=[trade['exit_price']],
                            mode='markers',
                            marker=dict(symbol='triangle-down', size=12, color=marker_color),
                            name='Exit',
                            showlegend=False
                        ), row=1, col=1)
                    
                    st.plotly_chart(chart_fig, use_container_width=True)
                
                else:
                    st.warning(f"No trades were generated during the backtest period. The strategy may need adjustment or the period may be too short.")
            
            else:
                st.error(f"Could not fetch data for {symbol}. Please check the symbol and try again.")

elif mode == "Watchlist & Alerts":
    st.subheader("📋 Watchlist & Price Alerts")
    
    tab1, tab2 = st.tabs(["Watchlist", "Price Alerts"])
    
    with tab1:
        col_add, col_view = st.columns([1, 2])
        
        with col_add:
            st.markdown("### Add to Watchlist")
            
            add_mode = st.radio("Select by", ["Popular Stocks", "Custom Symbol"], key="watchlist_add_mode")
            
            if add_mode == "Popular Stocks":
                stock_name = st.selectbox(
                    "Choose a stock",
                    options=list(popular_nse_stocks.keys()),
                    format_func=lambda x: f"{x} - {popular_nse_stocks[x]}",
                    key="watchlist_stock_select"
                )
                add_symbol = stock_name
                add_name = popular_nse_stocks[stock_name]
            else:
                add_symbol = st.text_input("Stock Symbol (without .NS)", "RELIANCE", key="watchlist_custom_symbol").upper()
                add_name = st.text_input("Company Name", "Reliance Industries", key="watchlist_custom_name")
            
            notes = st.text_area("Notes (optional)", key="watchlist_notes")
            
            if st.button("➕ Add to Watchlist", type="primary"):
                success, message = add_to_watchlist(add_symbol, add_name, notes)
                if success:
                    st.success(message)
                    st.rerun()
                else:
                    st.error(message)
        
        with col_view:
            st.markdown("### Your Watchlist")
            
            watchlist_items = get_watchlist()
            
            if watchlist_items:
                for item in watchlist_items:
                    with st.expander(f"**{item['symbol']}** - {item['name']}"):
                        st.write(f"**Added:** {item['added_date'].strftime('%Y-%m-%d %H:%M')}")
                        if item['notes']:
                            st.write(f"**Notes:** {item['notes']}")
                        
                        df = fetch_stock_data(item['symbol'], "1mo")
                        if df is not None and not df.empty:
                            df = calculate_indicators(df)
                            signals = detect_swing_signals(df)
                            recommendation = calculate_trade_recommendation(df, signals)
                            
                            latest = df.iloc[-1]
                            current_price = latest['Close']
                            
                            triggered = check_and_trigger_alerts(item['symbol'], current_price)
                            if triggered:
                                for alert in triggered:
                                    st.warning(f"🔔 Alert Triggered! Price {alert['alert_type'].lower()} ₹{alert['target_price']:.2f} (Current: ₹{alert['current_price']:.2f})")
                            
                            col1, col2, col3 = st.columns(3)
                            with col1:
                                st.metric("Current Price", f"₹{current_price:.2f}")
                            with col2:
                                st.metric("Recommendation", recommendation['action'])
                            with col3:
                                st.metric("RSI", f"{latest['RSI']:.1f}")
                            
                            if signals:
                                st.write("**Signals:**")
                                for signal_type, reason, strength in signals[:3]:
                                    emoji = "🟢" if signal_type == "BUY" else "🔴"
                                    st.write(f"{emoji} {signal_type}: {reason}")
                        
                        col_btn1, col_btn2 = st.columns(2)
                        with col_btn1:
                            if st.button(f"🗑️ Remove", key=f"remove_{item['symbol']}"):
                                success, message = remove_from_watchlist(item['symbol'])
                                if success:
                                    st.success(message)
                                    st.rerun()
                                else:
                                    st.error(message)
                        
                        with col_btn2:
                            if st.button(f"📊 Analyze", key=f"analyze_{item['symbol']}"):
                                st.session_state['analyze_symbol'] = item['symbol']
                                st.info(f"Switch to 'Single Stock Analysis' mode and select {item['symbol']} to analyze")
            else:
                st.info("Your watchlist is empty. Add stocks to get started!")
    
    with tab2:
        col_alert_add, col_alert_view = st.columns([1, 2])
        
        with col_alert_add:
            st.markdown("### Create Price Alert")
            
            watchlist_items = get_watchlist()
            if watchlist_items:
                alert_symbol = st.selectbox(
                    "Select Stock",
                    options=[item['symbol'] for item in watchlist_items],
                    format_func=lambda x: f"{x} - {next((item['name'] for item in watchlist_items if item['symbol'] == x), x)}",
                    key="alert_symbol"
                )
                
                df = fetch_stock_data(alert_symbol, "1mo")
                if df is not None and not df.empty:
                    current_price = df['Close'].iloc[-1]
                    st.info(f"Current Price: ₹{current_price:.2f}")
                
                alert_type = st.selectbox("Alert When Price", ["Above", "Below"], key="alert_type")
                
                target_price = st.number_input(
                    "Target Price (₹)",
                    min_value=0.0,
                    value=float(current_price) if df is not None else 100.0,
                    step=1.0,
                    key="alert_target_price"
                )
                
                if st.button("🔔 Create Alert", type="primary"):
                    success, message = add_price_alert(alert_symbol, alert_type, target_price)
                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.error(message)
            else:
                st.warning("Add stocks to your watchlist first to create alerts")
        
        with col_alert_view:
            st.markdown("### Active Alerts")
            
            all_alerts = get_active_alerts()
            
            if all_alerts:
                alerts_df = pd.DataFrame(all_alerts)
                alerts_df['created_date'] = alerts_df['created_date'].dt.strftime('%Y-%m-%d %H:%M')
                alerts_df['target_price'] = alerts_df['target_price'].apply(lambda x: f"₹{x:.2f}")
                
                alerts_df = alerts_df[['symbol', 'alert_type', 'target_price', 'created_date']]
                alerts_df.columns = ['Symbol', 'Alert Type', 'Target Price', 'Created']
                
                st.dataframe(alerts_df, use_container_width=True, hide_index=True)
                
                st.markdown("---")
                
                for alert in all_alerts:
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        st.write(f"**{alert['symbol']}** - {alert['alert_type']} {alert['target_price']:.2f}")
                    with col2:
                        if st.button(f"Delete", key=f"delete_alert_{alert['id']}"):
                            success, message = delete_alert(alert['id'])
                            if success:
                                st.success(message)
                                st.rerun()
                            else:
                                st.error(message)
            else:
                st.info("No active alerts. Create alerts to get notified when price targets are reached.")

st.sidebar.markdown("---")
st.sidebar.markdown("### ℹ️ About")
st.sidebar.info("""
This tool analyzes NSE stocks using:
- **Moving Averages**: EMA 9/21, SMA 50/200
- **RSI**: Overbought/Oversold levels
- **MACD**: Momentum indicator
- **Bollinger Bands**: Volatility bands
- **Support/Resistance**: Key price levels
- **ATR**: Risk management

**Disclaimer**: This is for educational purposes only. Always do your own research before trading.
""")
