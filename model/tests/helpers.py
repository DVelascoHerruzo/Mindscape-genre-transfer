"""Builders for tiny MIDI files, so tests need no binary fixtures."""


def varlen(n):
    out = [n & 127]
    while n > 127:
        n >>= 7
        out.append(128 | (n & 127))
    return bytes(reversed(out))


def midi_bytes(*tracks, tpq=480):
    """Each track is a list of (absolute_tick, raw_event_bytes)."""
    out = b"MThd" + (6).to_bytes(4, "big") + (1).to_bytes(2, "big")
    out += len(tracks).to_bytes(2, "big") + tpq.to_bytes(2, "big")
    for events in tracks:
        body, now = b"", 0
        for tick, event in events:
            body += varlen(tick - now) + event
            now = tick
        body += b"\x00\xff\x2f\x00"
        out += b"MTrk" + len(body).to_bytes(4, "big") + body
    return out


def tempo(us):
    return b"\xff\x51\x03" + us.to_bytes(3, "big")
