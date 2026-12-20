import struct

from open_webui.routers.audio import _unwrap_nested_wav


def wav(pcm: bytes) -> bytes:
    fmt = struct.pack('<HHIIHH', 1, 1, 24000, 48000, 2, 16)
    body = b'WAVE' + b'fmt ' + struct.pack('<I', 16) + fmt + b'data' + struct.pack('<I', len(pcm)) + pcm
    return b'RIFF' + struct.pack('<I', len(body)) + body


def test_inner_wav_replaces_the_doubled_header():
    inner = wav(b'\x01\x00' * 100)
    assert _unwrap_nested_wav(wav(inner)) == inner


def test_plain_wav_and_other_formats_are_untouched():
    plain = wav(b'\x01\x00' * 100)
    assert _unwrap_nested_wav(plain) == plain
    assert _unwrap_nested_wav(b'ID3\x04mp3data') == b'ID3\x04mp3data'
    assert _unwrap_nested_wav(b'') == b''
