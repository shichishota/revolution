import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go

# ==========================================
# 1. 設定・データ読み込み
# ==========================================
st.set_page_config(page_title="Gold Strategy Lab", layout="wide")
st.sidebar.title("🧪 ゴールド戦略研究所 (Debug版)")

@st.cache_data
def load_data(uploaded_file):
    try:
        uploaded_file.seek(0)
        content = uploaded_file.read(2048).decode('utf-8', errors='ignore').split('\n')
        sep = ',' if content[0].count(',') > content[0].count('\t') else '\t'
        header = 0
        for i, line in enumerate(content):
            if 'DATE' in line.upper() and 'TIME' in line.upper(): header = i; break
        
        uploaded_file.seek(0)
        df = pd.read_csv(uploaded_file, sep=sep, skiprows=header, engine='python', on_bad_lines='skip')
        df.columns = df.columns.str.replace('[<>]', '', regex=True).str.strip().str.title()
        
        d_col = next((c for c in df.columns if 'Date' in c), None)
        t_col = next((c for c in df.columns if 'Time' in c), None)
        if d_col and t_col:
            dt = df[d_col].astype(str) + ' ' + df[t_col].astype(str)
            df['Datetime'] = pd.to_datetime(dt.str.replace('.', '/'), errors='coerce')
            return df.dropna(subset=['Datetime']).set_index('Datetime')
    except: return None
    return None

# ==========================================
# 2. SVシステム (ロジック修正 & 詳細ログ)
# ==========================================
def strategy_sv_system(df, tp, sl, params):
    trades = []
    
    # 指標計算
    df['SMA2880'] = df['Close'].rolling(window=2880).mean()
    df['Env_MA'] = df['Close'].rolling(window=14).mean()
    
    # 乖離率 (0.01%単位で調整可能に)
    dev = params.get('env_dev', 0.1) / 100 
    df['Env_Up'] = df['Env_MA'] * (1 + dev)
    df['Env_Lo'] = df['Env_MA'] * (1 - dev)
    
    # 配列化
    closes = df['Close'].values; highs = df['High'].values
    lows = df['Low'].values; sma2880 = df['SMA2880'].values
    env_up = df['Env_Up'].values; env_lo = df['Env_Lo'].values
    spreads = df['Spread'].values
    times = df.index
    
    point = 0.01; pip = 0.1
    pos = 0; entry = 0.0; sl_p = 0.0; tp_p = 0.0
    
    # チャート表示用
    df['Buy_Signal'] = np.nan
    df['Sell_Signal'] = np.nan
    df['Reason'] = "" # エントリー理由を記録

    for i in range(2880, len(df)):
        spr = spreads[i] * point
        
        # 決済
        if pos == 1:
            if lows[i] <= sl_p: trades.append((sl_p - entry - spr)/pip); pos=0
            elif highs[i] >= tp_p: trades.append((tp_p - entry - spr)/pip); pos=0
        elif pos == -1:
            if highs[i] >= sl_p: trades.append((entry - sl_p - spr)/pip); pos=0
            elif lows[i] <= tp_p: trades.append((entry - tp_p - spr)/pip); pos=0

        # エントリー
        if pos == 0:
            # トレンド判定
            # SMA2880 < 価格 -> 上昇トレンド (買いのみ)
            # SMA2880 > 価格 -> 下降トレンド (売りのみ)
            is_uptrend = closes[i] > sma2880[i]
            is_downtrend = closes[i] < sma2880[i]
            
            # ロジック: 実体がバンドの外(i-1)から中(i)に戻って確定
            prev_close = closes[i-1]
            curr_close = closes[i]
            
            # 買い: 下バンドの外 -> 中
            buy_signal = (prev_close < env_lo[i-1]) and (curr_close > env_lo[i])
            
            # 売り: 上バンドの外 -> 中
            sell_signal = (prev_close > env_up[i-1]) and (curr_close < env_up[i])
            
            if is_uptrend and buy_signal:
                pos=1; entry=curr_close; sl_p=entry-sl*pip; tp_p=entry+tp*pip
                df.iloc[i, df.columns.get_loc('Buy_Signal')] = lows[i]
                # デバッグ情報を記録
                df.iloc[i, df.columns.get_loc('Reason')] = f"BUY<br>Time: {times[i]}<br>Price: {entry}<br>SMA2880: {sma2880[i]:.2f}<br>EnvLo: {env_lo[i]:.2f}<br>PrevClose: {prev_close}"
                
            elif is_downtrend and sell_signal:
                pos=-1; entry=curr_close; sl_p=entry+sl*pip; tp_p=entry-tp*pip
                df.iloc[i, df.columns.get_loc('Sell_Signal')] = highs[i]
                df.iloc[i, df.columns.get_loc('Reason')] = f"SELL<br>Time: {times[i]}<br>Price: {entry}<br>SMA2880: {sma2880[i]:.2f}<br>EnvUp: {env_up[i]:.2f}<br>PrevClose: {prev_close}"

    return trades, df

