import pandas as pd
import numpy as np

# --- 設定 ---
FILE_NAME = 'GOLD_M1_202508190604_202511272102.csv'
PIP_VALUE = 0.1
POINT_VALUE = 0.01

# ★勝率55%・利益最大化の設定★
TP_PIPS = 45.0  # リスクリワード 1:1.5
SL_PIPS = 30.0
FVG_MIN_SIZE = 50
EMA_PERIOD = 200

# --- 1. データ読み込み & 15分足作成 ---
print("バランス型(RR 1:1.5) バックテスト実行中...")
df_m1 = pd.read_csv(FILE_NAME, sep='\t')
df_m1['datetime'] = pd.to_datetime(df_m1['<DATE>'] + ' ' + df_m1['<TIME>'])
df_m1 = df_m1.set_index('datetime')
df_m1 = df_m1.rename(columns={'<OPEN>': 'open', '<HIGH>': 'high', '<LOW>': 'low', '<CLOSE>': 'close', '<SPREAD>': 'spread'})

ohlc_dict = {'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last', 'spread': 'max'}
df = df_m1.resample('15min').agg(ohlc_dict).dropna().reset_index()

# 指標
df['ema200'] = df['close'].ewm(span=EMA_PERIOD, adjust=False).mean()
df['hour'] = df['datetime'].dt.hour # 時間フィルター用

# --- 2. バックテスト ---
active_fvgs = []
trades = []
position = 0
entry_price = 0.0
tp_price = 0.0
sl_price = 0.0

start_idx = max(3, EMA_PERIOD)
for i in range(start_idx, len(df)):
    row = df.iloc[i]
    c1 = df.iloc[i-3]
    c2 = df.iloc[i-2]
    c3 = df.iloc[i-1]

    # FVG検知
    if c1['high'] < c3['low']:
        gap_size = (c3['low'] - c1['high']) / POINT_VALUE
        if gap_size >= FVG_MIN_SIZE:
            active_fvgs.append({'type': 'Bull', 'top': c3['low'], 'bottom': c1['high'], 'created_at': c3['datetime'], 'filled': False})
    if c1['low'] > c3['high']:
        gap_size = (c1['low'] - c3['high']) / POINT_VALUE
        if gap_size >= FVG_MIN_SIZE:
            active_fvgs.append({'type': 'Bear', 'top': c1['low'], 'bottom': c3['high'], 'created_at': c3['datetime'], 'filled': False})

    # トレード処理
    spread_cost = row['spread'] * POINT_VALUE

    # 決済
    if position != 0:
        if position == 1:
            if row['low'] <= sl_price:
                trades.append(((sl_price - entry_price - spread_cost) / PIP_VALUE))
                position = 0
            elif row['high'] >= tp_price:
                trades.append(((tp_price - entry_price - spread_cost) / PIP_VALUE))
                position = 0
        elif position == -1:
            if row['high'] >= sl_price:
                trades.append(((entry_price - sl_price - spread_cost) / PIP_VALUE))
                position = 0
            elif row['low'] <= tp_price:
                trades.append(((entry_price - tp_price - spread_cost) / PIP_VALUE))
                position = 0

    # エントリー (時間フィルターのみ)
    if position == 0:
        # ★時間フィルター: ロンドン～NY時間 (サーバー時間 8:00 - 22:00 想定)
        is_active_hours = 8 <= row['hour'] <= 22

        if is_active_hours:
            recent_fvgs = [f for f in active_fvgs[-5:] if not f['filled']]
            for fvg in recent_fvgs:
                is_uptrend = row['close'] > row['ema200']
                is_downtrend = row['close'] < row['ema200']

                if fvg['type'] == 'Bull' and is_uptrend:
                    if row['low'] <= fvg['top'] and row['low'] >= fvg['bottom']:
                        position = 1
                        entry_price = fvg['top']
                        sl_price = entry_price - (SL_PIPS * PIP_VALUE)
                        tp_price = entry_price + (TP_PIPS * PIP_VALUE)
                        fvg['filled'] = True
                        break
                elif fvg['type'] == 'Bear' and is_downtrend:
                    if row['high'] >= fvg['bottom'] and row['high'] <= fvg['top']:
                        position = -1
                        entry_price = fvg['bottom']
                        sl_price = entry_price + (SL_PIPS * PIP_VALUE)
                        tp_price = entry_price - (TP_PIPS * PIP_VALUE)
                        fvg['filled'] = True
                        break

# --- 結果表示 ---
if len(trades) > 0:
    win_cnt = len([p for p in trades if p > 0])
    win_rate = win_cnt / len(trades) * 100
    total_pips = sum(trades)

    print(f"="*30)
    print(f"戦略: RR 1:1.5 + 時間フィルター")
    print(f"TP: {TP_PIPS} / SL: {SL_PIPS}")
    print(f"="*30)
    print(f"勝率: {win_rate:.2f}%")
    print(f"合計pips: {total_pips:.1f}")
    print(f"="*30)
else:
    print("トレードなし")
