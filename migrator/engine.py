"""Mesin migrasi: menyalin pesan Channel A -> Channel B secara berurutan.

Cara kerja: Bot API tidak bisa "membaca riwayat" channel, jadi bot menelusuri
nomor ID pesan (1, 2, 3, ...) lalu memakai copyMessages / forwardMessages.
ID yang sudah dihapus atau berupa pesan sistem otomatis dilewati.
"""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Dict, Optional, Tuple

from telegram.constants import ParseMode
from telegram.error import BadRequest, Forbidden, NetworkError, RetryAfter, TelegramError, TimedOut

from .views import esc, job_keyboard, n, render_job

log = logging.getLogger(__name__)


class FatalJobError(Exception):
    """Error yang membuat migrasi harus dijeda sampai pengguna memperbaikinya."""


FATAL_MARKERS = (
    "chat not found", "not enough rights", "have no rights", "need administrator rights",
    "bot was kicked", "bot is not a member", "not a member of the channel",
    "chat_write_forbidden", "chat_admin_required", "peer_id_invalid", "channel_private",
    "chat_send_plain_forbidden", "chat_send_media_forbidden",
)
EMPTY_MARKERS = (
    "message to copy not found", "messages to copy not found", "message to forward not found",
    "messages to forward not found", "message_id_invalid", "messages not found",
    "message not found", "no messages",
)


def classify(text: str) -> str:
    t = text.lower()
    if any(m in t for m in FATAL_MARKERS):
        return "fatal"
    if any(m in t for m in EMPTY_MARKERS):
        return "empty"
    return "other"


def _seconds(value) -> float:
    return value.total_seconds() if hasattr(value, "total_seconds") else float(value)


