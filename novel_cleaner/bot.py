import hashlib, html, logging, os, re, sqlite3, zipfile
from difflib import SequenceMatcher
from html.parser import HTMLParser
from io import BytesIO
from pathlib import PurePosixPath
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
from pypdf import PdfReader

TOKEN=os.environ.get("BOT_TOKEN")
DB=os.environ.get("DATABASE_PATH","novel_cleaner.sqlite3")
MAX_MB=int(os.environ.get("MAX_DOWNLOAD_MB","20"))
EXT={".epub",".pdf",".txt"}
logging.basicConfig(level=logging.INFO)
log=logging.getLogger("novel-cleaner")

class Extract(HTMLParser):
    def __init__(self): super().__init__(); self.parts=[]
    def handle_data(self,data):
        if data.strip(): self.parts.append(data.strip())

def name_key(name):
    s=PurePosixPath(name).stem.lower()
    s=re.sub(r"\([^)]*\)|\[[^]]*\]"," ",s)
    s=re.sub(r"\b(copy|final|new|แก้ไข|สำเนา|ฉบับใหม่|\d+)\b"," ",s)
    return re.sub(r"[^\wก-๙]+","",s)

def extract(name,data):
    ext=PurePosixPath(name).suffix.lower()
    if ext==".txt":
        for enc in ("utf-8-sig","utf-16","gb18030","cp874","latin-1"):
            try: return data.decode(enc)
            except UnicodeDecodeError: pass
    if ext==".epub":
        out=[]
        with zipfile.ZipFile(BytesIO(data)) as z:
            for n in z.namelist():
                if n.lower().endswith((".xhtml",".html",".htm")):
                    p=Extract(); p.feed(z.read(n).decode("utf-8",errors="ignore")); out.extend(p.parts)
        return " ".join(out)
    if ext==".pdf":
        try: return " ".join(p.extract_text() or "" for p in PdfReader(BytesIO(data)).pages)
        except Exception: log.exception("PDF extraction failed")
    return ""

def sha(b): return hashlib.sha256(b).hexdigest()
def body_sha(s):
    s=re.sub(r"\s+","",s).casefold()
    return sha(s.encode()) if len(s)>=300 else None

def connect():
    c=sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS files(
      id INTEGER PRIMARY KEY, chat INTEGER, message INTEGER, file_unique TEXT,
      filename TEXT, size INTEGER, file_hash TEXT, name_key TEXT, body_hash TEXT,
      status TEXT DEFAULT 'pending', created TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(chat,file_unique))""")
    c.commit(); return c

async def start(u:Update,ctx:ContextTypes.DEFAULT_TYPE):
    await u.effective_message.reply_text("📚 Novel Cleaner พร้อมตรวจไฟล์ EPUB/PDF/TXT ในกลุ่มนี้\nส่งไฟล์เข้ามาเพื่อเปรียบเทียบ\n/stats ดูสถิติ — โหมดตรวจสอบเท่านั้น ไม่ลบไฟล์")

async def stats(u:Update,ctx:ContextTypes.DEFAULT_TYPE):
    c=connect(); row=c.execute("SELECT COUNT(*),SUM(status='pending') FROM files WHERE chat=?",(u.effective_chat.id,)).fetchone(); c.close()
    await u.effective_message.reply_text(f"📊 บันทึก {row[0]} ไฟล์ | รอตรวจ {row[1] or 0} รายการ")

async def scan(u:Update,ctx:ContextTypes.DEFAULT_TYPE):
    m=u.effective_message; d=m.document
    if not d: return
    filename=d.file_name or "unknown"
    if PurePosixPath(filename).suffix.lower() not in EXT: return
    if d.file_size and d.file_size>MAX_MB*1024*1024:
        await m.reply_text(f"⚠️ ไฟล์ใหญ่เกิน {MAX_MB} MB ยังตรวจไม่ได้"); return
    msg=await m.reply_text("🔎 กำลังตรวจ "+html.escape(filename))
    try:
        f=await ctx.bot.get_file(d.file_id); raw=bytes(await f.download_as_bytearray())
        fh=sha(raw); nk=name_key(filename); th=body_sha(extract(filename,raw))
        c=connect()
        if c.execute("SELECT 1 FROM files WHERE chat=? AND file_unique=?",(m.chat_id,d.file_unique_id)).fetchone():
            c.close(); await msg.edit_text("ℹ️ ไฟล์นี้เคยบันทึกแล้ว"); return
        rows=c.execute("SELECT id,message,filename,size,file_hash,name_key,body_hash FROM files WHERE chat=? ORDER BY id DESC LIMIT 5000",(m.chat_id,)).fetchall()
        matches=[]
        for r in rows:
            why=[]
            if r[4]==fh: why.append("SHA-256 ตรงกัน")
            if nk and r[5]==nk: why.append("ชื่อเรื่องตรง/ใกล้เคียง")
            if th and r[6]==th: why.append("เนื้อหาที่ดึงได้ตรงกัน")
            if why: matches.append((r,why))
        cur=c.execute("INSERT INTO files(chat,message,file_unique,filename,size,file_hash,name_key,body_hash) VALUES(?,?,?,?,?,?,?,?)",(m.chat_id,m.message_id,d.file_unique_id,filename,len(raw),fh,nk,th))
        new_id=cur.lastrowid; c.commit(); c.close()
        if not matches:
            await msg.edit_text(f"✅ ยังไม่พบรายการซ้ำ\n{html.escape(filename)}")
            return
        lines=[f"⚠️ พบไฟล์ที่อาจซ้ำกับ {html.escape(filename)}"]
        for r,why in matches[:5]:
            lines.append(f"\n• #{r[0]} {html.escape(r[2])}\n  {', '.join(why)}\n  ข้อความเดิม: {r[1]}")
        lines.append("\nโปรดตรวจสอบเอง ไม่มีการลบไฟล์")
        kb=InlineKeyboardMarkup([[InlineKeyboardButton("รับทราบ",callback_data=f"seen:{new_id}")]])
        await msg.edit_text("\n".join(lines),reply_markup=kb)
    except Exception:
        log.exception("scan failed"); await msg.edit_text("❌ ตรวจไฟล์ไม่สำเร็จ")

async def seen(u:Update,ctx:ContextTypes.DEFAULT_TYPE):
    q=u.callback_query; await q.answer("รับทราบ")
    try:
        fid=int(q.data.split(":")[1]); c=connect()
        c.execute("UPDATE files SET status='seen' WHERE id=? AND chat=?",(fid,q.message.chat_id)); c.commit(); c.close()
        await q.edit_message_reply_markup(reply_markup=None)
    except Exception: log.exception("review update failed")

def main():
    if not TOKEN: raise RuntimeError("Set BOT_TOKEN environment variable")
    app=Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start",start)); app.add_handler(CommandHandler("stats",stats))
    app.add_handler(CallbackQueryHandler(seen,pattern=r"^seen:\d+$"))
    app.add_handler(MessageHandler(filters.Document.ALL,scan))
    connect().close(); app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__=="__main__": main()
