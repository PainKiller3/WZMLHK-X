from ast import literal_eval
from asyncio import sleep
from base64 import b64encode
from html import escape
from os import path as ospath
from re import match as re_match
from time import time

from aiofiles import open as aiopen
from aiofiles.os import remove, path as aiopath
from bot.core.config_manager import Config

from .. import (
    DOWNLOAD_DIR,
    LOGGER,
    blacklisted_keywords,
    bot_loop,
    task_dict_lock,
    user_data,
)
from ..core.seedr_client import SeedrClient
from ..helper.ext_utils.db_handler import database
from ..helper.ext_utils.telegraph_helper import telegraph
from ..helper.ext_utils.bot_utils import (
    COMMAND_USAGE,
    arg_parser,
    get_content_type,
    new_task,
    sync_to_async,
)
from ..helper.ext_utils.status_utils import (
    get_readable_file_size,
    get_readable_time,
)
from ..helper.ext_utils.exceptions import DirectDownloadLinkException
from ..helper.ext_utils.links_utils import (
    is_gdrive_id,
    is_gdrive_link,
    is_mega_link,
    is_magnet,
    is_rclone_path,
    is_telegram_link,
    is_url,
    get_magnet_from_torrent,
    get_magnet_from_url,
)
from ..helper.ext_utils.task_manager import (
    pre_task_check,
    check_blacklisted_keywords,
)
from ..helper.listeners.task_listener import TaskListener
from ..helper.mirror_leech_utils.download_utils.alldebrid_resolver import (
    alldebrid_resolve,
    alldebrid_resolve_magnet,
    alldebrid_resolve_torrent,
)
from ..helper.mirror_leech_utils.download_utils.aria2_download import (
    add_aria2_download,
)
from ..helper.mirror_leech_utils.download_utils.direct_downloader import (
    add_direct_download,
)
from ..helper.mirror_leech_utils.download_utils.direct_link_generator import (
    direct_link_generator,
)
from ..helper.mirror_leech_utils.download_utils.gd_download import add_gd_download
from ..helper.mirror_leech_utils.download_utils.jd_download import add_jd_download
from ..helper.mirror_leech_utils.download_utils.mega_download import add_mega_download
from ..helper.mirror_leech_utils.download_utils.nzb_downloader import add_nzb
from ..helper.mirror_leech_utils.download_utils.qbit_download import add_qb_torrent
from ..helper.mirror_leech_utils.download_utils.rclone_download import (
    add_rclone_download,
)
from ..helper.mirror_leech_utils.download_utils.seedr_download import (
    _build_contents,
    _delete_seedr_folder,
    _match_folder,
    add_seedr_download,
)
from ..helper.mirror_leech_utils.download_utils.telegram_download import (
    TelegramDownloadHelper,
)
from ..helper.telegram_helper.button_build import ButtonMaker
from ..helper.telegram_helper.bot_commands import BotCommands
from ..helper.telegram_helper.filters import CustomFilters
from ..helper.telegram_helper.message_utils import (
    auto_delete_message,
    delete_message,
    delete_links,
    edit_message,
    get_tg_link_message,
    send_message,
)


