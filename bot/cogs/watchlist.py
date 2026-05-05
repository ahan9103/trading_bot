import discord
from discord import app_commands
from discord.ext import commands
from db.database import SessionLocal
from db.models import Watchlist, MarketSymbol
from db.logger import logger  # 導入我們之前建立的 log 系統


class WatchlistCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    # 1. 自動補完邏輯 (Autocomplete)
    async def symbol_autocomplete(self,
                                  interaction: discord.Interaction,
                                  current: str
                                  ) -> list[app_commands.Choice[str]]:
        db = SessionLocal()
        try:
            # 模糊搜尋：匹配代號或名稱，限制回傳 25 筆
            choices = db.query(MarketSymbol).filter(
                (MarketSymbol.symbol.ilike(f"%{current}%")) |
                (MarketSymbol.name.ilike(f"%{current}%"))
            ).limit(25).all()

            return [
                app_commands.Choice(name=f"{s.name} ({s.symbol})", value=s.symbol)
                for s in choices
            ]
        except Exception as e:
            logger.error(f"Autocomplete Error: {e}")
            return []
        finally:
            db.close()

    # 2. 指令：新增觀察個股
    @app_commands.command(name="watch_add", description="將個股加入觀察清單")
    @app_commands.autocomplete(symbol=symbol_autocomplete)
    async def watch_add(self, interaction: discord.Interaction, symbol: str):
        db = SessionLocal()
        user_id = str(interaction.user.id)
        logger.info(f"👤 用戶 {user_id} 嘗試新增觀察標的: {symbol}")[cite: 5]

        try:
            # 驗證標的
            target = db.query(MarketSymbol).filter_by(symbol=symbol).first()
            if not target:
                logger.warning(f"🚫 用戶輸入了無效代號: {symbol}")[cite: 5]
                await interaction.response.send_message(f"❌ 找不到代號 `{symbol}`，請使用選單選擇。", ephemeral=True)
                return

            # 寫入觀察清單
            new_watch = Watchlist(discord_id=user_id, symbol=symbol)
            db.add(new_watch)
            db.commit()
            logger.info(f"🎯 成功將 {target.name} ({symbol}) 加入 {user_id} 的清單。")[cite: 5]
            await interaction.response.send_message(f"✅ 已將 **{target.name}** 加入觀察清單！")

        except Exception as e:
            db.rollback()
            logger.error(f"❌ watch_add 失敗: {e}")[cite: 5]
            await interaction.response.send_message("❌ 新增失敗，該標的可能已在清單中。", ephemeral=True)
        finally:
            db.close()

    # 3. 指令：檢視觀察清單
    @app_commands.command(name="watch_list", description="檢視我的觀察清單")
    async def watch_list(self, interaction: discord.Interaction):
        db = SessionLocal()
        try:
            items = db.query(Watchlist).filter_by(discord_id=str(interaction.user.id)).all()
            if not items:
                await interaction.response.send_message("📭 你的觀察清單目前是空的。")
                return

            embed = discord.Embed(title="👀 我的觀察清單", color=discord.Color.green())
            for item in items:
                market_info = db.query(MarketSymbol).filter_by(symbol=item.symbol).first()
                name = market_info.name if market_info else "未知標的"
                embed.add_field(name=f"{name}", value=f"`{item.symbol}`", inline=True)

            await interaction.response.send_message(embed=embed)
        finally:
            db.close()

    # 4. 指令：全市場搜尋
    @app_commands.command(name="search", description="查詢全市場標的資訊")
    async def search_symbol(self, interaction: discord.Interaction, query: str):
        db = SessionLocal()
        try:
            results = db.query(MarketSymbol).filter(
                (MarketSymbol.symbol.ilike(f"%{query}%")) |
                (MarketSymbol.name.ilike(f"%{query}%"))
            ).limit(10).all()

            if not results:
                await interaction.response.send_message(f"🔍 找不到與 `{query}` 相關的標的。")
                return

            embed = discord.Embed(title=f"🔍 搜尋結果: {query}", color=discord.Color.blue())
            for r in results:
                embed.add_field(name=f"{r.name}", value=f"代號: `{r.symbol}` | 市場: {r.market}", inline=False)

            await interaction.response.send_message(embed=embed)
        finally:
            db.close()


# 💡 重要：setup 函式必須放在類別外面
async def setup(bot):
    await bot.add_cog(WatchlistCog(bot))