import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Config:
    bot_token: str
    groq_api_key: str
    allowed_user_ids: frozenset[int]
    allowed_chat_ids: frozenset[int]
    language: str | None
    model: str
    prompt: str | None


# Example of the desired style: Whisper imitates its spelling and punctuation.
DEFAULT_PROMPT = "Привіт! Це голосове повідомлення українською мовою, з розділовими знаками."


def _require(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise SystemExit(f"Missing required environment variable: {name}")
    return value


def _ids(name: str) -> frozenset[int]:
    raw = os.getenv(name, "")
    return frozenset(int(x) for x in raw.replace(" ", "").split(",") if x)


def load_config() -> Config:
    return Config(
        bot_token=_require("BOT_TOKEN"),
        groq_api_key=_require("GROQ_API_KEY"),
        allowed_user_ids=_ids("ALLOWED_USER_IDS"),
        allowed_chat_ids=_ids("ALLOWED_CHAT_IDS"),
        language=os.getenv("TRANSCRIBE_LANGUAGE", "uk").strip() or None,
        model=os.getenv("GROQ_MODEL", "whisper-large-v3").strip(),
        prompt=os.getenv("TRANSCRIBE_PROMPT", DEFAULT_PROMPT).strip() or None,
    )
