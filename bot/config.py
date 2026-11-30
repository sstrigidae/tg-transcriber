import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    groq_api_key: str
    allowed_user_ids: frozenset[int]
    language: str | None
    model: str


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required environment variable: {name}")
    return value


def load_config() -> Config:
    raw_ids = os.getenv("ALLOWED_USER_IDS", "")
    allowed = frozenset(int(x) for x in raw_ids.replace(" ", "").split(",") if x)

    return Config(
        bot_token=_require("BOT_TOKEN"),
        groq_api_key=_require("GROQ_API_KEY"),
        allowed_user_ids=allowed,
        language=os.getenv("TRANSCRIBE_LANGUAGE", "uk").strip() or None,
        model=os.getenv("GROQ_MODEL", "whisper-large-v3-turbo").strip(),
    )
