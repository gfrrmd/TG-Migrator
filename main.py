"""Titik masuk bot. Jalankan: python main.py"""
from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler

from telegram import BotCommand, Update
from telegram.ext import (Application, ApplicationBuilder, CallbackQueryHandler,
                          CommandHandler, MessageHandler, filters)

from migrator import __version__, handlers
from migrator.config import BASE_DIR, ConfigError, load_settings
from migrator.database import Database
from migrator.engine import MigrationEngine

log = logging.getLogger("main")
ON_RAILWAY = bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID"))


def setup_logging(level: str) -> None:
    fmt = logging.Formatter("%(asctime)s | %(levelname)-7s | %(name)s | %(message)s")
    root = logging.getLogger()
    root.setLevel(getattr(logging, level, logging.INFO))
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    root.addHandler(sh)
    # Di Railway cukup stdout (tab Logs). File log hanya untuk jalan lokal/Termux.
    if not ON_RAILWAY:
        logs = BASE_DIR / "logs"
        logs.mkdir(exist_ok=True)
        fh = RotatingFileHandler(logs / "bot.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    # httpx mencetak URL (berisi token bot) pada level INFO -> bungkam
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


async def post_init(app: Application) -> None:
    engine = MigrationEngine(app, app.bot_data["db"], app.bot_data["settings"])
    app.bot_data["engine"] = engine
    try:
        await app.bot.set_my_commands([
            BotCommand("migrasi", "Mulai migrasi channel"),
            BotCommand("status", "Lihat progres migrasi"),
            BotCommand("pause", "Jeda migrasi"),
            BotCommand("resume", "Lanjutkan migrasi"),
            BotCommand("stop", "Hentikan migrasi"),
            BotCommand("cancel", "Batalkan pengaturan"),
            BotCommand("help", "Bantuan"),
        ])
    except Exception as e:  # noqa: BLE001
        log.warning("Gagal mengatur daftar perintah: %s", e)
    me = await app.bot.get_me()
    log.info("Bot @%s siap (v%s)", me.username, __version__)
    engine.resume_all()


async def post_shutdown(app: Application) -> None:
    engine = app.bot_data.get("engine")
    if engine:
        await engine.shutdown()
    log.info("Bot berhenti.")


def main() -> None:
    try:
        settings = load_settings()
    except ConfigError as e:
        print(f"❌ {e}")
        sys.exit(78)  # kode 78 = konfigurasi salah (run_forever.sh tidak akan restart)

    setup_logging(settings.log_level)
    if ON_RAILWAY and not os.getenv("RAILWAY_VOLUME_MOUNT_PATH") and not os.getenv("DB_PATH"):
        log.warning("Volume Railway belum terpasang! Progres migrasi HILANG setiap redeploy/restart. "
                    "Tambahkan Volume (mount path /data) di service ini.")
    log.info("Database: %s", settings.db_path)
    app = (
        ApplicationBuilder()
        .token(settings.bot_token)
        .concurrent_updates(True)
        .read_timeout(60).write_timeout(60).connect_timeout(20).pool_timeout(20)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.bot_data["settings"] = settings
    app.bot_data["db"] = Database(settings.db_path)

    private = filters.ChatType.PRIVATE
    for name, fn in (
        ("start", handlers.start_cmd), ("help", handlers.help_cmd),
        ("migrasi", handlers.migrate_cmd), ("migrate", handlers.migrate_cmd),
        ("status", handlers.status_cmd), ("pause", handlers.pause_cmd),
        ("resume", handlers.resume_cmd), ("stop", handlers.stop_cmd),
        ("cancel", handlers.cancel_cmd), ("stats", handlers.stats_cmd),
    ):
        app.add_handler(CommandHandler(name, fn, filters=private))
    app.add_handler(CallbackQueryHandler(handlers.on_menu_cb, pattern=r"^menu:"))
    app.add_handler(CallbackQueryHandler(handlers.on_wizard_cb, pattern=r"^w:"))
    app.add_handler(CallbackQueryHandler(handlers.on_job_cb, pattern=r"^job:"))
    app.add_handler(MessageHandler(private & ~filters.COMMAND, handlers.on_message))
    app.add_error_handler(handlers.on_error)

    log.info("Memulai bot…")
    app.run_polling(allowed_updates=[Update.MESSAGE, Update.CALLBACK_QUERY],
                    drop_pending_updates=True)


if __name__ == "__main__":
    main()
