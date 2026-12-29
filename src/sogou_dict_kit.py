#!/usr/bin/env python3
"""
sogou-dict-kit: Zero-dependency toolkit for Sogou Pinyin (.scel / Phrases.ini),
Windows 10/11 Microsoft Pinyin (mschxudp .dat), Rime (.dict.yaml / custom_phrase.txt),
and macOS Text Substitutions (.plist).

Pure Python 3 standard library. No third-party packages required.
License: MIT
"""

from __future__ import annotations

import argparse
import csv
import datetime as _dt
import io
import json
import re
import struct
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape as xml_escape

SCEL_MAGIC = b"\x40\x15\x00\x00\x44\x43\x53\x01\x01\x00\x00\x00"
SCEL_PY_MAGIC = b"\x9d\x01\x00\x00"
MS_UDP_MAGIC = b"mschxudp"
MS_EPOCH_UNIX = 946684800  # 2000-01-01T00:00:00Z

VALID_SOGOU_MACROS = {
    "$year", "$year_yy", "$year_cn", "$month", "$month_mm", "$month_cn",
    "$day", "$day_dd", "$day_cn", "$weekday", "$weekday_cn",
    "$fullhour", "$halfhour", "$ampm", "$minute", "$second",
    "$lunaryear", "$lunarmonth", "$lunarday",
}


@dataclass
class DictEntry:
    word: str
    code: str
    rank: int = 1
    freq: int = 100
    multiline: bool = False


@dataclass
class ScelMetadata:
    name: str = ""
    category: str = ""
    description: str = ""
    examples: str = ""
    pinyin_count: int = 0
    word_count: int = 0


def _decode_utf16le_z(buf: bytes) -> str:
    """Decode a null-terminated UTF-16LE byte buffer safely."""
    chars: List[str] = []
    limit = len(buf) - (len(buf) % 2)
    for i in range(0, limit, 2):
        code_unit = struct.unpack_from("<H", buf, i)[0]
        if code_unit == 0:
            break
        chars.append(chr(code_unit))
    return "".join(chars).replace("\r\n", "\n").replace("\r", "\n").replace("\u3000", " ").strip()


def parse_scel_bytes(data: bytes) -> Tuple[ScelMetadata, List[DictEntry]]:
    """Parse a Sogou .scel binary cell dictionary."""
    if len(data) < 0x2628:
        raise ValueError(f"File too small ({len(data)} bytes) to be a valid .scel dictionary.")
    if data[:4] != b"\x40\x15\x00\x00":
        raise ValueError("Invalid .scel header magic (expected 40 15 00 00).")

    meta = ScelMetadata(
        name=_decode_utf16le_z(data[0x130:0x338]),
        category=_decode_utf16le_z(data[0x338:0x540]),
        description=_decode_utf16le_z(data[0x540:0xD40]),
        examples=_decode_utf16le_z(data[0xD40:0x1540]),
    )

    # Parse global pinyin table (0x1540 .. 0x2628)
    pos = 0x1540
    if data[pos:pos + 4] == SCEL_PY_MAGIC:
        pos += 4
    py_table: Dict[int, str] = {}
    while pos + 4 <= 0x2628:
        py_idx, py_len = struct.unpack_from("<HH", data, pos)
        pos += 4
        if py_len == 0 or pos + py_len > 0x2628:
            break
        py_str = data[pos:pos + py_len].decode("utf-16le", errors="ignore").strip("\x00")
        py_table[py_idx] = py_str
        pos += py_len
    meta.pinyin_count = len(py_table)

    # Parse Chinese word/phrase entries (0x2628 .. EOF)
    pos = 0x2628
    end = len(data)
    entries: List[DictEntry] = []
    while pos + 4 <= end:
        same_count, py_bytes_len = struct.unpack_from("<HH", data, pos)
        pos += 4
        if same_count == 0 or py_bytes_len == 0 or pos + py_bytes_len > end:
            break
        py_syllables: List[str] = []
        for off in range(0, py_bytes_len - (py_bytes_len % 2), 2):
            idx = struct.unpack_from("<H", data, pos + off)[0]
            syl = py_table.get(idx, "")
            if syl:
                py_syllables.append(syl)
        pos += py_bytes_len
        pinyin_joined = "'".join(py_syllables)

        for rank_idx in range(1, same_count + 1):
            if pos + 2 > end:
                break
            word_len = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            if pos + word_len > end:
                break
            word = data[pos:pos + word_len].decode("utf-16le", errors="ignore").strip("\x00")
            pos += word_len
            if pos + 2 > end:
                break
            ext_len = struct.unpack_from("<H", data, pos)[0]
            pos += 2
            if pos + ext_len > end:
                break
            ext = data[pos:pos + ext_len]
            pos += ext_len
            freq = struct.unpack_from("<H", ext, 0)[0] if len(ext) >= 2 else 1
            if word:
                entries.append(DictEntry(word=word, code=pinyin_joined, rank=min(rank_idx, 9), freq=max(1, freq)))

    meta.word_count = len(entries)
    return meta, entries


