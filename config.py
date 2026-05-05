# config.py
import os
from dotenv import load_dotenv

# 載入 .env 檔案
load_dotenv()

# 取得設定值
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./quant.db")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")