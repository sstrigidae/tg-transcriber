import asyncio
import html
import logging
import os
import sys
from io import BytesIO

if not __package__:  # run as a file (e.g. VS Code "Run"), not via `python -m bot.main`
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from aiogram import Bot, Dispatcher, F, Router
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
from aiogram.types import Message
from aiogram.utils.chat_action import ChatActionSender
from groq import AsyncGroq

from bot.config import load_config

log = logging.getLogger("tg-transcriber")

TELEGRAM_MAX_DOWNLOAD = 20 * 1024 * 1024  # Bot API download limit
TELEGRAM_MAX_MESSAGE = 4096
GROQ_EXTENSIONS = {".flac", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".ogg", ".wav", ".webm"}

HELP_TEXT = (
    "👋 Привіт! Я перетворюю голосові повідомлення на текст.\n\n"
    "Просто перешли мені голосове, аудіофайл або відеокружечок — "
    "і я надішлю розшифровку."
)

config = load_config()
groq = AsyncGroq(api_key=config.groq_api_key)
router = Router()


def _pick_filename(name: str | None, mime: str | None, default: str) -> str:
    """Groq detects the format from the file extension, so make sure it's one it accepts."""
    if name:
        ext = os.path.splitext(name)[1].lower()
        if ext in GROQ_EXTENSIONS:
            return name
        if ext in {".oga", ".opus"}:
            return os.path.splitext(name)[0] + ".ogg"
    mime = (mime or "").lower()
    if "ogg" in mime or "opus" in mime:
        return "audio.ogg"
    if "mpeg" in mime or "mp3" in mime:
        return "audio.mp3"
    if "mp4" in mime or "m4a" in mime or "aac" in mime:
        return "audio.m4a"
    if "wav" in mime:
        return "audio.wav"
    if "webm" in mime:
        return "audio.webm"
    if "flac" in mime:
        return "audio.flac"
    return default


def _split(text: str, limit: int = TELEGRAM_MAX_MESSAGE) -> list[str]:
    chunks = []
    while len(text) > limit:
        cut = text.rfind(" ", 0, limit)
        if cut <= 0:
            cut = limit
        chunks.append(text[:cut])
        text = text[cut:].lstrip()
    if text:
        chunks.append(text)
    return chunks


def _is_allowed(message: Message) -> bool:
    """No lists set → everyone. Otherwise the sender's ID or the chat's ID must be listed."""
    if not config.allowed_user_ids and not config.allowed_chat_ids:
        return True
    if message.chat.id in config.allowed_chat_ids:
        return True
    return message.from_user is not None and message.from_user.id in config.allowed_user_ids


@router.message(CommandStart())
@router.message(Command("help"))
async def cmd_start(message: Message) -> None:
    await message.answer(HELP_TEXT)


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    uid = message.from_user.id if message.from_user else "?"
    await message.answer(f"Chat ID: <code>{message.chat.id}</code>\nYour ID: <code>{uid}</code>", parse_mode=ParseMode.HTML)


# Groups: auto-transcribe voice notes and round videos only (not music/files).
@router.message(F.chat.type.in_({"group", "supergroup"}), F.voice | F.video_note)
async def handle_group_voice(message: Message, bot: Bot) -> None:
    if not _is_allowed(message):
        log.info("Ignoring voice in non-allowed group %s (%s)", message.chat.id, message.chat.title)
        return
    await _transcribe_and_reply(message, bot, quiet=True)


@router.message(
    F.chat.type == "private",
    F.voice | F.audio | F.video_note | (F.document & F.document.mime_type.startswith("audio/")),
)
async def handle_audio(message: Message, bot: Bot) -> None:
    if not _is_allowed(message):
        uid = message.from_user.id if message.from_user else "?"
        await message.reply(f"⛔ Немає доступу. Ваш ID: {uid}")
        return
    await _transcribe_and_reply(message, bot, quiet=False)


async def _transcribe_and_reply(message: Message, bot: Bot, quiet: bool) -> None:
    """quiet=True (groups): don't post "no speech recognised" noise."""

    if message.voice:
        media, filename = message.voice, "voice.ogg"
    elif message.video_note:
        media, filename = message.video_note, "video.mp4"
    elif message.audio:
        media = message.audio
        filename = _pick_filename(media.file_name, media.mime_type, "audio.mp3")
    else:
        media = message.document
        filename = _pick_filename(media.file_name, media.mime_type, "audio.ogg")

    if media.file_size and media.file_size > TELEGRAM_MAX_DOWNLOAD:
        await message.reply("⚠️ Файл завеликий: Telegram дозволяє ботам завантажувати лише до 20 МБ.")
        return

    try:
        async with ChatActionSender.typing(bot=bot, chat_id=message.chat.id):
            buf = BytesIO()
            await bot.download(media, destination=buf)

            kwargs = {}
            if config.language:
                kwargs["language"] = config.language
            if config.prompt:
                kwargs["prompt"] = config.prompt
            result = await groq.audio.transcriptions.create(
                file=(filename, buf.getvalue()),
                model=config.model,
                temperature=0.0,
                **kwargs,
            )
        text = (result.text or "").strip()
    except Exception:
        log.exception("Transcription failed")
        await message.reply("❌ Не вдалося розпізнати аудіо. Спробуйте ще раз пізніше.")
        return

    if not text:
        if not quiet:
            await message.reply("🤷 Мовлення не розпізнано.")
        return

    for chunk in _split(text):
        await message.reply(f"<pre>{html.escape(chunk)}</pre>", parse_mode=ParseMode.HTML)


@router.message(F.chat.type == "private")
async def fallback(message: Message) -> None:
    await message.answer("🎙 Надішліть або перешліть мені голосове чи аудіоповідомлення.")


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    bot = Bot(token=config.bot_token)
    dp = Dispatcher()
    dp.include_router(router)
    log.info("Bot started (model=%s, language=%s)", config.model, config.language or "auto")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
