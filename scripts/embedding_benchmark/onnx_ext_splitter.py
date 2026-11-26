"""Zero-RAM streaming ONNX inline-to-external initializer converter.

Converts a single-file `.onnx` protobuf (>500 MB) into a tiny `.onnx` graph
skeleton (<1 MB) + 64KB-aligned `.onnx_data` binary file on Drive E: using
read-only `mmap` (<15 MB Windows commit charge), enabling ONNX Runtime's
`session.use_external_initializer_file_buffers_directly = "1"` zero-commit mmap load.
"""

from __future__ import annotations

import mmap
from pathlib import Path

ALIGN_BYTES = 65536  # Windows VirtualAlloc / MapViewOfFile 64 KB granularity


def _read_varint(buf: mmap.mmap | bytes, pos: int) -> tuple[int, int]:
    result = 0
    shift = 0
    while True:
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, pos
        shift += 7


def _encode_varint(val: int) -> bytes:
    out = bytearray()
    while val > 0x7F:
        out.append((val & 0x7F) | 0x80)
        val >>= 7
    out.append(val & 0x7F)
    return bytes(out)


def _skip_field(buf: mmap.mmap | bytes, pos: int, wire_type: int) -> int:
    if wire_type == 0:
        _, pos = _read_varint(buf, pos)
        return pos
    if wire_type == 1:
        return pos + 8
    if wire_type == 2:
        length, pos = _read_varint(buf, pos)
        return pos + length
    if wire_type == 5:
        return pos + 4
    raise ValueError(f"Unsupported protobuf wire_type={wire_type} at pos={pos}")


def _encode_kv_entry(key: str, value: str) -> bytes:
    kb = key.encode("utf-8")
    vb = value.encode("utf-8")
    entry = b"\x0a" + _encode_varint(len(kb)) + kb + b"\x12" + _encode_varint(len(vb)) + vb
    # TensorProto.external_data = field 13, wire_type 2 -> tag 0x6a
    return b"\x6a" + _encode_varint(len(entry)) + entry


def _convert_tensor(
    mm: mmap.mmap,
    t_start: int,
    t_end: int,
    data_fh,
    ext_filename: str,
    min_bytes: int = 4096,
) -> bytes:
    pos = t_start
    kept_chunks: list[bytes] = []
    raw_slice: tuple[int, int] | None = None
    already_external = False

    while pos < t_end:
        field_start = pos
        tag, pos = _read_varint(mm, pos)
        field_num = tag >> 3
        wire_type = tag & 0x07

        if field_num == 9 and wire_type == 2:  # raw_data
            length, data_pos = _read_varint(mm, pos)
            pos = data_pos + length
            if length >= min_bytes:
                raw_slice = (data_pos, pos)
            else:
                kept_chunks.append(mm[field_start:pos])
        else:
            if field_num in (13, 14):
                already_external = True
            pos = _skip_field(mm, pos, wire_type)
            kept_chunks.append(mm[field_start:pos])

    if raw_slice is None or already_external:
        return mm[t_start:t_end]

    r_start, r_end = raw_slice
    raw_len = r_end - r_start

    cur_off = data_fh.tell()
    rem = cur_off % ALIGN_BYTES
    if rem != 0:
        data_fh.write(b"\x00" * (ALIGN_BYTES - rem))
        cur_off = data_fh.tell()

    # Stream in 4 MB slices from mmap to disk without allocating large buffers
    cursor = r_start
    step = 4 * 1024 * 1024
    while cursor < r_end:
        nxt = min(cursor + step, r_end)
        data_fh.write(mm[cursor:nxt])
        cursor = nxt

    kept_chunks.append(_encode_kv_entry("location", ext_filename))
    kept_chunks.append(_encode_kv_entry("offset", str(cur_off)))
    kept_chunks.append(_encode_kv_entry("length", str(raw_len)))
    # TensorProto.data_location = field 14, wire_type 0 -> tag 0x70, EXTERNAL = 1
    kept_chunks.append(b"\x70\x01")
    return b"".join(kept_chunks)


def convert_inline_onnx_to_external(src_onnx: Path, dst_onnx: Path) -> Path:
    ext_data_path = dst_onnx.with_suffix(".onnx_data")
    if dst_onnx.exists() and ext_data_path.exists() and ext_data_path.stat().st_size > 1024:
        return dst_onnx

    dst_onnx.parent.mkdir(parents=True, exist_ok=True)
    ext_filename = ext_data_path.name

    with src_onnx.open("rb") as src_fh, mmap.mmap(src_fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        total_len = len(mm)
        model_chunks: list[bytes] = []

        with ext_data_path.open("wb") as data_fh:
            pos = 0
            while pos < total_len:
                f_start = pos
                tag, pos = _read_varint(mm, pos)
                field_num = tag >> 3
                wire_type = tag & 0x07

                if field_num == 7 and wire_type == 2:  # ModelProto.graph
                    g_len, g_start = _read_varint(mm, pos)
                    g_end = g_start + g_len
                    pos = g_end

                    graph_chunks: list[bytes] = []
                    g_pos = g_start
                    while g_pos < g_end:
                        gf_start = g_pos
                        gtag, g_pos = _read_varint(mm, g_pos)
                        g_field = gtag >> 3
                        g_wire = gtag & 0x07

                        if g_field == 5 and g_wire == 2:  # GraphProto.initializer
                            t_len, t_start = _read_varint(mm, g_pos)
                            t_end = t_start + t_len
                            g_pos = t_end
                            new_tensor = _convert_tensor(mm, t_start, t_end, data_fh, ext_filename)
                            graph_chunks.append(b"\x2a" + _encode_varint(len(new_tensor)) + new_tensor)
                        else:
                            g_pos = _skip_field(mm, g_pos, g_wire)
                            graph_chunks.append(mm[gf_start:g_pos])

                    new_graph = b"".join(graph_chunks)
                    model_chunks.append(b"\x3a" + _encode_varint(len(new_graph)) + new_graph)
                else:
                    pos = _skip_field(mm, pos, wire_type)
                    model_chunks.append(mm[f_start:pos])

        dst_onnx.write_bytes(b"".join(model_chunks))

    return dst_onnx

