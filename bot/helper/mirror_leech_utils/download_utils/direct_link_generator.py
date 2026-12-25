from cloudscraper import create_scraper
from functools import lru_cache
from hashlib import sha256
from http.cookiejar import MozillaCookieJar
from json import loads
from lxml.etree import HTML
from os import path as ospath
from re import findall, match, search, sub
from niquests import Session, post, get
from niquests.adapters import HTTPAdapter
from time import sleep, time
from urllib.parse import parse_qs, quote, urlencode, urlparse
from niquests.packages.urllib3.util.retry import Retry
from uuid import uuid4
from base64 import b64decode, b64encode, urlsafe_b64encode
from curl_cffi import Session as CurlSession

from ....core.config_manager import Config
from ...ext_utils.exceptions import DirectDownloadLinkException
from ...ext_utils.help_messages import PASSWORD_ERROR_MESSAGE
from ...ext_utils.links_utils import is_share_link
from ...ext_utils.status_utils import get_readable_file_size, speed_string_to_bytes
from .url_shortener_bypass import bypass_shortener, is_url_shortener

user_agent = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:122.0) Gecko/20100101 Firefox/122.0"
)

debrid_link_supported_sites = [
    "1fichier.com",
    "anonfiles.com",
    "bayfiles.com",
    "clicknupload.link",
    "clicknupload.org",
    "clicknupload.co",
    "clicknupload.cc",
    "clicknupload.download",
    "clicknupload.club",
    "dailyuploads.net",
    "ddl.to",
    "ddownload.com",
    "ddownload.link",
    "drop.download",
    "dropbox.com",
    "dropboxusercontent.com",
    "easyupload.io",
    "emload.com",
    "file.al",
    "fileaxa.com",
    "filecat.net",
    "filedot.to",
    "filedot.xyz",
    "filextras.com",
    "filer.net",
    "filespace.com",
    "filestore.me",
    "gigapeta.com",
    "gofile.io",
    "hexupload.net",
    "hitfile.net",
    "hulkshare.com",
    "isra.cloud",
    "katfile.com",
    "kshared.com",
    "mediafire.com",
    "mega.nz",
    "mega.co.nz",
    "mexashare.com",
    "mixdrop.co",
    "mixdrop.to",
    "mixdrop.sx",
    "mixdrop.club",
    "modsbase.com",
    "nelion.me",
    "pixeldrain.com",
    "prefiles.com",
    "racaty.net",
    "rapidgator.net",
    "rapidgator.asia",
    "rg.to",
    "scribd.com",
    "send.cm",
    "sharemods.com",
    "silkfiles.com",
    "soundcloud.com",
    "streamtape.com",
    "terabox.com",
    "teraboxapp.com",
    "tezfiles.com",
    "turb.cc",
    "turb.to",
    "turbobit.net",
    "turbobit.cc",
    "turbobit.pw",
    "turbobit.online",
    "turbobit.ru",
    "turbobit.live",
    "trubobit.com",
    "turboblt.co",
    "uloz.to",
    "ulozto.net",
    "ulozto.sk",
    "ulozto.cz",
    "upload.ee",
    "uploadhaven.com",
    "up-4ever.com",
    "up-4ever.net",
    "uptobox.com",
    "uptobox.fr",
    "uptobox.eu",
    "uptobox.link",
    "uptostream.com",
    "uptostream.fr",
    "uptostream.eu",
    "uptostream.link",
    "upvid.pro",
    "upvid.live",
    "upvid.host",
    "upvid.biz",
    "upvid.cloud",
    "uqload.com",
    "uqload.co",
    "uqload.io",
    "userload.co",
    "usersdrive.com",
    "vidoza.net",
    "voe.sx",
    "voe-unblock.com",
    "voeunblock1.com",
    "voeunblock2.com",
    "voeunblock3.com",
    "voeunbl0ck.com",
    "voeunblck.com",
    "voeunblk.com",
    "voe-un-block.com",
    "voeun-block.net",
    "workupload.com",
    "world-bytez.com",
    "worldbytez.com",
    "world-files.com",
    "wupfile.com",
    "zippyshare.com",
]


def direct_link_generator(link, collect_servers=False):
    """direct links generator"""
    domain = urlparse(link).hostname
    if not domain:
        raise DirectDownloadLinkException("ERROR: Invalid URL")
    elif is_url_shortener(domain):
        resolved = bypass_shortener(link)
        try:
            return direct_link_generator(resolved, collect_servers=collect_servers)
        except DirectDownloadLinkException as e:
            if str(e).startswith("ERROR: No Direct link function found"):
                return resolved
            if collect_servers and resolved.startswith(("http://", "https://")):
                return {
                    "_link_only": True,
                    "source": "Bypassed Link",
                    "title": "",
                    "note": str(e),
                    "links": [("Open Resolved Link", resolved)],
                }
            raise
    elif Config.DEBRID_LINK_API and any(
        x in domain for x in debrid_link_supported_sites
    ):
        return debrid_link(link)
    elif "yadi.sk" in link or "disk.yandex." in link:
        return yandex_disk(link)
    elif any(x in domain for x in ("buzzheavier.com", "bzzhr.co", "bzzhr.to")):
        return buzzheavier(link)
    elif any(x in domain for x in ("gdflix", "gdlink.dev")):
        return gdflix(link, collect_servers=collect_servers)
    elif any(x in domain for x in ("drivenext", "apexes.workers.dev")):
        return drivenext(link, collect_servers=collect_servers)
    elif "hubdrive" in domain:
        return hubdrive(link, collect_servers=collect_servers)
    elif "hubcloud" in domain:
        return hubcloud(link, collect_servers=collect_servers)
    elif "devuploads" in domain:
        return devuploads(link)
    elif "lulacloud.com" in domain:
        return lulacloud(link)
    elif "uploadhaven" in domain:
        return uploadhaven(link)
    elif any(x in domain for x in ("fuckingfast.co", "fuckingfast.net")):
        return fuckingfast_dl(link)
    elif "mediafile.cc" in domain:
        return mediafile(link)
    elif "mediafire.com" in domain:
        return mediafire(link)
    elif "osdn.net" in domain:
        return osdn(link)
    elif "sourceforge.net" in domain:
        return sourceforge(link)
    elif "androidfilehost.com" in domain:
        return androidfilehost(link, collect_servers=collect_servers)
    elif "github.com" in domain:
        return github(link)
    elif "transfer.it" in domain:
        return transfer_it(link)
    elif "hxfile.co" in domain:
        return hxfile(link)
    elif "1drv.ms" in domain:
        return onedrive(link)
    elif any(
        x in domain
        for x in [
            "pixeldrain.com",
            "pixeldrain.net",
            "pixeldra.in",
            "pixeldrain.nl",
            "pixeldrain.biz",
            "pixeldrain.tech",
            "pixeldrain.dev",
        ]
    ):
        return pixeldrain(link)
    elif "racaty" in domain:
        return racaty(link)
    elif "1fichier.com" in domain:
        return fichier(link)
    elif "solidfiles.com" in domain:
        return solidfiles(link)
    elif "krakenfiles.com" in domain:
        return krakenfiles(link)
    elif "upload.ee" in domain:
        return uploadee(link)
    elif "gofile.io" in domain:
        return gofile(link)
    elif "send.cm" in domain:
        return send_cm(link)
    elif "tmpsend.com" in domain:
        return tmpsend(link)
    elif "easyupload.io" in domain:
        return easyupload(link)
    elif "streamvid.net" in domain:
        return streamvid(link)
    elif "shrdsk.me" in domain:
        return shrdsk(link)
    elif any(x in domain for x in ("u.pcloud.link", "e.pcloud.link", "e.ploud.link")):
        return pcloud(link)
    elif "qiwi.gg" in domain:
        return qiwi(link)
    elif "mp4upload.com" in domain:
        return mp4upload(link)
    elif "berkasdrive.com" in domain:
        return berkasdrive(link)
    elif "swisstransfer.com" in domain:
        return swisstransfer(link)
    elif "instagram.com" in domain:
        return instagram(link)
    elif any(x in domain for x in ["akmfiles.com", "akmfls.xyz"]):
        return akmfiles(link)
    elif any(
        x in domain
        for x in [
            "dood.watch",
            "doodstream.com",
            "dood.to",
            "dood.so",
            "dood.cx",
            "dood.la",
            "dood.ws",
            "dood.sh",
            "doodstream.co",
            "dood.pm",
            "dood.wf",
            "dood.re",
            "dood.video",
            "dooood.com",
            "dood.yt",
            "doods.yt",
            "dood.stream",
            "doods.pro",
            "ds2play.com",
            "d0o0d.com",
            "ds2video.com",
            "do0od.com",
            "d000d.com",
        ]
    ):
        return doods(link)
    elif any(
        x in domain
        for x in [
            "streamtape.com",
            "streamtape.co",
            "streamtape.cc",
            "streamtape.to",
            "streamtape.net",
            "streamta.pe",
            "streamtape.xyz",
        ]
    ):
        return streamtape(link)
    elif any(x in domain for x in ["wetransfer.com", "we.tl"]):
        return wetransfer(link)
    elif any(
        x in domain
        for x in [
            "terabox.com",
            "nephobox.com",
            "4funbox.com",
            "mirrobox.com",
            "momerybox.com",
            "teraboxapp.com",
            "1024tera.com",
            "terabox.app",
            "gibibox.com",
            "goaibox.com",
            "terasharelink.com",
            "teraboxlink.com",
            "freeterabox.com",
            "1024terabox.com",
            "teraboxshare.com",
            "terafileshare.com",
            "terabox.club",
        ]
    ):
        return terabox(link, collect_servers=collect_servers)
    elif any(
        x in domain
        for x in [
            "filelions.co",
            "filelions.site",
            "filelions.live",
            "filelions.to",
            "mycloudz.cc",
            "cabecabean.lol",
            "filelions.online",
            "embedwish.com",
            "kitabmarkaz.xyz",
            "wishfast.top",
            "streamwish.to",
            "kissmovies.net",
        ]
    ):
        return filelions_and_streamwish(link)
    elif any(x in domain for x in ["streamhub.ink", "streamhub.to"]):
        return streamhub(link)
    elif any(
        x in domain
        for x in [
            "linkbox.to",
            "lbx.to",
            "teltobx.net",
            "telbx.net",
            "linkbox.cloud",
        ]
    ):
        return linkBox(link)
    elif is_share_link(link):
        if "filepress" in domain or "filebee" in domain:
            return filepress(link, collect_servers=collect_servers)
        return sharer_scraper(link)
    elif any(
        x in domain
        for x in [
            "anonfiles.com",
            "zippyshare.com",
            "letsupload.io",
            "hotfile.io",
            "bayfiles.com",
            "megaupload.nz",
            "letsupload.cc",
            "filechan.org",
            "myfile.is",
            "vshare.is",
            "rapidshare.nu",
            "lolabits.se",
            "openload.cc",
            "share-online.is",
            "upvid.cc",
            "uptobox.com",
            "uptobox.fr",
        ]
    ):
        raise DirectDownloadLinkException(f"ERROR: R.I.P {domain}")
    else:
        raise DirectDownloadLinkException(f"No Direct link function found for {link}")


def get_captcha_token(session, params):
    recaptcha_api = "https://www.google.com/recaptcha/api2"
    res = session.get(f"{recaptcha_api}/anchor", params=params)
    anchor_html = HTML(res.text)
    if not (anchor_token := anchor_html.xpath('//input[@id="recaptcha-token"]/@value')):
        return None
    params["c"] = anchor_token[0]
    params["reason"] = "q"
    res = session.post(f"{recaptcha_api}/reload", params=params)
    if token := findall(r'"rresp","(.*?)"', res.text):
        return token[0]


def androidfilehost(url, collect_servers=False):
    parsed = urlparse(url.strip())
    if parsed.path.startswith("/dl/"):
        return url.strip()
    qs = parse_qs(parsed.query)
    fid = (qs.get("fid") or [""])[0].strip()
    if not fid:
        if "flid" in qs:
            raise DirectDownloadLinkException(
                "ERROR: AndroidFileHost folder links (flid) are not supported"
            )
        raise DirectDownloadLinkException("ERROR: AndroidFileHost fid not found")
    page_url = f"https://androidfilehost.com/?fid={fid}"
    with CurlSession(impersonate="chrome") as session:
        try:
            page_res = session.get(page_url, allow_redirects=True, timeout=20)
            page_tree = HTML(page_res.text)
            title = (
                (
                    page_tree.xpath("//input[@id='filename']/@value")
                    or page_tree.xpath("//title/text()")
                    or [fid]
                )[0]
                .split("|")[0]
                .strip()
            )
            resp = {}
            for attempt in range(2):
                m_resp = session.post(
                    "https://androidfilehost.com/libs/otf/mirrors.otf.php",
                    data={
                        "submit": "submit",
                        "action": "getdownloadmirrors",
                        "fid": fid,
                    },
                    headers={
                        "Referer": page_url,
                        "Origin": "https://androidfilehost.com",
                        "X-MOD-SBB-CTYPE": "xhr",
                        "X-Requested-With": "XMLHttpRequest",
                    },
                    timeout=20,
                )
                if m_resp.text and m_resp.text.strip():
                    resp = m_resp.json()
                    break
                if attempt == 0:
                    sleep(1.5)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        options = [
            {
                "label": (m.get("name") or m.get("abbrev") or "Mirror").strip()[:40],
                "url": m["url"],
                "kind": "direct",
            }
            for m in resp.get("MIRRORS", [])
            if m.get("url", "").startswith("http")
            and str(m.get("mirror_status", "1")) == "1"
        ]
        if collect_servers and len(options) > 1:
            return {
                "_server_select": True,
                "source": "AndroidFileHost",
                "title": title,
                "original_url": page_url,
                "options": options,
            }
        if durl := _first_alive(session, [o["url"] for o in options]):
            return durl
    raise DirectDownloadLinkException("ERROR: File Not Found or No Mirrors Available")


def sourceforge(url):
    if not url.rstrip("/").endswith("/download"):
        url = f"{url.rstrip('/')}/download"
    with CurlSession(impersonate="chrome") as session:
        res = session.get(url, headers={"Referer": url.rsplit("/", 2)[0] + "/"})
        meta = [
            x
            for x in HTML(res.text).xpath("//meta[@http-equiv]/@content")
            if "url=http" in x
        ]
        if not meta:
            raise DirectDownloadLinkException("ERROR: File Not Found")
        res = session.get(
            meta[0].split("url=", 1)[1],
            headers={"Referer": url},
            allow_redirects=False,
        )
    if not (durl := res.headers.get("location", "")):
        raise DirectDownloadLinkException("ERROR: File Not Found")
    return durl


