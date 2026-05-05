import pandas as pd
import numpy as np


def apply_moving_average_crossover(df: pd.DataFrame, short_window=10, long_window=20) -> pd.DataFrame:
    """簡單雙均線交叉策略"""
    df = df.copy()

    # 計算技術指標
    df['SMA_short'] = df['Close'].rolling(window=short_window).mean()
    df['SMA_long'] = df['Close'].rolling(window=long_window).mean()

    # 產生訊號：短線大於長線為 1 (買進/持有)，否則為 0 (空手)
    df['Signal'] = 0
    df.loc[df['SMA_short'] > df['SMA_long'], 'Signal'] = 1

    # 計算每日市場報酬率
    df['Daily_Return'] = df['Close'].pct_change()

    # 計算策略報酬率 (昨天的訊號 * 今天的報酬率，避免 Look-ahead bias)
    # 扣除單邊千分之1.425手續費與千分之3交易稅 (簡化版：設定固定摩擦成本)
    friction_cost = 0.001
    df['Position_Change'] = df['Signal'].diff().abs()
    df['Strategy_Return'] = (df['Signal'].shift(1) * df['Daily_Return']) - (df['Position_Change'] * friction_cost)

    # 處理 NaN 值
    df = df.dropna()

    # 計算累積報酬
    df['Cum_Market_Return'] = (1 + df['Daily_Return']).cumprod()
    df['Cum_Strategy_Return'] = (1 + df['Strategy_Return']).cumprod()

    return df