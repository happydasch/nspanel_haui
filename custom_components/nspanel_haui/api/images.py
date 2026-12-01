"""Pictures the editor uploads, served back as the address a panel names.

A panel's picture holds an address and the hub fetches it over http(s), the way it
fetches any picture (``haui/page/info.py``). A file the user picks in the editor is
therefore stored where this integration serves it - ``nspanel_haui/images`` in Home
Assistant's configuration directory - and the entry keeps that address, so an
uploaded picture needs no folder of its own and survives a restart.

The stored files are served without Home Assistant's credentials, because the hub
fetches a picture the way it fetches anything else a panel names and has no token to
send. Only a decodable picture is ever written there, under a name taken from the
file and stripped to letters, digits and dashes, so the address cannot reach another
file.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any

from aiohttp import web
from homeassistant.components.http.decorators import require_admin
from homeassistant.helpers.http import HomeAssistantView
from PIL import Image

from ..haui.picture.image_program import ImageProgramError, decode_image
from .common import ApiError, api_errors, error

#: The most a picture may weigh, the cap the draw services read a picture under
#: (``services.IMAGE_MAX_BYTES``): a 4 MiB PNG is 4000x4000, far past anything the
#: display can show.
UPLOAD_MAX_BYTES = 4 * 1024 * 1024
#: Where pictures are kept, under Home Assistant's configuration directory.
UPLOAD_FOLDER = "nspanel_haui"
#: The address a stored picture is served at; a panel keeps this path.
IMAGE_URL = "/api/nspanel_haui/image"
#: The formats a picture is stored as, with the extension its file gets. Pillow
#: decodes more, but these are what a phone, a screenshot and the web hand over.
_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "GIF": ".gif", "BMP": ".bmp", "WEBP": ".webp"}
#: What a name may not hold: only these characters survive, so a served name can
#: address nothing but a file this view wrote.
_UNSAFE = re.compile(r"[^A-Za-z0-9]+")
_MAX_STEM = 60
#: The content type of each stored format.
_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".bmp": "image/bmp",
    ".webp": "image/webp",
}


class ImageUploadView(HomeAssistantView):
    """Accept one picture and answer the address a panel names it by."""

    url = "/api/nspanel_haui/images"
    name = "api:nspanel_haui:images"
    requires_auth = True

    @require_admin
    @api_errors
    async def post(self, request: web.Request) -> web.Response:
        """Store the uploaded picture under the name of the file that was picked."""
        hass = request.app["hass"]
        folder = _upload_folder(hass)
        data = await _read_upload(request)
        name = await hass.async_add_executor_job(_store, folder, _filename(request), data)
        return self.json({"status": "ok", "name": name, "url": f"{IMAGE_URL}/{name}"})


class ImageView(HomeAssistantView):
    """Serve a stored picture: the hub fetches the address a panel holds."""

    url = "/api/nspanel_haui/image/{name}"
    name = "api:nspanel_haui:image"
    requires_auth = False

    @api_errors
    async def get(self, request: web.Request, name: str) -> web.Response:
        """Return the bytes of one stored picture."""
        hass = request.app["hass"]
        folder = _upload_folder(hass)
        target = _stored_path(folder, name)
        if target is None or not await hass.async_add_executor_job(target.is_file):
            return error(self, "No such picture", 404)
        data = await hass.async_add_executor_job(target.read_bytes)
        return web.Response(
            body=data,
            content_type=_content_type(target),
            # A panel that is shown again fetches the picture again, so nothing may
            # answer with the file that was there before.
            headers={"Cache-Control": "no-store"},
        )


def _upload_folder(hass: Any) -> Path:
    """The folder stored pictures live in, inside the configuration directory."""
    return Path(hass.config.path(UPLOAD_FOLDER)) / "images"


def _filename(request: web.Request) -> str:
    """The name of the file the editor picked ('' when it sent none)."""
    return str(request.query.get("filename", ""))


async def _read_upload(request: web.Request) -> bytes:
    """Read the uploaded file, refusing it as soon as it exceeds the picture cap.

    Raises:
        ApiError: When the file is empty or too large
    """
    too_large = ApiError(
        f"The picture is larger than the {UPLOAD_MAX_BYTES // (1024 * 1024)} MiB a picture may be",
        413,
    )
    if request.content_length is not None and request.content_length > UPLOAD_MAX_BYTES:
        raise too_large
    content = bytearray()
    async for chunk in request.content.iter_chunked(64 * 1024):
        if len(content) + len(chunk) > UPLOAD_MAX_BYTES:
            raise too_large
        content.extend(chunk)
    if not content:
        raise ApiError("The uploaded file is empty", 400)
    return bytes(content)


def _store(folder: Path, filename: str, data: bytes) -> str:
    """Write the picture and answer the name it is served under (blocking).

    The name is the picked file's own, so the address a panel keeps reads as the
    picture the user chose; a second picture with that name is kept beside the first
    instead of replacing it, and the same picture again is not written twice.

    Raises:
        ApiError: When the bytes are not a picture the display can draw
    """
    extension = _extension(data)
    folder.mkdir(parents=True, exist_ok=True)
    name = _free_name(folder, _stem(filename), extension, data)
    (folder / name).write_bytes(data)
    return name


def _extension(data: bytes) -> str:
    """The extension of a picture's format, refusing what the panel cannot draw.

    Raises:
        ApiError: When the bytes are not a decodable picture, or a format this keeps
    """
    try:
        decode_image(data)
        with Image.open(io.BytesIO(data)) as opened:
            image_format = (opened.format or "").upper()
    except (ImageProgramError, OSError) as exc:
        raise ApiError(f"This file is not a picture the panel can draw: {exc}", 400) from exc
    extension = _EXTENSIONS.get(image_format)
    if extension is None:
        raise ApiError(
            f"A {image_format or 'that'} picture cannot be used; save it as "
            f"{', '.join(sorted(set(_EXTENSIONS.values())))} and upload it again",
            400,
        )
    return extension


def _stem(filename: str) -> str:
    """The name a picture is stored under, taken from the file the user picked.

    Everything but letters and digits becomes a dash, and a leading dot cannot
    survive: the served name has to stay a plain, visible file name.
    """
    stem = _UNSAFE.sub("-", Path(filename).stem).strip("-.")[:_MAX_STEM].strip("-.")
    return stem or "picture"


def _free_name(folder: Path, stem: str, extension: str, data: bytes) -> str:
    """The name to store under: reused for the same picture, never overwritten."""
    name = f"{stem}{extension}"
    number = 2
    while (folder / name).is_file() and (folder / name).read_bytes() != data:
        name = f"{stem}-{number}{extension}"
        number += 1
    return name


def _stored_path(folder: Path, name: str) -> Path | None:
    """The file a served name points at, or None for a name that is not a plain one."""
    if Path(name).name != name or name.startswith("."):
        return None
    return folder / name


def _content_type(path: Path) -> str:
    """The content type of a stored picture, from its extension."""
    return _CONTENT_TYPES.get(path.suffix.lower(), "application/octet-stream")
