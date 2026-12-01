"""Tampilan teks & tombol (HTML Telegram)."""
from __future__ import annotations

import html
from typing import Optional

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup

STATUS_LABEL = {
    "queued": "⏳ Antre",
    "running": "🚀 Berjalan",
    "paused": "⏸ Dijeda",
    "done": "✅ Selesai",
    "stopped": "⏹ Dihentikan",
}


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=False)


def n(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def bar(pct: float, width: int = 12) -> str:
    filled = int(round(max(0.0, min(100.0, pct)) / 100 * width))
    return "▓" * filled + "░" * (width - filled)


def fmt_duration(seconds: float) -> str:
    s = int(max(0, seconds))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h} jam {m} menit"
    if m:
        return f"{m} menit {sec} detik"
    return f"{sec} detik"


def render_job(job: dict, eta: Optional[float] = None, rate: Optional[float] = None) -> str:
    lines = [
        f"<b>📦 Migrasi #{job['id']}</b> · {STATUS_LABEL.get(job['status'], job['status'])}",
        "",
        f"📤 Asal: <b>{esc(job['src_title'])}</b>",
        f"📥 Tujuan: <b>{esc(job['dst_title'])}</b>",
    ]
    if job["mode"] == "copy":
        cap = "dihapus" if job["remove_caption"] else "dipertahankan"
        lines.append(f"⚙️ Mode: salin tanpa label · caption {cap}")
    else:
        lines.append("⚙️ Mode: forward (dengan label asal)")

    end = job["end_id"]
    processed = max(job["next_id"] - 1, 0)
    lines.append("")
    if end:
        total = max(end - job["start_id"] + 1, 1)
        done = min(max(job["next_id"] - job["start_id"], 0), total)
        pct = done / total * 100
        lines.append(f"{bar(pct)} <b>{pct:.1f}%</b>")
        lines.append(f"🔢 ID diproses: {n(processed)} dari {n(end)}")
    else:
        lines.append(f"🔢 ID terakhir diproses: {n(processed)} (batas akhir otomatis)")

    lines += [
        f"✅ Tersalin: <b>{n(job['copied'])}</b>",
        f"⏭ Dilewati (terhapus/pesan sistem): {n(job['skipped'])}",
    ]
    if job["failed"]:
        lines.append(f"❌ Gagal: {n(job['failed'])}")

    if job["status"] == "running":
        if rate:
            lines.append(f"⚡ Kecepatan: ±{n(rate)} pesan/menit")
        if eta is not None:
            lines.append(f"🕒 Perkiraan sisa: {fmt_duration(eta)}")

    if job.get("last_error"):
        icon = "⏳" if job["status"] == "running" else "⚠️"
        lines += ["", f"{icon} {esc(job['last_error'])}"]
    return "\n".join(lines)


def job_keyboard(job: dict) -> InlineKeyboardMarkup:
    jid = job["id"]
    if job["status"] in ("queued", "running"):
        rows = [[Btn("⏸ Jeda", callback_data=f"job:pause:{jid}"),
                 Btn("⏹ Stop", callback_data=f"job:stop:{jid}")]]
    elif job["status"] == "paused":
        rows = [[Btn("▶️ Lanjut", callback_data=f"job:resume:{jid}"),
                 Btn("⏹ Stop", callback_data=f"job:stop:{jid}")]]
    else:
        rows = []  # keyboard kosong = tombol dihapus
    return InlineKeyboardMarkup(rows)
