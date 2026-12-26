# Dependency-Free Pure-Python HD Video Muxer (ISO-BMFF .mp4 + RIFF MJPG .avi + Baseline JPEG Fallback).
from __future__ import annotations

import io
import math
import struct
from pathlib import Path
from typing import List, Optional, Tuple

_STD_LUMA_Q = [
    16, 11, 10, 16, 24, 40, 51, 61,
    12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77,
    24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101,
    72, 92, 95, 98, 112, 100, 103, 99,
]

_ZIGZAG = [
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63,
]

_DC_NR_CODES = [0, 1, 5, 1, 1, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0]
_DC_VALUES = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]

_AC_NR_CODES = [0, 2, 1, 3, 3, 2, 4, 3, 5, 5, 4, 4, 0, 0, 1, 0x7D]
_AC_VALUES = [
    0x01, 0x02, 0x03, 0x00, 0x04, 0x11, 0x05, 0x12,
    0x21, 0x31, 0x41, 0x06, 0x13, 0x51, 0x61, 0x07,
    0x22, 0x71, 0x14, 0x32, 0x81, 0x91, 0xA1, 0x08,
    0x23, 0x42, 0xB1, 0xC1, 0x15, 0x52, 0xD1, 0xF0,
    0x24, 0x33, 0x62, 0x72, 0x82, 0x09, 0x0A, 0x16,
    0x17, 0x18, 0x19, 0x1A, 0x25, 0x26, 0x27, 0x28,
    0x29, 0x2A, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39,
    0x3A, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49,
    0x4A, 0x53, 0x54, 0x55, 0x56, 0x57, 0x58, 0x59,
    0x5A, 0x63, 0x64, 0x65, 0x66, 0x67, 0x68, 0x69,
    0x6A, 0x73, 0x74, 0x75, 0x76, 0x77, 0x78, 0x79,
    0x7A, 0x83, 0x84, 0x85, 0x86, 0x87, 0x88, 0x89,
    0x8A, 0x92, 0x93, 0x94, 0x95, 0x96, 0x97, 0x98,
    0x99, 0x9A, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7,
    0xA8, 0xA9, 0xAA, 0xB2, 0xB3, 0xB4, 0xB5, 0xB6,
    0xB7, 0xB8, 0xB9, 0xBA, 0xC2, 0xC3, 0xC4, 0xC5,
    0xC6, 0xC7, 0xC8, 0xC9, 0xCA, 0xD2, 0xD3, 0xD4,
    0xD5, 0xD6, 0xD7, 0xD8, 0xD9, 0xDA, 0xE1, 0xE2,
    0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA,
    0xF1, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8,
    0xF9, 0xFA,
]


def _build_huff_table(nr_codes: List[int], values: List[int]) -> dict:
    code = 0
    idx = 0
    table = {}
    for length in range(1, 17):
        for _ in range(nr_codes[length - 1]):
            table[values[idx]] = (code, length)
            code += 1
            idx += 1
        code <<= 1
    return table


