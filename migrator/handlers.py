"""Handler perintah, tombol, dan wizard pengaturan migrasi."""
from __future__ import annotations

import functools
import logging

from telegram import InlineKeyboardButton as Btn, InlineKeyboardMarkup, Update
from telegram.constants import ChatMemberStatus, ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

from . import __version__
from .database import ACTIVE_STATUSES
from .utils import UserError, resolve_channel
from .views import STATUS_LABEL, esc, job_keyboard, n, render_job

log = logging.getLogger(__name__)
HTML = ParseMode.HTML

WELCOME = (
    "👋 <b>Telegram Channel Migrator</b> v{ver}\n\n"
    "Pindahkan semua postingan <b>Channel A</b> ke <b>Channel B</b>, berurutan dari yang "
    "paling awal sampai terbaru — tanpa tulisan “Forwarded from”.\n\n"
    "<b>Sebelum mulai:</b>\n"
    "1️⃣ Jadikan bot ini <b>admin</b> di Channel A dan Channel B "
    "(di Channel B aktifkan izin <i>Post Messages</i>).\n"
    "2️⃣ Kamu juga harus admin di kedua channel.\n"
    "3️⃣ Channel A tidak boleh memakai <i>Restrict Saving Content</i>.\n\n"
    "Siap? Tekan tombol di bawah atau ketik /migrasi."
)

HELP = (
    "📖 <b>Bantuan</b>\n\n"
    "/migrasi — mulai migrasi baru\n"
    "/status — lihat progres\n"
    "/pause — jeda migrasi\n"
    "/resume — lanjutkan migrasi yang dijeda\n"
    "/stop — hentikan permanen\n"
    "/cancel — batalkan pengaturan yang sedang dibuat\n\n"
    "<b>Tips</b>\n"
    "• Forward postingan <b>terbaru</b> dari Channel A agar batas akhir terdeteksi otomatis.\n"
    "• Progres tersimpan: jika bot mati / HP restart, migrasi lanjut dari titik terakhir.\n"
    "• Album (grup foto/video) dijaga tetap utuh.\n"
    "• Pesan yang sudah dihapus atau pesan sistem otomatis dilewati."
)

PROMPT_SRC = (
    "📤 <b>Langkah 1/2 — Channel ASAL (Channel A)</b>\n\n"
    "Kirim salah satu:\n"
    "• <b>Forward postingan TERBARU</b> dari Channel A ← paling mudah\n"
    "• Link postingan, mis. <code>https://t.me/c/123456789/10234</code>\n"
    "• @username atau ID channel\n\n"
    "Batal: /cancel"
)

PROMPT_DST = (
    "📥 <b>Langkah 2/2 — Channel TUJUAN (Channel B)</b>\n\n"
    "Kirim cara yang sama (forward postingan / link / @username / ID).\n"
    "<i>Channel B private dan masih kosong? Kirim 1 pesan apa saja di sana, "
    "lalu forward pesan itu ke sini (hapus lagi nanti).</i>\n\n"
    "Batal: /cancel"
)


# ---------------------------------------------------------------- util
def is_allowed(settings, user_id: int) -> bool:
    if user_id in settings.owner_ids:
        return True
    return not settings.allowed_users or user_id in settings.allowed_users


def guarded(func):
    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if user is None:
            return
        if not is_allowed(context.bot_data["settings"], user.id):
            if update.callback_query:
                await update.callback_query.answer("Akses bot ini dibatasi.", show_alert=True)
            elif update.effective_chat:
                await context.bot.send_message(update.effective_chat.id, "🔒 Maaf, bot ini bersifat privat.")
            return
        return await func(update, context)
    return wrapper


async def say(update: Update, context, text: str, **kw):
    return await context.bot.send_message(
        update.effective_chat.id, text, parse_mode=HTML, **kw)


def db_(context):
    return context.bot_data["db"]


def engine_(context):
    return context.bot_data["engine"]


# ---------------------------------------------------------------- perintah umum
@guarded
async def start_cmd(update: Update, context):
    context.user_data.pop("wiz", None)
    kb = InlineKeyboardMarkup([
        [Btn("🚀 Mulai Migrasi", callback_data="menu:migrate")],
        [Btn("📊 Status", callback_data="menu:status"), Btn("📖 Bantuan", callback_data="menu:help")],
    ])
    await say(update, context, WELCOME.format(ver=__version__), reply_markup=kb)


@guarded
async def help_cmd(update: Update, context):
    await say(update, context, HELP)


@guarded
async def cancel_cmd(update: Update, context):
    if context.user_data.pop("wiz", None):
        await say(update, context, "❎ Pengaturan dibatalkan. Ketik /migrasi untuk mulai lagi.")
    else:
        await say(update, context, "Tidak ada pengaturan yang sedang dibuat.")