class Mirror(TaskListener):
    def __init__(
        self,
        client,
        message,
        is_qbit=False,
        is_leech=False,
        is_stremio=False,
        is_jd=False,
        is_nzb=False,
        is_seedr=False,
        is_uphoster=False,
        same_dir=None,
        bulk=None,
        multi_tag=None,
        options="",
        **kwargs,
    ):
        if same_dir is None:
            same_dir = {}
        if bulk is None:
            bulk = []
        self.message = message
        self.client = client
        self.multi_tag = multi_tag
        self.options = options
        self.same_dir = same_dir
        self.bulk = bulk
        super().__init__()
        self.is_qbit = is_qbit
        self.is_leech = is_leech
        self.is_stremio = is_stremio
        self.is_jd = is_jd
        self.is_nzb = is_nzb
        self.is_seedr = is_seedr
        self.is_uphoster = is_uphoster

    async def new_event(self):
        if self.is_leech:
            if Config.DISABLE_LEECH:
                await send_message(
                    self.message, "The Leech command is currently disabled."
                )
                return
        elif Config.DISABLE_MIRROR and not self.is_uphoster:
            await send_message(
                self.message, "The Mirror command is currently disabled."
            )
            return
        text = self.message.text.split("\n")
        input_list = text[0].split(" ")

        check_msg, check_button = await pre_task_check(self.message)
        if check_msg:
            await delete_links(self.message)
            await auto_delete_message(
                await send_message(self.message, check_msg, check_button)
            )
            return

        args = {
            "-doc": False,
            "-med": False,
            "-d": False,
            "-j": False,
            "-s": False,
            "-b": False,
            "-e": False,
            "-z": False,
            "-sv": False,
            "-ss": False,
            "-ssd": False,
            "-dup": False,
            "-ssar": False,
            "-f": False,
            "-fd": False,
            "-fu": False,
            "-hl": False,
            "-bt": False,
            "-ut": False,
            "-ad": False,
            "-yt": False,
            "-seedr": False,
            "-i": 0,
            "-sp": 0,
            "link": "",
            "-n": "",
            "-m": "",
            "-meta": "",
            "-up": "",
            "-ud": "",
            "-gc": "",
            "-rcf": "",
            "-au": "",
            "-ap": "",
            "-h": "",
            "-t": "",
            "-ca": "",
            "-cv": "",
            "-ns": "",
            "-tl": "",
            "-id": "",
            "-ff": set(),
        }

        arg_parser(input_list[1:], args)

        if Config.DISABLE_BULK and args.get("-b", False):
            await send_message(self.message, "Bulk downloads are currently disabled.")
            return

        if Config.DISABLE_MULTI and int(args.get("-i", 1)) > 1:
            await send_message(
                self.message,
                "Multi-downloads are currently disabled. Please try without the -i flag.",
            )
            return

        if Config.DISABLE_SEED and args.get("-d", False):
            await send_message(
                self.message,
                "Seeding is currently disabled. Please try without the -d flag.",
            )
            return

        if Config.DISABLE_FF_MODE and args.get("-ff"):
            await send_message(self.message, "FFmpeg commands are currently disabled.")
            return

        self.select = args["-s"]
        self.seed = args["-d"]
        self.name = args["-n"]
        self.custom_name = args["-n"]
        self.up_dest = args["-up"]
        self.dump_dest = args["-ud"]
        self.category = args["-gc"]
        self.rc_flags = args["-rcf"]
        self.link = args["link"]
        self.compress = args["-z"]
        self.extract = args["-e"]
        self.join = args["-j"]
        self.thumb = args["-t"]
        self.split_size = args["-sp"]
        self.sample_video = args["-sv"]
        self.screen_shots = args["-ss"]
        self.skip_stop_duplicate = args["-ssd"] or args["-dup"]
        self.skip_smart_autorename = args["-ssar"]
        if self.skip_smart_autorename:
            self.smart_autorename = False
        self.force_run = args["-f"]
        self.force_download = args["-fd"]
        self.force_upload = args["-fu"]
        self.convert_audio = args["-ca"]
        self.convert_video = args["-cv"]
        self.name_swap = args["-ns"]
        self.hybrid_leech = args["-hl"]
        self.thumbnail_layout = args["-tl"]
        self.as_doc = args["-doc"]
        self.as_med = args["-med"]
        self.media_id = (
            str(args["-id"] or "").strip() if (self.is_leech or self.is_stremio) else ""
        )
        self.folder_name = f"/{args['-m']}".rstrip("/") if len(args["-m"]) > 0 else ""
        self.bot_trans = args["-bt"]
        self.user_trans = args["-ut"]
        self.is_alldebrid = args["-ad"]
        self.is_seedr = args["-seedr"] or self.is_seedr
        self.is_yt = args["-yt"]

        if self.is_seedr and not await seedr_guard(self.message, self.user_id):
            return

        self.metadata_dict = self.default_metadata_dict.copy()
        self.audio_metadata_dict = self.audio_metadata_dict.copy()
        self.video_metadata_dict = self.video_metadata_dict.copy()
        self.subtitle_metadata_dict = self.subtitle_metadata_dict.copy()
        if args["-meta"]:
            meta = self.metadata_processor.parse_string(args["-meta"])
            self.metadata_dict = self.metadata_processor.merge_dicts(
                self.metadata_dict, meta
            )

        headers = args["-h"]
        is_bulk = args["-b"]

        bulk_start = 0
        bulk_end = 0
        ratio = None
        seed_time = None
        reply_to = None
        file_ = None
        session = ""

        try:
            self.multi = int(args["-i"])
        except Exception:
            self.multi = 0

        try:
            if args["-ff"]:
                if isinstance(args["-ff"], set):
                    self.ffmpeg_cmds = args["-ff"]
                else:
                    value = literal_eval(args["-ff"])
                    if not isinstance(value, (dict, set, list, tuple)):
                        raise ValueError("ffmpeg_cmds must be a dict/set/list/tuple")
                    self.ffmpeg_cmds = value
        except Exception as e:
            self.ffmpeg_cmds = None
            LOGGER.error(e)

        if not isinstance(self.seed, bool):
            dargs = self.seed.split(":")
            ratio = dargs[0] or None
            if len(dargs) == 2:
                seed_time = dargs[1] or None
            self.seed = True

        if not isinstance(is_bulk, bool):
            dargs = is_bulk.split(":")
            bulk_start = dargs[0] or 0
            if len(dargs) == 2:
                bulk_end = dargs[1] or 0
            is_bulk = True

        if not is_bulk:
            if self.multi > 0:
                if self.folder_name:
                    async with task_dict_lock:
                        if self.folder_name in self.same_dir:
                            self.same_dir[self.folder_name]["tasks"].add(self.mid)
                            for fd_name in self.same_dir:
                                if fd_name != self.folder_name:
                                    self.same_dir[fd_name]["total"] -= 1
                        elif self.same_dir:
                            self.same_dir[self.folder_name] = {
                                "total": self.multi,
                                "tasks": {self.mid},
                            }
                            for fd_name in self.same_dir:
                                if fd_name != self.folder_name:
                                    self.same_dir[fd_name]["total"] -= 1
                        else:
                            self.same_dir = {
                                self.folder_name: {
                                    "total": self.multi,
                                    "tasks": {self.mid},
                                }
                            }
                elif self.same_dir:
                    async with task_dict_lock:
                        for fd_name in self.same_dir:
                            self.same_dir[fd_name]["total"] -= 1
        else:
            await self.init_bulk(input_list, bulk_start, bulk_end, Mirror)
            return

        if len(self.bulk) != 0:
            del self.bulk[0]

        await self.run_multi(input_list, Mirror)

        await self.get_tag(text)

        path = f"{DOWNLOAD_DIR}{self.mid}{self.folder_name}"

        if not self.link and (reply_to := self.message.reply_to_message):
            if reply_to.text:
                self.link = reply_to.text.split("\n", 1)[0].strip()
        if is_telegram_link(self.link):
            try:
                reply_to, session = await get_tg_link_message(self.link)
            except Exception as e:
                await send_message(self.message, f"ERROR: {e}")
                await self.remove_from_same_dir()
                await delete_links(self.message)
                return

        if isinstance(reply_to, list):
            self.bulk = reply_to
            b_msg = input_list[:1]
            self.options = " ".join(input_list[1:])
            b_msg.append(f"{self.bulk[0]} -i {len(self.bulk)} {self.options}")
            nextmsg = await send_message(self.message, " ".join(b_msg))
            nextmsg = await self.client.get_messages(
                chat_id=self.message.chat.id, message_ids=nextmsg.id
            )
            if self.message.from_user:
                nextmsg.from_user = self.user
            else:
                nextmsg.sender_chat = self.user
            await Mirror(
                self.client,
                nextmsg,
                self.is_qbit,
                self.is_leech,
                self.is_jd,
                self.is_nzb,
                self.is_seedr,
                self.is_uphoster,
                self.same_dir,
                self.bulk,
                self.multi_tag,
                self.options,
            ).new_event()
            return

        if reply_to:
            file_ = (
                reply_to.document
                or reply_to.photo
                or reply_to.video
                or reply_to.audio
                or reply_to.voice
                or reply_to.video_note
                or reply_to.sticker
                or reply_to.animation
                or None
            )
            self.file_details = {"caption": reply_to.caption}

            if file_ is None:
                if reply_text := reply_to.text:
                    self.link = reply_text.split("\n", 1)[0].strip()
                else:
                    reply_to = None
            elif reply_to.document and (
                file_.mime_type == "application/x-bittorrent"
                or file_.file_name.endswith((".torrent", ".dlc", ".nzb"))
            ):
                self.link = await reply_to.download()
                file_ = None

        if (
            not self.link
            and file_ is None
            or is_telegram_link(self.link)
            and reply_to is None
            or file_ is None
            and not is_url(self.link)
            and not is_magnet(self.link)
            and not await aiopath.exists(self.link)
            and not is_rclone_path(self.link)
            and not is_gdrive_id(self.link)
            and not is_gdrive_link(self.link)
            and not is_mega_link(self.link)
        ):
            await send_message(
                self.message, COMMAND_USAGE["mirror"][0], COMMAND_USAGE["mirror"][1]
            )
            await self.remove_from_same_dir()
            await delete_links(self.message)
            return

        if len(self.link) > 0:
            LOGGER.info(self.link)

        try:
            await self.before_start()
        except Exception as e:
            await send_message(self.message, e)
            await self.remove_from_same_dir()
            await delete_links(self.message)
            return

        if self.is_cancelled:
            await self.remove_from_same_dir()
            await delete_links(self.message)
            return

        if getattr(self, "is_staged_qbit", False):
            unsupported = []
            for enabled, label in (
                (self.seed, "seeding (-d)"),
                (self.join, "joining (-j)"),
                (self.extract, "extracting (-e)"),
                (self.compress, "compression (-z)"),
                (self.ffmpeg_cmds, "FFmpeg (-ff)"),
                (self.screen_shots, "screenshots (-ss)"),
                (self.sample_video, "sample video (-sv)"),
                (self.convert_audio, "audio conversion (-ca)"),
                (self.convert_video, "video conversion (-cv)"),
                (self.name_swap, "name substitution (-ns)"),
                (args["-meta"], "metadata processing (-meta)"),
                (self.folder_name, "same-directory grouping (-m)"),
            ):
                if enabled:
                    unsupported.append(label)
            if self.up_dest == "mega:":
                unsupported.append("Mega upload destination")
            if unsupported:
                await send_message(
                    self.message,
                    "Staged torrents cannot safely use: " + ", ".join(unsupported),
                )
                await delete_links(self.message)
                return

        self._set_mode_engine()

        if self.is_alldebrid and (
            is_magnet(self.link) or self.link.endswith(".torrent")
        ):
            try:
                if is_magnet(self.link):
                    LOGGER.info("AllDebrid magnet route")
                    resolved = await alldebrid_resolve_magnet(
                        self.link,
                        is_cancelled=lambda: self.is_cancelled,
                    )
                else:
                    LOGGER.info(f"AllDebrid torrent file route: {self.link}")
                    async with aiopen(self.link, "rb") as fh:
                        torrent_bytes = await fh.read()
                    resolved = await alldebrid_resolve_torrent(
                        torrent_bytes,
                        ospath.basename(self.link),
                        is_cancelled=lambda: self.is_cancelled,
                    )
            except DirectDownloadLinkException as e:
                e = str(e)
                LOGGER.info(e)
                if e.startswith("ERROR:"):
                    await send_message(self.message, e)
                    await self.remove_from_same_dir()
                    await delete_links(self.message)
                    return
                resolved = None
            except Exception as e:
                await send_message(self.message, e)
                await self.remove_from_same_dir()
                await delete_links(self.message)
                return
            if isinstance(resolved, dict):
                self._alldebrid_magnet_id = resolved.get("magnet_id", 0)
                self.link = resolved
                self.is_jd = False
                self.is_qbit = False

        if (
            isinstance(self.link, str)
            and not self.is_jd
            and not self.is_nzb
            and not self.is_seedr
            and not self.is_qbit
            and not is_magnet(self.link)
            and not is_rclone_path(self.link)
            and not is_gdrive_link(self.link)
            and not self.link.endswith(".torrent")
            and file_ is None
            and not is_gdrive_id(self.link)
            and not is_mega_link(self.link)
        ):
            if self.is_alldebrid:
                try:
                    self.link = await alldebrid_resolve(self.link)
                    if isinstance(self.link, str):
                        LOGGER.info(f"AllDebrid link: {self.link}")
                except DirectDownloadLinkException as e:
                    e = str(e)
                    LOGGER.info(e)
                    if e.startswith("ERROR:"):
                        await send_message(self.message, e)
                        await self.remove_from_same_dir()
                        await delete_links(self.message)
                        return
                except Exception as e:
                    await send_message(self.message, e)
                    await self.remove_from_same_dir()
                    await delete_links(self.message)
                    return

            if isinstance(self.link, str) and (
                (content_type := await get_content_type(self.link)) is None
                or re_match(r"text/html|text/plain", content_type)
            ):
                try:
                    self.link = await sync_to_async(direct_link_generator, self.link)
                    if isinstance(self.link, tuple):
                        self.link, headers = self.link
                    elif isinstance(self.link, str):
                        LOGGER.info(f"Generated link: {self.link}")
                except DirectDownloadLinkException as e:
                    e = str(e)
                    if "This link requires a password!" not in e:
                        LOGGER.info(e)
                    if e.startswith("ERROR:"):
                        await send_message(self.message, e)
                        await self.remove_from_same_dir()
                        await delete_links(self.message)
                        return
                except Exception as e:
                    await send_message(self.message, e)
                    await self.remove_from_same_dir()
                    await delete_links(self.message)
        if (
            self.is_seedr
            and file_ is not None
            and (getattr(file_, "file_name", "") or "").endswith(".torrent")
        ):
            tor_path = await self.client.download_media(file_)
            try:
                self.link = get_magnet_from_torrent(tor_path)
                file_ = None
            except Exception as e:
                LOGGER.error(f"Failed to parse telegram torrent file for Seedr: {e}")
            finally:
                if ospath.exists(tor_path):
                    await remove(tor_path)

        if file_ is not None:
            await TelegramDownloadHelper(self).add_download(
                reply_to, f"{path}/", session
            )
        elif isinstance(self.link, dict):
            await add_direct_download(self, path)
        elif self.is_jd:
            await add_jd_download(self, path)
        elif self.is_qbit:
            if getattr(self, "is_staged_qbit", False):
                from ..helper.mirror_leech_utils.download_utils.staged_qbit_download import (
                    add_staged_qb_torrent,
                )

                await add_staged_qb_torrent(self, path)
            else:
                await add_qb_torrent(self, path, ratio, seed_time)
        elif self.is_nzb:
            await add_nzb(self, path)
        elif self.is_seedr:
            await add_seedr_download(self, path)
        elif is_rclone_path(self.link):
            await add_rclone_download(self, f"{path}/")
        elif is_gdrive_link(self.link) or is_gdrive_id(self.link):
            await add_gd_download(self, path)
        elif is_mega_link(self.link):
            await add_mega_download(self, f"{path}/")
        else:
            ussr = args["-au"]
            pssw = args["-ap"]
            if ussr or pssw:
                auth = f"{ussr}:{pssw}"
                headers += (
                    f" authorization: Basic {b64encode(auth.encode()).decode('ascii')}"
                )
            await add_aria2_download(self, path, headers, ratio, seed_time)


