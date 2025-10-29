# NSE Swing Trade Strategy Application

## Overview

This is a Streamlit-based web application designed to identify swing trading opportunities in NSE (National Stock Exchange) stocks using technical analysis indicators. The application fetches real-time stock data, applies multiple technical indicators, backtests strategies, manages watchlists, and provides price alerts to help traders make informed decisions about swing trading positions.

## Recent Changes (October 29, 2025)

### Added Features
1. **Backtesting Module** - Test swing trading strategy on historical data with performance metrics
2. **Watchlist System** - PostgreSQL-based persistence for saving favorite stocks
3. **Price Alerts** - Create and manage alerts when stocks reach target prices
4. **Position Sizing** - Already implemented in trade recommendations using risk-reward ratios

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Frontend Architecture
- **Framework**: Streamlit
- **Rationale**: Streamlit provides a rapid development framework for data applications with minimal boilerplate code. It's ideal for financial dashboards as it natively supports data visualization and interactive widgets.
- **UI Components**: 
  - Interactive charts using Plotly for multi-layered technical analysis visualization
  - Data tables for stock metrics display
  - User input controls for stock symbol selection and analysis parameters
  - Tab-based navigation for watchlist and alerts
  - Multi-mode interface: Single Stock Analysis, Multi-Stock Screener, Backtest Strategy, Watchlist & Alerts

### Data Processing Layer
- **Stock Data Retrieval**: yfinance library
  - **Problem Addressed**: Need for reliable, free access to NSE stock market data
  - **Solution**: yfinance provides a Python interface to Yahoo Finance, supporting NSE stocks via `.NS` suffix notation
  - **Alternatives**: Direct API calls to NSE or paid data providers (rejected due to cost and complexity)
  
- **Technical Analysis Engine**: pandas_ta library
  - **Indicators Implemented**:
    - Moving Averages: EMA (9, 21-period) and SMA (50, 200-period)
    - Momentum: RSI (14-period Relative Strength Index)
    - Trend: MACD (Moving Average Convergence Divergence)
    - Volatility: Bollinger Bands (20-period, 2 standard deviations)
    - Volatility: ATR (14-period Average True Range) for risk management
  - **Rationale**: pandas_ta provides optimized, vectorized implementations of technical indicators that integrate seamlessly with pandas DataFrames

### Backtesting System
- **Implementation**: Custom backtesting engine in `run_backtest()` function
- **Strategy**: Long-only swing trading based on signal detection
- **Entry Criteria**: BUY signals with confidence ≥ 60%
- **Exit Criteria**: Stop loss hit, target reached, or SELL signal generated
- **Position Sizing**: 20% of capital per trade
- **Performance Metrics**:
  - Total return percentage
  - Win rate
  - Total trades
  - Profit/Loss tracking
  - Average win/loss
  - Profit factor
  - Equity curve visualization

### Data Management
- **In-Memory Processing**: pandas DataFrames for real-time analysis
  - **Pros**: Fast computation, suitable for real-time analysis
  - **Cons**: Data must be re-fetched on each session
  
- **Database Persistence**: PostgreSQL via SQLAlchemy
  - **Purpose**: Watchlist and price alerts persistence
  - **Tables**:
    - `watchlist`: Stores favorite stocks with symbols, names, notes, and add dates
    - `price_alerts`: Stores price alerts with target prices, alert types, and trigger status
  - **ORM**: SQLAlchemy with declarative base pattern
  - **Database Module**: `database.py` contains all database operations

### Application State Management
- **Streamlit Session State**: Used for managing user interactions and cached data
- **Caching Strategy**: Streamlit's built-in caching mechanisms for expensive operations like data fetching and indicator calculations

### Visualization Layer
- **Library**: Plotly (plotly.graph_objects and plotly.subplots)
- **Rationale**: 
  - Interactive charts essential for technical analysis (zoom, pan, hover data)
  - Multi-subplot support for displaying price action, volume, and indicators simultaneously
  - Superior to static matplotlib charts for financial dashboards
  - Web-native rendering compatible with Streamlit
