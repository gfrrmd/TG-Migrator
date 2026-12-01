"""Membaca konfigurasi dari file .env / environment."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class ConfigError(Exception):
    """Konfigurasi tidak valid."""


def _load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.split(" #", 1)[0].strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)


def _int_set(value: str) -> frozenset:
    result = set()
    for part in value.replace(";", ",").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            result.add(int(part))
    return frozenset(result)


def _num(name: str, default, cast, lo, hi):
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = cast(raw)
    except ValueError:
        raise ConfigError(f"Nilai {name} harus berupa angka (sekarang: {raw!r}).")
    return max(lo, min(hi, value))


@dataclass(frozen=True)
class Settings:
    bot_token: str
    owner_ids: frozenset
    allowed_users: frozenset
    batch_size: int
    delay: float
    max_concurrent_jobs: int
    auto_stop_empty: int
    progress_interval: int
    db_path: Path
    log_level: str


def load_settings() -> Settings:
    _load_env_file(BASE_DIR / ".env")
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or ":" not in token or "ISI_TOKEN" in token:
        raise ConfigError(
            "BOT_TOKEN belum diisi. Isi di tab Variables (Railway) atau file .env (lokal) dengan token dari @BotFather."
        )
    # Prioritas: DB_PATH eksplisit > Railway Volume > data/migrator.db (lokal)
    raw_db = os.getenv("DB_PATH", "").strip()
    volume = os.getenv("RAILWAY_VOLUME_MOUNT_PATH", "").strip()
    if raw_db:
        db_path = Path(raw_db)
    elif volume:
        db_path = Path(volume) / "migrator.db"
    else:
        db_path = Path("data/migrator.db")
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path
    return Settings(
        bot_token=token,
        owner_ids=_int_set(os.getenv("OWNER_IDS", "")),
        allowed_users=_int_set(os.getenv("ALLOWED_USERS", "")),
        batch_size=_num("BATCH_SIZE", 10, int, 1, 100),
        delay=_num("DELAY", 2.0, float, 0.0, 60.0),
        max_concurrent_jobs=_num("MAX_CONCURRENT_JOBS", 3, int, 1, 20),
        auto_stop_empty=_num("AUTO_STOP_EMPTY", 300, int, 20, 5000),
        progress_interval=_num("PROGRESS_INTERVAL", 20, int, 5, 300),
        db_path=db_path,
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO",
    )
