"""Offline importer for one Telegram Desktop chat export."""
import argparse, csv, hashlib, json, logging, re, sqlite3, zipfile
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path, PurePosixPath
from pypdf import PdfReader

EXTENSIONS={".epub",".pdf",".txt"}
LOG=logging.getLogger("novel-cleaner-import")

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__(); self.parts=[]
    def handle_data(self,data):
        if data.strip(): self.parts.append(data.strip())

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def normalize_name(filename):
    stem=PurePosixPath(filename).stem.lower()
    stem=re.sub(r"\([^)]*\)|\[[^]]*\]"," ",stem)
    stem=re.sub(r"\b(copy|final|new|แก้ไข|สำเนา|ฉบับใหม่|\d+)\b"," ",stem)
    return re.sub(r"[^\wก-๙]+","",stem)

def extract_text(filename,data):
    ext=PurePosixPath(filename).suffix.lower()
    if ext==".txt":
        for enc in ("utf-8-sig","utf-16","gb18030","cp874","latin-1"):
            try: return data.decode(enc)
            except UnicodeDecodeError: pass
    elif ext==".epub":
        try:
            parts=[]
            with zipfile.ZipFile(BytesIO(data)) as archive:
                for member in archive.namelist():
                    if member.lower().endswith((".xhtml",".html",".htm")):
                        parser=TextExtractor()
                        parser.feed(archive.read(member).decode("utf-8",errors="ignore"))
                        parts.extend(parser.parts)
            return " ".join(parts)
        except (zipfile.BadZipFile,OSError):
            LOG.warning("Could not read EPUB: %s",filename)
    elif ext==".pdf":
        try: return " ".join(page.extract_text() or "" for page in PdfReader(BytesIO(data)).pages)
        except Exception: LOG.warning("Could not extract PDF text: %s",filename)
    return ""

def text_fingerprint(text):
    normalized=re.sub(r"\s+","",text).casefold()
    return sha256(normalized.encode("utf-8")) if len(normalized)>=300 else None