def _transfer_it_node_name(node):
    try:
        from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

        k = node["k"].replace("-", "+").replace("_", "/") + "=="
        kb = b64decode(k)
        key = (
            bytes(a ^ b for a, b in zip(kb[:16], kb[16:32]))
            if len(kb) >= 32
            else kb[:16]
        )
        ab = b64decode(node["a"].replace("-", "+").replace("_", "/") + "==")
        raw = (
            Cipher(algorithms.AES(key), modes.CBC(b"\x00" * 16))
            .decryptor()
            .update(ab)
            .rstrip(b"\x00")
        )
        if raw.startswith(b"MEGA{"):
            return loads(raw[4:].decode("utf-8", "ignore")).get("n", "")
    except Exception:
        pass
    return ""


def transfer_it(url):
    xh = urlparse(url).path.rstrip("/").rsplit("/", 1)[-1]
    api = "https://g.api.mega.co.nz/cs"
    with CurlSession(impersonate="chrome") as session:
        try:
            info = session.post(
                api, params={"x": xh}, json=[{"a": "xi", "xh": xh}]
            ).json()[0]
            if not isinstance(info, dict) or "size" not in info:
                raise ValueError("Invalid transfer metadata")
            name = ""
            if raw_t := info.get("t"):
                name = b64decode(
                    raw_t.replace("-", "+").replace("_", "/") + "=="
                ).decode()
            if info["size"][1] == 1:
                nodes = session.post(
                    api, params={"x": xh}, json=[{"a": "f", "c": 1, "r": 1}]
                ).json()[0]["f"]
                node = next(n for n in nodes if not n["t"])
                handle = node["h"]
                if not name:
                    name = _transfer_it_node_name(node) or f"{xh}_{handle}"
            else:
                handle = info["z"]
                name = f"{xh}{handle}.zip"
        except Exception as e:
            raise DirectDownloadLinkException(
                "ERROR: File Expired or File Not Found"
            ) from e
        res = session.get(
            f"https://bt7.api.mega.co.nz/cs/g?x={xh}&n={handle}&fn={quote(name)}",
            headers={"Referer": "https://transfer.it/"},
            allow_redirects=False,
        )
    if "userstorage" not in (durl := res.headers.get("location", "")):
        raise DirectDownloadLinkException("ERROR: File Expired or File Not Found")
    return durl


def _clean_server_label(text, fallback_url):
    label = " ".join((text or "").split())
    if label.lower().startswith("download "):
        label = label[9:].strip()
    if label.startswith("[") and label.endswith("]") and len(label) > 2:
        label = label[1:-1].strip()
    if not label:
        label = _mirror_label(fallback_url)
    return label[:40]


def _hubcloud_server_options(session, url):
    title = ""
    items = []
    try:
        tree = HTML(session.get(url).text)
        if t := tree.xpath("//title/text()"):
            title = t[0].split("|")[-1].strip()
        if gen := tree.xpath("//a[@id='download']/@href"):
            tree = HTML(session.get(gen[0]).text)
            if not title and (t := tree.xpath("//title/text()")):
                title = t[0].split("|")[-1].strip()
        for anchor in tree.xpath("//a[contains(@class, 'btn-lg')]"):
            href = (anchor.get("href") or "").strip()
            if not href.startswith("http") or "vdplay" in href:
                continue
            label = _clean_server_label("".join(anchor.itertext()), href)
            if any(
                skip in label.lower()
                for skip in ("watch online", "stream online", "play online")
            ):
                continue
            items.append((href, label))
    except Exception:
        return [], title
    return items, title


def _hubcloud_links(session, url):
    items, _ = _hubcloud_server_options(session, url)
    return [href for href, _ in items]


def _hubcloud_tbox(session, zd_url):
    try:
        rz = session.get(zd_url, allow_redirects=True, timeout=20)
        if not (m := search(r"T\s*=\s*[\"']([^\"']+)[\"']", rz.text)):
            return ""
        base = rz.url.split("/drive/zd/", 1)[0]
        api = session.get(
            f"{base}/drive/zd/api.php",
            params={"t": m.group(1)},
            timeout=20,
        ).json()
        if api.get("state") != "ready":
            return ""
        links = api.get("links") or ([api["link"]] if api.get("link") else [])
        if len(links) == 1:
            return links[0]
    except Exception:
        pass
    return ""


def _first_alive(session, links, with_kind=False):
    tbox_links = []
    for durl in links:
        try:
            if any(x in durl for x in ("/tg/go", "telegram.me/", "t.me/")):
                continue
            if "/drive/zd/" in durl:
                tbox_links.append(durl)
                continue
            if "bzzhr.co" in durl:
                out = buzzheavier(durl)
                return (out, False) if with_kind else out
            if any(x in durl for x in ("fuckingfast.co", "fuckingfast.net")):
                durl = fuckingfast_dl(durl)
            if "pixeldrain" in durl and "/u/" in durl:
                durl = pixeldrain(durl)
            if "transfer.it" in durl:
                durl = transfer_it(durl)
            res = session.head(durl, allow_redirects=True, timeout=20)
            if inner := parse_qs(urlparse(res.url).query).get("link"):
                durl = inner[0]
                res = session.head(durl, allow_redirects=True, timeout=20)
            if res.status_code in (403, 405):
                res = session.get(
                    durl,
                    headers={"Range": "bytes=0-0"},
                    allow_redirects=True,
                    stream=True,
                    timeout=20,
                )
                res.close()
            ct = res.headers.get("content-type", "").lower()
            if res.status_code < 400 and "text/html" not in ct:
                return (durl, False) if with_kind else durl
        except Exception:
            continue
    for zd_url in tbox_links:
        if durl := _hubcloud_tbox(session, zd_url):
            return (durl, True) if with_kind else durl
    return ("", False) if with_kind else ""


def _mirror_label(url):
    low = url.lower()
    if "/drive/zd/" in low:
        return "TBOX (ZIP)"
    if "r2.cloudflarestorage.com" in low or ".r2.dev" in low:
        return "Cloud R2"
    if "pixeldrain" in low:
        return "PixelDrain"
    if "fuckingfast" in low:
        return "FuckingFast"
    if "bzzhr." in low or "buzzheavier" in low:
        return "Buzzheavier"
    if "transfer.it" in low:
        return "transfer.it (MEGA)"
    if "gofile.io" in low or "goflix." in low:
        return "GoFile"
    if "workers.dev" in low:
        return "Fast Cloud"
    if "instadl" in low or "instant" in low:
        return "Instant DL"
    host = (urlparse(url).hostname or "Mirror").removeprefix("www.")
    return host[:32]


def _extract_extra_links(items):
    extras = []
    seen = set()
    for entry in items:
        durl = entry[0] if isinstance(entry, tuple) else entry
        if not durl or durl in seen:
            continue
        if any(x in durl for x in ("/tg/go", "telegram.me/", "t.me/", "filesgram.")):
            seen.add(durl)
            extras.append(("Telegram File", durl))
    return extras


def _build_mirror_options(links):
    options = []
    seen = set()
    for entry in links:
        if isinstance(entry, tuple):
            durl, custom_label = entry
        else:
            durl, custom_label = entry, ""
        if (
            not durl
            or durl in seen
            or any(x in durl for x in ("/tg/go", "telegram.me/", "t.me/"))
        ):
            continue
        seen.add(durl)
        low = durl.lower()
        if "/drive/zd/" in low:
            kind = "hubcloud_tbox"
        elif "bzzhr.co" in low:
            kind = "buzzheavier"
        elif any(x in low for x in ("fuckingfast.co", "fuckingfast.net")):
            kind = "fuckingfast"
        elif "pixeldrain" in low and "/u/" in low:
            kind = "pixeldrain"
        elif "transfer.it" in low:
            kind = "transferit"
        elif "gofile.io" in low:
            kind = "gofile"
        elif "goflix." in low:
            kind = "gdflix_goflix"
        else:
            kind = "direct"
        options.append(
            {
                "label": custom_label or _mirror_label(durl),
                "url": durl,
                "kind": kind,
            }
        )
    return options


def hubcloud(url, collect_servers=False):
    with CurlSession(impersonate="chrome") as session:
        if "/packs/" in url:
            res = session.get(url, allow_redirects=True, timeout=20)
            match_data = search(
                r"const\s+packData\s*=\s*JSON\.parse\(`([^`]+)`\);", res.text
            )
            if not match_data:
                raise DirectDownloadLinkException(
                    "ERROR: Could not parse HubCloud pack data"
                )
            try:
                data = loads(match_data.group(1))
            except Exception as e:
                raise DirectDownloadLinkException(
                    f"ERROR: Invalid HubCloud pack JSON: {e}"
                ) from e
            files = data.get("files", [])
            if not files:
                raise DirectDownloadLinkException(
                    "ERROR: No files found in HubCloud pack"
                )
            parsed = urlparse(res.url)
            host = f"{parsed.scheme}://{parsed.netloc}"
            pack_info = data.get("pack", {})
            details = {
                "contents": [],
                "title": pack_info.get("pack_name")
                or pack_info.get("slug")
                or "HubCloud Pack",
                "total_size": 0,
            }
            for item in files:
                share_id = item.get("share_id")
                if not share_id:
                    continue
                durl, is_tbox = _first_alive(
                    session,
                    _hubcloud_links(session, f"{host}/drive/{share_id}"),
                    with_kind=True,
                )
                if not durl:
                    continue
                fname = item.get("file_name", "Untitled").strip()
                if is_tbox and not fname.lower().endswith(".zip"):
                    fname += ".zip"
                details["contents"].append(
                    {
                        "path": "",
                        "filename": fname,
                        "url": durl,
                    }
                )
                details["total_size"] += int(item.get("file_size") or 0)
            if not details["contents"]:
                raise DirectDownloadLinkException(
                    "ERROR: No files could be resolved in pack"
                )
            return details
        if collect_servers:
            items, page_title = _hubcloud_server_options(session, url)
            options = _build_mirror_options(items)
            extra_links = _extract_extra_links(items)
            if len(options) > 1 or (options and extra_links):
                return {
                    "_server_select": True,
                    "source": "HubCloud",
                    "title": page_title
                    or urlparse(url).path.rstrip("/").rsplit("/", 1)[-1],
                    "original_url": url,
                    "options": options,
                    "extra_links": extra_links,
                }
            if durl := _first_alive(session, [href for href, _ in items]):
                return durl
        elif durl := _first_alive(session, _hubcloud_links(session, url)):
            return durl
    raise DirectDownloadLinkException("ERROR: File Not Found or Expired")


def hubdrive(url, collect_servers=False):
    parsed = urlparse(url)
    file_id = parsed.path.rstrip("/").rsplit("/", 1)[-1]
    host = f"{parsed.scheme}://{parsed.netloc}"
    links = []
    with CurlSession(impersonate="chrome") as session:
        tree = HTML(session.get(url).text)
        if "/packs/" in url:
            details = {
                "contents": [],
                "title": (tree.xpath("//title/text()") or [""])[0]
                .split("|")[-1]
                .strip(),
                "total_size": 0,
            }
            for row in tree.xpath("//div[contains(@class, 'pack-clean-file')]"):
                name = row.xpath(".//div[contains(@class, 'pack-clean-title')]/text()")
                size = row.xpath(".//div[contains(@class, 'pack-clean-size')]/text()")
                item = row.xpath(".//a[contains(@class, 'pack-clean-link')]/@href")
                if not name or not item:
                    continue
                try:
                    resolved = hubdrive(f"{host}{item[0]}")
                except DirectDownloadLinkException:
                    continue
                details["contents"].append(
                    {
                        "path": "",
                        "filename": name[0].strip(),
                        "url": resolved,
                    }
                )
                details["total_size"] += speed_string_to_bytes(
                    size[0].strip() if size else "0b"
                )
            if not details["contents"]:
                raise DirectDownloadLinkException("ERROR: No files found in pack")
            return details
        try:
            res = session.post(
                f"{host}/ajax.php?ajax=direct-download",
                data={"id": file_id},
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": url},
            )
            if gd := res.json().get("data", {}).get("gd"):
                links.append(gd)
        except Exception:
            pass
        labeled = [(gd, "Direct / Instant DL") for gd in links]
        if mirror := tree.xpath("//a[contains(@href, 'hubcloud')]/@href"):
            hc_items, _ = _hubcloud_server_options(session, mirror[0])
            labeled += hc_items
            links += [href for href, _ in hc_items]
        if collect_servers:
            options = _build_mirror_options(labeled)
            extra_links = _extract_extra_links(labeled)
            if len(options) > 1 or (options and extra_links):
                title = (tree.xpath("//title/text()") or [""])[0].split("|")[
                    -1
                ].strip() or file_id
                return {
                    "_server_select": True,
                    "source": "HubDrive",
                    "title": title,
                    "original_url": url,
                    "options": options,
                    "extra_links": extra_links,
                }
        if durl := _first_alive(session, links):
            return durl
    raise DirectDownloadLinkException("ERROR: File Not Found or Expired")