async def mirror(client, message):
    bot_loop.create_task(Mirror(client, message).new_event())


async def qb_mirror(client, message):
    bot_loop.create_task(Mirror(client, message, is_qbit=True).new_event())


async def jd_mirror(client, message):
    if Config.DISABLE_JD:
        await message.reply("JDownloader is currently disabled by the Bot Owner.")
        return
    bot_loop.create_task(Mirror(client, message, is_jd=True).new_event())


def hydra_nzb_id(message, cmd, force_extract=True):
    text_parts = message.text.split()
    if len(text_parts) > 1 and not text_parts[1].startswith(("http", "ftp", "/")):
        potential_id = text_parts[1]
        clean = potential_id.lstrip("-").replace("_", "")
        if clean.isalnum() and not (potential_id.startswith("-") and clean.isalpha()):
            nzb_url = f"{Config.HYDRA_IP.rstrip('/')}/getnzb/api/{potential_id}?apikey={Config.HYDRA_API_KEY}"
            extra = " ".join(text_parts[2:])
            message.text = f"{cmd} {nzb_url} -e {extra}".strip()
            return potential_id
    elif force_extract and "-e" not in message.text:
        message.text += " -e"
    return None


async def nzb_mirror(client, message):
    if Config.DISABLE_NZB:
        await message.reply("SABnzbd is currently disabled by the Bot Owner.")
        return
    nzb_id = hydra_nzb_id(message, "/nzbmirror")
    mirror_task = Mirror(client, message, is_nzb=True)
    if nzb_id:
        mirror_task.nzb_id = nzb_id
    bot_loop.create_task(mirror_task.new_event())