# ==========================================
# 3. メイン画面
# ==========================================
st.title("🛡️ Gold Strategy Lab (調整モード)")

uploaded_file = st.sidebar.file_uploader("📂 CSVファイルをアップロード", type=['csv', 'txt'])

if uploaded_file:
    with st.spinner("解析中..."):
        df_raw = load_data(uploaded_file)

    if df_raw is not None:
        # 時間足
        st.sidebar.subheader("1. 設定")
        tf_options = {"1分足": "1min", "5分足": "5min", "15分足": "15min", "1時間足": "1h"}
        tf_label = st.sidebar.selectbox("時間足", list(tf_options.keys()), index=1)
        
        ohlc = {'Open': 'first', 'High': 'max', 'Low': 'min', 'Close': 'last', 'Spread': 'max'}
        df = df_raw.resample(tf_options[tf_label]).agg(ohlc).dropna()
        st.success(f"データ: {len(df)}本 ({tf_label})")

        # パラメータ調整
        st.sidebar.subheader("2. SVシステム調整")
        # 乖離率の調整範囲を広げました
        env_dev = st.sidebar.slider("エンベロープ乖離率 (%)", 0.01, 1.0, 0.1, step=0.01, format="%.2f")
        tp = st.sidebar.number_input("利確 (pips)", value=20)
        sl = st.sidebar.number_input("損切 (pips)", value=20)
        
        params = {'env_dev': env_dev}

        if st.button("🚀 チャートで確認", type="primary"):
            trades, df_res = strategy_sv_system(df, tp, sl, params)
            
            if len(trades) > 0:
                win = len([x for x in trades if x > 0])
                win_rate = (win/len(trades))*100
                st.metric("勝率", f"{win_rate:.1f}%", f"取引回数: {len(trades)}")
                
                # チャート表示
                st.subheader("🔍 エントリーポイント詳細確認")
                st.info("▼マークにマウスを乗せると、エントリーした理由（数値）が表示されます。")
                
                # 直近500本を表示
                plot_df = df_res.iloc[-500:]
                
                fig = go.Figure()
                
                # ローソク足
                fig.add_trace(go.Candlestick(x=plot_df.index,
                                open=plot_df['Open'], high=plot_df['High'],
                                low=plot_df['Low'], close=plot_df['Close'],
                                name='Price'))
                
                # 指標ライン
                fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['SMA2880'], line=dict(color='orange', width=2), name='SMA 2880'))
                fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['Env_Up'], line=dict(color='blue', width=1, dash='dot'), name='Env Up'))
                fig.add_trace(go.Scatter(x=plot_df.index, y=plot_df['Env_Lo'], line=dict(color='blue', width=1, dash='dot'), name='Env Lo'))
                
                # エントリーサイン (ホバー情報付き！)
                fig.add_trace(go.Scatter(
                    x=plot_df.index, y=plot_df['Buy_Signal'], 
                    mode='markers', 
                    marker=dict(symbol='triangle-up', size=15, color='red'), 
                    name='Buy',
                    text=plot_df['Reason'], # ここに詳細が出る
                    hovertemplate="%{text}"
                ))
                
                fig.add_trace(go.Scatter(
                    x=plot_df.index, y=plot_df['Sell_Signal'], 
                    mode='markers', 
                    marker=dict(symbol='triangle-down', size=15, color='green'), 
                    name='Sell',
                    text=plot_df['Reason'],
                    hovertemplate="%{text}"
                ))

                fig.update_layout(height=700, xaxis_rangeslider_visible=False)
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.warning("トレードが発生しませんでした。")
                st.write("原因の可能性:")
                st.write("1. 「乖離率」が大きすぎて、バンドに届いていない -> 数値を小さくしてみてください")
                st.write("2. データ期間が短く、2880日線が計算できていない -> 長期間のデータが必要です")
else:
    st.info("CSVファイルをアップロードしてください")