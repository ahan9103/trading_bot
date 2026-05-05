import discord
from discord import app_commands
from discord.ext import commands
from db.database import SessionLocal
from db.models import User, Transaction, Portfolio, TradeAction


class PortfolioCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def _ensure_user(self, db, user_id: str):
        """輔助方法：確保使用者存在於資料庫中"""
        user = db.query(User).filter(User.discord_id == user_id).first()
        if not user:
            user = User(discord_id=user_id)
            db.add(user)
            db.commit()
        return user

    @app_commands.command(name="buy", description="記錄買入股票")
    @app_commands.describe(symbol="股票代號 (例: 2330.TW)", price="買入價格", quantity="買入股數")
    async def buy_stock(self, interaction: discord.Interaction, symbol: str, price: float, quantity: int):
        db = SessionLocal()
        user_id = str(interaction.user.id)
        symbol = symbol.upper()

        try:
            await self._ensure_user(db, user_id)

            # 1. 寫入交易紀錄 (Ledger)
            new_tx = Transaction(
                discord_id=user_id,
                symbol=symbol,
                action=TradeAction.BUY,
                price=price,
                quantity=quantity
            )
            db.add(new_tx)

            # 2. 更新持股快照 (Snapshot)
            portfolio = db.query(Portfolio).filter(
                Portfolio.discord_id == user_id,
                Portfolio.symbol == symbol
            ).first()

            if portfolio:
                # 重新計算均價: (原總成本 + 新成本) / 新總股數
                total_cost = (portfolio.total_shares * portfolio.average_cost) + (price * quantity)
                portfolio.total_shares += quantity
                portfolio.average_cost = total_cost / portfolio.total_shares
            else:
                portfolio = Portfolio(
                    discord_id=user_id,
                    symbol=symbol,
                    total_shares=quantity,
                    average_cost=price
                )
                db.add(portfolio)

            db.commit()

            # 回傳精美卡片
            embed = discord.Embed(title="✅ 買入紀錄成功", color=discord.Color.green())
            embed.add_field(name="股票代號", value=symbol, inline=True)
            embed.add_field(name="成交價格", value=f"${price:,.2f}", inline=True)
            embed.add_field(name="成交股數", value=f"{quantity} 股", inline=True)
            if portfolio:
                embed.set_footer(text=f"目前總持股: {portfolio.total_shares} 股 | 均價: ${portfolio.average_cost:,.2f}")

            await interaction.response.send_message(embed=embed)

        except Exception as e:
            db.rollback()
            await interaction.response.send_message(f"❌ 發生錯誤：{str(e)}", ephemeral=True)
        finally:
            db.close()

    @app_commands.command(name="sell", description="記錄賣出股票")
    @app_commands.describe(symbol="股票代號 (例: 2330.TW)", price="賣出價格", quantity="賣出股數")
    async def sell_stock(self, interaction: discord.Interaction, symbol: str, price: float, quantity: int):
        db = SessionLocal()
        user_id = str(interaction.user.id)
        symbol = symbol.upper()

        try:
            await self._ensure_user(db, user_id)

            # 檢查是否有足夠的持股可賣
            portfolio = db.query(Portfolio).filter(
                Portfolio.discord_id == user_id,
                Portfolio.symbol == symbol
            ).first()

            if not portfolio or portfolio.total_shares < quantity:
                await interaction.response.send_message(
                    f"⚠️ 賣出失敗：你目前沒有足夠的 `{symbol}` 股票 (庫存: {portfolio.total_shares if portfolio else 0} 股)。",
                    ephemeral=True)
                return

            # 1. 寫入交易紀錄
            new_tx = Transaction(
                discord_id=user_id,
                symbol=symbol,
                action=TradeAction.SELL,
                price=price,
                quantity=quantity
            )
            db.add(new_tx)

            # 2. 更新持股快照 (賣出不影響均價，只影響數量)
            portfolio.total_shares -= quantity

            # 如果股票賣光了，可以選擇保留均價紀錄為 0，或是直接刪除該筆快照
            if portfolio.total_shares == 0:
                db.delete(portfolio)

            db.commit()

            embed = discord.Embed(title="📉 賣出紀錄成功", color=discord.Color.red())
            embed.add_field(name="股票代號", value=symbol, inline=True)
            embed.add_field(name="成交價格", value=f"${price:,.2f}", inline=True)
            embed.add_field(name="賣出股數", value=f"{quantity} 股", inline=True)
            embed.set_footer(text=f"目前剩餘持股: {portfolio.total_shares} 股")

            await interaction.response.send_message(embed=embed)

        except Exception as e:
            db.rollback()
            await interaction.response.send_message(f"❌ 發生錯誤：{str(e)}", ephemeral=True)
        finally:
            db.close()

    @app_commands.command(name="list", description="查看目前的投資組合與持股")
    async def list_portfolio(self, interaction: discord.Interaction):
        db = SessionLocal()
        user_id = str(interaction.user.id)

        try:
            holdings = db.query(Portfolio).filter(Portfolio.discord_id == user_id).all()

            if not holdings or all(h.total_shares == 0 for h in holdings):
                await interaction.response.send_message("📊 你目前沒有任何持股紀錄喔！使用 `/buy` 來新增吧。",
                                                        ephemeral=True)
                return

            embed = discord.Embed(title=f"📊 {interaction.user.display_name} 的投資組合", color=discord.Color.blue())

            total_invested = 0
            for h in holdings:
                if h.total_shares > 0:
                    cost = h.total_shares * h.average_cost
                    total_invested += cost
                    embed.add_field(
                        name=h.symbol,
                        value=f"```\n股數: {h.total_shares:,}\n均價: ${h.average_cost:,.2f}\n成本: ${cost:,.0f}\n```",
                        inline=False
                    )

            embed.set_footer(text=f"總投入成本: ${total_invested:,.0f}")
            await interaction.response.send_message(embed=embed)

        finally:
            db.close()


async def setup(bot):
    await bot.add_cog(PortfolioCog(bot))