async def leech(client, message):
    bot_loop.create_task(Mirror(client, message, is_leech=True).new_event())


async def stremio_leech(client, message):
    bot_loop.create_task(
        Mirror(client, message, is_leech=True, is_stremio=True).new_event()
    )


async def stremio_list(client, message):
    reply_msg = await send_message(
        message, "⏳ <i>Fetching Stremio library catalog from database...</i>"
    )
    items = await database.get_stremio_items(limit=2000)
    if not items:
        await edit_message(reply_msg, "<i>No Stremio media items found in catalog!</i>")
        return

    movies = [i for i in items if i.get("collection") == "movie"]
    tv_shows = [i for i in items if i.get("collection") == "tv"]
    other_items = [i for i in items if i.get("collection") not in ("movie", "tv")]

    PAGE_SIZE = 80
    pages_content = []

    # Organize catalog entries
    all_sections = []
    if movies:
        all_sections.append(("🍿 <b>Movies</b>", movies, True))
    if tv_shows:
        all_sections.append(("📺 <b>TV Series</b>", tv_shows, True))
    if other_items:
        all_sections.append(("📁 <b>Other Media</b>", other_items, False))

    pages = []
    for header, section_items, is_media in all_sections:
        for i in range(0, len(section_items), PAGE_SIZE):
            chunk = section_items[i : i + PAGE_SIZE]
            pages.append((header, chunk, is_media))

    total_pages = len(pages)

    for idx, (header, chunk, is_media) in enumerate(pages, start=1):
        content = f"<h3>🎬 <b><u>Stremio Library Catalog</u></b> (Page {idx}/{total_pages})</h3>"
        content += f"<h4>{header}</h4><ol>"
        for item in chunk:
            if is_media:
                title = escape(
                    item.get("title") or item.get("title_english") or "Unknown Title"
                )
                year = item.get("release_year", "")
                year_str = f" ({year})" if year else ""
                rating = item.get("rating")
                rating_str = f" — ⭐ <b>{rating}</b>" if rating else ""
                imdb_id = item.get("imdb_id")
                imdb_url = f"https://www.imdb.com/title/{imdb_id}" if imdb_id else "#"
                if imdb_url != "#":
                    content += f"<li><a href='{imdb_url}'><b>{title}</b></a>{year_str}{rating_str}</li>"
                else:
                    content += f"<li><b>{title}</b>{year_str}{rating_str}</li>"
            else:
                name = escape(
                    item.get("title")
                    or item.get("name")
                    or item.get("filename")
                    or "Unknown Item"
                )
                content += f"<li><b>{name}</b></li>"
        content += "</ol>"
        pages_content.append(content)

    try:
        created_paths = []
        for idx, p_content in enumerate(pages_content, start=1):
            t_page = await telegraph.create_page(
                title=f"Stremio Catalog - Page {idx}", content=p_content
            )
            t_path = t_page.get("path", "") if isinstance(t_page, dict) else ""
            if t_path:
                created_paths.append(t_path)

        if created_paths:
            # Edit pages to link Next / Prev
            await telegraph.edit_telegraph(
                created_paths, pages_content, title="Stremio Catalog"
            )
            main_url = f"https://telegra.ph/{created_paths[0]}"
            buttons = ButtonMaker()
            buttons.url_button("📖 Open Stremio Library", main_url)
            await edit_message(
                reply_msg,
                f"⌬ <b><u>Stremio Media Catalog</u></b>\n\nTotal Items: <b>{len(items)}</b>\nTotal Pages: <b>{len(created_paths)}</b>",
                buttons.build_menu(1),
            )
        else:
            await edit_message(reply_msg, "<i>Failed to generate Telegraph page!</i>")
    except Exception as e:
        LOGGER.error(f"Failed to create Stremio Telegraph page: {e}", exc_info=True)
        await edit_message(reply_msg, f"❌ <b>Error:</b> {e}")


