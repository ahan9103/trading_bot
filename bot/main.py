# bot/main.py
import asyncio

import discord
from discord.ext import commands
import sys
import os

from discord.ext.commands import bot

from db.logger import logger
from quant.data_sync import sync_market_symbols, sync_us_symbols

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import DISCORD_TOKEN
from db.database import engine
from db.models import Base

# 初始化資料庫 (如果資料表不存在會自動建立)
Base.metadata.create_all(bind=engine)


class QuantBot(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(command_prefix='!', intents=intents)

    async def setup_hook(self):
        try:
            # 這裡會觸發打 API 並將 1,700+ 筆標的寫入 market_symbols 表
            await asyncio.to_thread(sync_market_symbols)
            await asyncio.to_thread(sync_us_symbols)
            logger.info("✅ [Startup] 標的池資料庫同步成功")
        except Exception as e:
            logger.error(f"❌ [Startup] 同步過程發生異常: {e}", exc_info=True)

        """機器人啟動時會執行的初始化設定"""
        await self.load_extension('cogs.portfolio')
        await self.load_extension('cogs.news')
        await self.load_extension('cogs.strategy')
        await self.load_extension('cogs.youtube')
        await self.load_extension('cogs.watchlist')

        await self.tree.sync()
        print("✅ 斜線指令同步完成")

    async def on_ready(self):
        print(f'🤖 機器人已上線！登入身分：{self.user}')
        print(f'📊 資料庫已連接：PostgreSQL')

if __name__ == '__main__':
    if not DISCORD_TOKEN:
        print("❌ 錯誤：找不到 DISCORD_TOKEN，請檢查 .env 檔案。")
        sys.exit(1)

    bot = QuantBot()
    bot.run(DISCORD_TOKEN)