def build_scel_bytes(
    entries: Sequence[DictEntry],
    name: str = "sogou-dict-kit 示例词库",
    category: str = "技术与办公",
    description: str = "由 sogou-dict-kit 生成的标准 .scel 二进制细胞词库",
    examples: str = "",
) -> bytes:
    """Build a spec-compliant Sogou .scel binary file (useful for testing & dictionary packaging)."""
    header = bytearray(0x1540)
    header[0:len(SCEL_MAGIC)] = SCEL_MAGIC

    def _put_u16(offset: int, max_len: int, text: str) -> None:
        raw = text.encode("utf-16le")[: max_len - 2]
        header[offset:offset + len(raw)] = raw

    _put_u16(0x130, 0x338 - 0x130, name)
    _put_u16(0x338, 0x540 - 0x338, category)
    _put_u16(0x540, 0xD40 - 0x540, description)
    if not examples:
        examples = " ".join(e.word for e in entries[:6])
    _put_u16(0xD40, 0x1540 - 0xD40, examples)

    # Collect unique syllables for 0x1540..0x2628 pinyin table
    syllable_set = sorted({
        syl
        for e in entries
        for syl in re.split(r"['\s]+", e.code.strip().lower())
        if syl
    })
    py_to_idx = {syl: i for i, syl in enumerate(syllable_set)}

    py_sec = bytearray(0x2628 - 0x1540)
    py_sec[0:4] = SCEL_PY_MAGIC
    cursor = 4
    for syl, idx in py_to_idx.items():
        syl_b = syl.encode("utf-16le")
        if cursor + 4 + len(syl_b) > len(py_sec):
            raise ValueError("Too many unique pinyin syllables for .scel fixed table.")
        struct.pack_into("<HH", py_sec, cursor, idx, len(syl_b))
        cursor += 4
        py_sec[cursor:cursor + len(syl_b)] = syl_b
        cursor += len(syl_b)

    # Group entries by normalized syllable sequence
    grouped: Dict[Tuple[int, ...], List[DictEntry]] = {}
    for e in entries:
        syls = [s for s in re.split(r"['\s]+", e.code.strip().lower()) if s]
        if not syls:
            continue
        key = tuple(py_to_idx[s] for s in syls)
        grouped.setdefault(key, []).append(e)

    body = bytearray()
    for py_ids, grp in grouped.items():
        body.extend(struct.pack("<HH", len(grp), len(py_ids) * 2))
        for idx in py_ids:
            body.extend(struct.pack("<H", idx))
        for e in grp:
            wb = e.word.encode("utf-16le")
            body.extend(struct.pack("<H", len(wb)))
            body.extend(wb)
            # 10-byte extension: uint16 freq + 8 zero bytes
            body.extend(struct.pack("<HHQ", 10, min(65535, max(1, e.freq)), 0))

    return bytes(header) + bytes(py_sec) + bytes(body)


