# db/models.py
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Enum
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime
import enum

Base = declarative_base()

class TradeAction(enum.Enum):
    BUY = "BUY"
    SELL = "SELL"

class User(Base):
    __tablename__ = 'users'

    discord_id = Column(String, primary_key=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    transactions = relationship("Transaction", back_populates="user")
    portfolios = relationship("Portfolio", back_populates="user")

class Transaction(Base):
    __tablename__ = 'transactions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    discord_id = Column(String, ForeignKey('users.discord_id'), nullable=False)
    symbol = Column(String, nullable=False, index=True)
    action = Column(Enum(TradeAction), nullable=False)
    price = Column(Float, nullable=False)
    quantity = Column(Integer, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="transactions")

class Portfolio(Base):
    __tablename__ = 'portfolios'

    id = Column(Integer, primary_key=True, autoincrement=True)
    discord_id = Column(String, ForeignKey('users.discord_id'), nullable=False)
    symbol = Column(String, nullable=False)
    total_shares = Column(Integer, nullable=False, default=0)
    average_cost = Column(Float, nullable=False, default=0.0)

    user = relationship("User", back_populates="portfolios")

class Watchlist(Base):
    __tablename__ = 'watchlists'

    id = Column(Integer, primary_key=True, autoincrement=True)
    discord_id = Column(String, ForeignKey('users.discord_id'), nullable=False)
    keyword = Column(String, nullable=False)  # 可以是股票代號、產業名稱或總經關鍵字

    user = relationship("User")

class YTSubscription(Base):
    __tablename__ = 'yt_subscriptions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    discord_id = Column(String, ForeignKey('users.discord_id'), nullable=False)
    channel_id = Column(String, nullable=False)  # YouTube 頻道 ID
    channel_name = Column(String, nullable=False)  # 頻道名稱 (方便辨識)

    user = relationship("User")


Base = declarative_base()


class YTChannel(Base):
    __tablename__ = 'yt_channels'

    id = Column(Integer, primary_key=True, autoincrement=True)
    channel_id = Column(String, unique=True, nullable=False)  # YouTube 的 UC... ID
    channel_name = Column(String, nullable=False)  # 方便你辨識的頻道名稱
    added_by = Column(String, nullable=False)  # 記錄是誰新增的 (Discord User ID)


class MarketSymbol(Base):
    __tablename__ = 'market_symbols'

    id = Column(Integer, primary_key=True, autoincrement=True)
    symbol = Column(String, unique=True, nullable=False, index=True)  # 例如: 2330.TW, AAPL
    name = Column(String, nullable=False)  # 例如: 台積電, Apple Inc.
    market = Column(String, nullable=False)  # 例如: TW, US
    type = Column(String)  # 例如: Equity, ETF