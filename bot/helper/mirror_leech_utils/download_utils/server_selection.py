from asyncio import sleep
from html import escape
from secrets import token_hex
from time import time

from pyrogram.enums import ButtonStyle

from .... import bot_cache
from ....helper.telegram_helper.button_build import ButtonMaker
from ....helper.telegram_helper.message_utils import (
    delete_message,
    edit_message,
    send_message,
)


async def open_server_selection(message, server_data: dict, timeout: int = 30):
    """Prompt the user to choose a download server when multiple mirrors exist.

    Returns ``(selected_idx, is_cancelled)``. When ``selected_idx`` is ``None``
    and ``is_cancelled`` is ``False``, the caller should auto-pick the first
    working server (used on timeout or when clicking Auto).
    """
    user = message.from_user or message.sender_chat
    user_id = user.id
    cache_key = f"dlsel_{token_hex(4)}"

    options = server_data.get("options") or []
    source = server_data.get("source") or "Direct Link"
    title = server_data.get("title") or "File"

    buttons = ButtonMaker()
    lines = [
        f"🌐 <b><u>{escape(source)} Server Selection</u></b>\n",
        f"📄 <b>File:</b> <code>{escape(title[:120])}</code>",
        f"⏱️ <b>Timeout:</b> {timeout}s <i>(auto-picks first working server)</i>\n",
    ]
    for idx, opt in enumerate(options):
        label = opt.get("label") or f"Server {idx + 1}"
        lines.append(f"<b>{idx + 1}.</b> {escape(label)}")
        buttons.data_button(
            f"{idx + 1}. {label}",
            f"dlsel {user_id} {cache_key} pick {idx}",
        )

    buttons.data_button(
        "⚡ Auto (First Alive)",
        f"dlsel {user_id} {cache_key} auto",
        position="footer",
        style=ButtonStyle.SUCCESS,
    )
    buttons.data_button(
        "Cancel",
        f"dlsel {user_id} {cache_key} cancel",
        position="footer",
        style=ButtonStyle.DANGER,
    )

    start_time = time()
    bot_cache[cache_key] = {
        "selected_idx": None,
        "is_done": False,
        "is_cancelled": False,
        "count": len(options),
    }

    prompt = await send_message(
        message, "\n".join(lines), buttons.build_menu(b_cols=2, f_cols=2)
    )

    try:
        while time() - start_time <= timeout:
            await sleep(0.5)
            state = bot_cache.get(cache_key)
            if not state or state["is_done"] or state["is_cancelled"]:
                break

        state = bot_cache.get(cache_key) or {}
        is_cancelled = bool(state.get("is_cancelled"))
        selected_idx = state.get("selected_idx")
    finally:
        bot_cache.pop(cache_key, None)

    if is_cancelled:
        await edit_message(prompt, "❌ <b>Server selection cancelled.</b>")
        return None, True

    await delete_message(prompt)
    return selected_idx, False


async def server_selection_cb(client, query):
    data = query.data.split()
    if len(data) < 4:
        return

    owner_id = int(data[1])
    cache_key = data[2]
    action = data[3]

    state = bot_cache.get(cache_key)
    if state is None:
        await query.answer("This server selection has expired!", show_alert=True)
        await delete_message(query.message)
        return

    if not query.from_user or query.from_user.id != owner_id:
        await query.answer("This selection menu is not for you!", show_alert=True)
        return

    if action == "cancel":
        state["is_cancelled"] = True
        await query.answer("Cancelled")
    elif action == "auto":
        state["selected_idx"] = None
        state["is_done"] = True
        await query.answer("Auto-selecting first working server...")
    elif action == "pick" and len(data) >= 5 and data[4].isdigit():
        idx = int(data[4])
        if 0 <= idx < state.get("count", 0):
            state["selected_idx"] = idx
            state["is_done"] = True
            await query.answer(f"Selected server #{idx + 1}")
        else:
            await query.answer("Invalid server choice!", show_alert=True)
