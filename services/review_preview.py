"""Short-lived, private first-page previews for the local Flask process."""
from io import BytesIO
from threading import Lock, Timer
from secrets import token_urlsafe

from modules.document_processing.grid import page_image

_cache = {}
_lock = Lock()


def discard(key):
    with _lock:
        _cache.pop(key, None)


def create(path, owner):
    image = page_image(path)
    image.thumbnail((1800, 2400))
    buffer = BytesIO()
    image.save(buffer, "JPEG", quality=92)
    key = token_urlsafe(24)
    with _lock:
        if len(_cache) >= 12:
            _cache.pop(next(iter(_cache)))
        _cache[key] = (owner, buffer.getvalue())
    expiry = Timer(900, discard, args=(key,))
    expiry.daemon = True
    expiry.start()
    return key


def read(key, owner):
    with _lock:
        entry = _cache.get(key)
        if entry and entry[0] == owner:
            return entry[1]