def parse_phrases_ini(text: str) -> List[DictEntry]:
    """Parse Sogou Pinyin Phrases.ini (supports single-line, multi-line, comments, and dynamic macros)."""
    entries: List[DictEntry] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    hdr_re = re.compile(r"^([A-Za-z0-9_']+),(\d+)=(.*)$")

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith(";"):
            i += 1
            continue
        m = hdr_re.match(line)
        if not m:
            i += 1
            continue
        code = m.group(1).strip()
        rank = max(1, min(9, int(m.group(2))))
        rest = m.group(3)
        if rest != "":
            entries.append(DictEntry(word=rest, code=code, rank=rank, freq=100, multiline=False))
            i += 1
        else:
            # Multi-line phrase continues until next header, comment, or blank line before next header
            buf: List[str] = []
            i += 1
            while i < n:
                nxt = lines[i]
                if hdr_re.match(nxt) or nxt.strip().startswith(";"):
                    break
                buf.append(nxt)
                i += 1
            while buf and buf[-1] == "":
                buf.pop()
            if buf:
                entries.append(DictEntry(word="\n".join(buf), code=code, rank=rank, freq=100, multiline=True))
    return entries


def parse_mspinyin_dat_bytes(data: bytes) -> List[DictEntry]:
    """Parse Windows 10/11 Microsoft Pinyin user-defined phrase .dat (mschxudp) binary."""
    if len(data) < 0x40 or data[:8] != MS_UDP_MAGIC:
        raise ValueError("Invalid Microsoft Pinyin .dat file (missing 'mschxudp' magic header).")

    _ver, offset_start, phrase_start, phrase_end, count = struct.unpack_from("<IIIII", data, 0x08)
    if offset_start + count * 4 > len(data) or phrase_start > len(data):
        raise ValueError("Corrupted Microsoft Pinyin .dat header offsets.")

    entries: List[DictEntry] = []
    for i in range(count):
        rel_off = struct.unpack_from("<I", data, offset_start + i * 4)[0]
        rec_pos = phrase_start + rel_off
        if rec_pos + 0x10 > len(data):
            break
        _m1, _m2, word_rel_off, rank, _flag = struct.unpack_from("<HHHBB", data, rec_pos)
        py_start = rec_pos + 0x10
        word_start = rec_pos + word_rel_off
        if word_start > len(data):
            break
        code = _decode_utf16le_z(data[py_start:word_start])
        next_limit = phrase_end if i + 1 == count else (phrase_start + struct.unpack_from("<I", data, offset_start + (i + 1) * 4)[0])
        word = _decode_utf16le_z(data[word_start:min(next_limit, len(data))])
        if word and code:
            entries.append(DictEntry(word=word, code=code, rank=max(1, min(9, rank or 1)), freq=100))
    return entries


def build_mspinyin_dat_bytes(entries: Sequence[DictEntry], timestamp: Optional[int] = None) -> bytes:
    """
    Build a Windows 10/11 Microsoft Pinyin user-defined phrase .dat (mschxudp) binary.
    Filters out multi-line entries and non-ASCII/overlong codes that Windows UDP rejects.
    """
    now_unix = int(time.time()) if timestamp is None else int(timestamp)
    ms_ts = max(0, now_unix - MS_EPOCH_UNIX)

    valid: List[Tuple[str, str, int]] = []
    for e in entries:
        code = re.sub(r"[^a-zA-Z']", "", e.code).lower().replace("'", "")
        word = e.word.replace("\r", "").replace("\n", " ").strip()
        if not code or not word or len(code) > 32 or len(word) > 128:
            continue
        valid.append((code, word, max(1, min(9, e.rank))))

    count = len(valid)
    offset_start = 0x40
    phrase_start = offset_start + count * 4

    offsets: List[int] = []
    records = bytearray()
    for code, word, rank in valid:
        offsets.append(len(records))
        py_b = code.encode("utf-16le") + b"\x00\x00"
        word_b = word.encode("utf-16le") + b"\x00\x00"
        word_rel_off = 0x10 + len(py_b)
        rec_hdr = struct.pack("<HHHBBII", 0x0010, 0x0010, word_rel_off, rank, 0x06, 0, ms_ts)
        records.extend(rec_hdr)
        records.extend(py_b)
        records.extend(word_b)

    phrase_end = phrase_start + len(records)
    header = bytearray(0x40)
    header[0:8] = MS_UDP_MAGIC
    # Standard Win10/11 mschxudp header
    struct.pack_into("<IIIIII", header, 0x08, 0x00000002, offset_start, phrase_start, phrase_end, count, now_unix)

    offset_table = bytearray()
    for off in offsets:
        offset_table.extend(struct.pack("<I", off))

    return bytes(header) + bytes(offset_table) + bytes(records)


