import aiohttp
import discord
from discord import app_commands
from discord.ext import commands, tasks
from db.database import SessionLocal
from db.models import User, YTSubscription, YTChannel
from config import GOOGLE_API_KEY
import feedparser
from youtube_transcript_api import YouTubeTranscriptApi, TranscriptsDisabled, NoTranscriptFound
from datetime import datetime
import google.generativeai as genai
import yt_dlp
import os
import urllib.request
import asyncio
import re
import asyncio

if GOOGLE_API_KEY:
    genai.configure(api_key=GOOGLE_API_KEY)
    ai_model = genai.GenerativeModel('gemini-1.5-flash')
else:
    ai_model = None


class YouTubeCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.processed_videos = set()
        self.yt_watcher.start()

    def cog_unload(self):
        self.yt_watcher.cancel()

    def get_video_transcript(self, video_id: str, max_chars: int = 4000) -> str:
        """Plan A: 嘗試抓取字幕 (包含自動生成的)"""
        try:
            transcript_list = YouTubeTranscriptApi.get_transcript(
                video_id, languages=['zh-TW', 'zh-Hant', 'zh-Hans', 'en']
            )
            full_text = " ".join([t['text'] for t in transcript_list])
            if len(full_text) > max_chars:
                return full_text[:max_chars] + "\n...(為節省 Token，後續內容已截斷)..."
            return full_text
        except (TranscriptsDisabled, NoTranscriptFound):
            # 抓不到字幕時，回傳 None 觸發 Plan B
            return None
        except Exception as e:
            print(f"獲取字幕發生未知錯誤: {e}")
            return None

    async def process_audio_fallback(self, video_url: str, video_id: str) -> str:
        """Plan B: 下載純音軌並讓 Gemini 直接聽音檔"""
        if not ai_model:
            return "⚠️ AI 服務未啟用，無法進行音檔分析。"

        print(f"[{video_id}] 進入 Plan B：開始下載音軌...")
        audio_filename = f"temp_audio_{video_id}.m4a"

        # yt-dlp 設定：只下載品質最差的純音軌 (節省頻寬與下載時間)
        ydl_opts = {
            'format': 'm4a/bestaudio/best',
            'outtmpl': audio_filename,
            'quiet': True
        }

        try:
            # 在背景執行下載，避免卡住 Discord 主線程
            await asyncio.to_thread(self._download_audio, video_url, ydl_opts)

            print(f"[{video_id}] 音軌下載完成，上傳至 Gemini...")
            # 上傳音檔至 Google GenAI 暫存空間
            audio_file = genai.upload_file(path=audio_filename)

            prompt = """
            你是一位專業的財經研究助理。請「聆聽」這段音檔，並整理出精華摘要。
            如果內容包含廢話或推銷請忽略，只提取與「投資、總經、產業趨勢或個股」相關的重點。

            請嚴格以繁體中文且條列式的格式回覆：
            1. 📌 **核心觀點**：(1-2句話總結最主要的論點)
            2. 💡 **關鍵情報**：(列出 2-3 點具體的數據或產業趨勢)
            3. ⚠️ **風險/警示**：(講者是否提到任何風險，若無則寫「未提及」)
            """

            print(f"[{video_id}] 正在請 Gemini 聽寫與分析...")
            response = await ai_model.generate_content_async([prompt, audio_file])

            # 清理資源：刪除 Gemini 雲端暫存檔與本地音檔
            audio_file.delete()
            if os.path.exists(audio_filename):
                os.remove(audio_filename)

            return response.text

        except Exception as e:
            if os.path.exists(audio_filename):
                os.remove(audio_filename)
            return f"⚠️ 音檔分析失敗: {e}"

    def _download_audio(self, url, opts):
        """同步的下載器，供 asyncio.to_thread 使用"""
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])

    async def generate_text_summary(self, title: str, transcript: str) -> str:
        """呼叫 Gemini 產生純文字摘要 (Plan A 使用)"""
        prompt = f"""
        你是一位專業的財經研究助理。請根據以下字幕內容整理出精華摘要... (格式同上)
        影片標題：{title}
        字幕內容：{transcript}
        """
        try:
            response = await ai_model.generate_content_async(prompt)
            return response.text
        except Exception as e:
            return f"⚠️ 文字摘要生成失敗: {e}"

    @app_commands.command(name="yt_sub", description="訂閱 YouTube 頻道以獲取 AI 摘要")
    async def subscribe_yt(self, interaction: discord.Interaction, channel_id: str, channel_name: str):
        # ... (此段與原本的訂閱邏輯完全相同，保持不變) ...
        pass

    @tasks.loop(hours=1)
    async def yt_watcher(self):
        db = SessionLocal()
        try:
            subscriptions = db.query(YTSubscription).all()
            if not subscriptions: return

            channels_to_check = {sub.channel_id: sub.channel_name for sub in subscriptions}

            for channel_id, channel_name in channels_to_check.items():
                rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"
                feed = feedparser.parse(rss_url)

                if feed.entries:
                    latest_video = feed.entries[0]
                    video_id = latest_video.yt_videoid

                    if video_id in self.processed_videos:
                        continue
                    self.processed_videos.add(video_id)

                    # ======= 核心雙層防護機制 =======
                    transcript = self.get_video_transcript(video_id)

                    if transcript:
                        # Plan A: 成功拿到字幕，做文字摘要
                        print(f"[{video_id}] 執行 Plan A: 字幕摘要")
                        ai_summary = await self.generate_text_summary(latest_video.title, transcript)
                    else:
                        # Plan B: 沒字幕，直接下載音軌讓 Gemini 聽
                        print(f"[{video_id}] 執行 Plan B: 音檔聽寫摘要")
                        ai_summary = await self.process_audio_fallback(latest_video.link, video_id)
                    # =================================

                    embed = discord.Embed(
                        title=f"📺 新影片上架：{channel_name}",
                        url=latest_video.link,
                        description=f"**原標題：** {latest_video.title}\n\n**🤖 AI 影片精華摘要：**\n{ai_summary}",
                        color=discord.Color.red()
                    )
                    embed.set_thumbnail(url=f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg")

                    users_to_notify = [sub.discord_id for sub in subscriptions if sub.channel_id == channel_id]
                    for uid in users_to_notify:
                        try:
                            user = await self.bot.fetch_user(int(uid))
                            if user: await user.send(embed=embed)
                        except:
                            pass

        finally:
            db.close()

    @yt_watcher.before_loop
    async def before_watcher(self):
        await self.bot.wait_until_ready()

async def setup(bot):
    await bot.add_cog(YouTubeCog(bot))


class YouTubeManagerCog(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    async def resolve_channel_id(self, url_or_id: str) -> str:
        """核心解析器：負責將網址轉換為標準 Channel ID (升級為內建函式庫版本)"""
        # 1. 如果使用者直接輸入 UC 開頭的 ID
        if url_or_id.startswith("UC") and len(url_or_id) == 24:
            return url_or_id

        # 2. 如果輸入的是網址，啟動背景解析
        if "youtube.com" in url_or_id or "youtu.be" in url_or_id:
            try:
                # 定義同步的網頁請求函數
                def fetch_html(url):
                    # 加入 User-Agent 偽裝成瀏覽器，避免被 YouTube 阻擋
                    req = urllib.request.Request(
                        url,
                        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
                    )
                    with urllib.request.urlopen(req, timeout=10) as response:
                        return response.read().decode('utf-8')

                # 使用 asyncio.to_thread 將同步請求丟到背景執行緒，確保 Discord 機器人不會卡住
                html = await asyncio.to_thread(fetch_html, url_or_id)

                # 🎯 使用正規表達式 (Regex) 在網頁原始碼中精準捕捉 channelId
                match = re.search(r'"channelId":"(UC[\w-]+)"', html)
                if not match:
                    # 備用匹配模式
                    match = re.search(r'<meta itemprop="channelId" content="(UC[\w-]+)">', html)

                if match:
                    return match.group(1)
            except Exception as e:
                print(f"解析網址失敗: {e}")
                return None

        return None

    @app_commands.command(name="yt_add", description="指定機器人追蹤 YouTube 頻道 (支援頻道網址或影片網址)")
    @app_commands.describe(link="請貼上頻道網址、影片網址，或直接輸入頻道 ID",
                           channel_name="自訂頻道名稱 (例如: 股癌, 財經M平方)")
    async def add_yt_channel(self, interaction: discord.Interaction, link: str, channel_name: str):
        # ⚠️ 網路請求可能需要一兩秒，先 defer 讓 Discord 知道我們正在處理
        await interaction.response.defer(ephemeral=True)

        db = SessionLocal()
        try:
            # 呼叫解析器
            channel_id = await self.resolve_channel_id(link)

            if not channel_id:
                await interaction.followup.send("❌ 解析失敗！請確定這是一個有效的 YouTube 網址。")
                return

            # 檢查是否已經在資料庫中
            existing = db.query(YTChannel).filter_by(channel_id=channel_id).first()
            if existing:
                await interaction.followup.send(
                    f"⚠️ 頻道 `{existing.channel_name}` (ID: {channel_id}) 已經在追蹤清單中了！")
                return

            # 新增到資料庫
            new_channel = YTChannel(
                channel_id=channel_id,
                channel_name=channel_name,
                added_by=str(interaction.user.id)
            )
            db.add(new_channel)
            db.commit()

            await interaction.followup.send(
                f"✅ **成功加入追蹤！**\n系統已成功從網址解析出 ID `{channel_id}`，未來將自動監控：**{channel_name}**")
        except Exception as e:
            db.rollback()
            await interaction.followup.send(f"❌ 資料庫發生錯誤: {e}")
        finally:
            db.close()

    @app_commands.command(name="yt_list", description="查看目前指定追蹤的所有 YouTube 頻道")
    async def list_yt_channels(self, interaction: discord.Interaction):
        db = SessionLocal()
        try:
            channels = db.query(YTChannel).all()
            if not channels:
                await interaction.response.send_message(
                    "📭 目前沒有指定任何追蹤的 YouTube 頻道，快使用 `/yt_add` 加入吧！", ephemeral=True)
                return

            embed = discord.Embed(title="📺 目前追蹤的 YouTube 頻道清單", color=discord.Color.red())
            for ch in channels:
                embed.add_field(
                    name=ch.channel_name,
                    value=f"ID: `{ch.channel_id}`\n[點此前往頻道](https://www.youtube.com/channel/{ch.channel_id})",
                    inline=False
                )

            await interaction.response.send_message(embed=embed)
        finally:
            db.close()

    @app_commands.command(name="yt_remove", description="從追蹤清單中移除 YouTube 頻道")
    @app_commands.describe(channel_id="要移除的頻道 ID (使用 /yt_list 查詢)")
    async def remove_yt_channel(self, interaction: discord.Interaction, channel_id: str):
        db = SessionLocal()
        try:
            channel = db.query(YTChannel).filter_by(channel_id=channel_id).first()
            if not channel:
                await interaction.response.send_message(f"⚠️ 找不到 ID 為 `{channel_id}` 的頻道。", ephemeral=True)
                return

            name = channel.channel_name
            db.delete(channel)
            db.commit()
            await interaction.response.send_message(f"🗑️ 已成功停止追蹤並移除頻道：**{name}**")
        finally:
            db.close()


async def setup(bot):
    await bot.add_cog(YouTubeManagerCog(bot))
