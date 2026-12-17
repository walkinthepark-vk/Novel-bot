# Novel Cleaner module

Review-only Telegram group bot for duplicate novel-file detection.

## Features
- Watches new group document messages (EPUB, PDF, TXT).
- SHA-256 exact-file match.
- Normalized filename candidate matching (suffixes such as (1), copy, แก้ไข).
- Extracted-text fingerprint for EPUB, text PDF and TXT.
- SQLite history per group; reports candidates and never deletes messages/files.

## Telegram setup
1. Create a bot with @BotFather; set BOT_TOKEN.
2. Add it to the group.
3. Disable Group Privacy in @BotFather or make the bot an admin, so it can receive document messages.
4. Bot can only inspect messages it receives after setup. Forward old files into the group to scan them.
5. Cloud Bot API download limit may restrict large files. Default scan limit is 20 MB.

## Windows
```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r novel_cleaner/requirements.txt
$env:BOT_TOKEN="YOUR_TOKEN"
python novel_cleaner/bot.py
```

Set DATABASE_PATH and MAX_DOWNLOAD_MB as needed. Scanned/image-only PDFs may not provide extractable text. Filename matches are only candidates, not proof.