def export_phrases_ini(entries: Sequence[DictEntry]) -> str:
    """Export entries to Sogou Pinyin Phrases.ini format."""
    out = [
        "; 搜狗输入法自定义短语配置文件 (Phrases.ini)",
        "; 语法: 缩写,候选位置(1-9)=短语内容  |  多行短语等号后换行书写",
        "; 由 sogou-dict-kit 生成 (参考文档: https://hz-sogou.com/setup/duanyu)",
        "",
    ]
    for e in entries:
        code = re.sub(r"[^a-zA-Z0-9_]", "", e.code.replace("'", "")).lower()
        if not code:
            continue
        rank = max(1, min(9, e.rank))
        if "\n" in e.word or e.multiline:
            out.append(f"{code},{rank}=")
            out.append(e.word)
        else:
            out.append(f"{code},{rank}={e.word}")
    return "\n".join(out) + "\n"


def export_rime_yaml(entries: Sequence[DictEntry], dict_name: str = "sogou_custom") -> str:
    """Export entries to Rime (.dict.yaml) UTF-8 no-BOM format."""
    today = _dt.date.today().isoformat()
    safe_name = re.sub(r"[^a-zA-Z0-9_]", "_", dict_name) or "sogou_custom"
    lines = [
        "---",
        f"name: {safe_name}",
        f'version: "{today}"',
        "sort: by_weight",
        "columns:",
        "  - text",
        "  - code",
        "  - weight",
        "...",
    ]
    for e in entries:
        word = e.word.replace("\r", "").replace("\n", " ").replace("\t", " ").strip()
        code = " ".join(s for s in re.split(r"['\s]+", e.code.strip().lower()) if s)
        if not word or not code:
            continue
        lines.append(f"{word}\t{code}\t{max(1, e.freq)}")
    return "\n".join(lines) + "\n"


def export_fcitx5_txt(entries: Sequence[DictEntry]) -> str:
    """Export entries to Fcitx5 libime_pinyindict source format: 'word py1\'py2 freq'."""
    lines: List[str] = []
    for e in entries:
        word = e.word.replace("\r", "").replace("\n", " ").replace("\t", " ").strip()
        syllables = [s for s in re.split(r"['\s]+", e.code.strip().lower()) if s]
        if not word or not syllables:
            continue
        py_apos = "'".join(syllables)
        lines.append(f"{word} {py_apos} {max(1, e.freq)}")
    return "\n".join(lines) + "\n"


def export_macos_plist(entries: Sequence[DictEntry]) -> str:
    """Export entries to macOS Text Substitutions (.plist) XML format."""
    items: List[str] = []
    for e in entries:
        shortcut = re.sub(r"\s+", "", e.code.replace("'", "")).lower()
        phrase = e.word.strip()
        if not shortcut or not phrase:
            continue
        items.append(
            "  <dict>\n"
            f"    <key>phrase</key>\n    <string>{xml_escape(phrase)}</string>\n"
            f"    <key>shortcut</key>\n    <string>{xml_escape(shortcut)}</string>\n"
            "  </dict>"
        )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n<array>\n'
        + "\n".join(items)
        + "\n</array>\n</plist>\n"
    )


def export_txt(entries: Sequence[DictEntry], mode: str = "word_code_freq") -> str:
    """Export entries to plain text (word_only | code_word | word_code_freq)."""
    lines: List[str] = []
    for e in entries:
        w = e.word.replace("\r", "").replace("\n", " ").strip()
        c = e.code.strip()
        if not w:
            continue
        if mode == "word_only":
            lines.append(w)
        elif mode == "code_word":
            lines.append(f"{c}\t{w}")
        else:
            lines.append(f"{w}\t{c}\t{e.freq}")
    return "\n".join(lines) + "\n"


def export_csv(entries: Sequence[DictEntry]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["word", "code", "rank", "freq"])
    for e in entries:
        writer.writerow([e.word, e.code, e.rank, e.freq])
    return buf.getvalue()


def export_json(entries: Sequence[DictEntry]) -> str:
    return json.dumps(
        [{"word": e.word, "code": e.code, "rank": e.rank, "freq": e.freq} for e in entries],
        ensure_ascii=False,
        indent=2,
    ) + "\n"