class MigrationEngine:
    def __init__(self, app, db, settings):
        self.app = app
        self.bot = app.bot
        self.db = db
        self.s = settings
        self.sem = asyncio.Semaphore(settings.max_concurrent_jobs)
        self.tasks: Dict[int, asyncio.Task] = {}
        self._delay: Dict[int, float] = {}
        self._run_info: Dict[int, Tuple[float, int, int]] = {}
        self._last_report: Dict[int, float] = {}

    # ------------------------------------------------------------ kontrol
    def start_job(self, job_id: int) -> None:
        task = self.tasks.get(job_id)
        if task and not task.done():
            return  # task lama masih hidup & akan lanjut sendiri
        self.tasks[job_id] = asyncio.get_running_loop().create_task(self._run(job_id))

    def resume_all(self) -> None:
        for job in self.db.jobs_with_status("queued", "running"):
            log.info("Melanjutkan migrasi #%s dari ID %s", job["id"], job["next_id"])
            self.start_job(job["id"])

    async def shutdown(self) -> None:
        tasks = [t for t in self.tasks.values() if not t.done()]
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _is_active(self, job_id: int) -> bool:
        job = self.db.get_job(job_id)
        return bool(job and job["status"] in ("queued", "running"))

    def _should_stop(self, job_id: int) -> bool:
        """Cek status; bila harus berhenti, lepaskan task (tanpa await di antaranya)."""
        if not self._is_active(job_id):
            self.tasks.pop(job_id, None)
            return True
        return False

    async def _sleep(self, job_id: int, seconds: float) -> bool:
        """Tidur yang bisa terputus jika job dijeda/dihentikan. False = terputus."""
        end = time.monotonic() + seconds
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                return True
            await asyncio.sleep(min(1.0, remaining))
            if not self._is_active(job_id):
                return False

    # ------------------------------------------------------------ task utama
    async def _run(self, job_id: int) -> None:
        me = asyncio.current_task()
        try:
            async with self.sem:
                if self._should_stop(job_id):
                    return
                self.db.update(job_id, status="running", last_error=None)
                await self._loop(job_id)
        except asyncio.CancelledError:
            raise
        except FatalJobError as e:
            await self._pause_with_error(job_id, str(e))
        except Exception as e:  # noqa: BLE001
            log.exception("Migrasi #%s error tak terduga", job_id)
            await self._pause_with_error(job_id, f"Error tak terduga: {e}")
        finally:
            if self.tasks.get(job_id) is me:
                self.tasks.pop(job_id, None)
            self._run_info.pop(job_id, None)
            self._delay.pop(job_id, None)
            self._last_report.pop(job_id, None)

    async def _loop(self, job_id: int) -> None:
        s = self.s
        job = self.db.get_job(job_id)
        self._run_info[job_id] = (time.monotonic(), job["next_id"], job["copied"])
        self._delay[job_id] = s.delay
        empty_streak = 0
        fail_streak = 0
        await self.refresh_status(job_id)
        self._last_report[job_id] = time.monotonic()

        while True:
            if self._should_stop(job_id):
                return
            job = self.db.get_job(job_id)
            if job["status"] == "queued":
                self.db.update(job_id, status="running")
            cur, end = job["next_id"], job["end_id"]
            if end is not None and cur > end:
                break

            last = cur + s.batch_size - 1
            if end is not None:
                last = min(last, end)
            ids = list(range(cur, last + 1))

            result = await self._send_batch(job, ids)
            if result is None:  # terputus (jeda/stop)
                continue
            copied, skipped, failed = result

            if copied > 0:
                empty_streak = fail_streak = 0
            else:
                empty_streak += len(ids)
                fail_streak += failed
            if fail_streak >= 30:
                self.db.update(job_id, next_id=last + 1)
                raise FatalJobError(
                    "Banyak pesan gagal disalin berturut-turut. Penyebab umum: Channel asal "
                    "memakai 'Restrict Saving Content' (konten terlindungi), atau bot kehilangan "
                    "izin. Perbaiki lalu tekan Lanjut / ketik /resume."
                )

            fields = dict(
                next_id=last + 1,
                copied=job["copied"] + copied,
                skipped=job["skipped"] + skipped,
                failed=job["failed"] + failed,
            )
            if job["last_error"]:
                fields["last_error"] = None
            self.db.update(job_id, **fields)

            if end is None and empty_streak >= s.auto_stop_empty:
                break

            now = time.monotonic()
            if now - self._last_report.get(job_id, 0) >= s.progress_interval:
                self._last_report[job_id] = now
                await self.refresh_status(job_id)

            await self._sleep(job_id, self._delay.get(job_id, s.delay))

        await self._finish(job_id)

    # ------------------------------------------------------------ kirim
    async def _call_batch(self, job: dict, ids: list):
        if job["mode"] == "forward":
            return await self.bot.forward_messages(
                chat_id=job["dst_id"], from_chat_id=job["src_id"],
                message_ids=ids, disable_notification=True,
            )
        return await self.bot.copy_messages(
            chat_id=job["dst_id"], from_chat_id=job["src_id"], message_ids=ids,
            disable_notification=True, remove_caption=bool(job["remove_caption"]),
        )

    async def _send_batch(self, job: dict, ids: list) -> Optional[Tuple[int, int, int]]:
        """Return (copied, skipped, failed) atau None bila terputus."""
        job_id = job["id"]
        net_attempts = 0
        while True:
            try:
                res = await self._call_batch(job, ids)
                return len(res), len(ids) - len(res), 0
            except RetryAfter as e:
                wait = int(_seconds(e.retry_after)) + 1
                self._delay[job_id] = min(self._delay.get(job_id, self.s.delay) + 0.5, 10.0)
                log.warning("Migrasi #%s kena flood limit, tunggu %ss", job_id, wait)
                self.db.update(job_id, last_error=f"Kena batas kecepatan Telegram, menunggu {wait} detik…")
                if not await self._sleep(job_id, wait):
                    return None
            except Forbidden as e:
                raise FatalJobError(self._explain(e))
            except BadRequest as e:  # BadRequest turunan NetworkError -> harus lebih dulu
                kind = classify(str(e))
                if kind == "empty":
                    return 0, len(ids), 0
                if kind == "fatal":
                    raise FatalJobError(self._explain(e))
                log.info("Batch %s-%s gagal (%s), coba satu per satu", ids[0], ids[-1], e)
                return await self._send_individually(job, ids)
            except (TimedOut, NetworkError) as e:
                net_attempts += 1
                if net_attempts > 6:
                    raise FatalJobError(f"Koneksi internet bermasalah: {e}")
                log.warning("Gangguan jaringan (%s), percobaan %s", e, net_attempts)
                if not await self._sleep(job_id, 3 * net_attempts):
                    return None

    async def _send_individually(self, job: dict, ids: list) -> Tuple[int, int, int]:
        copied = skipped = failed = 0
        for mid in ids:
            outcome = await self._send_single(job, mid)
            if outcome == "copied":
                copied += 1
            elif outcome == "empty":
                skipped += 1
            else:
                failed += 1
        return copied, skipped, failed

    async def _send_single(self, job: dict, mid: int) -> str:
        attempts = 0
        while True:
            try:
                if job["mode"] == "forward":
                    await self.bot.forward_message(
                        chat_id=job["dst_id"], from_chat_id=job["src_id"],
                        message_id=mid, disable_notification=True)
                else:
                    kwargs = {"caption": ""} if job["remove_caption"] else {}
                    await self.bot.copy_message(
                        chat_id=job["dst_id"], from_chat_id=job["src_id"],
                        message_id=mid, disable_notification=True, **kwargs)
                return "copied"
            except RetryAfter as e:
                await asyncio.sleep(_seconds(e.retry_after) + 1)
            except Forbidden as e:
                raise FatalJobError(self._explain(e))
            except BadRequest as e:
                kind = classify(str(e))
                if kind == "empty":
                    return "empty"
                if kind == "fatal":
                    raise FatalJobError(self._explain(e))
                log.info("Pesan ID %s gagal disalin: %s", mid, e)
                return "failed"
            except (TimedOut, NetworkError):
                attempts += 1
                if attempts > 4:
                    return "failed"
                await asyncio.sleep(3 * attempts)

    @staticmethod
    def _explain(e: Exception) -> str:
        raw = str(e)
        t = raw.lower()
        if "chat not found" in t or "kicked" in t or "not a member" in t:
            hint = "Bot tidak ada / dikeluarkan dari salah satu channel. Tambahkan lagi sebagai admin."
        elif "rights" in t or "forbidden" in t or "admin" in t:
            hint = "Izin bot kurang. Pastikan bot admin di kedua channel dan di Channel B izin 'Post Messages' aktif."
        else:
            hint = "Periksa pengaturan kedua channel lalu coba lanjutkan."
        return f"{hint} (detail: {raw})"

    # ------------------------------------------------------------ status & notifikasi
    def _estimate(self, job_id: int, job: dict):
        info = self._run_info.get(job_id)
        if not info:
            return None, None
        t0, id0, copied0 = info
        elapsed = time.monotonic() - t0
        if elapsed < 15:
            return None, None
        rate = (job["copied"] - copied0) / elapsed * 60
        eta = None
        if job["end_id"]:
            speed = (job["next_id"] - id0) / elapsed
            if speed > 0:
                eta = max(job["end_id"] - job["next_id"] + 1, 0) / speed
        return rate, eta

    async def refresh_status(self, job_id: int) -> None:
        job = self.db.get_job(job_id)
        if not job:
            return
        rate = eta = None
        if job["status"] == "running":
            rate, eta = self._estimate(job_id, job)
        text = render_job(job, eta, rate)
        markup = job_keyboard(job)
        mid = job["status_msg_id"]
        try:
            if mid:
                await self.bot.edit_message_text(
                    chat_id=job["chat_id"], message_id=mid, text=text,
                    parse_mode=ParseMode.HTML, reply_markup=markup)
                return
        except BadRequest as e:
            if "not modified" in str(e).lower():
                return
            log.info("Edit status gagal (%s), kirim pesan baru", e)
        except RetryAfter:
            return
        except TelegramError as e:
            log.warning("Gagal update status: %s", e)
            return
        try:
            m = await self.bot.send_message(
                chat_id=job["chat_id"], text=text, parse_mode=ParseMode.HTML, reply_markup=markup)
            self.db.update(job_id, status_msg_id=m.message_id)
        except TelegramError as e:
            log.warning("Gagal kirim status: %s", e)

    async def _notify(self, chat_id: int, text: str) -> None:
        try:
            await self.bot.send_message(chat_id=chat_id, text=text, parse_mode=ParseMode.HTML)
        except TelegramError as e:
            log.warning("Gagal kirim notifikasi: %s", e)

    async def _finish(self, job_id: int) -> None:
        self.db.update(job_id, status="done", last_error=None)
        await self.refresh_status(job_id)
        job = self.db.get_job(job_id)
        text = (
            f"🎉 <b>Migrasi #{job_id} selesai!</b>\n\n"
            f"✅ Tersalin: <b>{n(job['copied'])}</b>\n"
            f"⏭ Dilewati: {n(job['skipped'])}\n"
            f"❌ Gagal: {n(job['failed'])}"
        )
        if job["copied"] == 0:
            text += (
                "\n\n⚠️ Tidak ada pesan yang tersalin. Cek: bot admin di kedua channel, "
                "rentang ID benar, dan Channel asal tidak memakai <i>Restrict Saving Content</i>."
            )
        await self._notify(job["chat_id"], text)

    async def _pause_with_error(self, job_id: int, message: str) -> None:
        self.db.update(job_id, status="paused", last_error=message[:500])
        await self.refresh_status(job_id)
        job = self.db.get_job(job_id)
        if job:
            await self._notify(
                job["chat_id"],
                f"⚠️ <b>Migrasi #{job_id} dijeda</b>\n{esc(message)}\n\n"
                "Perbaiki masalahnya, lalu tekan <b>▶️ Lanjut</b> atau ketik /resume. "
                "Progres tersimpan, tidak mulai dari awal.",
            )
