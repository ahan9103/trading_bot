# db/database.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from config import DATABASE_URL

# 直接使用環境變數的 PostgreSQL 連線字串
engine = create_engine(DATABASE_URL)

# 建立 Session 工廠
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db():
    """取得資料庫 Session 的依賴函數"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()