def encode_rgb_buffer_to_jpeg_bytes(width: int, height: int, rgb_bytes: bytes, quality: int = 84, force_stdlib: bool = False) -> bytes:
    if not force_stdlib:
        try:
            from PIL import Image
            img = Image.frombytes("RGB", (width, height), bytes(rgb_bytes))
            bio = io.BytesIO()
            img.save(bio, format="JPEG", quality=quality, optimize=True)
            return bio.getvalue()
        except Exception:
            pass

    dc_tbl = _build_huff_table(_DC_NR_CODES, _DC_VALUES)
    ac_tbl = _build_huff_table(_AC_NR_CODES, _AC_VALUES)
    cos_lut = [
        [math.cos((2 * x + 1) * u * math.pi / 16.0) * (1.0 / math.sqrt(2.0) if u == 0 else 1.0) for x in range(8)]
        for u in range(8)
    ]
    out = bytearray()
    out += bytes([0xFF, 0xD8])
    out += bytes([0xFF, 0xE0, 0x00, 0x10]) + b"JFIF\x00" + bytes([0x01, 0x01, 0x00, 0x00, 0x01, 0x00, 0x01, 0x00, 0x00])
    q_zig = bytes(_STD_LUMA_Q[i] for i in _ZIGZAG)
    out += bytes([0xFF, 0xDB, 0x00, 0x43, 0x00]) + q_zig
    out += struct.pack(">BBHHBBBB", 0xFF, 0xC0, 11, 8, height, width, 1, 1) + bytes([0x11, 0x00])
    dht_dc = bytes([0x00] + _DC_NR_CODES + _DC_VALUES)
    out += struct.pack(">BBH", 0xFF, 0xC4, len(dht_dc) + 2) + dht_dc
    dht_ac = bytes([0x10] + _AC_NR_CODES + _AC_VALUES)
    out += struct.pack(">BBH", 0xFF, 0xC4, len(dht_ac) + 2) + dht_ac
    out += bytes([0xFF, 0xDA, 0x00, 0x08, 0x01, 0x01, 0x00, 0x00, 0x3F, 0x00])

    bit_buf = 0
    bit_cnt = 0

    def put_bits(val: int, nbits: int) -> None:
        nonlocal bit_buf, bit_cnt
        bit_buf = (bit_buf << nbits) | (val & ((1 << nbits) - 1))
        bit_cnt += nbits
        while bit_cnt >= 8:
            bit_cnt -= 8
            b = (bit_buf >> bit_cnt) & 0xFF
            out.append(b)
            if b == 0xFF:
                out.append(0x00)

    def mag_cat(v: int) -> Tuple[int, int]:
        if v == 0:
            return 0, 0
        av = abs(v)
        cat = av.bit_length()
        bits = v if v > 0 else ((1 << cat) - 1 + v)
        return cat, bits

    prev_dc = 0
    for by in range(0, height, 8):
        for bx in range(0, width, 8):
            blk = [[0.0] * 8 for _ in range(8)]
            for y in range(8):
                py = min(height - 1, by + y)
                row_off = py * width * 3
                for x in range(8):
                    px = min(width - 1, bx + x)
                    o = row_off + px * 3
                    lum = 0.299 * rgb_bytes[o] + 0.587 * rgb_bytes[o + 1] + 0.114 * rgb_bytes[o + 2]
                    blk[y][x] = lum - 128.0

            tmp = [[0.0] * 8 for _ in range(8)]
            for y in range(8):
                for u in range(8):
                    tmp[y][u] = sum(blk[y][x] * cos_lut[u][x] for x in range(8)) * 0.5
            coeffs = [0] * 64
            for v in range(8):
                for u in range(8):
                    val = sum(tmp[y][u] * cos_lut[v][y] for y in range(8)) * 0.5
                    coeffs[v * 8 + u] = int(round(val / _STD_LUMA_Q[v * 8 + u]))

            zz = [coeffs[i] for i in _ZIGZAG]
            diff = zz[0] - prev_dc
            prev_dc = zz[0]
            cat, bits = mag_cat(diff)
            c_val, c_len = dc_tbl[cat]
            put_bits(c_val, c_len)
            if cat > 0:
                put_bits(bits, cat)

            zero_run = 0
            for k in range(1, 64):
                ac = zz[k]
                if ac == 0:
                    zero_run += 1
                else:
                    while zero_run >= 16:
                        c_val, c_len = ac_tbl[0xF0]
                        put_bits(c_val, c_len)
                        zero_run -= 16
                    cat, bits = mag_cat(ac)
                    c_val, c_len = ac_tbl[(zero_run << 4) | cat]
                    put_bits(c_val, c_len)
                    put_bits(bits, cat)
                    zero_run = 0
            if zero_run > 0:
                c_val, c_len = ac_tbl[0x00]
                put_bits(c_val, c_len)

    if bit_cnt > 0:
        put_bits((1 << (8 - bit_cnt)) - 1, 8 - bit_cnt)
    out += bytes([0xFF, 0xD9])
    return bytes(out)


