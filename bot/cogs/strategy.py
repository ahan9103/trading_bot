import discord
from discord import app_commands
from discord.ext import commands
import io
import matplotlib.pyplot as plt
import sys
import mplfinance as mpf
import os

# 確保能動態載入 quant 模組
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from quant.data_fetcher import fetch_taiwan_stock_data
from quant.indicators import apply_moving_average_crossover


class StrategyCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @app_commands.command(name="backtest", description="生成專業 K 線圖與均線策略")
    @app_commands.describe(
        symbol="台股代號 (例: 2330)",
        short_ma="短均線天數 (預設10)",
        long_ma="長均線天數 (預設20)",
        days="要回測的天數 (預設100)"
    )
    async def run_backtest(self, interaction: discord.Interaction, symbol: str, short_ma: int = 10, long_ma: int = 20,
                           days: int = 100):
        await interaction.response.defer()  # 避免超時

        try:
            # 1. 抓取資料 (確保有 Open, High, Low, Close, Volume)
            df = fetch_taiwan_stock_data(symbol, days=days)
            if df.empty:
                await interaction.followup.send("⚠️ 查無資料。")
                return

            # 2. 設定 K 線圖樣式 (紅黑配色的經典台股風格，或 Yahoo 財經風格)
            mc = mpf.make_marketcolors(up='r', down='g', edge='inherit', wick='inherit', volume='in')
            s = mpf.make_mpf_style(marketcolors=mc, gridstyle='--', rc={'font.family': 'Microsoft JhengHei'})

            # 3. 將圖表畫入記憶體緩衝區
            buf = io.BytesIO()

            # 使用 mplfinance 直接畫出 K線 + 均線 + 成交量
            mpf.plot(
                df,
                type='candle',  # 指定為 K 線圖
                mav=(short_ma, long_ma),  # 動態套用使用者指定的均線參數
                volume=True,  # 顯示成交量
                style=s,  # 套用樣式
                title=f"{symbol} K-Line & MA({short_ma},{long_ma})",
                savefig=dict(fname=buf, dpi=120, bbox_inches='tight')
            )

            buf.seek(0)
            file = discord.File(buf, filename="kline.png")

            # 4. 回傳給使用者
            embed = discord.Embed(title=f"📈 {symbol} 量化圖表分析", color=discord.Color.blue())
            embed.set_image(url="attachment://kline.png")
            await interaction.followup.send(embed=embed, file=file)

        except Exception as e:
            await interaction.followup.send(f"❌ 發生錯誤: {e}")


    @app_commands.command(name="scan", description="掃描熱門股，尋找符合『均線黃金交叉』的標的")
    async def scan_market(self, interaction: discord.Interaction):
        await interaction.response.defer()

        # 定義我們要掃描的觀察池 (可以是你自己選的科技股或高股息)
        watch_list = ['2330', '2317', '2454', '2382', '2881', '2603', '3231', '2308']
        found_stocks = []

        try:
            for symbol in watch_list:
                # 抓取近一個月的資料就夠判斷均線了
                df = fetch_taiwan_stock_data(symbol, days=40)
                if df.empty:
                    continue

                # 計算 5日 與 20日 均線
                df['MA5'] = df['Close'].rolling(window=5).mean()
                df['MA20'] = df['Close'].rolling(window=20).mean()

                # 取出昨天和今天的資料
                yesterday = df.iloc[-2]
                today = df.iloc[-1]

                # 判斷黃金交叉邏輯：昨天 MA5 在 MA20 之下，今天 MA5 在 MA20 之上
                if (yesterday['MA5'] <= yesterday['MA20']) and (today['MA5'] > today['MA20']):
                    found_stocks.append({
                        'symbol': symbol,
                        'price': today['Close'],
                        'volume': today['Volume']
                    })

            # 組裝回傳結果
            if not found_stocks:
                await interaction.followup.send("📊 掃描完成：今日觀察池中 **沒有** 股票出現均線黃金交叉。")
                return

            embed = discord.Embed(title="🎯 量化策略掃描結果：均線黃金交叉", description="以下標的在今日觸發了多頭買進訊號：",
                                  color=discord.Color.gold())
            for stock in found_stocks:
                embed.add_field(
                    name=f"股票代號: {stock['symbol']}",
                    value=f"收盤價: ${stock['price']} | 成交量: {stock['volume'] // 1000} 張",
                    inline=False
                )

            await interaction.followup.send(embed=embed)

        except Exception as e:
            await interaction.followup.send(f"❌ 掃描過程發生錯誤: {e}")

async def setup(bot):
    await bot.add_cog(StrategyCog(bot))