@guarded
async def stats_cmd(update: Update, context):
    if update.effective_user.id not in context.bot_data["settings"].owner_ids:
        return
    st = db_(context).stats()
    lines = [f"📈 <b>Statistik bot</b>", f"👥 Pengguna: {n(st['users'])}",
             f"📨 Total pesan tersalin: {n(st['total_copied'])}", ""]
    for status, count in sorted(st["by_status"].items()):
        lines.append(f"{STATUS_LABEL.get(status, status)}: {count}")
    await say(update, context, "\n".join(lines))


# ---------------------------------------------------------------- wizard
async def begin_wizard(update: Update, context):
    user = update.effective_user
    job = db_(context).active_job_for_user(user.id)
    if job:
        await say(update, context,
                  f"⚠️ Kamu masih punya migrasi aktif <b>#{job['id']}</b> "
                  f"({STATUS_LABEL.get(job['status'])}).\n"
                  "Cek /status, atau hentikan dulu dengan /stop.")
        return
    context.user_data["wiz"] = {
        "step": "src", "mode": "copy", "remove_caption": False, "start_id": 1, "end_id": None,
    }
    await say(update, context, PROMPT_SRC)


@guarded
async def migrate_cmd(update: Update, context):
    await begin_wizard(update, context)


def settings_text(wiz: dict) -> str:
    end = wiz["end_id"]
    if end:
        total = max(end - wiz["start_id"] + 1, 0)
        rng = f"ID {n(wiz['start_id'])} → {n(end)} (±{n(total)} ID)"
    else:
        rng = f"ID {n(wiz['start_id'])} → otomatis sampai habis"
    if wiz["mode"] == "copy":
        mode = "Salin — tanpa label “Forwarded from”"
        cap = "dihapus" if wiz["remove_caption"] else "dipertahankan"
        mode += f"\n📝 Caption: {cap}"
    else:
        mode = "Forward — label “Forwarded from” tetap ada"
    return (
        "⚙️ <b>Pengaturan Migrasi</b>\n\n"
        f"📤 Asal: <b>{esc(wiz['src']['title'])}</b>\n"
        f"📥 Tujuan: <b>{esc(wiz['dst']['title'])}</b>\n"
        f"🔢 Rentang: {rng}\n"
        f"🔀 Mode: {mode}\n\n"
        "Pesan dikirim <b>berurutan dari ID awal ke akhir</b>. "
        "Sebaiknya Channel B masih kosong. Cek lagi lalu tekan <b>Mulai</b>."
    )


def settings_keyboard(wiz: dict) -> InlineKeyboardMarkup:
    rows = [[Btn("🔀 Mode: Salin (tanpa label)" if wiz["mode"] == "copy"
                 else "🔀 Mode: Forward (ada label)", callback_data="w:mode")]]
    if wiz["mode"] == "copy":
        rows.append([Btn("📝 Caption: Hapus" if wiz["remove_caption"]
                         else "📝 Caption: Pertahankan", callback_data="w:cap")])
    rows.append([
        Btn(f"⏮ ID awal: {wiz['start_id']}", callback_data="w:start"),
        Btn(f"⏭ ID akhir: {wiz['end_id'] or 'Otomatis'}", callback_data="w:end"),
    ])
    rows.append([Btn("✅ Mulai Migrasi", callback_data="w:go")])
    rows.append([Btn("❌ Batal", callback_data="w:cancel")])
    return InlineKeyboardMarkup(rows)


async def send_settings(context, chat_id: int, wiz: dict):
    wiz["step"] = "settings"
    await context.bot.send_message(
        chat_id, settings_text(wiz), parse_mode=HTML, reply_markup=settings_keyboard(wiz))


async def check_channel(context, chat_id: int, user_id: int, need_post: bool):
    """Return pesan error (HTML) atau None bila semuanya OK."""
    bot = context.bot
    try:
        me = await bot.get_chat_member(chat_id, bot.id)
    except TelegramError:
        return ("Bot belum ada di channel ini. Tambahkan bot sebagai <b>admin</b> dulu, "
                "lalu kirim ulang channelnya.")
    if me.status != ChatMemberStatus.ADMINISTRATOR:
        return "Bot belum menjadi <b>admin</b> di channel ini. Jadikan admin dulu, lalu coba lagi."
    if need_post and getattr(me, "can_post_messages", None) is False:
        return "Bot sudah admin, tetapi izin <b>Post Messages</b> belum aktif di channel tujuan."
    if user_id in context.bot_data["settings"].owner_ids:
        return None
    try:
        member = await bot.get_chat_member(chat_id, user_id)
    except TelegramError:
        return "Aku tidak bisa memverifikasi status admin kamu di channel ini."
    if member.status not in (ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.OWNER):
        return "Kamu harus menjadi <b>admin</b> di channel ini untuk bisa memigrasikannya."
    return None


