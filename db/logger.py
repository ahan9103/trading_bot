import logging
import os
from logging.handlers import RotatingFileHandler


def setup_custom_logger(name):
    # 建立 logs 資料夾
    if not os.path.exists('logs'):
        os.makedirs('logs')

    # 設定輸出格式
    formatter = logging.Formatter(
        fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )

    # 1. 控制台處理器 (Console Handler)
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    # 2. 檔案處理器 (File Handler) - 使用自動捲動機制，避免單一檔案過大
    file_handler = RotatingFileHandler(
        'logs/bot.log',
        maxBytes=5 * 1024 * 1024,  # 5MB
        backupCount=5,
        encoding='utf-8'
    )
    file_handler.setFormatter(formatter)

    # 3. 錯誤專用檔案處理器 (Error Handler)
    error_file_handler = RotatingFileHandler(
        'logs/error.log',
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding='utf-8'
    )
    error_file_handler.setLevel(logging.ERROR)
    error_file_handler.setFormatter(formatter)

    # 取得 Logger 實例
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    # 避免重複添加處理器
    if not logger.handlers:
        logger.addHandler(console_handler)
        logger.addHandler(file_handler)
        logger.addHandler(error_file_handler)

    return logger


# 建立預設 logger
logger = setup_custom_logger('QuantBot')