from FinMind.data import DataLoader
import pandas as pd
from datetime import datetime, timedelta


def fetch_taiwan_stock_data(symbol: str, days: int = 365) -> pd.DataFrame:
    """使用 FinMind 獲取台股歷史股價"""
    # 處理代號，通常使用者輸入 2330.TW，FinMind 只需要 2330
    stock_id = symbol.replace('.TW', '').replace('.TWO', '')

    dl = DataLoader()
    start_date = (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')

    try:
        df = dl.taiwan_stock_daily(
            stock_id=stock_id,
            start_date=start_date
        )
    except Exception as e:
        raise ConnectionError(f"抓取股價失敗，請檢查網路或 API 狀態：{e}")

    if df.empty:
        raise ValueError(f"無法獲取 {symbol} 的資料，請確認代號是否正確。")

    # 將 FinMind 欄位標準化為常見的量化格式
    df = df.rename(columns={
        'date': 'Date',
        'Trading_Volume': 'Volume',
        'open': 'Open',
        'max': 'High',
        'min': 'Low',
        'close': 'Close'
    })

    df['Date'] = pd.to_datetime(df['Date'])
    df.set_index('Date', inplace=True)

    # 確保資料照時間排序，避免回測出現未來函數
    df = df.sort_index()

    return df