def gdflix(url, collect_servers=False):
    def _alive(session, durl):
        if not durl or not durl.startswith("http"):
            return ""
        durl = durl.replace(" ", "%20")
        try:
            r = session.head(durl, allow_redirects=True, timeout=15)
            if r.status_code in (403, 405):
                r = session.get(
                    durl,
                    headers={"Range": "bytes=0-0"},
                    allow_redirects=True,
                    stream=True,
                    timeout=15,
                )
                r.close()
            ct = r.headers.get("content-type", "").lower()
            if (
                r.status_code < 400
                and "text/html" not in ct
                and "application/json" not in ct
                and "text/plain" not in ct
            ):
                return durl
        except Exception:
            pass
        return ""

    with CurlSession(impersonate="chrome") as session:
        res = session.get(url, allow_redirects=True, timeout=20)
        tree = HTML(res.text)
        host = f"{urlparse(res.url).scheme}://{urlparse(res.url).netloc}"
        if "/pack/" in url:
            details = {
                "contents": [],
                "title": (tree.xpath("//title/text()") or [""])[0]
                .split("|")[-1]
                .strip(),
                "total_size": 0,
            }
            for link in tree.xpath("//a[starts-with(@href, '/file/')]"):
                name, _, size = " ".join(link.itertext()).strip().rpartition("[")
                try:
                    resolved = gdflix(f"{host}{link.attrib['href']}")
                except DirectDownloadLinkException:
                    continue
                if isinstance(resolved, dict):
                    if not resolved.get("contents"):
                        continue
                    item_url = resolved["contents"][0]["url"]
                    if not details.get("header") and resolved.get("header"):
                        details["header"] = resolved["header"]
                elif isinstance(resolved, tuple):
                    item_url, hdr = resolved
                    if not details.get("header") and hdr:
                        details["header"] = hdr
                else:
                    item_url = resolved
                details["contents"].append(
                    {
                        "path": "",
                        "filename": name.strip(),
                        "url": item_url,
                    }
                )
                details["total_size"] += speed_string_to_bytes(size.strip("] "))
            if not details["contents"]:
                raise DirectDownloadLinkException("ERROR: No files found in pack")
            return details
        title = (tree.xpath("//title/text()") or [""])[0].split("|", 1)[-1].strip()
        if collect_servers:
            options = []
            seen = set()
            for sel, label, kind in (
                (
                    "//a[contains(@href, 'instant') or contains(@href, 'instadl') or contains(., 'Instant DL')]/@href",
                    "Instant DL",
                    "gdflix_instant",
                ),
                (
                    "//a[contains(@href, '/cloud/')]/@href",
                    "Fast Cloud",
                    "gdflix_cloud",
                ),
                ("//a[contains(@href, '.r2.dev')]/@href", "Cloud R2", "gdflix_r2"),
                (
                    "//a[contains(@href, 'pixeldrain.')]/@href",
                    "PixelDrain",
                    "pixeldrain",
                ),
                ("//a[contains(@href, 'gofile.io')]/@href", "GoFile", "gofile"),
                (
                    "//a[contains(@href, 'goflix.')]/@href",
                    "GoFile (Multiup)",
                    "gdflix_goflix",
                ),
            ):
                for href in tree.xpath(sel):
                    full = href if href.startswith("http") else f"{host}{href}"
                    if full in seen:
                        continue
                    seen.add(full)
                    opt = {"label": label, "url": full, "kind": kind}
                    if kind == "gdflix_r2" and title:
                        opt["title"] = title
                    options.append(opt)
            if len(options) > 1:
                extra_links = []
                for tg in tree.xpath(
                    "//a[contains(@href, 'filesgram.') or (contains(@href, 't.me/') and contains(., 'Telegram File'))]/@href"
                ):
                    if tg.startswith("http") and all(tg != u for _, u in extra_links):
                        extra_links.append(("Telegram File", tg))
                return {
                    "_server_select": True,
                    "source": "GDFlix",
                    "title": title or urlparse(url).path.rstrip("/").rsplit("/", 1)[-1],
                    "original_url": url,
                    "options": options,
                    "extra_links": extra_links,
                }
        if instant := tree.xpath(
            "//a[contains(@href, 'instant') or contains(@href, 'instadl') or contains(., 'Instant DL')]/@href"
        ):
            try:
                ir = session.get(instant[0], allow_redirects=False, timeout=15)
                if loc := ir.headers.get("location", "").strip():
                    durl = (parse_qs(urlparse(loc).query).get("url") or [loc])[0]
                    if valid := _alive(session, durl):
                        return valid
            except Exception:
                pass
        for cloud in tree.xpath("//a[contains(@href, '/cloud/')]/@href"):
            try:
                cu = cloud if cloud.startswith("http") else f"{host}{cloud}"
                cr = session.get(cu, allow_redirects=True, timeout=20)
                for btn in HTML(cr.text).xpath(
                    "//a[contains(., 'Cloud Resume Download') or contains(@class, 'btn')]/@href"
                ):
                    if valid := _alive(session, btn):
                        return valid
            except Exception:
                continue
        for r2 in tree.xpath("//a[contains(@href, '.r2.dev')]/@href"):
            if valid := _alive(session, r2):
                title = (
                    (tree.xpath("//title/text()") or [""])[0].split("|", 1)[-1].strip()
                )
                if (
                    title
                    and "." in title
                    and not urlparse(valid)
                    .path.rsplit("/", 1)[-1]
                    .endswith(title.rsplit(".", 1)[-1])
                ):
                    size = 0
                    try:
                        hr = session.head(valid, allow_redirects=True, timeout=15)
                        if cl := hr.headers.get("content-length"):
                            size = int(cl)
                    except Exception:
                        pass
                    return {
                        "contents": [{"path": "", "filename": title, "url": valid}],
                        "title": title,
                        "total_size": size,
                    }
                return valid
        for pd in tree.xpath("//a[contains(@href, 'pixeldrain.')]/@href"):
            try:
                if valid := _alive(session, pixeldrain(pd)):
                    return valid
            except Exception:
                continue
        for gf in tree.xpath("//a[contains(@href, 'gofile.io')]/@href"):
            try:
                return gofile(gf)
            except Exception:
                continue
        for mirror in tree.xpath("//a[contains(@href, 'goflix.')]/@href"):
            try:
                mr = session.get(mirror, allow_redirects=True, timeout=20)
                for gf in HTML(mr.text).xpath(
                    "//a[contains(@href, 'gofile.io')]/@href"
                ):
                    try:
                        return gofile(gf)
                    except Exception:
                        continue
            except Exception:
                continue
        raise DirectDownloadLinkException("ERROR: File Not Found or Expired")


def _drivenext_file(session, url, collect_servers=False):
    res = session.get(url, allow_redirects=True, timeout=20)
    parsed = urlparse(res.url)
    base = f"{parsed.scheme}://{parsed.netloc}"
    token = parsed.path.rstrip("/").rsplit("/", 1)[-1]
    if not token:
        return ""
    gp = session.post(
        f"{base}/dl/generate_link.php",
        params={"token": token},
        headers={"Referer": res.url, "Origin": base},
        timeout=20,
    ).json()
    if not gp.get("success") or not gp.get("url"):
        return ""
    p2_url = gp["url"] if gp["url"].startswith("http") else f"{base}{gp['url']}"
    r2 = session.get(
        p2_url, headers={"Referer": res.url}, allow_redirects=True, timeout=20
    )
    tree = HTML(r2.text)
    candidates = []
    for sel in (
        "//a[contains(@class, 'r2') and @href]/@href",
        "//a[contains(@class, 'pixeldrain') and @href]/@href",
        "//a[contains(@class, 'transferit') and @href]/@href",
        "//a[contains(@class, 'zipdisk') and @href]/@href",
        "//a[contains(@class, 'dl-provider-btn') and not(contains(@class, 'player')) and @href]/@href",
    ):
        for href in tree.xpath(sel):
            href = href.strip()
            if href.startswith("http") and href not in candidates:
                candidates.append(href)
    if collect_servers:
        options = _build_mirror_options(candidates)
        if len(options) > 1:
            title = (tree.xpath("//title/text()") or [""])[0].removeprefix(
                "DriveNext - "
            ).strip() or token
            return {
                "_server_select": True,
                "source": "DriveNext",
                "title": title,
                "original_url": url,
                "options": options,
            }
    return _first_alive(session, candidates)


def drivenext(url, collect_servers=False):
    with CurlSession(impersonate="chrome") as session:
        if "/pack/" in url:
            res = session.get(url, allow_redirects=True, timeout=20)
            parsed = urlparse(res.url)
            base = f"{parsed.scheme}://{parsed.netloc}"
            tree = HTML(res.text)
            title = (
                tree.xpath("//h1[contains(@class, 'pack-title')]/text()")
                or tree.xpath("//title/text()")
                or ["DriveNext Pack"]
            )[0].strip()
            details = {"contents": [], "title": title, "total_size": 0}
            for row in tree.xpath("//div[contains(@class, 'pack-file-row')]"):
                name = row.xpath(".//div[contains(@class, 'pack-file-name')]/text()")
                size = row.xpath(".//div[contains(@class, 'pack-file-size')]/text()")
                href = row.xpath(".//a[@href]/@href")
                if not name or not href:
                    continue
                item_url = href[0] if href[0].startswith("http") else f"{base}{href[0]}"
                try:
                    durl = _drivenext_file(session, item_url)
                except Exception:
                    continue
                if not durl:
                    continue
                details["contents"].append(
                    {
                        "path": "",
                        "filename": name[0].strip(),
                        "url": durl,
                    }
                )
                details["total_size"] += speed_string_to_bytes(
                    size[0].strip() if size else "0b"
                )
            if not details["contents"]:
                raise DirectDownloadLinkException("ERROR: No files found in pack")
            return details
        if result := _drivenext_file(session, url, collect_servers=collect_servers):
            return result
    raise DirectDownloadLinkException("ERROR: File Not Found or Expired")


def resolve_direct_server(server_data, idx=None):
    """Resolve either a user-selected server option or auto-pick the best one."""
    options = server_data.get("options") or []
    if idx is None:
        if server_data.get("source") == "AndroidFileHost" and options:
            with CurlSession(impersonate="chrome") as session:
                if durl := _first_alive(session, [o["url"] for o in options]):
                    return durl
        return direct_link_generator(server_data["original_url"], collect_servers=False)

    if not (0 <= idx < len(options)):
        raise DirectDownloadLinkException("ERROR: Invalid server selection")
    opt = options[idx]
    durl = opt["url"]
    kind = opt.get("kind", "direct")

    if kind == "pixeldrain":
        return pixeldrain(durl)
    if kind == "buzzheavier":
        return buzzheavier(durl)
    if kind == "fuckingfast":
        return fuckingfast_dl(durl)
    if kind == "transferit":
        return transfer_it(durl)
    if kind == "gofile":
        return gofile(durl)
    if kind == "pixeldrop_ref":
        with CurlSession(impersonate="chrome") as session:
            try:
                ir = session.post(
                    "https://pixeldrop.hlinks.sbs/api",
                    json={"url": durl, "ref": opt.get("ref", "")},
                    timeout=30,
                ).json()
            except Exception as e:
                raise DirectDownloadLinkException(
                    f"ERROR: PixelDrop request failed: {e.__class__.__name__}"
                ) from e
        if direct := ir.get("direct"):
            name = ir.get("name") or opt.get("title") or "terabox_file"
            size = int(ir.get("bytes") or 0)
            return {
                "contents": [{"path": "", "filename": name, "url": direct}],
                "title": name,
                "total_size": size,
                "header": "Accept-Encoding: identity",
            }
        raise DirectDownloadLinkException(
            f"ERROR: {ir.get('message') or ir.get('error') or 'TeraBox download unavailable'}"
        )

    with CurlSession(impersonate="chrome") as session:
        if kind == "hubcloud_tbox":
            if resolved := _hubcloud_tbox(session, durl):
                return resolved
            raise DirectDownloadLinkException(
                "ERROR: TBOX server not ready yet, try another server"
            )
        if kind == "gdflix_instant":
            ir = session.get(durl, allow_redirects=False, timeout=15)
            if loc := ir.headers.get("location", "").strip():
                return (parse_qs(urlparse(loc).query).get("url") or [loc])[0]
            raise DirectDownloadLinkException("ERROR: Instant DL link unavailable")
        if kind == "gdflix_cloud":
            cr = session.get(durl, allow_redirects=True, timeout=20)
            for btn in HTML(cr.text).xpath(
                "//a[contains(., 'Cloud Resume Download') or contains(@class, 'btn')]/@href"
            ):
                if btn.startswith("http"):
                    return btn.replace(" ", "%20")
            raise DirectDownloadLinkException("ERROR: Fast Cloud link unavailable")
        if kind == "gdflix_r2":
            valid = durl.replace(" ", "%20")
            title = opt.get("title", "")
            if (
                title
                and "." in title
                and not urlparse(valid)
                .path.rsplit("/", 1)[-1]
                .endswith(title.rsplit(".", 1)[-1])
            ):
                size = 0
                try:
                    hr = session.head(valid, allow_redirects=True, timeout=15)
                    if cl := hr.headers.get("content-length"):
                        size = int(cl)
                except Exception:
                    pass
                return {
                    "contents": [{"path": "", "filename": title, "url": valid}],
                    "title": title,
                    "total_size": size,
                }
            return valid
        if kind == "gdflix_goflix":
            mr = session.get(durl, allow_redirects=True, timeout=20)
            for gf in HTML(mr.text).xpath("//a[contains(@href, 'gofile.io')]/@href"):
                try:
                    return gofile(gf)
                except Exception:
                    continue
            raise DirectDownloadLinkException("ERROR: GoFile mirror unavailable")
        return durl.replace(" ", "%20")


def buzzheavier(url):
    """
    Generate a direct download link for buzzheavier URLs.
    @param link: URL from buzzheavier
    @return: Direct download link
    """
    pattern = r"^https?://(?:buzzheavier\.com|bzzhr\.(?:co|to))/[a-zA-Z0-9]+$"
    if not match(pattern, url):
        return url
    host = f"https://{urlparse(url).netloc}"

    def _bhscraper(session, url):
        if "/download" not in url:
            url += "/download"
        url = url.strip()
        try:
            response = session.get(url, allow_redirects=False)
            d_url = response.headers.get("location", "").strip()
            if not d_url:
                return
            return d_url
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {str(e)}") from e

    with CurlSession(impersonate="chrome") as session:
        response = session.get(url)
        tree = HTML(response.text)
        if link := tree.xpath("//a[contains(@hx-get, 'download')]"):
            hx_get = link[0].attrib.get("hx-get", "").strip()
            return _bhscraper(session, f"{host}{hx_get}")
        elif folders := tree.xpath("//tbody[@id='tbody']/tr"):
            details = {"contents": [], "title": "", "total_size": 0}
            for data in folders:
                try:
                    filename = data.xpath(".//a")[0].text.strip()
                    _id = data.xpath(".//a")[0].attrib.get("href", "").strip()
                    size = data.xpath(".//td[@class='text-center']/text()")[0].strip()
                    url = buzzheavier(f"{host}{_id}")
                    if not url:
                        raise DirectDownloadLinkException(
                            "ERROR: No download link found"
                        )
                    item = {
                        "path": "",
                        "filename": filename,
                        "url": url,
                    }
                    details["contents"].append(item)
                    size = speed_string_to_bytes(size)
                    details["total_size"] += size
                except Exception:
                    continue
            details["title"] = tree.xpath("//span/text()")[0].strip()
            return details
        else:
            raise DirectDownloadLinkException("ERROR: No download link found")


