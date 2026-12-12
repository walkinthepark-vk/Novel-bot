from telegram import Update
from telegram.ext import Application, MessageHandler, filters, ContextTypes
import urllib.parse
import os

TOKEN = os.environ.get("BOT_TOKEN")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return

    text = update.message.text.strip()

    if text.startswith("/") or len(text) < 2:
        return

    query = urllib.parse.quote(text)

    webnovel = f"https://www.webnovel.com/search?keywords={query}"
    goodnovel = f"https://www.goodnovel.com/search?keyword={query}"

    reply = (
        f"🔍 ค้นหา: **{text}**\n\n"
        f"📘 Webnovel:\n{webnovel}\n\n"
        f"📗 GoodNovel:\n{goodnovel}"
    )

    await update.message.reply_text(reply, disable_web_page_preview=True)

def main():
    if not TOKEN:
        print("ไม่พบ BOT_TOKEN")
        return

    app = Application.builder().token(TOKEN).build()
    app.add_handler(MessageHandler(filters.TEXT & \~filters.COMMAND, handle_message))
    print("บอทเริ่มทำงานแล้ว...")
    app.run_polling()

if __name__ == "__main__":
    main()
