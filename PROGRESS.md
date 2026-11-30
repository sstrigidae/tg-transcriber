# Progress log

Work log for the Telegram voice transcriber bot (Groq Whisper + Oracle Cloud Always Free).

## Checklist
- [x] `PROGRESS.md` work log
- [x] Bot code: `bot/config.py`, `bot/main.py`
- [x] `requirements.txt`, `.env.example`, `.gitignore`
- [x] `Dockerfile`, `docker-compose.yml`
- [x] `README.md` with setup + deployment guide
- [x] Static checks (install deps, import/compile)
- [x] Local test with real tokens (user confirmed working bot)
- [x] Commit on branch `feat/local-bot` (719c8c5)
- [ ] Deploy to Oracle VM (user)

## Log
### 2026-11-30
- Plan approved: aiogram 3 + Groq `whisper-large-v3-turbo`, long polling, Docker on Oracle Always Free VM.
- Decision: default `TRANSCRIBE_LANGUAGE=uk` (messages mostly Ukrainian; avoids misdetection as Russian). Bot UI text in Ukrainian.
- Created bot code: handles voice, audio, video_note, and audio/* documents; downloads in memory; sends to Groq; splits replies >4096 chars; optional `ALLOWED_USER_IDS` whitelist (blocked users see their ID).
- Filename normalisation: Groq infers format from extension, so `.oga`/`.opus` → `.ogg`, missing names derived from MIME type.
- Added Dockerfile + docker-compose (`restart: unless-stopped`, log rotation) and README deployment guide for Oracle Always Free.
- Static check: created `.venv` (Python 3.11.9), installed deps, imported `bot.main` with dummy env — OK. Filename mapping and text splitting verified.
- Next: user creates BotFather token + Groq key, fills `.env`, runs `python -m bot.main` and forwards a Ukrainian voice message.
- Re-verified `.venv` deps: aiogram 3.34.0, groq 1.7.0, python-dotenv 1.2.4. Docker is not installed locally (not needed; only on the VM).
- `.env` filled by user. Validated: Telegram token OK (@ya_na_pari_bot), Groq key OK, `whisper-large-v3-turbo` available.
- Started bot locally with long polling — running. Waiting for user's test voice message.
- Fix: running `bot/main.py` directly as a file (VS Code Run) failed with `ModuleNotFoundError: No module named 'bot'`. Added a `sys.path` fallback when `__package__` is empty; both `python bot/main.py` and `python -m bot.main` now work. Stopped Claude's background instance so the user can run their own (only one poller allowed).
- Transcript replies now render as a code block: user's ```` ``` ```` wrapper showed literally because no parse_mode was set. Switched to `parse_mode=HTML` with `<pre>` + `html.escape()`. HTML was chosen over MarkdownV2, which breaks on unescaped `_ * . ` in transcripts.
- README.md was UTF-16 (from the initial commit), so git treated it as binary. Converted it to UTF-8.
- Committed the working local bot on branch `feat/local-bot` (719c8c5). Excluded `.env` and `.venv` via .gitignore. Not pushed yet.