def fuckingfast_dl(url):
    """
    Generate a direct download link for fuckingfast.co / fuckingfast.net URLs.
    @param url: URL from fuckingfast.co or fuckingfast.net
    @return: Direct download link
    """
    page_url = url.strip().split("#", 1)[0]
    parsed = urlparse(page_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"

    try:
        with CurlSession(impersonate="chrome") as session:
            response = session.get(page_url, timeout=20)
            content = response.text
            tree = HTML(content)
            headers = {
                "HX-Request": "true",
                "Referer": page_url,
                "Origin": origin,
            }
            if hx_post := tree.xpath("//a[@hx-post]/@hx-post"):
                ep = (
                    hx_post[0]
                    if hx_post[0].startswith("http")
                    else f"{origin}{hx_post[0]}"
                )
                res = session.post(
                    ep, headers=headers, allow_redirects=False, timeout=20
                )
                if durl := res.headers.get("hx-redirect", "").strip():
                    return durl
            if hx_get := tree.xpath("//a[contains(@hx-get, '/download')]/@hx-get"):
                ep = (
                    hx_get[0]
                    if hx_get[0].startswith("http")
                    else f"{origin}{hx_get[0]}"
                )
                res = session.get(
                    ep, headers=headers, allow_redirects=False, timeout=20
                )
                if durl := res.headers.get("hx-redirect", "").strip():
                    return durl
            pattern = (
                r'window\.open\((["\'])(https://fuckingfast\.(?:co|net)/dl/[^"\']+)\1'
            )
            if m := search(pattern, content):
                return m.group(2)
            raise DirectDownloadLinkException(
                "ERROR: Could not find download link in page"
            )
    except DirectDownloadLinkException:
        raise
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {str(e)}") from e


def lulacloud(url):
    """
    Generate a direct download link for www.lulacloud.com URLs.
    @param url: URL from www.lulacloud.com
    @return: Direct download link
    """
    try:
        res = post(url, headers={"Referer": url}, allow_redirects=False)
        return res.headers["location"]
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {str(e)}") from e


def _parse_devuploads_html(res, error_msg):
    if res.status_code >= 400:
        raise DirectDownloadLinkException(f"{error_msg} (HTTP {res.status_code})")
    if not res.text or not res.text.strip():
        raise DirectDownloadLinkException(error_msg)
    html = HTML(res.text)
    if html is None:
        raise DirectDownloadLinkException(error_msg)
    return html


def _devuploads_primary(url):
    with Session() as session:
        res = session.get(url, timeout=20)
        html = _parse_devuploads_html(res, "ERROR: Unable to find link data")
        inputs = html.xpath("//input[@name]")
        if not inputs:
            raise DirectDownloadLinkException("ERROR: Unable to find link data")
        data = {i.get("name"): i.get("value") for i in inputs}
        res = session.post("https://gujjukhabar.in/", data=data, timeout=20)
        html = _parse_devuploads_html(res, "ERROR: Unable to find link data")
        inputs = html.xpath("//input[@name]")
        if not inputs:
            raise DirectDownloadLinkException("ERROR: Unable to find link data")
        data = {i.get("name"): i.get("value") for i in inputs}
        resp = session.get(
            "https://du2.devuploads.com/dlhash.php",
            headers={
                "Origin": "https://gujjukhabar.in",
                "Referer": "https://gujjukhabar.in/",
            },
            timeout=20,
        )
        if resp.status_code >= 400 or not resp.text.strip():
            raise DirectDownloadLinkException("ERROR: Unable to find ipp value")
        data["ipp"] = resp.text.strip()
        if not data.get("rand"):
            raise DirectDownloadLinkException("ERROR: Unable to find rand value")
        randpost = session.post(
            "https://devuploads.com/token/token.php",
            data={"rand": data["rand"], "msg": ""},
            headers={
                "Origin": "https://gujjukhabar.in",
                "Referer": "https://gujjukhabar.in/",
            },
            timeout=20,
        )
        if randpost.status_code >= 400 or not randpost.text.strip():
            raise DirectDownloadLinkException("ERROR: Unable to find xd value")
        data["xd"] = randpost.text.strip()
        res = session.post(url, data=data, timeout=20)
        html = _parse_devuploads_html(res, "ERROR: Unable to find Direct Link")
        direct_link = html.xpath("//input[@name='orilink']/@value")
        if not direct_link:
            raise DirectDownloadLinkException("ERROR: Unable to find Direct Link")
        return direct_link[0]


def _devuploads_fallback(url):
    path_parts = [p for p in urlparse(url).path.strip("/").split("/") if p]
    if not path_parts:
        return "", "invalid URL"
    file_code = (
        path_parts[1] if path_parts[0] == "d" and len(path_parts) > 1 else path_parts[0]
    )
    file_code = file_code.removesuffix(".html")
    if not file_code:
        return "", "invalid URL"
    fallback_url = f"https://devuploads.dzhq.workers.dev/{quote(file_code, safe='')}"
    try:
        with Session() as session:
            res = session.get(
                fallback_url,
                stream=True,
                allow_redirects=False,
                timeout=20,
            )
            try:
                content_type = res.headers.get("content-type", "").lower()
                if 300 <= res.status_code < 400:
                    if res.headers.get("location"):
                        return fallback_url, ""
                    return "", f"HTTP {res.status_code}"
                if res.status_code < 300:
                    if "text/html" not in content_type:
                        return fallback_url, ""
                    return "", "unexpected HTML response"
                reason = f"HTTP {res.status_code}"
                content_length = res.headers.get("content-length", "")
                if (
                    "text/plain" in content_type
                    and content_length.isdigit()
                    and 0 < int(content_length) <= 256
                ):
                    detail = " ".join((res.text or "").split())[:80]
                    if detail:
                        reason = f"{reason}: {detail}"
                return "", reason
            finally:
                res.close()
    except Exception as e:
        return "", " ".join(str(e).split())[:80] or e.__class__.__name__


def devuploads(url):
    """
    Generate a direct download link for devuploads.com URLs.
    @param url: URL from devuploads.com
    @return: Direct download link
    """
    try:
        return _devuploads_primary(url)
    except Exception as e:
        fallback_url, fallback_error = _devuploads_fallback(url)
        if fallback_url:
            return fallback_url
        primary_error = (
            str(e).removeprefix("ERROR: ").strip()
            if isinstance(e, DirectDownloadLinkException)
            else e.__class__.__name__
        )
        raise DirectDownloadLinkException(
            f"ERROR: DevUploads failed ({primary_error}; fallback: {fallback_error})"
        ) from e


def uploadhaven(url):
    """
    Generate a direct download link for uploadhaven.com URLs.
    @param url: URL from uploadhaven.com
    @return: Direct download link
    """
    try:
        res = get(url, headers={"Referer": "http://steamunlocked.net/"})
        html = HTML(res.text)
        if not html.xpath('//form[@method="POST"]//input'):
            raise DirectDownloadLinkException("ERROR: Unable to find link data")
        data = {
            i.get("name"): i.get("value")
            for i in html.xpath('//form[@method="POST"]//input')
        }
        sleep(15)
        res = post(url, data=data, headers={"Referer": url}, cookies=res.cookies)
        html = HTML(res.text)
        if not html.xpath('//div[@class="alert alert-success mb-0"]//a'):
            raise DirectDownloadLinkException("ERROR: Unable to find link data")
        a = html.xpath('//div[@class="alert alert-success mb-0"]//a')[0]
        return a.get("href")
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {str(e)}") from e


def mediafile(url):
    """
    Generate a direct download link for mediafile.cc URLs.
    @param url: URL from mediafile.cc
    @return: Direct download link
    """
    try:
        res = get(url, allow_redirects=True)
        match = search(r"href='([^']+)'", res.text)
        if not match:
            raise DirectDownloadLinkException("ERROR: Unable to find link data")
        download_url = match[1]
        sleep(60)
        res = get(download_url, headers={"Referer": url}, cookies=res.cookies)
        postvalue = search(r"showFileInformation(.*);", res.text)
        if not postvalue:
            raise DirectDownloadLinkException("ERROR: Unable to find post value")
        postid = postvalue[1].replace("(", "").replace(")", "")
        response = post(
            "https://mediafile.cc/account/ajax/file_details",
            data={"u": postid, "p": "true"},
            headers={"X-Requested-With": "XMLHttpRequest"},
        )
        html = response.json()["html"]
        return [
            i for i in findall(r'https://[^\s"\']+', html) if "download_token" in i
        ][1]
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {str(e)}") from e


def mediafire(url, session=None):
    if "/folder/" in url:
        return mediafireFolder(url)
    if "::" in url:
        _password = url.split("::")[-1]
        url = url.split("::")[-2]
    else:
        _password = ""
    if final_link := findall(
        r"https?:\/\/download\d+\.mediafire\.com\/\S+\/\S+\/\S+", url
    ):
        return final_link[0]

    def _repair_download(url, session):
        try:
            html = HTML(session.get(url).text)
            if new_link := html.xpath('//a[@id="continue-btn"]/@href'):
                return mediafire(f"https://mediafire.com/{new_link[0]}")
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e

    if session is None:
        session = create_scraper()
        parsed_url = urlparse(url)
        url = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"
    try:
        html = HTML(session.get(url).text)
    except Exception as e:
        session.close()
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if error := html.xpath('//p[@class="notranslate"]/text()'):
        session.close()
        raise DirectDownloadLinkException(f"ERROR: {error[0]}")
    if html.xpath("//div[@class='passwordPrompt']"):
        if not _password:
            session.close()
            raise DirectDownloadLinkException(
                f"ERROR: {PASSWORD_ERROR_MESSAGE}".format(url)
            )
        try:
            html = HTML(session.post(url, data={"downloadp": _password}).text)
        except Exception as e:
            session.close()
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if html.xpath("//div[@class='passwordPrompt']"):
            session.close()
            raise DirectDownloadLinkException("ERROR: Wrong password.")
    if not (final_link := html.xpath('//a[@aria-label="Download file"]/@href')):
        if repair_link := html.xpath("//a[@class='retry']/@href"):
            return _repair_download(repair_link[0], session)
        raise DirectDownloadLinkException(
            "ERROR: No links found in this page Try Again"
        )
    if final_link[0].startswith("//"):
        final_url = f"https://{final_link[0][2:]}"
        if _password:
            final_url += f"::{_password}"
        return mediafire(final_url, session)
    session.close()
    return final_link[0]


def osdn(url):
    with create_scraper() as session:
        try:
            html = HTML(session.get(url).text)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if not (direct_link := html.xapth('//a[@class="mirror_link"]/@href')):
            raise DirectDownloadLinkException("ERROR: Direct link not found")
        return f"https://osdn.net{direct_link[0]}"


def yandex_disk(url: str) -> str:
    """Yandex.Disk direct link generator
    Based on https://github.com/wldhx/yadisk-direct"""
    try:
        link = findall(r"\b(https?://(yadi\.sk|disk\.yandex\.(com|ru))\S+)", url)[0][0]
    except IndexError:
        return "No Yandex.Disk links found\n"
    api = "https://cloud-api.yandex.net/v1/disk/public/resources/download?public_key={}"
    try:
        return get(api.format(link)).json()["href"]
    except KeyError as e:
        raise DirectDownloadLinkException(
            "ERROR: File not found/Download limit reached"
        ) from e


def github(url):
    """GitHub direct links generator"""
    try:
        findall(r"\bhttps?://.*github\.com.*releases\S+", url)[0]
    except IndexError as e:
        raise DirectDownloadLinkException("No GitHub Releases links found") from e
    with create_scraper() as session:
        _res = session.get(url, stream=True, allow_redirects=False)
        if "location" in _res.headers:
            return _res.headers["location"]
        raise DirectDownloadLinkException("ERROR: Can't extract the link")


def hxfile(url):
    if not ospath.isfile("hxfile.txt"):
        raise DirectDownloadLinkException("ERROR: hxfile.txt (cookies) Not Found!")
    try:
        jar = MozillaCookieJar()
        jar.load("hxfile.txt")
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    cookies = {cookie.name: cookie.value for cookie in jar}
    try:
        if url.strip().endswith(".html"):
            url = url[:-5]
        file_code = url.split("/")[-1]
        html = HTML(
            post(
                url,
                data={"op": "download2", "id": file_code},
                cookies=cookies,
            ).text
        )
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if direct_link := html.xpath("//a[@class='btn btn-dow']/@href"):
        header = [f"Referer: {url}"]
        return direct_link[0], header
    raise DirectDownloadLinkException("ERROR: Direct download link not found")


def onedrive(link):
    """Onedrive direct link generator
    By https://github.com/junedkh"""
    encoded = "u!" + urlsafe_b64encode(link.strip().encode()).decode().rstrip("=")
    with CurlSession(impersonate="chrome") as curl:
        try:
            br = curl.post(
                "https://api-badgerp.svc.ms/v1.0/token",
                json={"appId": "5cbed6ac-a083-4e14-b191-b4ba07653de2"},
                headers={"AppId": "1141147648"},
                timeout=15,
            )
            if br.status_code == 200 and (token := br.json().get("token")):
                hdr = {"Authorization": f"Badger {token}", "Prefer": "autoredeem"}
                for api_base in (
                    "https://my.microsoftpersonalcontent.com/_api/v2.0",
                    "https://api.onedrive.com/v1.0",
                ):
                    gr = curl.get(
                        f"{api_base}/shares/{encoded}/driveitem",
                        headers=hdr,
                        timeout=15,
                    )
                    if gr.status_code == 200 and (
                        dl := gr.json().get("@content.downloadUrl")
                    ):
                        return dl
        except Exception:
            pass
    with create_scraper() as session:
        try:
            link = session.get(link).url
            parsed_link = urlparse(link)
            link_data = parse_qs(parsed_link.query)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if not link_data:
            raise DirectDownloadLinkException("ERROR: Unable to find link_data")
        folder_id = link_data.get("resid") or link_data.get("resId")
        if not folder_id:
            raise DirectDownloadLinkException("ERROR: folder id not found")
        folder_id = folder_id[0]
        authkey = link_data.get("authkey")
        if not authkey:
            raise DirectDownloadLinkException("ERROR: authkey not found")
        authkey = authkey[0]
        boundary = uuid4()
        headers = {"content-type": f"multipart/form-data;boundary={boundary}"}
        data = f"--{boundary}\r\nContent-Disposition: form-data;name=data\r\nPrefer: Migration=EnableRedirect;FailOnMigratedFiles\r\nX-HTTP-Method-Override: GET\r\nContent-Type: application/json\r\n\r\n--{boundary}--"
        try:
            resp = session.get(
                f"https://api.onedrive.com/v1.0/drives/{folder_id.split('!', 1)[0]}/items/{folder_id}?$select=id,@content.downloadUrl&ump=1&authKey={authkey}",
                headers=headers,
                data=data,
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if "@content.downloadUrl" not in resp:
        raise DirectDownloadLinkException("ERROR: Direct link not found")
    return resp["@content.downloadUrl"]


def pixeldrain(url):
    try:
        parsed = urlparse(url.strip())
        host = (parsed.hostname or "pixeldrain.com").removeprefix("www.")
        code = parsed.path.rstrip("/").rsplit("/", 1)[-1]
        if not code:
            raise DirectDownloadLinkException("ERROR: Direct link not found")
        try:
            response = get(
                f"https://cdn.pixeldrain.eu.cc/{code}",
                allow_redirects=True,
                stream=True,
                timeout=8,
            )
            try:
                ct = response.headers.get("content-type", "").lower()
                if response.status_code < 400 and "text/html" not in ct:
                    return response.url
            finally:
                response.close()
        except Exception:
            pass
        fallback = f"https://{host}/api/file/{code}?download"
        try:
            res = get(
                fallback,
                headers={"Range": "bytes=0-0"},
                allow_redirects=True,
                stream=True,
                timeout=10,
            )
            try:
                ct = res.headers.get("content-type", "").lower()
                if res.status_code in (404, 410):
                    raise DirectDownloadLinkException(
                        f"ERROR: PixelDrain returned HTTP {res.status_code}"
                    )
                if res.status_code < 400 and "text/html" in ct:
                    raise DirectDownloadLinkException(
                        "ERROR: PixelDrain returned an HTML page instead of a file"
                    )
            finally:
                res.close()
        except DirectDownloadLinkException:
            raise
        except Exception:
            pass
        return fallback
    except DirectDownloadLinkException:
        raise
    except Exception as e:
        raise DirectDownloadLinkException("ERROR: Direct link not found") from e


def streamtape(url):
    splitted_url = url.split("/")
    _id = splitted_url[4] if len(splitted_url) >= 6 else splitted_url[-1]
    try:
        html = HTML(get(url).text)
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    script = html.xpath(
        "//script[contains(text(),'ideoooolink')]/text()"
    ) or html.xpath("//script[contains(text(),'ideoolink')]/text()")
    if not script:
        raise DirectDownloadLinkException("ERROR: requeries script not found")
    if not (link := findall(r"(&expires\S+)'", script[0])):
        raise DirectDownloadLinkException("ERROR: Download link not found")
    return f"https://streamtape.com/get_video?id={_id}{link[-1]}"


def racaty(url):
    with create_scraper() as session:
        try:
            url = session.get(url).url
            json_data = {"op": "download2", "id": url.split("/")[-1]}
            html = HTML(session.post(url, data=json_data).text)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if direct_link := html.xpath("//a[@id='uniqueExpirylink']/@href"):
        return direct_link[0]
    else:
        raise DirectDownloadLinkException("ERROR: Direct link not found")


def fichier(link):
    """1Fichier direct link generator
    Based on https://github.com/Maujar
    """
    regex = r"^([http:\/\/|https:\/\/]+)?.*1fichier\.com\/\?.+"
    gan = match(regex, link)
    if not gan:
        raise DirectDownloadLinkException("ERROR: The link you entered is wrong!")
    if "::" in link:
        pswd = link.split("::")[-1]
        url = link.split("::")[-2]
    else:
        pswd = None
        url = link
    parsed = urlparse(url.strip())
    if file_id := next(
        (part for part in parsed.query.split("&") if part and "=" not in part),
        "",
    ):
        url = f"{parsed.scheme}://{parsed.netloc}/?{file_id}"
    parsed = urlparse(url.strip())
    if file_id := next(
        (part for part in parsed.query.split("&") if part and "=" not in part),
        "",
    ):
        url = f"{parsed.scheme}://{parsed.netloc}/?{file_id}"
    cget = create_scraper().request
    try:
        if pswd is None:
            req = cget("post", url)
        else:
            pw = {"pass": pswd}
            req = cget("post", url, data=pw)
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if req.status_code == 404:
        raise DirectDownloadLinkException(
            "ERROR: File not found/The link you entered is wrong!"
        )
    html = HTML(req.text)
    if dl_url := html.xpath('//a[@class="ok btn-general btn-orange"]/@href'):
        return dl_url[0]
    if not (ct_warn := html.xpath('//div[@class="ct_warn"]')):
        raise DirectDownloadLinkException(
            "ERROR: Error trying to generate Direct Link from 1fichier!"
        )
    if len(ct_warn) == 3:
        str_2 = ct_warn[-1].text
        if "you must wait" in str_2.lower():
            if numbers := [int(word) for word in str_2.split() if word.isdigit()]:
                raise DirectDownloadLinkException(
                    f"ERROR: 1fichier is on a limit. Please wait {numbers[0]} minute."
                )
            else:
                raise DirectDownloadLinkException(
                    "ERROR: 1fichier is on a limit. Please wait a few minutes/hour."
                )
        elif "protect access" in str_2.lower():
            raise DirectDownloadLinkException(
                f"ERROR:\n{PASSWORD_ERROR_MESSAGE.format(link)}"
            )
        else:
            raise DirectDownloadLinkException(
                "ERROR: Failed to generate Direct Link from 1fichier!"
            )
    elif len(ct_warn) == 4:
        str_1 = ct_warn[-2].text
        str_3 = ct_warn[-1].text
        if "you must wait" in str_1.lower():
            if numbers := [int(word) for word in str_1.split() if word.isdigit()]:
                raise DirectDownloadLinkException(
                    f"ERROR: 1fichier is on a limit. Please wait {numbers[0]} minute."
                )
            else:
                raise DirectDownloadLinkException(
                    "ERROR: 1fichier is on a limit. Please wait a few minutes/hour."
                )
        elif "bad password" in str_3.lower():
            raise DirectDownloadLinkException(
                "ERROR: The password you entered is wrong!"
            )
    raise DirectDownloadLinkException(
        "ERROR: Error trying to generate Direct Link from 1fichier!"
    )


def solidfiles(url):
    """Solidfiles direct link generator
    Based on https://github.com/Xonshiz/SolidFiles-Downloader
    By https://github.com/Jusidama18"""
    with create_scraper() as session:
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_9_4) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/36.0.1985.125 Safari/537.36"
            }
            pageSource = session.get(url, headers=headers).text
            mainOptions = str(
                search(r"viewerOptions\'\,\ (.*?)\)\;", pageSource).group(1)
            )
            return loads(mainOptions)["downloadUrl"]
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e


