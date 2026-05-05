import yfinance as yf
from FinMind.data import DataLoader
from db.database import SessionLocal
from db.logger import logger
from db.models import MarketSymbol
from sqlalchemy.exc import IntegrityError, SQLAlchemyError


def sync_market_symbols():
    db = SessionLocal()
    logger.info("🚀 [啟動同步] 正在執行標的池差異比對...")

    try:
        dl = DataLoader()
        tw_stocks = dl.taiwan_stock_info()

        if tw_stocks.empty:
            logger.warning("⚠️ 無法獲取 API 數據，跳過同步。")
            return

        tw_stocks = tw_stocks.drop_duplicates(subset=["stock_id"])


        # 1. 取得目前資料庫中所有的標的代號 (優化查詢效能)
        existing_symbols = {s[0] for s in db.query(MarketSymbol.symbol).all()}

        new_objects = []
        for _, row in tw_stocks.iterrows():
            symbol_code = f"{row['stock_id']}.TW"

            # 2. 只針對不存在的標的進行新增 (避免 UniqueViolation)
            if symbol_code not in existing_symbols:
                new_objects.append(MarketSymbol(
                    symbol=symbol_code,
                    name=row['stock_name'],
                    market='TW',
                    type='Equity'
                ))

        # 3. 執行批次寫入
        if new_objects:
            db.bulk_save_objects(new_objects)
            db.commit()
            logger.info(f"✅ 同步成功！本次新增了 {len(new_objects)} 筆新掛牌標的。")
        else:
            logger.info("ℹ️ 資料庫已是最新狀態，無需更新。")

    except Exception as e:
        db.rollback()
        logger.error(f"❌ 同步失敗: {str(e)}", exc_info=True)
    finally:
        db.close()

def sync_us_symbols():
    db = SessionLocal()
    logger.info("🚀 [US Sync] 開始同步美股標的...")

    try:
        import pandas as pd
        import requests

        headers = {
            "User-Agent": "Mozilla/5.0"
        }

        symbols = set()

        # =========================
        # ✅ S&P 500（修正 403）
        # =========================
        sp500_url = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
        res = requests.get(sp500_url, headers=headers)

        sp500 = pd.read_html(res.text)[0]
        sp500 = sp500[sp500["Symbol"].notna()]

        for _, row in sp500.iterrows():
            symbols.add((
                row["Symbol"],
                row["Security"]
            ))

        # =========================
        # ✅ NASDAQ 全市場（正確方式）
        # =========================
        nasdaq_url = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt"

        nasdaq_df = pd.read_csv(nasdaq_url, sep="|")
        nasdaq_df = nasdaq_df[nasdaq_df["Symbol"].notna()]
        # 過濾測試資料
        nasdaq_df = nasdaq_df[nasdaq_df["Test Issue"] == "N"]

        for _, row in nasdaq_df.iterrows():
            symbols.add((
                row["Symbol"],
                row["Security Name"]
            ))

        logger.info(f"📊 共抓到 {len(symbols)} 筆美股候選標的")

        # =========================
        # DB 比對
        # =========================
        existing_symbols = {s[0] for s in db.query(MarketSymbol.symbol).all()}

        new_objects = []

        seen = set()  # ✅ 防 API 重複

        for symbol, name in symbols:
            symbol = symbol.replace(".", "-")

            if symbol in seen:
                continue
            seen.add(symbol)

            if symbol not in existing_symbols:
                new_objects.append(MarketSymbol(
                    symbol=symbol,
                    name=name,
                    market='US',
                    type='Equity'
                ))

        # =========================
        # 寫入 DB
        # =========================
        if new_objects:
            db.bulk_save_objects(new_objects)
            db.commit()
            logger.info(f"✅ 美股新增 {len(new_objects)} 筆")
        else:
            logger.info("ℹ️ 美股已是最新")

    except Exception as e:
        db.rollback()
        logger.error(f"❌ 美股同步失敗: {e}", exc_info=True)
    finally:
        db.close()