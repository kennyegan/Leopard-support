"""TechSpot step screenshots, kept in memory once read (about 10 MB per corpus) with their sizes."""

import logging
import struct
import threading

_data: dict[tuple[str, str], bytes] = {}
_sizes: dict[tuple[str, str], tuple[int, int] | None] = {}


def webp_size(data):
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8 ":
        width, height = struct.unpack("<HH", data[26:30])
        return width & 0x3FFF, height & 0x3FFF
    if chunk == b"VP8L":
        bits = int.from_bytes(data[21:25], "little")
        return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if chunk == b"VP8X":
        return int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1
    return None


def _keep(version, ident, data):
    _data[(version, ident)] = bytes(data)
    _sizes[(version, ident)] = webp_size(_data[(version, ident)])


def _fetch(conn, version, ids):
    missing = [i for i in dict.fromkeys(ids) if (version, i) not in _data]
    if missing:
        for row in conn.execute(
            "SELECT id,data FROM kb_images WHERE corpus_version=%s AND id = ANY(%s)", (version, missing)
        ).fetchall():
            _keep(version, row["id"], row["data"])


def image(conn, version, ident):
    _fetch(conn, version, [ident])
    return _data.get((version, ident))


def sizes(conn, version, ids):
    """{id: [width, height]} so the page can reserve space before a screenshot arrives."""
    if not ids:
        return {}
    _fetch(conn, version, ids)
    return {i: list(_sizes[(version, i)]) for i in ids if _sizes.get((version, i))}


def warm(connection, version):
    """Read every screenshot of the corpus in the background so the first walkthrough isn't waiting."""

    def run():
        try:
            with connection() as conn:
                for row in conn.execute("SELECT id,data FROM kb_images WHERE corpus_version=%s", (version,)):
                    _keep(version, row["id"], row["data"])
        except Exception:  # A cold cache only costs speed.
            logging.getLogger("techspot.images").exception("kb_images_warm_failed")

    threading.Thread(target=run, daemon=True).start()