def _normalize_title_key(title_str):
    if not title_str:
        return ""
    import re

    # Remove extension, release tags, and symbols
    clean = re.sub(
        r"\.(mkv|mp4|avi|mov|flv|wmv|ts)$", "", title_str, flags=re.IGNORECASE
    )
    clean = re.sub(r"[\.\-_\+\[\]\(\)\{\}\:,]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip().lower()
    return clean


def _extract_resolution_and_episode(name):
    if not name:
        return "Unknown", None, None
    import re

    # Try guessit first if possible
    res = None
    season = None
    episode = None
    try:
        from guessit import guessit

        info = guessit(name)
        if info.get("screen_size"):
            res = str(info["screen_size"]).lower()
        if info.get("season"):
            season = info["season"]
        if info.get("episode"):
            episode = info["episode"]
    except Exception:
        pass

    # Regex fallbacks
    if not res:
        res_match = re.search(
            r"\b(2160p|4k|1080p|720p|480p|576p|360p)\b", name, re.IGNORECASE
        )
        if res_match:
            res = res_match.group(1).lower()
            if res == "4k":
                res = "2160p"
        else:
            res = "Unknown"

    if season is None or episode is None:
        se_match = re.search(r"\b[sS](\d{1,2})[eE](\d{1,3})\b", name)
        if se_match:
            season = int(se_match.group(1))
            episode = int(se_match.group(2))
        else:
            ep_match = re.search(r"\b[eE](\d{1,3})\b", name)
            if ep_match:
                episode = int(ep_match.group(1))

    return res, season, episode


async def stremio_duplicate(client, message):
    reply_msg = await send_message(
        message, "⏳ <i>Scanning Stremio database for media duplicates...</i>"
    )
    # Fetch all items without a small limit
    items = await database.get_stremio_items(limit=0)
    if not items:
        await edit_message(
            reply_msg, "<i>No Stremio media items found in database!</i>"
        )
        return

    from collections import defaultdict

    # Duplicate grouping:
    # Key: (media_type, id_key, season, episode, resolution)
    groups = defaultdict(list)
    total_streams_scanned = 0

    for item in items:
        coll = item.get("collection", "media")
        title = (
            item.get("title")
            or item.get("title_english")
            or item.get("name")
            or "Unknown Title"
        )
        year = str(item.get("release_year") or item.get("year") or "").strip()
        imdb_id = item.get("imdb_id") or ""

        # Identity key for the parent movie/show
        if imdb_id:
            id_key = f"imdb:{imdb_id}"
        else:
            norm_title = _normalize_title_key(title)
            id_key = f"title:{norm_title}"

        if year:
            id_key += f":{year}"

        # 1. Check TV Series schema: item["seasons"] -> season["episodes"] -> episode["telegram"]
        seasons = item.get("seasons")
        if isinstance(seasons, list) and seasons:
            for s_entry in seasons:
                if not isinstance(s_entry, dict):
                    continue
                s_num = s_entry.get("season_number")
                episodes = s_entry.get("episodes")
                if not isinstance(episodes, list):
                    continue
                for ep in episodes:
                    if not isinstance(ep, dict):
                        continue
                    ep_num = ep.get("episode_number")
                    ep_title = ep.get("title") or f"Episode {ep_num}"
                    streams = ep.get("telegram") or []
                    if isinstance(streams, list):
                        for stream in streams:
                            if not isinstance(stream, dict):
                                continue
                            total_streams_scanned += 1
                            f_name = (
                                stream.get("name")
                                or stream.get("file_name")
                                or f"{title} S{s_num}E{ep_num}"
                            )
                            # Resolution from stream field (e.g. "1080p") or parse from filename
                            raw_quality = (
                                str(stream.get("quality") or "").strip().lower()
                            )
                            parsed_res, _, _ = _extract_resolution_and_episode(
                                f"{raw_quality} {f_name}"
                            )
                            res = (
                                raw_quality
                                if raw_quality and raw_quality != "unknown"
                                else parsed_res
                            )

                            size_val = (
                                stream.get("size") or stream.get("file_size") or ""
                            )

                            group_key = (coll, id_key, s_num, ep_num, res)
                            groups[group_key].append(
                                {
                                    "title": title,
                                    "ep_title": ep_title,
                                    "file_name": f_name,
                                    "year": year,
                                    "resolution": res,
                                    "season": s_num,
                                    "episode": ep_num,
                                    "collection": coll,
                                    "size": size_val,
                                }
                            )
            continue

        # 2. Check Movie / Direct Stream schema: item["telegram"] (list of streams)
        direct_streams = item.get("telegram")
        if isinstance(direct_streams, list) and direct_streams:
            for stream in direct_streams:
                if not isinstance(stream, dict):
                    continue
                total_streams_scanned += 1
                f_name = stream.get("name") or stream.get("file_name") or title
                raw_quality = str(stream.get("quality") or "").strip().lower()
                parsed_res, s_num, ep_num = _extract_resolution_and_episode(
                    f"{raw_quality} {f_name}"
                )
                res = (
                    raw_quality
                    if raw_quality and raw_quality != "unknown"
                    else parsed_res
                )

                size_val = stream.get("size") or stream.get("file_size") or ""

                group_key = (coll, id_key, s_num, ep_num, res)
                groups[group_key].append(
                    {
                        "title": title,
                        "file_name": f_name,
                        "year": year,
                        "resolution": res,
                        "season": s_num,
                        "episode": ep_num,
                        "collection": coll,
                        "size": size_val,
                    }
                )
            continue

        # 3. Fallback for flat items (or other collections)
        total_streams_scanned += 1
        file_name = (
            item.get("file_name")
            or item.get("filename")
            or item.get("name")
            or title
            or "Unknown File"
        )
        res, season, episode = _extract_resolution_and_episode(f"{title} {file_name}")
        group_key = (coll, id_key, season, episode, res)
        groups[group_key].append(
            {
                "title": title or file_name,
                "file_name": file_name,
                "year": year,
                "resolution": res,
                "season": season,
                "episode": episode,
                "collection": coll,
                "size": item.get("file_size") or item.get("size") or 0,
            }
        )

    # Filter only groups with 2 or more files (Duplicates)
    dup_groups = [g for g in groups.values() if len(g) > 1]

    if not dup_groups:
        await edit_message(
            reply_msg,
            f"✅ <b>Clean! No duplicate media found in Stremio database.</b>\n\n"
            f"Total Titles: <b>{len(items)}</b>\n"
            f"Total Streams Scanned: <b>{total_streams_scanned}</b>",
        )
        return

    total_dup_groups = len(dup_groups)
    total_redundant_files = sum(len(g) - 1 for g in dup_groups)

    # Build Telegraph pages (80 duplicate groups per page)
    PAGE_SIZE = 40
    pages = [
        dup_groups[i : i + PAGE_SIZE] for i in range(0, len(dup_groups), PAGE_SIZE)
    ]
    total_pages = len(pages)
    pages_content = []

    for idx, page_groups in enumerate(pages, start=1):
        content = (
            f"<h3>🔍 <b><u>Stremio Database Duplicates</u></b> (Page {idx}/{total_pages})</h3>"
            f"<p><b>Total Media Scanned:</b> {len(items)}<br>"
            f"<b>Duplicate Groups:</b> {total_dup_groups}<br>"
            f"<b>Redundant Extra Copies:</b> {total_redundant_files}</p><hr>"
        )
        content += "<ol>"
        for g in page_groups:
            first = g[0]
            m_title = escape(first["title"])
            year_str = f" ({first['year']})" if first["year"] else ""
            res_str = (
                f" [{first['resolution'].upper()}]"
                if first["resolution"] != "Unknown"
                else ""
            )
            ep_str = ""
            if first.get("season") is not None and first.get("episode") is not None:
                ep_name = f" - {first.get('ep_title')}" if first.get("ep_title") else ""
                ep_str = f" — S{first['season']:02d}E{first['episode']:02d}{ep_name}"
            elif first.get("episode") is not None:
                ep_str = f" — EP {first['episode']}"

            content += f"<li><b>{m_title}{year_str}{ep_str}{res_str}</b> — <i>{len(g)} copies</i>"
            for item in g:
                fname = escape(item["file_name"])
                raw_size = item["size"]
                if isinstance(raw_size, (int, float)) and raw_size > 0:
                    size_str = f" ({get_readable_file_size(raw_size)})"
                elif isinstance(raw_size, str) and raw_size:
                    size_str = f" ({raw_size})"
                else:
                    size_str = ""
                content += f"<br>↳ <code>{fname}</code>{size_str}"
            content += "<br><br></li>"
        content += "</ol>"
        pages_content.append(content)

    try:
        created_paths = []
        for idx, p_content in enumerate(pages_content, start=1):
            t_page = await telegraph.create_page(
                title=f"Stremio Duplicates - Page {idx}", content=p_content
            )
            t_path = t_page.get("path", "") if isinstance(t_page, dict) else ""
            if t_path:
                created_paths.append(t_path)

        if created_paths:
            await telegraph.edit_telegraph(
                created_paths, pages_content, title="Stremio Duplicates"
            )
            main_url = f"https://telegra.ph/{created_paths[0]}"
            buttons = ButtonMaker()
            buttons.url_button("📑 View Duplicates on Telegraph", main_url)
            await edit_message(
                reply_msg,
                f"⌬ <b><u>Stremio Duplicates Audit</u></b>\n\n"
                f"📊 <b>Total Media Scanned:</b> {len(items)}\n"
                f"⚠️ <b>Duplicate Groups:</b> {total_dup_groups}\n"
                f"🗑️ <b>Redundant Copies:</b> {total_redundant_files}\n"
                f"📄 <b>Telegraph Pages:</b> {len(created_paths)}",
                buttons.build_menu(1),
            )
        else:
            await edit_message(reply_msg, "<i>Failed to generate Telegraph page!</i>")
    except Exception as e:
        LOGGER.error(
            f"Failed to create Stremio Duplicates Telegraph page: {e}", exc_info=True
        )
        await edit_message(reply_msg, f"❌ <b>Error:</b> {e}")


async def qb_leech(client, message):
    bot_loop.create_task(
        Mirror(client, message, is_qbit=True, is_leech=True).new_event()
    )


async def jd_leech(client, message):
    if Config.DISABLE_JD:
        await message.reply("JDownloader is currently disabled by the Bot Owner.")
        return
    bot_loop.create_task(Mirror(client, message, is_leech=True, is_jd=True).new_event())


async def nzb_leech(client, message):
    if Config.DISABLE_NZB:
        await message.reply("SABnzbd is currently disabled by the Bot Owner.")
        return
    nzb_id = hydra_nzb_id(message, "/nzbleech")
    mirror_task = Mirror(client, message, is_leech=True, is_nzb=True)
    if nzb_id:
        mirror_task.nzb_id = nzb_id
    bot_loop.create_task(mirror_task.new_event())


async def uphoster(client, message):
    nzb_id = hydra_nzb_id(message, "/uphoster", force_extract=False)
    if nzb_id and Config.DISABLE_NZB:
        await message.reply("SABnzbd is currently disabled by the Bot Owner.")
        return
    mirror_task = Mirror(client, message, is_uphoster=True, is_nzb=bool(nzb_id))
    if nzb_id:
        mirror_task.nzb_id = nzb_id
    bot_loop.create_task(mirror_task.new_event())


async def clear_seedr_account(email, password):
    client = SeedrClient(email, password)
    await client.login()
    res = await client.list_contents("0")
    if not isinstance(res, dict):
        return 0, 0
    t_count = 0
    f_count = 0
    for t in res.get("torrents", []):
        t_id = t.get("id") or t.get("user_torrent_id")
        if t_id:
            try:
                await client.delete("torrent", t_id)
                t_count += 1
            except Exception:
                pass
    for f in res.get("folders", []):
        f_id = f.get("id")
        if f_id:
            try:
                await client.delete("folder", f_id)
                f_count += 1
            except Exception:
                pass
    return t_count, f_count


def _seedr_creds(user_id):
    user_dict = user_data.get(user_id, {})
    email = user_dict.get("SEEDR_EMAIL") or Config.SEEDR_EMAIL
    password = user_dict.get("SEEDR_PASSWORD") or Config.SEEDR_PASSWORD
    return email, password


async def seedr_guard(message, user_id):
    if Config.DISABLE_SEEDR:
        await send_message(message, "Seedr is currently disabled by the Bot Owner.")
        return False
    email, password = _seedr_creds(user_id)
    if not email or not password:
        uset_cmd = (
            f"/{BotCommands.UserSetCommand[0]}"
            if isinstance(BotCommands.UserSetCommand, list)
            else f"/{BotCommands.UserSetCommand}"
        )
        await send_message(
            message,
            f"Seedr credentials are not configured! Please set SEEDR_EMAIL and SEEDR_PASSWORD in {uset_cmd} or bot config.",
        )
        return False
    return True


@new_task
async def seedr_link(client, message):
    user_id = message.from_user.id
    if not await seedr_guard(message, user_id):
        return
    email, password = _seedr_creds(user_id)
    tag = message.from_user.mention if message.from_user else "N/A"
    seedrlink_cmd = (
        f"/{BotCommands.SeedrLinkCommand[0]}"
        if isinstance(BotCommands.SeedrLinkCommand, list)
        else f"/{BotCommands.SeedrLinkCommand}"
    )

    link = ""
    args = message.text.split(maxsplit=1)
    if len(args) > 1:
        link = args[1].strip()
    elif reply_to := message.reply_to_message:
        if reply_to.text:
            link = reply_to.text.split("\n", 1)[0].strip()
        elif reply_to.document and (reply_to.document.file_name or "").endswith(
            ".torrent"
        ):
            tor_path = await client.download_media(reply_to.document)
            try:
                link = get_magnet_from_torrent(tor_path)
            except Exception as e:
                LOGGER.error(
                    f"Failed to parse telegram torrent file for SeedrLink: {e}"
                )
            finally:
                if ospath.exists(tor_path):
                    await remove(tor_path)

    if (
        not link
        and message.document
        and (message.document.file_name or "").endswith(".torrent")
    ):
        tor_path = await client.download_media(message.document)
        try:
            link = get_magnet_from_torrent(tor_path)
        except Exception as e:
            LOGGER.error(f"Failed to parse attached torrent file for SeedrLink: {e}")
        finally:
            if ospath.exists(tor_path):
                await remove(tor_path)

    if is_url(link) and not is_magnet(link):
        try:
            link = await get_magnet_from_url(link)
        except Exception as e:
            LOGGER.error(f"Failed to fetch/parse torrent URL for SeedrLink: {e}")
            await message.reply(f"Failed to fetch/parse .torrent from URL: {e}")
            return

    if not link or not is_magnet(link):
        await message.reply(
            f"Please provide a valid magnet link or .torrent URL!\n\n<b>Usage:</b> <code>{seedrlink_cmd} magnet:...</code> or <code>{seedrlink_cmd} https://.../file.torrent</code>"
        )
        return

    user_dict = user_data.get(user_id, {})
    bl_keywords = user_dict.get("BLACKLISTED_KEYWORDS") or (
        blacklisted_keywords if "BLACKLISTED_KEYWORDS" not in user_dict else []
    )
    listener_dummy = type("Listener", (), {"blacklisted_keywords": bl_keywords})()

    is_bl, bl_kw = await check_blacklisted_keywords(listener_dummy, link)
    if is_bl:
        await message.reply(
            f"Task cancelled! Name/Link contains blacklisted keyword: <code>{bl_kw}</code>"
        )
        return

    msg = await send_message(message, "<i>Processing Seedr Magnet Link...</i>")
    seedr_client = SeedrClient(email, password)
    torrent_id = None
    folder_id = None

    try:
        await seedr_client.login()
        log_link = f"{link[:60]}..." if is_magnet(link) else link
        LOGGER.info(f"SeedrLink: Adding magnet: {log_link}")
        result = await seedr_client.add_torrent(link)
        torrent_id = result.get("torrent_id") or result.get("user_torrent_id")
        title = result.get("title") or ""

        if not torrent_id:
            raise ValueError("Failed to obtain Seedr torrent ID!")

        if title:
            is_bl, bl_kw = await check_blacklisted_keywords(listener_dummy, title)
            if is_bl:
                if torrent_id:
                    await seedr_client.delete("torrent", torrent_id)
                await edit_message(
                    msg,
                    f"Task cancelled! Name contains blacklisted keyword: <code>{bl_kw}</code>",
                )
                return

        known_folders = {
            f.get("id")
            for f in (await seedr_client.list_contents("0")).get("folders", [])
        }
        folder_names = {title} if title else set()
        not_found_count = 0
        last_progress = ""
        last_prog_value = -1.0
        stall_count = 0

        while True:
            await sleep(3)
            stall_count += 1
            if stall_count >= 400:
                raise ValueError("Seedr cloud download stalled with no progress!")
            res = await seedr_client.list_contents("0")
            torrent = next(
                (
                    t
                    for t in res.get("torrents", [])
                    if t.get("id") == torrent_id
                    or t.get("user_torrent_id") == torrent_id
                ),
                None,
            )
            if torrent is not None:
                not_found_count = 0
                prog = float(torrent.get("progress", 0) or 0)
                if 0 < prog <= 1.0:
                    prog *= 100.0
                size_val = float(torrent.get("size", 0) or 0)
                dl_val = float(torrent.get("downloaded", 0) or 0)
                if size_val > 0 and dl_val > 0:
                    prog = max(prog, (dl_val / size_val) * 100.0)

                if prog != last_prog_value:
                    last_prog_value = prog
                    stall_count = 0
                name_str = torrent.get("name") or title or "Torrent"
                if torrent.get("name"):
                    folder_names.add(torrent["name"])
                is_bl, bl_kw = await check_blacklisted_keywords(
                    listener_dummy, name_str
                )
                if is_bl:
                    if torrent_id:
                        await seedr_client.delete("torrent", torrent_id)
                    await edit_message(
                        msg,
                        f"Task cancelled! Name contains blacklisted keyword: <code>{bl_kw}</code>",
                    )
                    return
                prog_str = (
                    f"<b><i>Seedr Cloud Download...</i></b>\n│\n"
                    f"┟ <b>Task Name</b> → <code>{escape(name_str)}</code>\n"
                    f"┠ <b>Progress</b> → <code>{round(prog, 2)}%</code>\n"
                    "┠ <b>In Mode</b> → Seedr Cloud\n"
                    f"┖ <b>Task By</b> → {tag}"
                )
                if prog_str != last_progress:
                    last_progress = prog_str
                    c_btn = ButtonMaker()
                    c_btn.data_button(
                        "🔄 Sync",
                        f"seedrlink sync {user_id} 0 {torrent_id or 0}",
                    )
                    c_btn.data_button(
                        "🚫 Cancel Task",
                        f"seedrlink cancel {user_id} 0 {torrent_id or 0}",
                    )
                    await edit_message(msg, prog_str, c_btn.build_menu(2))

            if torrent is None or float(torrent.get("progress", 0) or 0) >= 100:
                folder = _match_folder(
                    res.get("folders", []),
                    folder_names,
                    known_folders,
                    torrent is None,
                )

                if folder is not None:
                    folder_contents = await seedr_client.list_contents(folder["id"])
                    if folder_contents.get("files") or folder_contents.get("folders"):
                        folder_id = folder["id"]
                        break
            else:
                not_found_count += 1
                if not_found_count >= 36:
                    raise ValueError("Torrent not found on Seedr account!")

        contents, total_size = await _build_contents(seedr_client, folder_id)
        if not contents:
            raise ValueError("No downloadable files found in Seedr folder!")

        for item in contents:
            is_bl, bl_kw = await check_blacklisted_keywords(
                listener_dummy, item["filename"]
            )
            if is_bl:
                if torrent_id:
                    await seedr_client.delete("torrent", torrent_id)
                await _delete_seedr_folder(seedr_client, folder_id)
                await edit_message(
                    msg,
                    f"Task cancelled! Name contains blacklisted keyword: <code>{bl_kw}</code>",
                )
                return

        page_title = title or contents[0]["filename"]
        html_content = f"<h3>{escape(page_title)}</h3>"
        html_content += f"<p><b>Task Size:</b> {get_readable_file_size(total_size)}<br>"
        html_content += f"<b>Total Files:</b> {len(contents)}</p><ol>"

        for item in contents:
            fname = escape(item["filename"])
            furl = item["url"]
            fsize = get_readable_file_size(item["size"])
            html_content += (
                f"<li><a href='{furl}'>{fname}</a> (<code>{fsize}</code>)</li>"
            )
        html_content += "</ol>"

        page = await telegraph.create_page(title=page_title[:64], content=html_content)
        telegraph_path = page.get("path", "") if isinstance(page, dict) else ""
        telegraph_url = f"https://telegra.ph/{telegraph_path}" if telegraph_path else ""

        buttons = ButtonMaker()
        if len(contents) == 1:
            buttons.url_button("💾 Direct Download", contents[0]["url"])
        elif telegraph_url:
            buttons.url_button("🌐 View Telegraph Page", telegraph_url)
        else:
            buttons.url_button("Download Link", contents[0]["url"])

        buttons.data_button(
            "🗑 Delete",
            f"seedrlink del {user_id} {folder_id or 0} {torrent_id or 0}",
        )

        out_text = (
            f"<b><i>{escape(title or contents[0]['filename'])}</i></b>\n│\n"
            f"┟ <b>Task Size</b> → {get_readable_file_size(total_size)}\n"
            f"┠ <b>Time Taken</b> → {get_readable_time(time() - message.date.timestamp())}\n"
            "┠ <b>In Mode</b> → Seedr Cloud\n"
            f"┠ <b>Total Files</b> → {len(contents)}\n"
            f"┖ <b>Task By</b> → {tag}"
        )

        await edit_message(msg, out_text, buttons.build_menu(2))

    except Exception as e:
        LOGGER.error(f"SeedrLink error: {e}")
        if torrent_id:
            try:
                await seedr_client.delete("torrent", torrent_id)
            except Exception:
                pass
        await _delete_seedr_folder(seedr_client, folder_id)
        await edit_message(
            msg,
            "<i><b>〶 Seedr Link Stopped!</b></i>"
            "\n│"
            f"\n┟ <b>Due To</b> → {escape(str(e))}"
            f"\n┠ <b>Time Taken</b> → {get_readable_time(time() - message.date.timestamp())}"
            "\n┠ <b>In Mode</b> → Seedr Cloud"
            f"\n┖ <b>Task By</b> → {tag}",
        )


async def seedr_link_cb(client, query):
    data = query.data.split()
    action = data[1]
    target_user_id = int(data[2])
    user_id = query.from_user.id

    if user_id != target_user_id and not await CustomFilters.sudo("", query):
        await query.answer("You cannot interact with this task!", show_alert=True)
        return

    if action == "sync":
        await query.answer("Syncing progress...", show_alert=False)
        return

    if action in ("del", "cancel"):
        folder_id = data[3]
        torrent_id = data[4]
        msg_action = "Cancelling" if action == "cancel" else "Deleting"
        await query.answer(f"{msg_action} task from Seedr Cloud...", show_alert=False)
        email, password = _seedr_creds(target_user_id)
        sc = SeedrClient(email, password)
        try:
            await sc.login()
            if folder_id and folder_id != "0":
                await sc.delete("folder", folder_id)
            if torrent_id and torrent_id != "0":
                await sc.delete("torrent", torrent_id)
            alert_msg = (
                "Task Cancelled!" if action == "cancel" else "Deleted from Seedr Cloud!"
            )
            await query.answer(alert_msg, show_alert=True)
            await delete_message(query.message)
            if query.message.reply_to_message:
                await delete_message(query.message.reply_to_message)
        except Exception as e:
            await query.answer(f"Failed: {e}"[:180], show_alert=True)


async def _get_seedr_clean_details(user_id, message_or_query):
    user_dict = user_data.get(user_id, {})
    email = user_dict.get("SEEDR_EMAIL", "")
    password = user_dict.get("SEEDR_PASSWORD", "")
    is_global = False
    if not (email and password):
        if await CustomFilters.sudo("", message_or_query):
            email = Config.SEEDR_EMAIL
            password = Config.SEEDR_PASSWORD
            is_global = True

    return email, password, is_global


async def get_seedr_clean_menu(user_id, message_or_query):
    email, password, is_global = await _get_seedr_clean_details(
        user_id, message_or_query
    )

    if not (email and password):
        uset_cmd = (
            f"/{BotCommands.UserSetCommand[0]}"
            if isinstance(BotCommands.UserSetCommand, list)
            else f"/{BotCommands.UserSetCommand}"
        )
        return (
            "<b>Seedr credentials not configured!</b>\n"
            f"Please set <code>SEEDR_EMAIL</code> and <code>SEEDR_PASSWORD</code> in {uset_cmd} to manage your personal Seedr cloud storage.",
            None,
        )

    try:
        sc = SeedrClient(email, password)
        await sc.login()
        res = await sc.list_contents("0")
    except Exception as e:
        return f"<b>Seedr Login Failed:</b> <code>{escape(str(e))}</code>", None

    if not isinstance(res, dict):
        return "<b>Failed to fetch Seedr contents!</b>", None

    space_max, space_used = await sc.get_space()
    torrents = res.get("torrents", [])
    folders = res.get("folders", [])

    account_type = "Global Shared Account" if is_global else "Personal User Account"
    text = (
        f"⌬ <b><u>Seedr Cloud Storage Manager</u></b>\n"
        f"│\n"
        f"┟ <b>Account</b> → {account_type}\n"
        f"┠ <b>Space Used</b> → <code>{get_readable_file_size(space_used)} / {get_readable_file_size(space_max)}</code>\n"
        f"┠ <b>Torrents</b> → <code>{len(torrents)}</code>\n"
        f"┖ <b>Folders</b> → <code>{len(folders)}</code>\n\n"
    )

    buttons = ButtonMaker()
    has_items = False

    if torrents:
        text += "〶 <b>Torrents:</b>\n"
        for t in torrents:
            t_id = t.get("id") or t.get("user_torrent_id")
            name = t.get("name") or t.get("title") or f"Torrent #{t_id}"
            size = get_readable_file_size(t.get("size", 0))
            text += f"• <code>{escape(name)}</code> ({size})\n"
            buttons.data_button(f"❌ {name[:20]}", f"seedrclean del_t {user_id} {t_id}")
            has_items = True

    if folders:
        if torrents:
            text += "\n"
        text += "〶 <b>Folders:</b>\n"
        for f in folders:
            f_id = f.get("id")
            name = f.get("name") or f"Folder #{f_id}"
            size = get_readable_file_size(f.get("size", 0))
            text += f"• <code>{escape(name)}</code> ({size})\n"
            buttons.data_button(f"❌ {name[:20]}", f"seedrclean del_f {user_id} {f_id}")
            has_items = True

    if not has_items:
        text += "<i>Seedr cloud storage is currently empty!</i>"
    else:
        buttons.data_button(
            "🗑️ Clear All", f"seedrclean clear_all {user_id}", position="footer"
        )

    buttons.data_button(
        "🔄 Refresh", f"seedrclean refresh {user_id}", position="footer"
    )
    buttons.data_button("✖️ Close", f"seedrclean close {user_id}", position="footer")

    return text, buttons.build_menu(2)


@new_task
async def seedr_clean(client, message):
    if Config.DISABLE_SEEDR:
        await send_message(message, "Seedr is currently disabled by the Bot Owner.")
        return
    user_id = message.from_user.id
    msg_text, buttons = await get_seedr_clean_menu(user_id, message)
    await send_message(message, msg_text, buttons)


async def seedr_clean_cb(client, query):
    data = query.data.split()
    action = data[1]
    target_user_id = int(data[2])
    user_id = query.from_user.id

    if user_id != target_user_id and not await CustomFilters.sudo("", query):
        await query.answer("You cannot interact with this menu!", show_alert=True)
        return

    if action == "close":
        await query.answer()
        await delete_message(query.message)
        return

    email, password, _ = await _get_seedr_clean_details(target_user_id, query)

    if not (email and password):
        await query.answer("Seedr credentials missing!", show_alert=True)
        return

    sc = SeedrClient(email, password)

    if action == "clear_all":
        await query.answer("Clearing all Seedr storage...", show_alert=False)
        try:
            t_c, f_c = await clear_seedr_account(email, password)
            await query.answer(
                f"Removed {t_c} torrent(s) and {f_c} folder(s)!", show_alert=True
            )
        except Exception as e:
            await query.answer(f"Error: {e}"[:180], show_alert=True)
    elif action in ("del_t", "del_f"):
        item_id = data[3]
        item_type = "torrent" if action == "del_t" else "folder"
        await query.answer(f"Deleting {item_type}...", show_alert=False)
        try:
            await sc.login()
            await sc.delete(item_type, item_id)
            await query.answer(f"Deleted {item_type} successfully!", show_alert=False)
        except Exception as e:
            await query.answer(f"Failed to delete: {e}"[:180], show_alert=True)
    elif action == "refresh":
        await query.answer("Refreshing...", show_alert=False)

    msg_text, buttons = await get_seedr_clean_menu(target_user_id, query)
    await edit_message(query.message, msg_text, buttons)