def krakenfiles(url):
    with Session() as session:
        try:
            _res = session.get(url)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        html = HTML(_res.text)
        if post_url := html.xpath('//form[@id="dl-form"]/@action'):
            post_url = f"https://krakenfiles.com{post_url[0]}"
        else:
            raise DirectDownloadLinkException("ERROR: Unable to find post link.")
        if token := html.xpath('//input[@id="dl-token"]/@value'):
            data = {"token": token[0]}
        else:
            raise DirectDownloadLinkException("ERROR: Unable to find token for post.")
        try:
            _json = session.post(post_url, data=data).json()
        except Exception as e:
            raise DirectDownloadLinkException(
                f"ERROR: {e.__class__.__name__} While send post request"
            ) from e
    if _json["status"] != "ok":
        raise DirectDownloadLinkException(
            "ERROR: Unable to find download after post request"
        )
    return _json["url"]


def uploadee(url):
    with create_scraper() as session:
        try:
            html = HTML(session.get(url).text)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if link := html.xpath("//a[@id='d_l']/@href"):
        return link[0]
    else:
        raise DirectDownloadLinkException("ERROR: Direct Link not found")


def terabox(url, collect_servers=False):
    if "/file/" in url:
        return url

    COOKIE_DOMAINS = (
        "terabox",
        "1024tera",
        "freeterabox",
        "nephobox",
        "4funbox",
        "mirrobox",
        "momerybox",
        "gibibox",
        "goaibox",
        "teraboxapp",
        "terasharelink",
        "teraboxlink",
        "teraboxshare",
        "terafileshare",
    )
    API_PARAMS = {
        "app_id": "250528",
        "web": "1",
        "channel": "dubox",
        "clienttype": "0",
    }

    def __load_cookies():
        cfile = next(
            (f for f in ("terabox.txt", "cookies.txt") if ospath.isfile(f)), None
        )
        if not cfile:
            return None
        cookies = {}
        try:
            with open(cfile) as f:
                for line in f:
                    line = line.rstrip("\r\n")
                    if line.startswith("#HttpOnly_"):
                        line = line[len("#HttpOnly_") :]
                    if not line or line.startswith("#"):
                        continue
                    parts = line.split(None, 6)
                    if len(parts) < 7:
                        continue
                    if any(k in parts[0].lower() for k in COOKIE_DOMAINS):
                        cookies[parts[5]] = parts[6]
        except Exception:
            return None
        if not cookies.get("BDUSS") and not cookies.get("ndus"):
            return None
        return cookies

    def __parse_share(share_url):
        parsed = urlparse(share_url)
        qs = parse_qs(parsed.query)
        password = (qs.get("pwd") or [""])[0]
        surl = ""
        if "surl" in qs:
            surl = qs["surl"][0]
        elif "/s/" in parsed.path:
            surl = parsed.path.split("/s/", 1)[1].split("/", 1)[0]
        if surl.startswith("1"):
            surl = surl[1:]
        if not surl:
            raise DirectDownloadLinkException(
                "ERROR: Could not parse Terabox share URL"
            )
        return surl, password

    def __bootstrap(session, surl, password):
        try:
            resp = session.get(
                f"https://www.terabox.com/sharing/link?surl={surl}",
                timeout=30,
                allow_redirects=True,
            )
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        html_text = resp.text
        m = search(r"fn%28%22([0-9A-F]+)%22%29", html_text) or search(
            r'fn\("([0-9A-F]+)"\)', html_text
        )
        if not m:
            raise DirectDownloadLinkException(
                "ERROR: jsToken not found (login expired?)"
            )
        js_token = m.group(1)
        pcf = search(r'pcftoken["\']?\s*[:=]\s*["\']([0-9a-f]+)', html_text)
        pcftoken = pcf[1] if pcf else "0"
        if password:
            try:
                v = session.post(
                    f"https://{resp.url.split('/')[2]}/share/verify",
                    params={**API_PARAMS, "surl": surl},
                    data={"pwd": password},
                    timeout=30,
                ).json()
                if v.get("errno") != 0:
                    raise DirectDownloadLinkException(
                        f"ERROR: Share password verification failed "
                        f"(errno={v.get('errno')})"
                    )
            except DirectDownloadLinkException:
                raise
            except Exception as e:
                raise DirectDownloadLinkException(
                    f"ERROR: {e.__class__.__name__}"
                ) from e
        return js_token, pcftoken

    def __share_list(
        session, surl, js_token, pcftoken, *, dir_path=None, root=False, page=1, num=200
    ):
        params = {
            **API_PARAMS,
            "jsToken": js_token,
            "pcftoken": pcftoken,
            "shorturl": surl,
            "page": str(page),
            "num": str(num),
            "by": "name",
            "order": "asc",
            "scene": "",
        }
        if root:
            params["root"] = "1"
        if dir_path is not None:
            params["dir"] = dir_path
        try:
            data = session.get(
                "https://dm.terabox.com/share/list",
                params=params,
                timeout=30,
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if data.get("errno") not in (0, None):
            raise DirectDownloadLinkException(
                f"ERROR: share/list errno={data.get('errno')}"
            )
        return data

    def __shorturlinfo(session, surl, js_token):
        try:
            data = session.get(
                "https://www.terabox.com/api/shorturlinfo",
                params={
                    **API_PARAMS,
                    "jsToken": js_token,
                    "shorturl": f"1{surl}",
                    "root": "1",
                    "page": "1",
                    "num": "20",
                },
                timeout=30,
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if data.get("errno") not in (0, None):
            raise DirectDownloadLinkException(
                f"ERROR: shorturlinfo errno={data.get('errno')}"
            )
        return data

    def __resolve_dlinks(session, js_token, meta, fs_ids):
        out = {}
        for fid in fs_ids:
            try:
                data = session.post(
                    "https://www.terabox.com/share/download",
                    params={
                        **API_PARAMS,
                        "jsToken": js_token,
                        "sign": meta["sign"],
                        "timestamp": str(meta["timestamp"]),
                    },
                    data={
                        "shareid": str(meta["shareid"]),
                        "uk": str(meta["uk"]),
                        "product": "share",
                        "fid_list": f"[{str(fid)}]",
                        "primaryid": str(meta["shareid"]),
                        "type": "nolimit",
                    },
                    timeout=30,
                ).json()
            except Exception as e:
                raise DirectDownloadLinkException(
                    f"ERROR: {e.__class__.__name__}"
                ) from e
            if data.get("errno") not in (0, None):
                raise DirectDownloadLinkException(
                    f"ERROR: share/download errno={data.get('errno')}"
                )
            if data.get("dlink"):
                out[fid] = data["dlink"]
            sleep(0.3)
        return out

    def __crawl_with_cookies(cookies):
        surl, password = __parse_share(url)
        session = Session()
        session.cookies.update(cookies)
        session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "en-US,en;q=0.9",
                "Referer": f"https://www.terabox.com/sharing/link?surl={surl}",
            }
        )
        js_token, pcftoken = __bootstrap(session, surl, password)
        info = __shorturlinfo(session, surl, js_token)
        meta = {
            "sign": info.get("sign", ""),
            "timestamp": info.get("timestamp", ""),
            "shareid": info.get("shareid") or info.get("share_id"),
            "uk": info.get("uk"),
        }
        details = {"contents": [], "title": "", "total_size": 0}
        pending = []
        base = {"dir": ""}

        def __walk(dir_path=None, root=False):
            page = 1
            while True:
                data = __share_list(
                    session,
                    surl,
                    js_token,
                    pcftoken,
                    dir_path=dir_path,
                    root=root,
                    page=page,
                    num=200,
                )
                if root and page == 1 and not details["title"]:
                    base["dir"] = (data.get("title") or "").rstrip("/")
                    details["title"] = ospath.basename(base["dir"]) or surl
                items = data.get("list") or []
                if not items:
                    break
                for it in items:
                    if int(it.get("isdir") or 0):
                        __walk(dir_path=it["path"])
                    else:
                        parent = ospath.dirname(it.get("path", ""))
                        if base["dir"] and parent.startswith(base["dir"]):
                            parent = parent[len(base["dir"]) :]
                        entry = {
                            "path": parent.strip("/"),
                            "filename": it["server_filename"],
                            "url": it.get("dlink", ""),
                        }
                        details["contents"].append(entry)
                        details["total_size"] += int(it.get("size") or 0)
                        if not entry["url"]:
                            pending.append(
                                (int(it["fs_id"]), len(details["contents"]) - 1)
                            )
                if len(items) < 200:
                    break
                page += 1
                sleep(0.3)

        __walk(root=True)

        if pending:
            resolved = __resolve_dlinks(
                session, js_token, meta, [fid for fid, _ in pending]
            )
            for fid, idx in pending:
                if fid in resolved:
                    details["contents"][idx]["url"] = resolved[fid]
            missing = [
                details["contents"][idx]["filename"]
                for fid, idx in pending
                if fid not in resolved
            ]
            if missing:
                raise DirectDownloadLinkException(
                    f"ERROR: failed to resolve dlink for {len(missing)} "
                    f"file(s); first: {missing[0]}"
                )

        if not details["contents"]:
            raise DirectDownloadLinkException("ERROR: Empty share or invalid cookies")
        if not details["title"]:
            details["title"] = details["contents"][0]["filename"]

        cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())
        details["header"] = (
            f"Cookie: {cookie_header}\n"
            f"User-Agent: {user_agent}\n"
            f"Referer: https://www.terabox.com/"
        )
        if len(details["contents"]) == 1:
            return details["contents"][0]["url"], details["header"]
        return details

    def __pixeldrop():
        clean_url = url.split("::", 1)[0].split("#", 1)[0].strip()
        parsed = urlparse(clean_url)
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if host not in ("terabox.com", "1024terabox.com", "1024tera.com"):
            host = "www.terabox.com"
        else:
            host = (parsed.hostname or "").lower()
        qs = parse_qs(parsed.query)
        query = urlencode({"surl": qs["surl"][0]}) if qs.get("surl") else ""
        clean_url = f"https://{host}{parsed.path or '/'}" + (
            f"?{query}" if query else ""
        )
        api_url = "https://pixeldrop.hlinks.sbs/api"
        with CurlSession(impersonate="chrome") as session:
            try:
                resp = session.post(
                    api_url,
                    json={"url": clean_url},
                    timeout=30,
                )
                data = resp.json()
            except Exception as e:
                raise DirectDownloadLinkException(
                    f"ERROR: PixelDrop request failed: {e.__class__.__name__}"
                ) from e
            if resp.status_code >= 400 or data.get("error"):
                raise DirectDownloadLinkException(
                    f"ERROR: {data.get('error') or f'PixelDrop HTTP {resp.status_code}'}"
                )
            if direct := data.get("direct"):
                name = data.get("name") or "terabox_file"
                size = int(data.get("bytes") or 0)
                return {
                    "contents": [{"path": "", "filename": name, "url": direct}],
                    "title": name,
                    "total_size": size,
                    "header": "Accept-Encoding: identity",
                }
            if items := data.get("items"):
                if collect_servers and len(items) > 1:
                    options = []
                    for item in items:
                        ref = item.get("ref")
                        if not ref:
                            continue
                        fname = str(item.get("name") or "File").strip()
                        fsize = int(item.get("bytes") or 0)
                        sz = get_readable_file_size(fsize) if fsize > 0 else ""
                        label = f"{fname[:26]} ({sz})" if sz else fname[:38]
                        options.append(
                            {
                                "label": label,
                                "url": clean_url,
                                "ref": ref,
                                "title": fname,
                                "kind": "pixeldrop_ref",
                            }
                        )
                    if len(options) > 1:
                        return {
                            "_server_select": True,
                            "source": "TeraBox (PixelDrop)",
                            "title": f"{len(options)} files",
                            "original_url": url,
                            "options": options,
                        }
                details = {
                    "contents": [],
                    "title": "",
                    "total_size": 0,
                    "header": "Accept-Encoding: identity",
                }
                last_msg = ""
                for item in items:
                    ref = item.get("ref")
                    if not ref:
                        continue
                    try:
                        ir = session.post(
                            api_url,
                            json={"url": clean_url, "ref": ref},
                            timeout=30,
                        ).json()
                    except Exception:
                        continue
                    if durl := ir.get("direct"):
                        fname = ir.get("name") or item.get("name") or "terabox_file"
                        fsize = int(ir.get("bytes") or item.get("bytes") or 0)
                        details["contents"].append(
                            {"path": "", "filename": fname, "url": durl}
                        )
                        details["total_size"] += fsize
                    elif msg := ir.get("message") or ir.get("error"):
                        last_msg = msg
                if details["contents"]:
                    details["title"] = details["contents"][0]["filename"]
                    return details
                raise DirectDownloadLinkException(
                    f"ERROR: {last_msg or 'TeraBox folder downloads unavailable via PixelDrop'}"
                )
            if collect_servers and data.get("preview"):
                return {
                    "_link_only": True,
                    "source": "TeraBox (PixelDrop)",
                    "title": data.get("name") or "",
                    "note": data.get("message")
                    or "Direct download unavailable without verification.",
                    "links": [("Preview Page", data["preview"])],
                }
            raise DirectDownloadLinkException(
                f"ERROR: {data.get('message') or 'TeraBox download unavailable via PixelDrop'}"
            )

    cookies = __load_cookies()
    if cookies:
        try:
            return __crawl_with_cookies(cookies)
        except DirectDownloadLinkException as cookie_err:
            try:
                return __pixeldrop()
            except DirectDownloadLinkException:
                raise cookie_err
    return __pixeldrop()