- **Chart Features**:
  - Candlestick price charts
  - Volume bars with color coding
  - Multiple indicator overlays (EMA, SMA, Bollinger Bands)
  - Support/resistance levels
  - RSI and MACD subplots
  - Trade entry/exit markers for backtesting

## External Dependencies

### Third-Party Services
1. **Yahoo Finance** (via yfinance)
   - **Purpose**: Real-time and historical stock price data for NSE stocks
   - **Integration**: HTTP requests to Yahoo Finance API endpoints
   - **Data Format**: OHLCV (Open, High, Low, Close, Volume) time series data
   - **Rate Limiting**: Subject to Yahoo Finance's rate limits; no authentication required

### Python Libraries
1. **streamlit**: Web application framework
2. **pandas**: Data manipulation and analysis
3. **numpy**: Numerical computing (supporting pandas operations)
4. **yfinance**: Stock market data retrieval
5. **plotly**: Interactive visualization
6. **pandas_ta**: Technical analysis indicators
7. **sqlalchemy**: ORM for database operations
8. **psycopg2-binary**: PostgreSQL database adapter
9. **datetime**: Date and time manipulation for period calculations

### Database
- **Current State**: PostgreSQL database implemented via Replit's built-in database service
- **Connection**: Uses environment variable DATABASE_URL
- **Schema**: Watchlist and PriceAlert tables with proper indexing
- **Operations**: CRUD operations for watchlist and alert management
- **Features**: 
  - Add/remove stocks from watchlist
  - Create price alerts (Above/Below target price)
  - Automatic alert triggering when price conditions are met
  - Alert history tracking with trigger timestamps

### Market Data Specifics
- **Market**: NSE (National Stock Exchange of India)
- **Symbol Convention**: Stock symbols suffixed with `.NS` (e.g., "RELIANCE.NS")
- **Supported Time Periods**: 1mo, 3mo, 6mo, 1y, 2y, 5y for various analyses
- **Popular Stocks**: Pre-configured list of 20 major NSE stocks for quick access

## Application Features

### 1. Single Stock Analysis
- Real-time price and indicator data
- Swing trade signal detection
- Buy/Sell/Hold recommendations with confidence scores
- Entry price, stop loss, and target price suggestions
- Risk-reward ratio calculations
- Support and resistance level identification
- Comprehensive technical indicator display

### 2. Multi-Stock Screener
- Screen multiple stocks simultaneously
- Customizable confidence threshold
- Filter by signal type (BUY/SELL/HOLD)
- Sortable results table
- Quick access to top opportunities
- Expandable charts for detailed analysis

### 3. Strategy Backtesting
- Historical performance testing (6mo to 5y)
- Configurable initial capital
- Comprehensive performance metrics
- Equity curve visualization
- Detailed trade history with entry/exit points
- Trade markers on price charts
- Profit/loss analysis per trade

### 4. Watchlist & Price Alerts
- Persistent stock watchlist
- Quick overview of watchlist stocks
- Current price and recommendation for each stock
- Create price alerts (above/below targets)
- Automatic alert triggering
- Alert management (view/delete active alerts)
- Notes functionality for each watchlist item

## Technical Implementation Notes

### Indicator Column Name Handling
- pandas_ta bbands() returns columns with format: BBU_20_2.0_2.0 (includes both upper/lower std)
- Dynamic column detection using prefix matching to handle version changes
- Graceful fallback to None if indicators can't be calculated (insufficient data)

### Signal Detection Logic
- Multi-factor approach combining EMA crossovers, RSI levels, MACD signals, Bollinger Bands, and SMA trends
- Weighted scoring system: Strong (3 points), Medium (2 points), Weak (1 point)
- Minimum score threshold of 3 for actionable recommendations
- Edge case handling for datasets with < 2 rows

### Database Session Management
- SessionLocal pattern for database access
- Proper session cleanup in finally blocks
- Transaction rollback on errors
- Connection pooling via SQLAlchemy engine
