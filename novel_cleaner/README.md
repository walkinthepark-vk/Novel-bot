# Novel Cleaner module

Review-only Telegram group bot for duplicate novel-file detection.

## Features
- Watches new group document messages (EPUB, PDF, TXT).
- SHA-256 exact-file match, normalized filename candidate matching, and extracted-text fingerprint.
- SQLite history per group; reports candidates and never deletes messages/files.
- Offline historical importer for one Telegram Desktop chat export; writes into the same SQLite database and creates a CSV review report.

## Export old files from one group (Windows)
1. Open the target group in Telegram Desktop.
2. Open the group menu (⋮) and choose **Export chat history**.
3. Choose **Machine-readable JSON**.
4. Enable **Files/documents**. Photos and videos are not needed.
5. Export the full date range and wait until it finishes.
6. Keep the export folder intact: it must contain result.json and the media files/folders referenced by that JSON.

Telegram's official export schema documents the JSON structure and relative media paths: https://core.telegram.org/import-export

## Run the historical importer
From the repository root in PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r novel_cleaner/requirements.txt

# Preview only: does not insert records into the database
python novel_cleaner/import_history.py --export-dir "D:\TelegramExport\ChatExport" --db "novel_cleaner.sqlite3" --report "historical_review.csv" --dry-run

# Import after checking the preview
python novel_cleaner/import_history.py --export-dir "D:\TelegramExport\ChatExport" --db "novel_cleaner.sqlite3" --report "historical_review.csv"
```

If result.json contains multiple chats, the importer stops and asks for an explicit --chat-id. A single-chat export is detected automatically.

CSV statuses:
- POSSIBLE_DUPLICATE: matched by exact file hash, normalized filename, or extracted text fingerprint.
- INDEXED: no match found in the existing database.
- MISSING_MEDIA: JSON references a file absent from the export.

The import is idempotent: running it again skips historical files already indexed. --dry-run creates a report without inserting records.

## Important limitations
- Only media included in the export can be scanned. Enable Files/documents and avoid a restrictive file-size limit.
- Image-only/scanned PDFs may not yield searchable text.
- Filename/text fingerprints are candidate signals, not proof that two editions are identical.
- Partial-chapter matching and fuzzy text similarity are not implemented yet.
- To compare old files with files seen by the live bot, both must use the exact same DATABASE_PATH database file.
- No automatic deletion, message removal, file renaming, or file modification is performed.

## Telegram live-bot setup
1. Create a bot with @BotFather; set BOT_TOKEN.
2. Add it to the group.
3. Disable Group Privacy in @BotFather or make the bot an admin so it can receive document messages.
4. The bot only inspects messages it receives after setup; use the historical importer for old files.
5. The cloud Bot API download limit may restrict large files. Default live scan limit is 20 MB.

## Windows live-bot run
```powershell
$env:BOT_TOKEN="YOUR_TOKEN"
$env:DATABASE_PATH="novel_cleaner.sqlite3"
python novel_cleaner/bot.py
```