def filepress(url, collect_servers=False):
    fid = urlparse(url.strip()).path.rstrip("/").rsplit("/", 1)[-1]
    if not fid:
        raise DirectDownloadLinkException("ERROR: FilePress file ID not found")
    with CurlSession(impersonate="chrome") as session:
        try:
            landed = session.get(
                f"https://filebee.xyz/file/{fid}", allow_redirects=True, timeout=20
            ).url
            raw = urlparse(landed)
            base = f"{raw.scheme}://{raw.hostname}"
            fid = raw.path.rstrip("/").rsplit("/", 1)[-1] or fid
            headers = {"Referer": f"{base}/file/{fid}", "Origin": base}
            title = fid
            size_txt = ""
            try:
                info = session.get(
                    f"{base}/api/file/get/{fid}", headers=headers, timeout=15
                ).json()
                meta = info.get("data") or {}
                if meta.get("name"):
                    title = str(meta["name"]).strip()
                if meta.get("size"):
                    size_txt = get_readable_file_size(int(meta["size"]))
            except Exception:
                pass
            tg_res = session.post(
                f"{base}/api/file/downlaod/",
                headers=headers,
                json={
                    "id": fid,
                    "method": "telegramDownload",
                    "captchaValue": None,
                },
                timeout=20,
            ).json()
            tg_link = tg_res.get("data") if tg_res.get("status") else ""
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e

    if collect_servers and isinstance(tg_link, str) and tg_link.startswith("http"):
        display_title = f"{title} ({size_txt})" if size_txt else title
        return {
            "_link_only": True,
            "source": "FilePress / FileBee",
            "title": display_title,
            "note": "Direct HTTP requires Cloudflare Turnstile or login.",
            "links": [("Telegram Download", tg_link)],
        }
    raise DirectDownloadLinkException(
        "ERROR: FilePress direct HTTP requires Cloudflare Turnstile or login"
    )


def sharer_scraper(url):
    cget = create_scraper().request
    try:
        url = cget("GET", url).url
        raw = urlparse(url)
        header = {
            "useragent": "Mozilla/5.0 (Windows; U; Windows NT 5.1; en-US) AppleWebKit/534.10 (KHTML, like Gecko) Chrome/7.0.548.0 Safari/534.10"
        }
        res = cget("GET", url, headers=header)
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    key = findall(r'"key",\s+"(.*?)"', res.text)
    if not key:
        raise DirectDownloadLinkException("ERROR: Key not found!")
    key = key[0]
    if not HTML(res.text).xpath("//button[@id='drc']"):
        raise DirectDownloadLinkException(
            "ERROR: This link don't have direct download button"
        )
    boundary = uuid4()
    headers = {
        "Content-Type": f"multipart/form-data; boundary=----WebKitFormBoundary{boundary}",
        "x-token": raw.hostname,
        "useragent": "Mozilla/5.0 (Windows; U; Windows NT 5.1; en-US) AppleWebKit/534.10 (KHTML, like Gecko) Chrome/7.0.548.0 Safari/534.10",
    }

    data = (
        f'------WebKitFormBoundary{boundary}\r\nContent-Disposition: form-data; name="action"\r\n\r\ndirect\r\n'
        f'------WebKitFormBoundary{boundary}\r\nContent-Disposition: form-data; name="key"\r\n\r\n{key}\r\n'
        f'------WebKitFormBoundary{boundary}\r\nContent-Disposition: form-data; name="action_token"\r\n\r\n\r\n'
        f"------WebKitFormBoundary{boundary}--\r\n"
    )
    try:
        res = cget("POST", url, cookies=res.cookies, headers=headers, data=data).json()
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if "url" not in res:
        raise DirectDownloadLinkException(
            "ERROR: Drive Link not found, Try in your browser"
        )
    if "drive.google.com" in res["url"] or "drive.usercontent.google.com" in res["url"]:
        return res["url"]
    try:
        res = cget("GET", res["url"])
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if (drive_link := HTML(res.text).xpath("//a[contains(@class,'btn')]/@href")) and (
        "drive.google.com" in drive_link[0]
        or "drive.usercontent.google.com" in drive_link[0]
    ):
        return drive_link[0]
    else:
        raise DirectDownloadLinkException(
            "ERROR: Drive Link not found, Try in your browser"
        )