def _mp4_box(box_type: bytes, payload: bytes) -> bytes:
    return struct.pack(">I4s", 8 + len(payload), box_type) + payload


def mux_jpeg_frames_to_iso_mp4(
    out_mp4: Path,
    jpeg_slides: List[bytes],
    seconds_per_slide: int = 16,
    fps: int = 2,
    width: int = 1280,
    height: int = 720,
    frame_duration_sec: Optional[int] = None,
) -> int:
    if frame_duration_sec is not None and frame_duration_sec >= 1:
        frames_per_slide = max(1, seconds_per_slide // frame_duration_sec)
        timescale = 1000
        sample_delta = frame_duration_sec * 1000
    else:
        frames_per_slide = max(1, seconds_per_slide * fps)
        timescale = max(1, fps) * 1000
        sample_delta = 1000

    expanded_frames: List[bytes] = []
    for slide_bytes in jpeg_slides:
        for _ in range(frames_per_slide):
            expanded_frames.append(slide_bytes)

    num_samples = len(expanded_frames)
    total_duration = num_samples * sample_delta

    ftyp = _mp4_box(b"ftyp", b"isom" + struct.pack(">I", 0x200) + b"isomiso2mp41")
    mdat_header_offset = len(ftyp) + 8
    mdat_payload = bytearray()
    sample_sizes: List[int] = []
    chunk_offsets: List[int] = []

    for jb in expanded_frames:
        chunk_offsets.append(mdat_header_offset + len(mdat_payload))
        sample_sizes.append(len(jb))
        mdat_payload.extend(jb)

    mdat = _mp4_box(b"mdat", bytes(mdat_payload))
    mvhd_body = (
        struct.pack(">IIIIII", 0, 0, 0, timescale, total_duration, 0x00010000)
        + struct.pack(">H", 0x0100)
        + (b"\x00" * 10)
        + struct.pack(">9I", 0x00010000, 0, 0, 0, 0x00010000, 0, 0, 0, 0x40000000)
        + (b"\x00" * 24)
        + struct.pack(">I", 2)
    )
    mvhd = _mp4_box(b"mvhd", mvhd_body)
    tkhd_body = (
        struct.pack(">IIIIII", 0x00000003, 0, 0, 1, 0, total_duration)
        + (b"\x00" * 8)
        + struct.pack(">HHHH", 0, 0, 0, 0)
        + struct.pack(">9I", 0x00010000, 0, 0, 0, 0x00010000, 0, 0, 0, 0x40000000)
        + struct.pack(">II", width << 16, height << 16)
    )
    tkhd = _mp4_box(b"tkhd", tkhd_body)
    mdhd = _mp4_box(b"mdhd", struct.pack(">IIIIII", 0, 0, 0, timescale, total_duration, 0x55C40000))
    hdlr = _mp4_box(b"hdlr", struct.pack(">II4sIII", 0, 0, b"vide", 0, 0, 0) + b"NemotronForgeVideo\x00")
    vmhd = _mp4_box(b"vmhd", struct.pack(">IHHHH", 0x00000001, 0, 0, 0, 0))
    dref = _mp4_box(b"dref", struct.pack(">II", 0, 1) + _mp4_box(b"url ", struct.pack(">I", 1)))
    dinf = _mp4_box(b"dinf", dref)
    jpeg_entry_body = (
        (b"\x00" * 6)
        + struct.pack(">H", 1)
        + struct.pack(">HHIII", 0, 0, 0, 0, 0)
        + struct.pack(">HHII", width, height, 0x00480000, 0x00480000)
        + struct.pack(">IH", 0, 1)
        + (b"\x00" * 32)
        + struct.pack(">Hh", 0x0018, -1)
    )
    stsd = _mp4_box(b"stsd", struct.pack(">II", 0, 1) + _mp4_box(b"jpeg", jpeg_entry_body))
    stts = _mp4_box(b"stts", struct.pack(">IIII", 0, 1, num_samples, sample_delta))
    stsc = _mp4_box(b"stsc", struct.pack(">IIIII", 0, 1, 1, 1, 1))
    stsz = _mp4_box(b"stsz", struct.pack(">III", 0, 0, num_samples) + struct.pack(f">{num_samples}I", *sample_sizes))
    stco = _mp4_box(b"stco", struct.pack(">II", 0, num_samples) + struct.pack(f">{num_samples}I", *chunk_offsets))

    stbl = _mp4_box(b"stbl", stsd + stts + stsc + stsz + stco)
    minf = _mp4_box(b"minf", vmhd + dinf + stbl)
    mdia = _mp4_box(b"mdia", mdhd + hdlr + minf)
    trak = _mp4_box(b"trak", tkhd + mdia)
    moov = _mp4_box(b"moov", mvhd + trak)

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    full_bytes = ftyp + mdat + moov
    out_mp4.write_bytes(full_bytes)
    return len(full_bytes)


def mux_jpeg_frames_to_riff_mjpg_avi(
    out_avi: Path,
    jpeg_slides: List[bytes],
    seconds_per_slide: int = 16,
    fps: int = 2,
    width: int = 1280,
    height: int = 720,
    frame_duration_sec: Optional[int] = None,
) -> int:
    if frame_duration_sec is not None and frame_duration_sec >= 1:
        frames_per_slide = max(1, seconds_per_slide // frame_duration_sec)
        dw_scale = frame_duration_sec
        dw_rate = 1
        usec_per_frame = int(frame_duration_sec * 1_000_000)
    else:
        frames_per_slide = max(1, seconds_per_slide * fps)
        dw_scale = 1
        dw_rate = max(1, fps)
        usec_per_frame = int(round(1_000_000.0 / dw_rate))

    frames: List[bytes] = []
    for sb in jpeg_slides:
        for _ in range(frames_per_slide):
            frames.append(sb)

    total_frames = len(frames)
    max_frame_size = max((len(f) for f in frames), default=0)

    def riff_chunk(fourcc: bytes, payload: bytes) -> bytes:
        pad = b"\x00" if (len(payload) % 2 == 1) else b""
        return fourcc + struct.pack("<I", len(payload)) + payload + pad

    def riff_list(list_type: bytes, payload: bytes) -> bytes:
        body = list_type + payload
        pad = b"\x00" if (len(body) % 2 == 1) else b""
        return b"LIST" + struct.pack("<I", len(body)) + body + pad

    avih = riff_chunk(
        b"avih",
        struct.pack(
            "<14I",
            usec_per_frame, max_frame_size * dw_rate, 0, 0x10,
            total_frames, 0, 1, max_frame_size, width, height, 0, 0, 0, 0,
        ),
    )
    strh = riff_chunk(
        b"strh",
        struct.pack(
            "<4s4sIHHIIIIIIII4H",
            b"vids", b"MJPG", 0, 0, 0, 0, dw_scale, dw_rate, 0, total_frames, max_frame_size, 10000, 0, 0, 0, width, height,
        ),
    )
    strf = riff_chunk(
        b"strf",
        struct.pack("<IiiHH4sIiiII", 40, width, height, 1, 24, b"MJPG", width * height * 3, 0, 0, 0, 0),
    )
    hdrl = riff_list(b"hdrl", avih + riff_list(b"strl", strh + strf))

    movi_chunks = bytearray()
    idx1_entries = bytearray()
    offset_in_movi = 4
    for jb in frames:
        chunk_bytes = riff_chunk(b"00dc", jb)
        idx1_entries.extend(struct.pack("<4sIII", b"00dc", 0x10, offset_in_movi, len(jb)))
        movi_chunks.extend(chunk_bytes)
        offset_in_movi += len(chunk_bytes)

    movi = riff_list(b"movi", bytes(movi_chunks))
    idx1 = riff_chunk(b"idx1", bytes(idx1_entries))
    avi_body = b"AVI " + hdrl + movi + idx1
    full_avi = b"RIFF" + struct.pack("<I", len(avi_body)) + avi_body
    out_avi.parent.mkdir(parents=True, exist_ok=True)
    out_avi.write_bytes(full_avi)
    return len(full_avi)
