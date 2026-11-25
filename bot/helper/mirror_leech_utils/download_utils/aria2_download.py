from aiofiles.os import remove, path as aiopath
from aiofiles import open as aiopen
from base64 import b64encode
from aiohttp.client_exceptions import ClientError
from asyncio import TimeoutError
from os import path as ospath
import re
from urllib.parse import urlparse, parse_qs, unquote

from .... import task_dict_lock, task_dict, LOGGER
from ....core.config_manager import Config
from ....core.torrent_manager import TorrentManager, is_metadata, aria2_name
from ...ext_utils.bot_utils import bt_selection_buttons
from ...ext_utils.task_manager import (
    check_running_tasks,
    stop_duplicate_check,
    check_blacklisted_keywords,
)
from ...mirror_leech_utils.status_utils.aria2_status import Aria2Status
from ...telegram_helper.message_utils import send_status_message, send_message

_WEB_SCRIPT_EXTS = {".php", ".asp", ".aspx", ".jsp", ".cgi", ".html", ".htm"}


def _sanitize_filename(raw_name: str) -> str:
    name = unquote(str(raw_name or "")).strip(" \"'\r\n")
    name = ospath.basename(name.replace("\\", "/"))
    if name in ("", ".", ".."):
        return ""
    return name


def _extract_filename_from_url(link: str) -> str:
    """Extract clean filename from presigned disposition params or path with real extension."""
    parsed = urlparse(link)
    qs_lower = {k.lower(): v for k, v in parse_qs(parsed.query).items()}

    for key in ("response-content-disposition", "content-disposition"):
        for val in qs_lower.get(key, []):
            dec = unquote(val)
            m_ext = re.search(r"(?i)filename\*\s*=\s*(?:[^']*'[^']*')?([^;\r\n]+)", dec)
            if m_ext:
                if clean := _sanitize_filename(m_ext.group(1)):
                    return clean
            m_std = re.search(r'(?i)filename\s*=\s*"?([^";\r\n]+)"?', dec)
            if m_std:
                if clean := _sanitize_filename(m_std.group(1)):
                    return clean

    for key in ("filename", "file", "name"):
        for val in qs_lower.get(key, []):
            clean = _sanitize_filename(val)
            ext = ospath.splitext(clean)[1].lower()
            if clean and ext and ext not in _WEB_SCRIPT_EXTS:
                return clean

    path_name = _sanitize_filename(unquote(parsed.path).rstrip("/").split("/")[-1])
    ext = ospath.splitext(path_name)[1].lower()
    if (
        path_name
        and ext
        and 2 <= len(ext) <= 7
        and ext[1:].isalnum()
        and ext not in _WEB_SCRIPT_EXTS
    ):
        return path_name
    return ""


async def add_aria2_download(listener, dpath, header, ratio, seed_time):
    if Config.DISABLE_TORRENTS and (
        listener.link.startswith("magnet:") or listener.link.endswith(".torrent")
    ):
        await listener.on_download_error("Torrent and magnet downloads are disabled.")
        return
    is_bl, bl_kw = await check_blacklisted_keywords(
        listener, listener.name or listener.link
    )
    if is_bl:
        await listener.on_download_error(
            f"Task cancelled! Name/Link contains blacklisted keyword: <code>{bl_kw}</code>"
        )
        return
    if listener.name:
        msg, button = await stop_duplicate_check(listener)
        if msg:
            await listener.on_download_error(msg, button)
            return
    a2c_opt = {"dir": dpath}
    if listener.name:
        a2c_opt["out"] = listener.name
    elif (
        not listener.link.startswith("magnet:")
        and not listener.link.endswith(".torrent")
        and "?" in listener.link
    ):
        try:
            if clean_name := _extract_filename_from_url(listener.link):
                a2c_opt["out"] = clean_name
        except Exception as e:
            LOGGER.error(f"Error parsing clean name from link: {e}")
    if header:
        a2c_opt["header"] = header
    if ratio:
        a2c_opt["seed-ratio"] = ratio
    if seed_time:
        a2c_opt["seed-time"] = seed_time
    if TORRENT_TIMEOUT := Config.TORRENT_TIMEOUT:
        a2c_opt["bt-stop-timeout"] = f"{TORRENT_TIMEOUT}"

    add_to_queue, event = await check_running_tasks(listener)
    if add_to_queue:
        if listener.link.startswith("magnet:"):
            a2c_opt["pause-metadata"] = "true"
        else:
            a2c_opt["pause"] = "true"

    try:
        if await aiopath.exists(listener.link):
            async with aiopen(listener.link, "rb") as tf:
                torrent = await tf.read()
            encoded = b64encode(torrent).decode()
            params = [encoded, [], a2c_opt]
            gid = await TorrentManager.aria2.jsonrpc("addTorrent", params)
            """gid = await TorrentManager.aria2.add_torrent(path=listener.link, options=a2c_opt)"""
        else:
            gid = await TorrentManager.aria2.addUri(
                uris=[listener.link], options=a2c_opt
            )
    except (TimeoutError, ClientError, Exception) as e:
        LOGGER.info(f"Aria2c Download Error: {e}")
        await listener.on_download_error(f"{e}")
        return
    download = await TorrentManager.aria2.tellStatus(gid)
    if download.get("errorMessage"):
        error = str(download["errorMessage"]).replace("<", " ").replace(">", " ")
        LOGGER.info(f"Aria2c Download Error: {error}")
        await TorrentManager.aria2_remove(download)
        await listener.on_download_error(error)
        return
    if await aiopath.exists(listener.link):
        await remove(listener.link)

    name = aria2_name(download)
    if not is_metadata(download):
        listener.name = listener.name or name
        msg, button = await stop_duplicate_check(listener)
        if msg:
            await TorrentManager.aria2_remove(download)
            await listener.on_download_error(msg, button)
            return
    async with task_dict_lock:
        task_dict[listener.mid] = Aria2Status(listener, gid, queued=add_to_queue)
    if add_to_queue:
        LOGGER.info(f"Added to Queue/Download: {name}. Gid: {gid}")
        if (
            (not listener.select or "bittorrent" not in download)
            and listener.multi <= 1
            and not listener.is_rss
        ):
            await send_status_message(listener.message)
    else:
        LOGGER.info(f"Aria2Download started: {name}. Gid: {gid}")

    await listener.on_download_start()

    if (
        not add_to_queue
        and (not listener.select or not Config.BASE_URL)
        and listener.multi <= 1
        and not listener.is_rss
    ):
        await send_status_message(listener.message)
    elif listener.select and "bittorrent" in download and not is_metadata(download):
        if not add_to_queue:
            await TorrentManager.aria2.forcePause(gid)
        SBUTTONS = bt_selection_buttons(gid, listener.message)
        msg = "<b>Download Paused!</b>\n\n<i>Select your files &amp; press <b>Done Selecting</b> to start.</i>"
        await send_message(listener.message, msg, SBUTTONS)

    if add_to_queue:
        await event.wait()
        if listener.is_cancelled:
            return
        async with task_dict_lock:
            task = task_dict[listener.mid]
            task.queued = False
            await task.update()
            new_gid = task.gid()

        await TorrentManager.aria2.unpause(new_gid)
        LOGGER.info(f"Start Queued Download from Aria2c: {name}. Gid: {new_gid}")