def deduplicate_and_filter(
    entries: Iterable[DictEntry],
    min_len: int = 1,
    max_len: int = 64,
    min_freq: int = 0,
    dedup: bool = True,
) -> List[DictEntry]:
    seen = set()
    result: List[DictEntry] = []
    for e in entries:
        wlen = len(e.word)
        if wlen < min_len or wlen > max_len or e.freq < min_freq:
            continue
        key = (e.code.lower(), e.word)
        if dedup and key in seen:
            continue
        seen.add(key)
        result.append(e)
    return result


def check_phrases_ini(text: str) -> Dict[str, object]:
    """Lint a Sogou Phrases.ini file for syntax, rank collisions, and macro typos."""
    entries = parse_phrases_ini(text)
    code_ranks: Dict[Tuple[str, int], List[str]] = {}
    unknown_macros: List[Tuple[str, str]] = []
    overlong_codes: List[str] = []

    for e in entries:
        code_ranks.setdefault((e.code.lower(), e.rank), []).append(e.word)
        if len(e.code) > 20:
            overlong_codes.append(e.code)
        if e.word.startswith("#"):
            for mac in re.findall(r"\$[a-zA-Z_]+", e.word):
                if mac not in VALID_SOGOU_MACROS:
                    unknown_macros.append((e.code, mac))

    rank_conflicts = [
        {"code": c, "rank": r, "words": ws}
        for (c, r), ws in code_ranks.items()
        if len(ws) > 1
    ]
    return {
        "total_entries": len(entries),
        "rank_conflicts": rank_conflicts,
        "unknown_macros": unknown_macros,
        "overlong_codes": overlong_codes,
        "ok": not (rank_conflicts or unknown_macros or overlong_codes),
    }


