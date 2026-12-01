"""Fungsi bantu: parsing channel dari forward / link / @username / ID."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional, Tuple, Union

from telegram import Bot, Message, MessageOriginChannel
from telegram.error import TelegramError


class UserError(Exception):
    """Kesalahan yang pesannya boleh ditampilkan langsung ke pengguna."""


@dataclass
class ChannelInfo:
    id: int
    title: str
    last_id: Optional[int] = None


LINK_PRIVATE = re.compile(r"(?:https?://)?t\.me/c/(\d+)/(?:\d+/)?(\d+)")
LINK_PUBLIC = re.compile(r"(?:https?://)?t\.me/([A-Za-z][A-Za-z0-9_]{3,})/(\d+)")
USERNAME = re.compile(r"^(?:(?:https?://)?t\.me/|@)([A-Za-z][A-Za-z0-9_]{3,})/?$")
NUMERIC = re.compile(r"^-?\d{5,}$")


def parse_reference(text: str) -> Tuple[Union[int, str, None], Optional[int]]:
    """Return (chat_ref, message_id). chat_ref bisa int, '@username', atau None."""
    text = (text or "").strip()
    m = LINK_PRIVATE.search(text)
    if m:
        return int("-100" + m.group(1)), int(m.group(2))
    m = LINK_PUBLIC.search(text)
    if m:
        return "@" + m.group(1), int(m.group(2))
    m = USERNAME.match(text)
    if m:
        return "@" + m.group(1), None
    if NUMERIC.match(text):
        return (int(text) if text.startswith("-") else int("-100" + text)), None
    return None, None


def _title(chat) -> str:
    return chat.title or (f"@{chat.username}" if chat.username else str(chat.id))


async def resolve_channel(bot: Bot, message: Message) -> ChannelInfo:
    origin = getattr(message, "forward_origin", None)
    if origin is not None:
        if isinstance(origin, MessageOriginChannel):
            return ChannelInfo(origin.chat.id, _title(origin.chat), origin.message_id)
        raise UserError(
            "Pesan yang kamu forward bukan berasal dari channel. "
            "Forward satu postingan langsung dari channel, atau kirim link/@username/ID channel."
        )

    ref, msg_id = parse_reference(message.text or message.caption or "")
    if ref is None:
        raise UserError(
            "Aku belum mengenali itu. Kirim salah satu:\n"
            "• forward postingan dari channel\n"
            "• link postingan (https://t.me/c/123456789/10)\n"
            "• @username channel\n"
            "• ID channel (-100xxxxxxxxxx)"
        )
    try:
        chat = await bot.get_chat(ref)
    except TelegramError:
        raise UserError(
            "Channel tidak ditemukan. Pastikan bot sudah ditambahkan sebagai admin di channel itu, "
            "atau coba forward satu postingannya ke sini."
        )
    if chat.type == "private":
        raise UserError("Itu bukan channel. Kirim channel yang benar.")
    return ChannelInfo(chat.id, _title(chat), msg_id)
