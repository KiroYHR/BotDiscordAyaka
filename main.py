import logging
from core.bot import bot
from core import config

if __name__ == "__main__":
    logging.info("Đang khởi động Kamisato Ayaka thông qua main.py...")
    bot.run(config.DISCORD_BOT_TOKEN)
