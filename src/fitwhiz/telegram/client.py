"""Small async client for the Telegram Bot API."""

from collections.abc import Sequence
from html import escape
import re

import httpx


class TelegramClient:
    def __init__(self, token: str, client: httpx.AsyncClient | None = None) -> None:
        self.token = token
        self.client = client

    @property
    def base_url(self) -> str:
        return f"https://api.telegram.org/bot{self.token}"

    async def _call(self, method: str, payload: dict[str, object] | None = None) -> dict[str, object]:
        if self.client is not None:
            response = await self.client.post(f"{self.base_url}/{method}", json=payload or {}, timeout=30)
        else:
            async with httpx.AsyncClient() as client:
                response = await client.post(f"{self.base_url}/{method}", json=payload or {}, timeout=30)
        response.raise_for_status()
        result = response.json()
        if not result.get("ok"):
            raise RuntimeError(f"Telegram {method} request was rejected")
        return result

    async def send_message(
        self,
        chat_id: str,
        text: str,
        keyboard: Sequence[Sequence[dict[str, object]]] | None = None,
        reply_keyboard: Sequence[Sequence[dict[str, object]]] | None = None,
    ) -> None:
        chunks = _split_message(text)
        for index, chunk in enumerate(chunks):
            payload: dict[str, object] = {"chat_id": chat_id, "text": render_telegram_html(chunk), "parse_mode": "HTML"}
            if index == len(chunks) - 1 and keyboard:
                payload["reply_markup"] = {"inline_keyboard": keyboard}
            elif index == len(chunks) - 1 and reply_keyboard:
                payload["reply_markup"] = {"keyboard": reply_keyboard, "resize_keyboard": True, "one_time_keyboard": True}
            await self._call("sendMessage", payload)

    async def send_animation(self, chat_id: str, animation_url: str, caption: str) -> None:
        """Send a GIF animation hosted at a public HTTPS URL."""
        await self._call(
            "sendAnimation",
            {
                "chat_id": chat_id,
                "animation": animation_url,
                "caption": render_telegram_html(caption),
                "parse_mode": "HTML",
            },
        )

    async def answer_callback(self, callback_id: str) -> None:
        await self._call("answerCallbackQuery", {"callback_query_id": callback_id})

    async def clear_keyboard(self, chat_id: str, message_id: int) -> None:
        await self._call("editMessageReplyMarkup", {"chat_id": chat_id, "message_id": message_id, "reply_markup": {"inline_keyboard": []}})

    async def set_webhook(self, url: str, secret_token: str) -> dict[str, object]:
        return await self._call("setWebhook", {"url": url, "secret_token": secret_token, "allowed_updates": ["message", "callback_query"], "drop_pending_updates": False})

    async def webhook_info(self) -> dict[str, object]:
        return await self._call("getWebhookInfo")


def _split_message(text: str, limit: int = 4096) -> list[str]:
    value = text or "I’m here. What would you like to work on?"
    chunks: list[str] = []
    while len(value) > limit:
        cut = value.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = value.rfind(" ", 0, limit)
        if cut < 1:
            cut = limit
        chunks.append(value[:cut].rstrip())
        value = value[cut:].lstrip()
    chunks.append(value)
    return chunks


def render_telegram_html(markdown: str) -> str:
    """Render the small Markdown subset FitWhiz produces into Telegram-safe HTML.

    Telegram does not support GitHub-flavoured Markdown tables or headings. HTML
    gives us predictable formatting, while every source character is escaped
    before a supported Telegram tag is introduced.
    """
    lines = markdown.splitlines()
    rendered: list[str] = []
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith("```"):
            code: list[str] = []
            index += 1
            while index < len(lines) and not lines[index].startswith("```"):
                code.append(lines[index])
                index += 1
            rendered.append(f"<pre>{escape(chr(10).join(code))}</pre>")
            index += 1
            continue
        if _is_table_start(lines, index):
            table_lines: list[str] = []
            while index < len(lines) and "|" in lines[index] and lines[index].strip():
                table_lines.append(lines[index])
                index += 1
            rendered.append(f"<pre>{escape(_format_table(table_lines))}</pre>")
            continue
        rendered.append(_render_line(line))
        index += 1
    return "\n".join(rendered) or "I’m here. What would you like to work on?"


def _render_line(line: str) -> str:
    heading = re.match(r"^#{1,6}\s+(.+)$", line)
    if heading:
        return f"<b>{_render_inline(heading.group(1))}</b>"
    bullet = re.match(r"^\s*[-*]\s+(.+)$", line)
    if bullet:
        return f"• {_render_inline(bullet.group(1))}"
    return _render_inline(line)


def _render_inline(value: str) -> str:
    escaped = escape(value)
    escaped = re.sub(r"`([^`\n]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"__(.+?)__", r"<u>\1</u>", escaped)
    escaped = re.sub(r"~~(.+?)~~", r"<s>\1</s>", escaped)
    return re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<i>\1</i>", escaped)


def _is_table_start(lines: list[str], index: int) -> bool:
    return (
        index + 1 < len(lines)
        and "|" in lines[index]
        and bool(re.fullmatch(r"[\s|:-]+", lines[index + 1]))
    )


def _format_table(lines: list[str]) -> str:
    rows: list[list[str]] = []
    for line in lines:
        if re.fullmatch(r"[\s|:-]+", line):
            continue
        cells = [_plain_table_cell(cell.strip()) for cell in line.strip().strip("|").split("|")]
        rows.append(cells)
    if not rows:
        return ""
    columns = max(len(row) for row in rows)
    widths = [max(len(row[column]) if column < len(row) else 0 for row in rows) for column in range(columns)]
    result = [" | ".join((row[column] if column < len(row) else "").ljust(widths[column]) for column in range(columns)).rstrip() for row in rows]
    if len(result) > 1:
        result.insert(1, "-+-".join("-" * width for width in widths))
    return "\n".join(result)


def _plain_table_cell(value: str) -> str:
    return re.sub(r"(?:\*\*|__|~~|`)(.+?)(?:\*\*|__|~~|`)", r"\1", value)