def ensure_schema(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS files(
      id INTEGER PRIMARY KEY, chat INTEGER, message INTEGER, file_unique TEXT,
      filename TEXT, size INTEGER, file_hash TEXT, name_key TEXT, body_hash TEXT,
      status TEXT DEFAULT 'pending', created TEXT DEFAULT CURRENT_TIMESTAMP,
      UNIQUE(chat,file_unique))""")
    conn.commit()

def load_chat(root,chat_id=None):
    path=root/"result.json"
    if not path.is_file(): raise FileNotFoundError(f"ไม่พบ result.json ใน {root}")
    with path.open("r",encoding="utf-8-sig") as f: payload=json.load(f)
    if isinstance(payload,dict) and isinstance(payload.get("messages"),list):
        chats=[payload]
    else:
        container=payload.get("chats",{}) if isinstance(payload,dict) else {}
        chats=container.get("list",[]) if isinstance(container,dict) else []
    if not chats: raise ValueError("ไม่พบ messages ใน JSON; กรุณา Export เป็น Machine-readable JSON")
    if chat_id is not None:
        found=[c for c in chats if str(c.get("id"))==str(chat_id)]
        if not found: raise ValueError(f"ไม่พบ chat id {chat_id}")
        return found[0]
    if len(chats)!=1:
        names=", ".join(f"{c.get('name','?')} (id={c.get('id')})" for c in chats)
        raise ValueError("Export มีหลายแชต กรุณาระบุ --chat-id: "+names)
    return chats[0]

def safe_media_path(root,relative):
    rel=Path(relative)
    if rel.is_absolute(): return None
    base=root.resolve(); candidate=(root/rel).resolve()
    try: candidate.relative_to(base)
    except ValueError: return None
    return candidate if candidate.is_file() else None

def import_export(export_dir,database,report,chat_id=None,dry_run=False):
    root=Path(export_dir).resolve(); chat=load_chat(root,chat_id)
    chat_key=int(chat.get("id") or 0); messages=chat.get("messages",[])
    if not isinstance(messages,list): raise ValueError("messages ต้องเป็นรายการ")
    counts={"messages":len(messages),"supported":0,"missing":0,"inserted":0,"already_indexed":0,"duplicates":0}
    report_rows=[]
    conn=sqlite3.connect(database); ensure_schema(conn)
    try:
        for msg in messages:
            if not isinstance(msg,dict) or msg.get("type")!="message": continue
            relative=msg.get("file")
            if not isinstance(relative,str) or PurePosixPath(relative).suffix.lower() not in EXTENSIONS: continue
            counts["supported"]+=1
            path=safe_media_path(root,relative)
            if path is None:
                counts["missing"]+=1
                report_rows.append({"status":"MISSING_MEDIA","filename":PurePosixPath(relative).name,
                    "message_id":msg.get("id",""),"date":msg.get("date",""),"duplicate_of":"",
                    "match_reason":"ไม่พบไฟล์หรือ path ไม่ปลอดภัย","relative_path":relative})
                continue
            data=path.read_bytes(); filename=path.name; file_hash=sha256(data)
            name_key=normalize_name(filename); body_hash=text_fingerprint(extract_text(filename,data))
            message_id=int(msg.get("id") or 0); unique=f"history:{message_id}:{relative}"
            if conn.execute("SELECT 1 FROM files WHERE chat=? AND file_unique=?",(chat_key,unique)).fetchone():
                counts["already_indexed"]+=1; continue
            existing=conn.execute("""SELECT id,message,filename,file_hash,name_key,body_hash
                FROM files WHERE chat=? ORDER BY id DESC LIMIT 10000""",(chat_key,)).fetchall()
            matches=[]
            for row in existing:
                reasons=[]
                if row[3]==file_hash: reasons.append("SHA-256 ตรงกัน")
                if name_key and row[4]==name_key: reasons.append("ชื่อไฟล์ตรงกันหลังปรับรูปแบบ")
                if body_hash and row[5]==body_hash: reasons.append("เนื้อหาที่ดึงได้ตรงกัน")
                if reasons: matches.append((row,reasons))
            if not dry_run:
                conn.execute("""INSERT OR IGNORE INTO files
                    (chat,message,file_unique,filename,size,file_hash,name_key,body_hash,status)
                    VALUES(?,?,?,?,?,?,?,?,'pending')""",
                    (chat_key,message_id,unique,filename,len(data),file_hash,name_key,body_hash))
                if not dry_run:
                    conn.commit()
            counts["inserted"]+=1
            if matches: counts["duplicates"]+=1
            report_rows.append({"status":"POSSIBLE_DUPLICATE" if matches else "INDEXED",
                "filename":filename,"message_id":message_id,"date":msg.get("date",""),
                "duplicate_of":" | ".join(f"#{r[0]} {r[2]}" for r,_ in matches[:10]),
                "match_reason":" | ".join(sorted({reason for _,rs in matches for reason in rs})),
                "relative_path":relative})
    finally:
        if dry_run:
            conn.rollback()
        conn.close()
    report=Path(report); report.parent.mkdir(parents=True,exist_ok=True)
    with report.open("w",encoding="utf-8-sig",newline="") as f:
        fields=["status","filename","message_id","date","duplicate_of","match_reason","relative_path"]
        writer=csv.DictWriter(f,fieldnames=fields); writer.writeheader(); writer.writerows(report_rows)
    return counts

def main():
    parser=argparse.ArgumentParser(description="Import old novel files from one Telegram Desktop chat export.")
    parser.add_argument("--export-dir",required=True,type=Path)
    parser.add_argument("--db",type=Path,default=Path("novel_cleaner.sqlite3"))
    parser.add_argument("--report",type=Path,default=Path("historical_review.csv"))
    parser.add_argument("--chat-id",type=int,default=None)
    parser.add_argument("--dry-run",action="store_true")
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    result=import_export(args.export_dir,args.db,args.report,args.chat_id,args.dry_run)
    print(json.dumps(result,ensure_ascii=False,indent=2)); print(f"รายงาน: {args.report}")

if __name__=="__main__": main()
