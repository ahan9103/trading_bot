import re

import discord
from discord import app_commands
from discord.ext import commands, tasks
from db.database import SessionLocal
from db.models import User, Portfolio, Watchlist
from config import GOOGLE_API_KEY
import feedparser
import urllib.parse
from datetime import datetime
import google.generativeai as genai

# 初始化 Gemini API
if GOOGLE_API_KEY:
    genai.configure(api_key=GOOGLE_API_KEY)
    # 使用 flash 模型，速度快且適合處理文字摘要
    ai_model = genai.GenerativeModel('gemini-1.5-flash')
else:
    print("⚠️ 警告：未設定 GOOGLE_API_KEY，AI 摘要功能將無法使用。")
    ai_model = None


class NewsCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.news_cache = set()
        self.market_watcher.start()

    def cog_unload(self):
        self.market_watcher.cancel()

    async def generate_ai_summary(self, title: str, description: str, keyword: str) -> str:
        """強化版 AI 財經分析邏輯"""
        if not ai_model:
            return "⚠️ AI 服務未啟動"

        # 如果內文太短，將標題重複放入加強語境
        content = description if len(description) > 20 else title

        prompt = f"""
        你是一位專業的量化交易員。請針對以下新聞中提及的關鍵字「{keyword}」進行深度摘要。

        新聞標題：{title}
        參考內容：{content}

        請依照以下格式回覆（繁體中文），嚴禁廢話：
        📌【事件摘要】: 1句話點出最核心事實。
        📈【市場評估】: 分析對「{keyword}」或相關板塊的利多/利空影響。
        🚦【關注層級】: 區分 [高/中/低] 並說明原因。
        """

        try:
            response = await ai_model.generate_content_async(prompt)
            # 確保回傳內容不為空
            return response.text if response.text else "無法從現有資訊分析。"
        except Exception as e:
            print(f"Gemini API Error: {e}")
            return "⚠️ 摘要分析暫時無法產生，請參考原連結。"

    @app_commands.command(name="unwatch", description="從觀察清單中移除特定的財經關鍵字")
    @app_commands.describe(keyword="要移除的關鍵字 (使用 /watchlist 查詢)")
    async def remove_watch(self, interaction: discord.Interaction, keyword: str):
        db = SessionLocal()
        user_id = str(interaction.user.id)

        try:
            # 尋找該名使用者對應的關鍵字紀錄
            watch_item = db.query(Watchlist).filter_by(discord_id=user_id, keyword=keyword).first()

            if not watch_item:
                await interaction.response.send_message(f"⚠️ 你的觀察清單中沒有 `{keyword}` 這個項目喔！",
                                                        ephemeral=True)
                return

            # 從資料庫中刪除並提交
            db.delete(watch_item)
            db.commit()
            await interaction.response.send_message(f"🗑️ 已成功停止追蹤並移除關鍵字：**{keyword}**")

        except Exception as e:
            db.rollback()
            await interaction.response.send_message(f"❌ 發生錯誤: {e}", ephemeral=True)
        finally:
            db.close()

    @app_commands.command(name="watch", description="新增關注的財經關鍵字或產業 (例: AI, 降息, 台積電)")
    async def add_watch(self, interaction: discord.Interaction, keyword: str):
        db = SessionLocal()
        user_id = str(interaction.user.id)

        try:
            existing = db.query(Watchlist).filter_by(discord_id=user_id, keyword=keyword).first()
            if existing:
                await interaction.response.send_message(f"⚠️ 你已經在關注 `{keyword}` 了！", ephemeral=True)
                return

            new_watch = Watchlist(discord_id=user_id, keyword=keyword)
            db.add(new_watch)
            db.commit()
            await interaction.response.send_message(f"🔔 成功將 `{keyword}` 加入關注清單！有最新消息會立刻通知你。")
        finally:
            db.close()

    @app_commands.command(name="watchlist", description="查看目前的關注清單")
    async def list_watch(self, interaction: discord.Interaction):
        db = SessionLocal()
        try:
            items = db.query(Watchlist).filter_by(discord_id=str(interaction.user.id)).all()
            if not items:
                await interaction.response.send_message("📭 你的關注清單是空的，使用 `/watch` 來新增吧！", ephemeral=True)
                return

            keywords = [item.keyword for item in items]
            await interaction.response.send_message(f"👀 **你的關注清單：**\n" + "\n".join(f"• {k}" for k in keywords))
        finally:
            db.close()

    @tasks.loop(minutes=30)
    async def market_watcher(self):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 啟動 AI 市場新聞掃描...")
        db = SessionLocal()

        try:
            portfolios = db.query(Portfolio).all()
            watchlists = db.query(Watchlist).all()

            keywords_to_track = set([p.symbol.split('.')[0] for p in portfolios])
            keywords_to_track.update([w.keyword for w in watchlists])

            if not keywords_to_track:
                return

            for keyword in keywords_to_track:
                encoded_kw = urllib.parse.quote(keyword)
                rss_url = f"https://news.google.com/rss/search?q={encoded_kw}+when:1h&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"

                feed = feedparser.parse(rss_url)

                if feed.entries:
                    latest_news = feed.entries[0]
                    news_id = latest_news.link

                    if news_id in self.news_cache:
                        continue
                    self.news_cache.add(news_id)

                    # 擷取新聞描述 (通常包含內文片段)
                    description = latest_news.description if hasattr(latest_news, 'description') else "無詳細內容"

                    # 🚀 呼叫 Gemini 進行 AI 摘要
                    ai_summary = await self.generate_ai_summary(latest_news.title, description, keyword)

                    users_to_notify = set()
                    for p in portfolios:
                        if keyword == p.symbol.split('.')[0]:
                            users_to_notify.add(p.discord_id)
                    for w in watchlists:
                        if keyword == w.keyword:
                            users_to_notify.add(w.discord_id)

                    # 建立美觀的財經快訊卡片
                    title = clean_text(latest_news.title, 200)
                    description = clean_text(description, 500)

                    embed = discord.Embed(
                        title=f"🔔 {keyword}",
                        url=latest_news.link,
                        color=0x2b2d31,
                        timestamp=datetime.now()
                    )

                    embed.add_field(
                        name="📰 新聞標題",
                        value=title,
                        inline=False
                    )

                    embed.add_field(
                        name="🤖 AI 解讀",
                        value=clean_text(ai_summary, 900),
                        inline=False
                    )

                    embed.set_author(
                        name="Quant Intel Engine"
                    )

                    embed.set_footer(
                        text=f"來源: {getattr(latest_news.source, 'title', 'Google News')}"
                    )
                    # 檢查新聞是否包含圖片 (Google News RSS 有時會提供連結)
                    if hasattr(latest_news, 'media_content') and latest_news.media_content:
                        embed.set_image(url=latest_news.media_content[0]['url'])
                    embed.set_footer(
                        text=f"新聞來源: {latest_news.source.title if hasattr(latest_news, 'source') else 'Google News'} | Powered by Gemini AI")

                    for uid in users_to_notify:
                        try:
                            user = await self.bot.fetch_user(int(uid))
                            if user:
                                await user.send(embed=embed)
                        except Exception as e:
                            print(f"無法發送訊息給 {uid}: {e}")

        except Exception as e:
            print(f"新聞掃描器發生錯誤: {e}")
        finally:
            db.close()

def clean_text(text: str, limit: int = 900):
    """避免 embed 爆掉"""
    if not text:
        return "無內容"

    # 移除 HTML
    text = re.sub(r"<.*?>", "", text)

    # 截斷
    if len(text) > limit:
        text = text[:limit] + "..."

    return text

    @market_watcher.before_loop
    async def before_watcher(self):
        await self.bot.wait_until_ready()


async def setup(bot):
    await bot.add_cog(NewsCog(bot))