@guarded
async def on_message(update: Update, context):
    wiz = context.user_data.get("wiz")
    msg = update.effective_message
    if not wiz:
        await msg.reply_text("Ketik /migrasi untuk memulai migrasi, atau /help untuk bantuan.")
        return
    step = wiz["step"]
    if step in ("src", "dst"):
        await _channel_step(update, context, wiz, step)
    elif step in ("start_id", "end_id"):
        await _number_step(update, context, wiz, step)
    else:
        await msg.reply_text("Atur lewat tombol di pesan pengaturan, lalu tekan ✅ Mulai Migrasi. "
                             "Batal: /cancel")


async def _channel_step(update: Update, context, wiz: dict, step: str):
    msg, user = update.effective_message, update.effective_user
    try:
        info = await resolve_channel(context.bot, msg)
    except UserError as e:
        await msg.reply_text(f"⚠️ {e}")
        return
    err = await check_channel(context, info.id, user.id, need_post=(step == "dst"))
    if err:
        await msg.reply_text("⚠️ " + err, parse_mode=HTML)
        return

    if step == "src":
        wiz["src"] = {"id": info.id, "title": info.title}
        if info.last_id:
            wiz["end_id"] = info.last_id
            note = (f"📌 Batas akhir terdeteksi: ID <b>{n(info.last_id)}</b> "
                    "(pastikan itu postingan terbaru).\n")
        else:
            note = "ℹ️ Batas akhir belum diketahui — akan dideteksi otomatis (bisa diatur manual).\n"
        wiz["step"] = "dst"
        await say(update, context,
                  f"✅ Channel asal: <b>{esc(info.title)}</b>\n{note}\n{PROMPT_DST}")
        return

    if info.id == wiz["src"]["id"]:
        await msg.reply_text("⚠️ Channel tujuan tidak boleh sama dengan channel asal.")
        return
    wiz["dst"] = {"id": info.id, "title": info.title}
    await send_settings(context, update.effective_chat.id, wiz)


async def _number_step(update: Update, context, wiz: dict, step: str):
    msg = update.effective_message
    text = (msg.text or "").strip().lower().replace(".", "").replace(",", "")
    if step == "end_id" and text in ("0", "auto", "otomatis"):
        wiz["end_id"] = None
    elif text.isdigit() and int(text) >= 1:
        value = int(text)
        if step == "start_id":
            if wiz["end_id"] and value > wiz["end_id"]:
                await msg.reply_text("⚠️ ID awal tidak boleh lebih besar dari ID akhir.")
                return
            wiz["start_id"] = value
        else:
            if value < wiz["start_id"]:
                await msg.reply_text("⚠️ ID akhir tidak boleh lebih kecil dari ID awal.")
                return
            wiz["end_id"] = value
    else:
        await msg.reply_text("⚠️ Kirim angka saja, mis. 1 atau 10234"
                             + (" (atau ketik “otomatis”)." if step == "end_id" else "."))
        return
    await send_settings(context, update.effective_chat.id, wiz)


@guarded
async def on_wizard_cb(update: Update, context):
    q = update.callback_query
    wiz = context.user_data.get("wiz")
    if not wiz or "dst" not in wiz:
        await q.answer("Sesi berakhir. Ketik /migrasi lagi.", show_alert=True)
        return
    await q.answer()
    action = q.data.split(":", 1)[1]

    if action == "cancel":
        context.user_data.pop("wiz", None)
        await q.edit_message_text("❎ Dibatalkan. Ketik /migrasi untuk mulai lagi.")
        return
    if action in ("start", "end"):
        wiz["step"] = "start_id" if action == "start" else "end_id"
        if action == "start":
            await context.bot.send_message(q.message.chat_id,
                "⏮ Kirim <b>ID awal</b> (angka). <code>1</code> = dari postingan paling awal.",
                parse_mode=HTML)
        else:
            await context.bot.send_message(q.message.chat_id,
                "⏭ Kirim <b>ID akhir</b> (angka), atau ketik <code>otomatis</code>.\n"
                "ID postingan ada di link-nya: t.me/c/123456/<b>10234</b>", parse_mode=HTML)
        return
    if action == "go":
        await _launch(update, context, wiz)
        return

    if action == "mode":
        wiz["mode"] = "forward" if wiz["mode"] == "copy" else "copy"
    elif action == "cap":
        wiz["remove_caption"] = not wiz["remove_caption"]
    try:
        await q.edit_message_text(settings_text(wiz), parse_mode=HTML,
                                  reply_markup=settings_keyboard(wiz))
    except BadRequest:
        pass