def load_auto(path: Path) -> Tuple[str, Optional[ScelMetadata], List[DictEntry]]:
    raw = path.read_bytes()
    ext = path.suffix.lower()
    if ext == ".scel" or raw[:4] == b"\x40\x15\x00\x00":
        meta, entries = parse_scel_bytes(raw)
        return "scel", meta, entries
    if ext == ".dat" or raw[:8] == MS_UDP_MAGIC:
        return "mspinyin-dat", None, parse_mspinyin_dat_bytes(raw)
    # Try UTF-8 / UTF-16 / GB18030 for Phrases.ini
    text: Optional[str] = None
    for enc in ("utf-8-sig", "utf-16", "gb18030"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        text = raw.decode("utf-8", errors="replace")
    return "phrases-ini", None, parse_phrases_ini(text)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sogou-dict-kit",
        description="搜狗输入法词库 (.scel / Phrases.ini) 与微软拼音 (.dat) / Rime / macOS 跨平台无损转换工具",
    )
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ins = sub.add_parser("inspect", help="解析并查看词库元数据与前 N 条预览")
    p_ins.add_argument("input", type=Path)
    p_ins.add_argument("--limit", type=int, default=15)

    p_conv = sub.add_parser("convert", help="转换词库或自定义短语格式")
    p_conv.add_argument("input", type=Path)
    p_conv.add_argument("-o", "--output", type=Path, required=True)
    p_conv.add_argument("--to", required=True, choices=["phrases", "rime", "fcitx5", "mspinyin", "macos-plist", "txt", "csv", "json"])
    p_conv.add_argument("--txt-mode", default="word_code_freq", choices=["word_only", "code_word", "word_code_freq"])
    p_conv.add_argument("--dict-name", default="sogou_custom")
    p_conv.add_argument("--min-len", type=int, default=1)
    p_conv.add_argument("--max-len", type=int, default=64)
    p_conv.add_argument("--min-freq", type=int, default=0)
    p_conv.add_argument("--no-dedup", action="store_true")

    p_merge = sub.add_parser("merge", help="合并多个词库/短语文件并去重输出")
    p_merge.add_argument("inputs", type=Path, nargs="+")
    p_merge.add_argument("-o", "--output", type=Path, required=True)
    p_merge.add_argument("--to", default="phrases", choices=["phrases", "rime", "fcitx5", "mspinyin", "macos-plist", "txt", "csv", "json"])

    p_chk = sub.add_parser("check-phrases", help="体检 Phrases.ini（检查候选位冲突与时间宏拼写）")
    p_chk.add_argument("input", type=Path)

    p_samp = sub.add_parser("make-sample-scel", help="生成符合搜狗二进制规范的示例 .scel 文件")
    p_samp.add_argument("-o", "--output", type=Path, required=True)

    args = parser.parse_args(argv)

    if args.cmd == "inspect":
        fmt, meta, entries = load_auto(args.input)
        print(f"Format  : {fmt}")
        if meta:
            print(f"Name    : {meta.name}")
            print(f"Category: {meta.category}")
            print(f"Desc    : {meta.description}")
            print(f"Pinyins : {meta.pinyin_count}")
        print(f"Entries : {len(entries)}")
        for idx, e in enumerate(entries[: args.limit], 1):
            print(f"  {idx:02d}. {e.word}  [{e.code}]  rank={e.rank} freq={e.freq}")
        return 0

    if args.cmd == "check-phrases":
        raw = args.input.read_bytes()
        text = None
        for enc in ("utf-8-sig", "utf-16", "gb18030"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        report = check_phrases_ini(text or raw.decode("utf-8", errors="replace"))
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if report["ok"] else 2

    if args.cmd == "make-sample-scel":
        sample_entries = [
            DictEntry("容器编排", "rong'qi'bian'pai", 1, 980),
            DictEntry("反向代理", "fan'xiang'dai'li", 1, 920),
            DictEntry("负载均衡", "fu'zai'jun'heng", 1, 890),
            DictEntry("增量备份", "zeng'liang'bei'fen", 1, 860),
            DictEntry("结构化数据", "jie'gou'hua'shu'ju", 1, 840),
            DictEntry("细胞词库", "xi'bao'ci'ku", 1, 950),
            DictEntry("自定义短语", "zi'ding'yi'duan'yu", 1, 940),
            DictEntry("模糊音设置", "mo'hu'yin'she'zhi", 1, 810),
            DictEntry("双拼方案", "shuang'pin'fang'an", 1, 820),
            DictEntry("无损迁移", "wu'sun'qian'yi", 1, 800),
            DictEntry("静态部署", "jing'tai'bu'shu", 1, 790),
            DictEntry("边缘缓存", "bian'yuan'huan'cun", 1, 830),
        ]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(build_scel_bytes(sample_entries))
        print(f"Generated valid sample .scel ({args.output.stat().st_size} bytes, {len(sample_entries)} entries): {args.output}")
        return 0

    if args.cmd in ("convert", "merge"):
        all_entries: List[DictEntry] = []
        in_paths = [args.input] if args.cmd == "convert" else args.inputs
        for ip in in_paths:
            _, _, ents = load_auto(ip)
            all_entries.extend(ents)
        if args.cmd == "convert":
            filtered = deduplicate_and_filter(
                all_entries,
                min_len=args.min_len,
                max_len=args.max_len,
                min_freq=args.min_freq,
                dedup=not args.no_dedup,
            )
            txt_mode = args.txt_mode
            dict_name = args.dict_name
        else:
            filtered = deduplicate_and_filter(all_entries)
            txt_mode = "word_code_freq"
            dict_name = args.output.stem

        args.output.parent.mkdir(parents=True, exist_ok=True)
        if args.to == "mspinyin":
            args.output.write_bytes(build_mspinyin_dat_bytes(filtered))
        elif args.to == "phrases":
            args.output.write_text(export_phrases_ini(filtered), encoding="utf-8")
        elif args.to == "rime":
            args.output.write_text(export_rime_yaml(filtered, dict_name), encoding="utf-8")
        elif args.to == "fcitx5":
            args.output.write_text(export_fcitx5_txt(filtered), encoding="utf-8")
        elif args.to == "macos-plist":
            args.output.write_text(export_macos_plist(filtered), encoding="utf-8")
        elif args.to == "txt":
            args.output.write_text(export_txt(filtered, txt_mode), encoding="utf-8")
        elif args.to == "csv":
            args.output.write_text(export_csv(filtered), encoding="utf-8")
        elif args.to == "json":
            args.output.write_text(export_json(filtered), encoding="utf-8")
        print(f"Exported {len(filtered)} entries -> {args.output} ({args.to})")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