def wetransfer(url):
    with create_scraper() as session:
        try:
            url = session.get(url).url
            splited_url = url.split("/")
            json_data = {"security_hash": splited_url[-1], "intent": "entire_transfer"}
            res = session.post(
                f"https://wetransfer.com/api/v4/transfers/{splited_url[-2]}/download",
                json=json_data,
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if "direct_link" in res:
        return res["direct_link"]
    elif "message" in res:
        raise DirectDownloadLinkException(f"ERROR: {res['message']}")
    elif "error" in res:
        raise DirectDownloadLinkException(f"ERROR: {res['error']}")
    else:
        raise DirectDownloadLinkException("ERROR: cannot find direct link")


def akmfiles(url):
    with create_scraper() as session:
        try:
            html = HTML(
                session.post(
                    url,
                    data={"op": "download2", "id": url.split("/")[-1]},
                ).text
            )
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if direct_link := html.xpath("//a[contains(@class,'btn btn-dow')]/@href"):
        return direct_link[0]
    else:
        raise DirectDownloadLinkException("ERROR: Direct link not found")


def shrdsk(url):
    with create_scraper() as session:
        try:
            _json = session.get(
                f"https://us-central1-affiliate2apk.cloudfunctions.net/get_data?shortid={url.split('/')[-1]}",
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if "download_data" not in _json:
            raise DirectDownloadLinkException("ERROR: Download data not found")
        try:
            _res = session.get(
                f"https://shrdsk.me/download/{_json['download_data']}",
                allow_redirects=False,
            )
            if "Location" in _res.headers:
                return _res.headers["Location"]
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    raise DirectDownloadLinkException("ERROR: cannot find direct link in headers")


def linkBox(url: str):
    parsed_url = urlparse(url)
    try:
        shareToken = parsed_url.path.split("/")[-1]
    except Exception:
        raise DirectDownloadLinkException("ERROR: invalid URL")

    details = {"contents": [], "title": "", "total_size": 0}

    def __singleItem(session, itemId):
        try:
            _json = session.get(
                "https://www.linkbox.to/api/file/detail",
                params={"itemId": itemId},
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        data = _json["data"]
        if not data:
            if "msg" in _json:
                raise DirectDownloadLinkException(f"ERROR: {_json['msg']}")
            raise DirectDownloadLinkException("ERROR: data not found")
        itemInfo = data["itemInfo"]
        if not itemInfo:
            raise DirectDownloadLinkException("ERROR: itemInfo not found")
        filename = itemInfo["name"]
        sub_type = itemInfo.get("sub_type")
        if sub_type and not filename.strip().endswith(sub_type):
            filename += f".{sub_type}"
        if not details["title"]:
            details["title"] = filename
        item = {
            "path": "",
            "filename": filename,
            "url": itemInfo["url"],
        }
        if "size" in itemInfo:
            size = itemInfo["size"]
            if isinstance(size, str) and size.isdigit():
                size = float(size)
            details["total_size"] += size
        details["contents"].append(item)

    def __fetch_links(session, _id=0, folderPath=""):
        params = {
            "shareToken": shareToken,
            "pageSize": 1000,
            "pid": _id,
        }
        try:
            _json = session.get(
                "https://www.linkbox.to/api/file/share_out_list",
                params=params,
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        data = _json["data"]
        if not data:
            if "msg" in _json:
                raise DirectDownloadLinkException(f"ERROR: {_json['msg']}")
            raise DirectDownloadLinkException("ERROR: data not found")
        try:
            if data["shareType"] == "singleItem":
                return __singleItem(session, data["itemId"])
        except Exception:
            pass
        if not details["title"]:
            details["title"] = data["dirName"]
        contents = data["list"]
        if not contents:
            return None
        for content in contents:
            if content["type"] == "dir" and "url" not in content:
                if not folderPath:
                    newFolderPath = ospath.join(details["title"], content["name"])
                else:
                    newFolderPath = ospath.join(folderPath, content["name"])
                if not details["title"]:
                    details["title"] = content["name"]
                __fetch_links(session, content["id"], newFolderPath)
            elif "url" in content:
                if not folderPath:
                    folderPath = details["title"]
                filename = content["name"]
                if (
                    sub_type := content.get("sub_type")
                ) and not filename.strip().endswith(sub_type):
                    filename += f".{sub_type}"
                item = {
                    "path": ospath.join(folderPath),
                    "filename": filename,
                    "url": content["url"],
                }
                if "size" in content:
                    size = content["size"]
                    if isinstance(size, str) and size.isdigit():
                        size = float(size)
                    details["total_size"] += size
                details["contents"].append(item)

    try:
        with Session() as session:
            __fetch_links(session)
    except DirectDownloadLinkException as e:
        raise e
    return details


@lru_cache(1)
def _gofile_salt(_slot):
    try:
        js = get("https://gofile.io/js/wt.obf.js", timeout=15).text
        js = sub(r"\\x([0-9a-f]{2})", lambda m: chr(int(m[1], 16)), js)
        if salt := search(r"'([0-9a-f]{14})'", js[js.index("generateWT") :]):
            return salt[1]
    except Exception:
        pass
    return "12af056dacea0b"


def gofile(url):
    try:
        if "::" in url:
            _password = url.split("::")[-1]
            _password = sha256(_password.encode("utf-8")).hexdigest()
            url = url.split("::")[-2]
        else:
            _password = ""
        _id = url.split("/")[-1]
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}")

    def __add_content_item(node, folderPath, details):
        if not folderPath:
            folderPath = details["title"]
        item = {
            "path": ospath.join(folderPath),
            "filename": node["name"],
            "url": node["link"],
        }
        if "size" in node:
            size = node["size"]
            if isinstance(size, str) and size.isdigit():
                size = float(size)
            details["total_size"] += size
        details["contents"].append(item)
        return folderPath

    def __get_token(session):
        headers = {
            "User-Agent": user_agent,
            "Accept-Encoding": "gzip, deflate, br",
            "Accept": "*/*",
            "Connection": "keep-alive",
        }
        __url = "https://api.gofile.io/accounts"
        try:
            __res = session.post(__url, headers=headers).json()
            if __res["status"] != "ok":
                raise DirectDownloadLinkException("ERROR: Failed to get token.")
            return __res["data"]["token"]
        except Exception as e:
            raise e

    def __fetch_links(session, _id, folderPath=""):
        _url = f"https://api.gofile.io/contents/{_id}?cache=true"
        time_slot = int(time()) // 14400
        raw = f"{user_agent}::en-US::{token}::{time_slot}::{_gofile_salt(time_slot)}"
        wt = sha256(raw.encode()).hexdigest()
        headers = {
            "User-Agent": user_agent,
            "Accept-Encoding": "gzip, deflate, br",
            "Accept": "*/*",
            "Connection": "keep-alive",
            "Authorization": "Bearer" + " " + token,
            "X-Website-Token": wt,
            "X-BL": "en-US",
        }
        if _password:
            _url += f"&password={_password}"
        try:
            _json = session.get(_url, headers=headers).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}")
        if _json["status"] in "error-passwordRequired":
            raise DirectDownloadLinkException(
                f"ERROR:\n{PASSWORD_ERROR_MESSAGE.format(url)}"
            )
        if _json["status"] in "error-passwordWrong":
            raise DirectDownloadLinkException("ERROR: This password is wrong !")
        if _json["status"] in "error-notFound":
            raise DirectDownloadLinkException(
                "ERROR: File not found on gofile's server"
            )
        if _json["status"] in "error-notPublic":
            raise DirectDownloadLinkException("ERROR: This folder is not public")

        data = _json["data"]

        if not details["title"]:
            details["title"] = data["name"] if data["type"] == "folder" else _id

        if "children" not in data:
            __add_content_item(data, folderPath, details)
            return

        for content in data["children"].values():
            if content["type"] == "folder":
                if not content["public"]:
                    continue
                base = folderPath if folderPath else details["title"]
                newFolderPath = ospath.join(base, content["name"])
                __fetch_links(session, content["id"], newFolderPath)
            else:
                folderPath = __add_content_item(content, folderPath, details)

    details = {"contents": [], "title": "", "total_size": 0}
    with Session() as session:
        try:
            token = __get_token(session)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}")
        details["header"] = f"Cookie: accountToken={token}"
        try:
            __fetch_links(session, _id)
        except Exception as e:
            raise DirectDownloadLinkException(e)

    if len(details["contents"]) == 1:
        return (details["contents"][0]["url"], details["header"])
    return details


def mediafireFolder(url):
    if "::" in url:
        _password = url.split("::")[-1]
        url = url.split("::")[-2]
    else:
        _password = ""
    try:
        raw = url.split("/", 4)[-1]
        folderkey = raw.split("/", 1)[0]
        folderkey = folderkey.split(",")
    except Exception:
        raise DirectDownloadLinkException("ERROR: Could not parse ")
    if len(folderkey) == 1:
        folderkey = folderkey[0]
    details = {"contents": [], "title": "", "total_size": 0, "header": ""}

    session = create_scraper()
    adapter = HTTPAdapter(
        max_retries=Retry(total=10, read=10, connect=10, backoff_factor=0.3)
    )
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    session = create_scraper(
        browser={"browser": "firefox", "platform": "windows", "mobile": False},
        delay=10,
        sess=session,
    )
    folder_infos = []

    def __get_info(folderkey):
        try:
            if isinstance(folderkey, list):
                folderkey = ",".join(folderkey)
            _json = session.post(
                "https://www.mediafire.com/api/1.5/folder/get_info.php",
                data={
                    "recursive": "yes",
                    "folder_key": folderkey,
                    "response_format": "json",
                },
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(
                f"ERROR: {e.__class__.__name__} While getting info"
            )
        _res = _json["response"]
        if "folder_infos" in _res:
            folder_infos.extend(_res["folder_infos"])
        elif "folder_info" in _res:
            folder_infos.append(_res["folder_info"])
        elif "message" in _res:
            raise DirectDownloadLinkException(f"ERROR: {_res['message']}")
        else:
            raise DirectDownloadLinkException("ERROR: something went wrong!")

    try:
        __get_info(folderkey)
    except Exception as e:
        raise DirectDownloadLinkException(e)

    details["title"] = folder_infos[0]["name"]

    def __scraper(url):
        session = create_scraper()
        parsed_url = urlparse(url)
        url = f"{parsed_url.scheme}://{parsed_url.netloc}{parsed_url.path}"

        try:
            html = HTML(session.get(url).text)
        except Exception:
            return None
        if html.xpath("//div[@class='passwordPrompt']"):
            if not _password:
                raise DirectDownloadLinkException(
                    f"ERROR: {PASSWORD_ERROR_MESSAGE}".format(url)
                )
            try:
                html = HTML(session.post(url, data={"downloadp": _password}).text)
            except Exception:
                return None
            if html.xpath("//div[@class='passwordPrompt']"):
                return None
        try:
            final_link = __decode_url(html)
        except Exception:
            return None
        return final_link

    def __decode_url(html):
        enc_url = html.xpath('//a[@id="downloadButton"]')
        if enc_url:
            final_link = enc_url[0].attrib.get("href")
            scrambled = enc_url[0].attrib.get("data-scrambled-url")
            if final_link and scrambled:
                try:
                    final_link = b64decode(scrambled).decode("utf-8")
                    return final_link
                except Exception:
                    return None
            elif final_link.startswith("http"):
                return final_link
            elif final_link.startswith("//"):
                return __scraper(f"https:{final_link}")
            else:
                return None
        else:
            return None

    def __get_content(folderKey, folderPath="", content_type="folders"):
        try:
            params = {
                "content_type": content_type,
                "folder_key": folderKey,
                "response_format": "json",
            }
            _json = session.get(
                "https://www.mediafire.com/api/1.5/folder/get_content.php",
                params=params,
            ).json()
        except Exception as e:
            raise DirectDownloadLinkException(
                f"ERROR: {e.__class__.__name__} While getting content"
            )
        _res = _json["response"]
        if "message" in _res:
            raise DirectDownloadLinkException(f"ERROR: {_res['message']}")
        _folder_content = _res["folder_content"]
        if content_type == "folders":
            folders = _folder_content["folders"]
            for folder in folders:
                if folderPath:
                    newFolderPath = ospath.join(folderPath, folder["name"])
                else:
                    newFolderPath = ospath.join(folder["name"])
                __get_content(folder["folderkey"], newFolderPath)
            __get_content(folderKey, folderPath, "files")
        else:
            files = _folder_content["files"]
            for file in files:
                item = {}
                if not (_url := __scraper(file["links"]["normal_download"])):
                    continue
                item["filename"] = file["filename"]
                if not folderPath:
                    folderPath = details["title"]
                item["path"] = ospath.join(folderPath)
                item["url"] = _url
                if "size" in file:
                    size = file["size"]
                    if isinstance(size, str) and size.isdigit():
                        size = float(size)
                    details["total_size"] += size
                details["contents"].append(item)

    try:
        for folder in folder_infos:
            __get_content(folder["folderkey"], folder["name"])
    except Exception as e:
        raise DirectDownloadLinkException(e)
    finally:
        session.close()
    if len(details["contents"]) == 1:
        return (details["contents"][0]["url"], [details["header"]])
    return details


def cf_bypass(url):
    "DO NOT ABUSE THIS"
    try:
        data = {"cmd": "request.get", "url": url, "maxTimeout": 60000}
        _json = post(
            "https://cf.jmdkh.eu.org/v1",
            headers={"Content-Type": "application/json"},
            json=data,
        ).json()
        if _json["status"] == "ok":
            return _json["solution"]["response"]
    except Exception as e:
        e
    raise DirectDownloadLinkException("ERROR: Con't bypass cloudflare")


def send_cm_file(url, file_id=None):
    if "::" in url:
        _password = url.split("::")[-1]
        url = url.split("::")[-2]
    else:
        _password = ""
    _passwordNeed = False
    with create_scraper() as session:
        if file_id is None:
            try:
                html = HTML(session.get(url).text)
            except Exception as e:
                raise DirectDownloadLinkException(
                    f"ERROR: {e.__class__.__name__}"
                ) from e
            if html.xpath("//input[@name='password']"):
                _passwordNeed = True
            if not (file_id := html.xpath("//input[@name='id']/@value")):
                raise DirectDownloadLinkException("ERROR: file_id not found")
        try:
            data = {"op": "download2", "id": file_id}
            if _password and _passwordNeed:
                data["password"] = _password
            _res = session.post("https://send.cm/", data=data, allow_redirects=False)
            if "Location" in _res.headers:
                return (_res.headers["Location"], ["Referer: https://send.cm/"])
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if _passwordNeed:
            raise DirectDownloadLinkException(
                f"ERROR:\n{PASSWORD_ERROR_MESSAGE.format(url)}"
            )
        raise DirectDownloadLinkException("ERROR: Direct link not found")


def send_cm(url):
    if "/d/" in url:
        return send_cm_file(url)
    elif "/s/" not in url:
        file_id = url.split("/")[-1]
        return send_cm_file(url, file_id)
    splitted_url = url.split("/")
    details = {
        "contents": [],
        "title": "",
        "total_size": 0,
        "header": "Referer: https://send.cm/",
    }
    if len(splitted_url) == 5:
        url += "/"
        splitted_url = url.split("/")
    if len(splitted_url) >= 7:
        details["title"] = splitted_url[5]
    else:
        details["title"] = splitted_url[-1]
    session = Session()

    def __collectFolders(html):
        folders = []
        folders_urls = html.xpath("//h6/a/@href")
        folders_names = html.xpath("//h6/a/text()")
        for folders_url, folders_name in zip(folders_urls, folders_names):
            folders.append(
                {
                    "folder_link": folders_url.strip(),
                    "folder_name": folders_name.strip(),
                }
            )
        return folders

    def __getFile_link(file_id):
        try:
            _res = session.post(
                "https://send.cm/",
                data={"op": "download2", "id": file_id},
                allow_redirects=False,
            )
            if "Location" in _res.headers:
                return _res.headers["Location"]
        except Exception:
            pass

    def __getFiles(html):
        files = []
        hrefs = html.xpath('//tr[@class="selectable"]//a/@href')
        file_names = html.xpath('//tr[@class="selectable"]//a/text()')
        sizes = html.xpath('//tr[@class="selectable"]//span/text()')
        for href, file_name, size_text in zip(hrefs, file_names, sizes):
            files.append(
                {
                    "file_id": href.split("/")[-1],
                    "file_name": file_name.strip(),
                    "size": speed_string_to_bytes(size_text.strip()),
                }
            )
        return files

    def __writeContents(html_text, folderPath=""):
        folders = __collectFolders(html_text)
        for folder in folders:
            _html = HTML(cf_bypass(folder["folder_link"]))
            __writeContents(_html, ospath.join(folderPath, folder["folder_name"]))
        files = __getFiles(html_text)
        for file in files:
            if not (link := __getFile_link(file["file_id"])):
                continue
            item = {"url": link, "filename": file["filename"], "path": folderPath}
            details["total_size"] += file["size"]
            details["contents"].append(item)

    try:
        mainHtml = HTML(cf_bypass(url))
    except DirectDownloadLinkException as e:
        raise e
    except Exception as e:
        raise DirectDownloadLinkException(
            f"ERROR: {e.__class__.__name__} While getting mainHtml"
        )

    try:
        __writeContents(mainHtml, details["title"])
    except DirectDownloadLinkException as e:
        raise e
    except Exception as e:
        raise DirectDownloadLinkException(
            f"ERROR: {e.__class__.__name__} While writing Contents"
        )
    finally:
        session.close()
    if len(details["contents"]) == 1:
        return (details["contents"][0]["url"], [details["header"]])
    return details


def doods(url):
    if "/e/" in url:
        url = url.replace("/e/", "/d/")
    parsed_url = urlparse(url)
    with create_scraper() as session:
        try:
            html = HTML(session.get(url).text)
        except Exception as e:
            raise DirectDownloadLinkException(
                f"ERROR: {e.__class__.__name__} While fetching token link"
            ) from e
        if not (link := html.xpath("//div[@class='download-content']//a/@href")):
            raise DirectDownloadLinkException(
                "ERROR: Token Link not found or maybe not allow to download! open in browser."
            )
        link = f"{parsed_url.scheme}://{parsed_url.hostname}{link[0]}"
        sleep(2)
        try:
            _res = session.get(link)
        except Exception as e:
            raise DirectDownloadLinkException(
                f"ERROR: {e.__class__.__name__} While fetching download link"
            ) from e
    if not (link := search(r"window\.open\('(\S+)'", _res.text)):
        raise DirectDownloadLinkException("ERROR: Download link not found try again")
    return (link.group(1), [f"Referer: {parsed_url.scheme}://{parsed_url.hostname}/"])


def easyupload(url):
    if "::" in url:
        _password = url.split("::")[-1]
        url = url.split("::")[-2]
    else:
        _password = ""
    file_id = url.split("/")[-1]
    with create_scraper() as session:
        try:
            _res = session.get(url)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}")
        first_page_html = HTML(_res.text)
        if (
            first_page_html.xpath("//h6[contains(text(),'Password Protected')]")
            and not _password
        ):
            raise DirectDownloadLinkException(
                f"ERROR:\n{PASSWORD_ERROR_MESSAGE.format(url)}"
            )
        if not (
            match := search(
                r"https://eu(?:[1-9][0-9]?|100)\.easyupload\.io/action\.php", _res.text
            )
        ):
            raise DirectDownloadLinkException(
                "ERROR: Failed to get server for EasyUpload Link"
            )
        action_url = match.group()
        session.headers.update({"referer": "https://easyupload.io/"})
        recaptcha_params = {
            "k": "6LfWajMdAAAAAGLXz_nxz2tHnuqa-abQqC97DIZ3",
            "ar": "1",
            "co": "aHR0cHM6Ly9lYXN5dXBsb2FkLmlvOjQ0Mw..",
            "hl": "en",
            "v": "0hCdE87LyjzAkFO5Ff-v7Hj1",
            "size": "invisible",
            "cb": "c3o1vbaxbmwe",
        }
        if not (captcha_token := get_captcha_token(session, recaptcha_params)):
            raise DirectDownloadLinkException("ERROR: Captcha token not found")
        try:
            data = {
                "type": "download-token",
                "url": file_id,
                "value": _password,
                "captchatoken": captcha_token,
                "method": "regular",
            }
            json_resp = session.post(url=action_url, data=data).json()
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if "download_link" in json_resp:
        return json_resp["download_link"]
    elif "data" in json_resp:
        raise DirectDownloadLinkException(
            f"ERROR: Failed to generate direct link due to {json_resp['data']}"
        )
    raise DirectDownloadLinkException(
        "ERROR: Failed to generate direct link from EasyUpload."
    )


def filelions_and_streamwish(url):
    parsed_url = urlparse(url)
    hostname = parsed_url.hostname
    scheme = parsed_url.scheme
    if any(
        x in hostname
        for x in [
            "filelions.co",
            "filelions.live",
            "filelions.to",
            "filelions.site",
            "cabecabean.lol",
            "filelions.online",
            "mycloudz.cc",
        ]
    ):
        apiKey = Config.FILELION_API
        apiUrl = "https://vidhideapi.com"
    elif any(
        x in hostname
        for x in [
            "embedwish.com",
            "kissmovies.net",
            "kitabmarkaz.xyz",
            "wishfast.top",
            "streamwish.to",
        ]
    ):
        apiKey = Config.STREAMWISH_API
        apiUrl = "https://api.streamwish.com"
    if not apiKey:
        raise DirectDownloadLinkException(
            f"ERROR: API is not provided get it from {scheme}://{hostname}"
        )
    file_code = url.split("/")[-1]
    quality = ""
    if bool(file_code.strip().endswith(("_o", "_h", "_n", "_l"))):
        spited_file_code = file_code.rsplit("_", 1)
        quality = spited_file_code[1]
        file_code = spited_file_code[0]
    url = f"{scheme}://{hostname}/{file_code}"
    try:
        _res = get(
            f"{apiUrl}/api/file/direct_link",
            params={"key": apiKey, "file_code": file_code, "hls": "1"},
        ).json()
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if _res["status"] != 200:
        raise DirectDownloadLinkException(f"ERROR: {_res['msg']}")
    result = _res["result"]
    if not result["versions"]:
        raise DirectDownloadLinkException("ERROR: File Not Found")
    error = "\nProvide a quality to download the video\nAvailable Quality:"
    for version in result["versions"]:
        if quality == version["name"]:
            return version["url"]
        elif version["name"] == "l":
            error += "\nLow"
        elif version["name"] == "n":
            error += "\nNormal"
        elif version["name"] == "o":
            error += "\nOriginal"
        elif version["name"] == "h":
            error += "\nHD"
        error += f" <code>{url}_{version['name']}</code>"
    raise DirectDownloadLinkException(f"ERROR: {error}")


def streamvid(url: str):
    file_code = url.split("/")[-1]
    parsed_url = urlparse(url)
    url = f"{parsed_url.scheme}://{parsed_url.hostname}/d/{file_code}"
    quality_defined = bool(url.strip().endswith(("_o", "_h", "_n", "_l")))
    with create_scraper() as session:
        try:
            html = HTML(session.get(url).text)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if quality_defined:
            data = {}
            if not (inputs := html.xpath('//form[@id="F1"]//input')):
                raise DirectDownloadLinkException("ERROR: No inputs found")
            for i in inputs:
                if key := i.get("name"):
                    data[key] = i.get("value")
            try:
                html = HTML(session.post(url, data=data).text)
            except Exception as e:
                raise DirectDownloadLinkException(
                    f"ERROR: {e.__class__.__name__}"
                ) from e
            if not (
                script := html.xpath(
                    '//script[contains(text(),"document.location.href")]/text()'
                )
            ):
                if error := html.xpath(
                    '//div[@class="alert alert-danger"][1]/text()[2]'
                ):
                    raise DirectDownloadLinkException(f"ERROR: {error[0]}")
                raise DirectDownloadLinkException(
                    "ERROR: direct link script not found!"
                )
            if directLink := findall(r'document\.location\.href="(.*)"', script[0]):
                return directLink[0]
            raise DirectDownloadLinkException(
                "ERROR: direct link not found! in the script"
            )
        elif (qualities_urls := html.xpath('//div[@id="dl_versions"]/a/@href')) and (
            qualities := html.xpath('//div[@id="dl_versions"]/a/text()[2]')
        ):
            error = "\nProvide a quality to download the video\nAvailable Quality:"
            for quality_url, quality in zip(qualities_urls, qualities):
                error += f"\n{quality.strip()} <code>{quality_url}</code>"
            raise DirectDownloadLinkException(f"ERROR: {error}")
        elif error := html.xpath('//div[@class="not-found-text"]/text()'):
            raise DirectDownloadLinkException(f"ERROR: {error[0]}")
        raise DirectDownloadLinkException("ERROR: Something went wrong")


def streamhub(url):
    file_code = url.split("/")[-1]
    parsed_url = urlparse(url)
    url = f"{parsed_url.scheme}://{parsed_url.hostname}/d/{file_code}"
    with create_scraper() as session:
        try:
            html = HTML(session.get(url).text)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if not (inputs := html.xpath('//form[@name="F1"]//input')):
            raise DirectDownloadLinkException("ERROR: No inputs found")
        data = {}
        for i in inputs:
            if key := i.get("name"):
                data[key] = i.get("value")
        session.headers.update({"referer": url})
        sleep(1)
        try:
            html = HTML(session.post(url, data=data).text)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
        if directLink := html.xpath(
            '//a[@class="btn btn-primary btn-go downloadbtn"]/@href'
        ):
            return directLink[0]
        if error := html.xpath('//div[@class="alert alert-danger"]/text()[2]'):
            raise DirectDownloadLinkException(f"ERROR: {error[0]}")
        raise DirectDownloadLinkException("ERROR: direct link not found!")


def pcloud(url):
    parsed = urlparse(url.strip())
    if (parsed.hostname or "").lower() == "e.ploud.link":
        url = parsed._replace(netloc="e.pcloud.link").geturl()
    with create_scraper() as session:
        try:
            res = session.get(url)
        except Exception as e:
            raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    if link := findall(r'"downloadlink"\s*:\s*"([^"]+)"', res.text):
        return link[0].replace(r"\/", "/")
    raise DirectDownloadLinkException("ERROR: Direct link not found")


def tmpsend(url):
    parsed_url = urlparse(url)
    if any(x in parsed_url.path for x in ["thank-you", "download"]):
        query_params = parse_qs(parsed_url.query)
        if file_id := query_params.get("d"):
            file_id = file_id[0]
    elif not (file_id := parsed_url.path.strip("/")):
        raise DirectDownloadLinkException("ERROR: Invalid URL format")
    referer_url = f"https://tmpsend.com/thank-you?d={file_id}"
    header = [f"Referer: {referer_url}"]
    download_link = f"https://tmpsend.com/download?d={file_id}"
    return download_link, header


def qiwi(url):
    """qiwi.gg link generator
    based on https://github.com/aenulrofik"""
    file_id = url.split("/")[-1]
    try:
        res = get(url).text
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    tree = HTML(res)
    if name := tree.xpath('//h1[@class="page_TextHeading__VsM7r"]/text()'):
        ext = name[0].split(".")[-1]
        return f"https://spyderrock.com/{file_id}.{ext}"
    else:
        raise DirectDownloadLinkException("ERROR: File not found")


def mp4upload(url):
    with Session() as session:
        try:
            url = url.replace("embed-", "")
            req = session.get(url).text
            tree = HTML(req)
            inputs = tree.xpath("//input")
            header = ["Referer: https://www.mp4upload.com/"]
            data = {input.get("name"): input.get("value") for input in inputs}
            if not data:
                raise DirectDownloadLinkException("ERROR: File Not Found!")
            post = session.post(
                url,
                data=data,
                headers={
                    "User-Agent": user_agent,
                    "Referer": "https://www.mp4upload.com/",
                },
            ).text
            tree = HTML(post)
            inputs = tree.xpath('//form[@name="F1"]//input')
            data = {
                input.get("name"): input.get("value").replace(" ", "")
                for input in inputs
            }
            if not data:
                raise DirectDownloadLinkException("ERROR: File Not Found!")
            data["referer"] = url
            direct_link = session.post(url, data=data).url
            return direct_link, header
        except Exception:
            raise DirectDownloadLinkException("ERROR: File Not Found!")


def berkasdrive(url):
    """berkasdrive.com link generator
    by https://github.com/aenulrofik"""
    try:
        sesi = get(url).text
    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e.__class__.__name__}") from e
    html = HTML(sesi)
    if link := html.xpath("//script")[0].text.split('"')[1]:
        return b64decode(link).decode("utf-8")
    else:
        raise DirectDownloadLinkException("ERROR: File Not Found!")