async def _launch(update: Update, context, wiz: dict):
    q, user = update.callback_query, update.effective_user
    chat_id = q.message.chat_id
    db = db_(context)

    if db.active_job_for_user(user.id):
        await context.bot.send_message(chat_id, "⚠️ Kamu sudah punya migrasi aktif. Cek /status.")
        return
    if db.active_job_for_dest(wiz["dst"]["id"]):
        await context.bot.send_message(
            chat_id, "⚠️ Channel tujuan itu sedang dipakai migrasi lain. Coba lagi nanti.")
        return
    for key, need_post in (("src", False), ("dst", True)):
        err = await check_channel(context, wiz[key]["id"], user.id, need_post)
        if err:
            await context.bot.send_message(chat_id, "⚠️ " + err, parse_mode=HTML)
            return

    job_id = db.create_job(
        user_id=user.id, chat_id=chat_id,
        src_id=wiz["src"]["id"], src_title=wiz["src"]["title"],
        dst_id=wiz["dst"]["id"], dst_title=wiz["dst"]["title"],
        start_id=wiz["start_id"], end_id=wiz["end_id"],
        mode=wiz["mode"], remove_caption=wiz["remove_caption"],
    )
    context.user_data.pop("wiz", None)
    try:
        await q.edit_message_reply_markup(reply_markup=None)
    except TelegramError:
        pass
    job = db.get_job(job_id)
    m = await context.bot.send_message(chat_id, render_job(job), parse_mode=HTML,
                                       reply_markup=job_keyboard(job))
    db.update(job_id, status_msg_id=m.message_id)
    engine_(context).start_job(job_id)
    log.info("Migrasi #%s dibuat oleh user %s: %s -> %s", job_id, user.id,
             wiz["src"]["id"], wiz["dst"]["id"])


# ---------------------------------------------------------------- kontrol job
async def apply_action(context, job: dict, action: str) -> str:
    db, engine = db_(context), engine_(context)
    jid = job["id"]
    if action == "pause":
        if job["status"] not in ("queued", "running"):
            return "Migrasi tidak sedang berjalan."
        db.update(jid, status="paused")
        await engine.refresh_status(jid)
        return "⏸ Migrasi dijeda."
    if action == "resume":
        if job["status"] != "paused":
            return "Tidak ada migrasi yang dijeda."
        db.update(jid, status="queued", last_error=None)
        engine.start_job(jid)
        await engine.refresh_status(jid)
        return "▶️ Migrasi dilanjutkan."
    if action == "stop":
        if job["status"] not in ACTIVE_STATUSES:
            return "Migrasi sudah tidak aktif."
        db.update(jid, status="stopped")
        await engine.refresh_status(jid)
        return "⏹ Migrasi dihentikan."
    return "Aksi tidak dikenal."


async def _command_action(update: Update, context, action: str):
    job = db_(context).active_job_for_user(update.effective_user.id)
    if not job:
        await say(update, context, "Kamu tidak punya migrasi aktif. Ketik /migrasi untuk mulai.")
        return
    await say(update, context, await apply_action(context, job, action))


@guarded
async def pause_cmd(update: Update, context):
    await _command_action(update, context, "pause")


@guarded
async def resume_cmd(update: Update, context):
    await _command_action(update, context, "resume")


@guarded
async def stop_cmd(update: Update, context):
    await _command_action(update, context, "stop")


async def show_status(update: Update, context):
    uid = update.effective_user.id
    db = db_(context)
    job = db.active_job_for_user(uid) or db.last_job_for_user(uid)
    if not job:
        await say(update, context, "Belum ada migrasi. Ketik /migrasi untuk mulai.")
        return
    m = await say(update, context, render_job(job), reply_markup=job_keyboard(job))
    db.update(job["id"], status_msg_id=m.message_id)  # update live pindah ke pesan ini


@guarded
async def status_cmd(update: Update, context):
    await show_status(update, context)


@guarded
async def on_job_cb(update: Update, context):
    q = update.callback_query
    _, action, raw_id = q.data.split(":")
    job = db_(context).get_job(int(raw_id))
    user_id = update.effective_user.id
    if not job or (job["user_id"] != user_id
                   and user_id not in context.bot_data["settings"].owner_ids):
        await q.answer("Migrasi tidak ditemukan.", show_alert=True)
        return
    await q.answer(await apply_action(context, job, action))


@guarded
async def on_menu_cb(update: Update, context):
    q = update.callback_query
    await q.answer()
    action = q.data.split(":", 1)[1]
    if action == "migrate":
        await begin_wizard(update, context)
    elif action == "status":
        await show_status(update, context)
    elif action == "help":
        await say(update, context, HELP)


async def on_error(update, context):
    err = context.error
    if err.__class__.__name__ == "Conflict":
        log.error("Ada instance bot lain yang berjalan dengan token yang sama! "
                  "Jalankan 'bash stop.sh' dulu.")
        return
    log.error("Error tak tertangani", exc_info=err)