def swisstransfer(link):
    matched_link = match(
        r"https://www\.swisstransfer\.com/d/([\w-]+)(?:\:\:(\w+))?", link
    )
    if not matched_link:
        raise DirectDownloadLinkException(
            f"ERROR: Invalid SwissTransfer link format {link}"
        )

    transfer_id, password = matched_link.groups()
    password = password or ""

    def encode_password(password):
        return b64encode(password.encode("utf-8")).decode("utf-8") if password else ""

    def getfile(transfer_id, password):
        url = f"https://www.swisstransfer.com/api/links/{transfer_id}"
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Authorization": encode_password(password) if password else "",
            "Content-Type": "" if password else "application/json",
        }
        response = get(url, headers=headers)

        if response.status_code == 200:
            try:
                return response.json(), [f"{k}: {v}" for k, v in headers.items() if v]
            except ValueError:
                raise DirectDownloadLinkException(
                    f"ERROR: Error parsing JSON response {response.text}"
                )
        raise DirectDownloadLinkException(
            f"ERROR: Error fetching file details {response.status_code}, {response.text}"
        )

    def gettoken(password, containerUUID, fileUUID):
        url = "https://www.swisstransfer.com/api/generateDownloadToken"
        headers = {
            "User-Agent": "Mozilla/5.0",
            "Content-Type": "application/json",
        }
        body = {
            "password": password,
            "containerUUID": containerUUID,
            "fileUUID": fileUUID,
        }

        response = post(url, headers=headers, json=body)

        if response.status_code == 200:
            return response.text.strip().replace('"', "")
        raise DirectDownloadLinkException(
            f"ERROR: Error generating download token {response.status_code}, {response.text}"
        )

    data, _ = getfile(transfer_id, password)
    if not data:
        return None

    try:
        container_uuid = data["data"]["containerUUID"]
        download_host = data["data"]["downloadHost"]
        files = data["data"]["container"]["files"]
        folder_name = data["data"]["container"]["message"] or "unknown"
    except (KeyError, IndexError, TypeError) as e:
        raise DirectDownloadLinkException(f"ERROR: Error parsing file details {e}")

    total_size = sum(file["fileSizeInBytes"] for file in files)

    if len(files) == 1:
        file = files[0]
        file_uuid = file["UUID"]
        token = gettoken(password, container_uuid, file_uuid)
        download_url = f"https://{download_host}/api/download/{transfer_id}/{file_uuid}?token={token}"
        return download_url, ["User-Agent:Mozilla/5.0"]

    contents = []
    for file in files:
        file_uuid = file["UUID"]
        file_name = file["fileName"]
        # file_size = file["fileSizeInBytes"]

        token = gettoken(password, container_uuid, file_uuid)
        if not token:
            continue

        download_url = f"https://{download_host}/api/download/{transfer_id}/{file_uuid}?token={token}"
        contents.append({"filename": file_name, "path": "", "url": download_url})

    return {
        "contents": contents,
        "title": folder_name,
        "total_size": total_size,
        "header": "User-Agent:Mozilla/5.0",
    }


def instagram(link: str) -> str:
    """
    Fetches the direct video download URL from an Instagram post.

    Args:
        link (str): The Instagram post URL.

    Returns:
        str: The direct video URL.

    Raises:
        DirectDownloadLinkException: If any error occurs during the process.
    """
    api_url = Config.INSTADL_API or "https://instagramcdn.vercel.app"
    full_url = f"{api_url}/api/video?postUrl={link}"

    try:
        response = get(full_url)
        response.raise_for_status()
        data = response.json()

        if (
            data.get("status") == "success"
            and "data" in data
            and "videoUrl" in data["data"]
        ):
            return data["data"]["videoUrl"]

        raise DirectDownloadLinkException("ERROR: Failed to retrieve video URL.")

    except Exception as e:
        raise DirectDownloadLinkException(f"ERROR: {e}")


def debrid_link(url):
    cget = create_scraper().request
    resp = cget(
        "POST",
        f"https://debrid-link.com/api/v2/downloader/add?access_token={Config.DEBRID_LINK_API}",
        data={"url": url},
    ).json()
    if not resp["success"]:
        raise DirectDownloadLinkException(
            f"ERROR: {resp['error']} & ERROR ID: {resp['error_id']}"
        )
    if isinstance(resp["value"], dict):
        return resp["value"]["downloadUrl"]
    elif isinstance(resp["value"], list):
        details = {
            "contents": [],
            "title": ospath.basename(url.rstrip("/")),
            "total_size": 0,
        }
        for dl in resp["value"]:
            if dl.get("expired", False):
                continue
            item = {
                "path": ospath.join(details["title"]),
                "filename": dl["name"],
                "url": dl["downloadUrl"],
            }
            if "size" in dl:
                details["total_size"] += dl["size"]
            details["contents"].append(item)
        return details
