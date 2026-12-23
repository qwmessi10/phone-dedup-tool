"""核心数据处理逻辑（纯 Python，无任何 UI 依赖，便于测试与复用）。

针对百万级手机号文件做了如下优化：
1. 逐行流式读取（迭代器），不会一次性把整个文件读进内存；
2. 去重 / 差集使用 set()，O(1) 判定，只保留去重所需的最小内存；
3. 写出使用分块缓冲（攒够一批再写盘），大幅减少磁盘 IO 次数；
4. 读文件使用 1MB 缓冲、newline="\\n"，避免逐字节调用的开销；
5. xlsx 使用 openpyxl read_only 流式模式，避免整表载入。

所有函数通过回调与调用方解耦：
- progress(processed:int, output:int)   每处理若干行回调一次
- cancel() -> bool                      返回 True 时中断处理
- phase(str)                            多阶段任务用于更新阶段文案
"""

from __future__ import annotations

import csv
import os
import random
import re
import threading
import unicodedata

# 某些 CSV 单元格可能极长，放宽字段长度上限
csv.field_size_limit(2 ** 31 - 1)

_SNIFF_BYTES = 128 * 1024       # 编码嗅探读取量
_WRITE_BATCH = 20000            # 分块写出：攒满多少行写一次盘
_OUT_ENCODING = "utf-8"         # 输出统一 UTF-8（无 BOM）


class Cancelled(Exception):
    """用户主动取消。"""


# --------------------------------------------------------------------------- #
# 工具函数
# --------------------------------------------------------------------------- #
def sniff_encoding(path: str) -> str:
    """根据 BOM 与内容嗅探 txt/csv 文件编码，返回可用于 open() 的编码名。"""
    with open(path, "rb") as f:
        raw = f.read(_SNIFF_BYTES)
    if raw.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return "utf-16"
    try:
        raw.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        raw.decode("gb18030")
        return "gb18030"
    except UnicodeDecodeError:
        return "latin-1"


def _open_text(path: str, encoding: str):
    return open(path, "r", encoding=encoding, errors="replace",
                buffering=1024 * 1024, newline="\n")


def iter_lines(path: str, encoding: str = "auto"):
    """逐行迭代 txt 文件，去掉行尾换行与首尾空白，跳过空行。"""
    if encoding in (None, "", "auto"):
        encoding = sniff_encoding(path)
    with _open_text(path, encoding) as f:
        for line in f:
            s = line.strip()
            if s:
                yield s


def _write_buf(out, buf: list):
    """把缓冲的一批行一次性写入文件并清空缓冲。"""
    out.write("\n".join(buf))
    out.write("\n")
    buf.clear()


def _check_cancel(cancel):
    if cancel and cancel():
        raise Cancelled()


def _norm_key(s: str) -> str:
    """号码归一化：只保留 ASCII 数字，用于容错比对。

    忽略 + 号、空格、横杠、括号、全角字符等一切非数字内容，
    例如 '+4915216743193' / '4915216743193' / '4915 2167 43193'
    归一化后都是 '4915216743193'。
    若该行不含任何数字（普通文本），则退化为原始文本本身，不影响文本去重。
    """
    if s.isascii() and s.isdigit():  # 常见情况：纯数字，快速返回
        return s
    norm = unicodedata.normalize("NFKC", s)
    digits = "".join(ch for ch in norm if "0" <= ch <= "9")
    return digits if digits else s


def _cell_to_text(val) -> str:
    """把 Excel 单元格值安全转为文本；整数型浮点避免出现 1.38e+10 / .0。"""
    if val is None:
        return ""
    if isinstance(val, bool):
        return "1" if val else "0"
    if isinstance(val, float):
        if val.is_integer():
            return str(int(val))
        return repr(val)
    if isinstance(val, int):
        return str(val)
    return str(val).strip()


# --------------------------------------------------------------------------- #
# 1. 多文件合并（可选去重）
# --------------------------------------------------------------------------- #
def merge_files(paths, output, dedup=False, normalize=True, encoding="auto",
                progress=None, cancel=None, phase=None):
    """把多个 txt 合并为一个；dedup=True 时按行去重（保留首次出现顺序）。

    normalize=True 时按「号码归一化」比对（忽略 + 号、空格、横杠等非数字字符），
    例如 '+4915216743193' 与 '4915216743193' 视为重复；不含数字的行按原文比对。
    """
    seen = set()
    processed = 0
    written = 0
    removed = 0

    with open(output, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
              newline="\n") as out:
        buf = []
        for idx, p in enumerate(paths, 1):
            _check_cancel(cancel)
            if phase:
                phase(f"正在合并文件 {idx}/{len(paths)}：{os.path.basename(p)}")
            enc = sniff_encoding(p) if encoding in (None, "", "auto") else encoding
            with _open_text(p, enc) as f:
                for line in f:
                    _check_cancel(cancel)
                    s = line.strip()
                    if not s:
                        continue
                    processed += 1
                    if dedup:
                        key = _norm_key(s) if normalize else s
                        if key in seen:
                            removed += 1
                            continue
                        seen.add(key)
                    buf.append(s)
                    written += 1
                    if len(buf) >= _WRITE_BATCH:
                        _write_buf(out, buf)
                    if progress and processed % 200000 == 0:
                        progress(processed, written)
        if buf:
            _write_buf(out, buf)

    return {"processed": processed, "written": written,
            "duplicates_removed": removed, "output": output}


# --------------------------------------------------------------------------- #
# 2. 单文件清洗：正则、清除非手机号、排序/乱序
# --------------------------------------------------------------------------- #
def clean_file(path, output, regex_pattern=None, regex_mode="remove",
               remove_non_digit=False, sort_mode="none", encoding="auto",
               progress=None, cancel=None, phase=None):
    """对单个 txt 做清洗处理。

    regex_pattern  : 正则表达式；为空则跳过正则处理
    regex_mode     : "remove" 移除匹配内容 / "keep" 只保留匹配内容
    remove_non_digit: True 时删除含有非数字字符的行（清除非手机号）
    sort_mode      : "none" | "asc" | "desc" | "shuffle"
    """
    regex = re.compile(regex_pattern) if regex_pattern else None

    def transform(s: str) -> str:
        if regex:
            if regex_mode == "remove":
                s = regex.sub("", s)
            else:  # keep
                parts = regex.findall(s)
                if parts and isinstance(parts[0], tuple):
                    s = "".join(p[0] for p in parts if p and p[0])
                else:
                    s = "".join(parts)
        if remove_non_digit and s and not s.isdigit():
            return ""
        return s

    processed = 0
    kept = 0

    def _gen():
        nonlocal processed, kept
        for line in iter_lines(path, encoding):
            _check_cancel(cancel)
            processed += 1
            s = transform(line)
            if not s:
                continue
            kept += 1
            yield s
            if progress and processed % 200000 == 0:
                progress(processed, kept)

    def _writer(out):
        buf = []
        for s in _gen():
            buf.append(s)
            if len(buf) >= _WRITE_BATCH:
                _write_buf(out, buf)
        if buf:
            _write_buf(out, buf)

    if sort_mode in ("asc", "desc", "shuffle"):
        lines = list(_gen())
        if sort_mode == "asc":
            lines.sort()
        elif sort_mode == "desc":
            lines.sort(reverse=True)
        else:
            random.shuffle(lines)
        with open(output, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
                  newline="\n") as out:
            _writer_from_list(out, lines)
    else:
        with open(output, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
                  newline="\n") as out:
            _writer(out)

    return {"processed": processed, "kept": kept, "output": output}


def _writer_from_list(out, lines):
    buf = []
    for s in lines:
        buf.append(s)
        if len(buf) >= _WRITE_BATCH:
            _write_buf(out, buf)
    if buf:
        _write_buf(out, buf)


# --------------------------------------------------------------------------- #
# 3. xlsx / csv 提取第一列
# --------------------------------------------------------------------------- #
def extract_first_column(path, output, skip_header=False,
                         progress=None, cancel=None, phase=None):
    """读取 xlsx / csv / xls 文件的第一列，逐行写出为 txt。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return _extract_csv(path, output, skip_header, progress, cancel, phase)
    if ext in (".xlsx", ".xlsm"):
        return _extract_xlsx(path, output, skip_header, progress, cancel, phase)
    if ext == ".xls":
        return _extract_xls(path, output, skip_header, progress, cancel, phase)
    raise ValueError(f"不支持的文件类型：{ext}（仅支持 xlsx / xlsm / xls / csv）")


def _extract_csv(path, output, skip_header, progress, cancel, phase):
    rows = 0
    kept = 0
    enc = sniff_encoding(path)
    with open(path, "r", encoding=enc, errors="replace", newline="") as f:
        reader = csv.reader(f)
        with open(output, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
                  newline="\n") as out:
            buf = []
            for i, row in enumerate(reader):
                _check_cancel(cancel)
                if i == 0 and skip_header:
                    continue
                rows += 1
                if not row:
                    continue
                s = str(row[0]).strip()
                if not s:
                    continue
                kept += 1
                buf.append(s)
                if len(buf) >= _WRITE_BATCH:
                    _write_buf(out, buf)
                if progress and rows % 200000 == 0:
                    progress(rows, kept)
            if buf:
                _write_buf(out, buf)
    return {"rows": rows, "kept": kept, "output": output}


def _extract_xlsx(path, output, skip_header, progress, cancel, phase):
    from openpyxl import load_workbook
    if phase:
        phase("正在打开 Excel 文件（流式读取）...")
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        rows = 0
        kept = 0
        with open(output, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
                  newline="\n") as out:
            buf = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                _check_cancel(cancel)
                if i == 0 and skip_header:
                    continue
                rows += 1
                val = row[0] if row else None
                s = _cell_to_text(val)
                if not s:
                    continue
                kept += 1
                buf.append(s)
                if len(buf) >= _WRITE_BATCH:
                    _write_buf(out, buf)
                if progress and rows % 50000 == 0:
                    progress(rows, kept)
            if buf:
                _write_buf(out, buf)
    finally:
        wb.close()
    return {"rows": rows, "kept": kept, "output": output}


def _extract_xls(path, output, skip_header, progress, cancel, phase):
    try:
        import xlrd
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("读取 .xls 需要先安装 xlrd：pip install xlrd") from e
    if phase:
        phase("正在读取 .xls 文件...")
    book = xlrd.open_workbook(path)
    sh = book.sheet_by_index(0)
    rows = 0
    kept = 0
    with open(output, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
              newline="\n") as out:
        buf = []
        for i in range(sh.nrows):
            _check_cancel(cancel)
            if i == 0 and skip_header:
                continue
            rows += 1
            val = sh.cell_value(i, 0)
            s = _cell_to_text(val)
            if not s:
                continue
            kept += 1
            buf.append(s)
            if len(buf) >= _WRITE_BATCH:
                _write_buf(out, buf)
            if progress and rows % 50000 == 0:
                progress(rows, kept)
        if buf:
            _write_buf(out, buf)
    return {"rows": rows, "kept": kept, "output": output}


# --------------------------------------------------------------------------- #
# 4. 差集去重：A（待去重）− B（总库）
# --------------------------------------------------------------------------- #
def diff_files(file_a, file_b, output, dedup_within_a=True, normalize=True,
               encoding="auto", progress=None, cancel=None, phase=None):
    """求差集：输出 A 中存在、但 B 中不存在的行。

    file_a : 待去重文件（A）
    file_b : 总库文件（B）
    dedup_within_a : True 时 A 内部也去重，保证结果行唯一
    normalize : True 时按「号码归一化」比对（忽略 + 号、空格、横杠等非数字字符），
                例如 B 里的 '+4915216743193' 也能去掉 A 里的 '4915216743193'；
                不含数字的行按原文比对。输出仍保留 A 的原始写法。
    """
    keyfn = _norm_key if normalize else (lambda x: x)

    if phase:
        phase("正在加载总库文件（B）...")
    total = set()
    b_loaded = 0
    for line in iter_lines(file_b, encoding):
        _check_cancel(cancel)
        total.add(keyfn(line))
        b_loaded += 1
        if progress and b_loaded % 500000 == 0:
            progress(b_loaded, 0)

    if phase:
        phase("正在比对并写出差集...")
    a_processed = 0
    kept = 0
    seen = set()
    with open(output, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
              newline="\n") as out:
        buf = []
        for line in iter_lines(file_a, encoding):
            _check_cancel(cancel)
            a_processed += 1
            key = keyfn(line)
            if key in total:
                continue
            if dedup_within_a and key in seen:
                continue
            seen.add(key)
            kept += 1
            buf.append(line)
            if len(buf) >= _WRITE_BATCH:
                _write_buf(out, buf)
            if progress and a_processed % 200000 == 0:
                progress(a_processed, kept)
        if buf:
            _write_buf(out, buf)

    return {"a_processed": a_processed, "b_loaded": b_loaded,
            "kept": kept, "output": output}


# --------------------------------------------------------------------------- #
# 5. 下载头像并嵌入到 xlsx 最后一列（同时移除头像链接列）
# --------------------------------------------------------------------------- #
def _read_table(path):
    """读取 csv / xlsx / xls，返回 (表头 list, 数据行 list[list])。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return _read_csv_table(path)
    if ext in (".xlsx", ".xlsm"):
        return _read_xlsx_table(path)
    if ext == ".xls":
        return _read_xls_table(path)
    raise ValueError(f"不支持的文件类型：{ext}（仅支持 xlsx / xlsm / xls / csv）")


def _read_csv_table(path):
    enc = sniff_encoding(path)
    with open(path, "r", encoding=enc, errors="replace", newline="") as f:
        rows = [list(row) for row in csv.reader(f)]
    if not rows:
        return [], []
    header = [str(h).strip().lstrip("\ufeff") for h in rows[0]]
    return header, rows[1:]


def _read_xlsx_table(path):
    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb.active
        rows = [list(row) for row in ws.iter_rows(values_only=True)]
    finally:
        wb.close()
    if not rows:
        return [], []
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    return header, rows[1:]


def _read_xls_table(path):
    try:
        import xlrd
    except ImportError as e:  # pragma: no cover
        raise RuntimeError("读取 .xls 需要先安装 xlrd：pip install xlrd") from e
    book = xlrd.open_workbook(path)
    sh = book.sheet_by_index(0)
    rows = [[sh.cell_value(i, c) for c in range(sh.ncols)]
            for i in range(sh.nrows)]
    if not rows:
        return [], []
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    return header, rows[1:]


def _find_avatar_col(header, rows):
    """定位「头像」列：优先表头含「头像」；兜底找值为 http 链接的列。"""
    for i, h in enumerate(header):
        if "头像" in h:
            return i
    for i in range(len(header)):
        vals = [str(r[i]) for r in rows
                if i < len(r) and r[i] not in (None, "")]
        if vals and all(str(v).startswith("http") for v in vals[:50]):
            return i
    raise ValueError("未找到「头像」列：请确认表头含「头像」，且该列值为 http 开头的链接")


_tls = threading.local()  # 每线程一个 Session，复用 TCP 连接，避免重复 TLS 握手


def _get_session():
    import requests
    if not hasattr(_tls, "session"):
        s = requests.Session()
        s.headers["User-Agent"] = "Mozilla/5.0"
        _tls.session = s
    return _tls.session


def _download(url, timeout=25, retries=1):
    import requests
    session = _get_session()
    for _ in range(retries + 1):
        try:
            r = session.get(url, timeout=timeout)
            if r.status_code == 200 and r.content:
                return r.content
        except Exception:  # noqa: BLE001
            pass
    return None


def _to_png(data, size):
    """把下载的图片字节统一缩放为 size×size 的 RGB PNG，返回 PNG 字节。"""
    from io import BytesIO
    from PIL import Image
    try:
        img = Image.open(BytesIO(data))
        img.load()
        if img.mode != "RGB":
            img = img.convert("RGB")
        img = img.resize((size, size), Image.LANCZOS)
        buf = BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()
    except Exception:  # noqa: BLE001
        return None


def embed_avatars(input_path, output_path, avatar_size=50, max_workers=40,
                  progress=None, cancel=None, phase=None):
    """下载表格中「头像」列的所有图片，嵌入到输出 xlsx 的最后一列，并删除链接列。

    input_path  : csv / xlsx / xls 文件
    output_path : 输出的 .xlsx 文件（图片只能嵌入 xlsx，无法存进 csv）
    avatar_size : 头像显示尺寸（像素，默认 50×50）
    max_workers : 并发下载线程数
    """
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from io import BytesIO

    if phase:
        phase("正在读取表格...")
    header, rows = _read_table(input_path)
    if not header:
        raise ValueError("文件为空或没有表头")

    avatar_col = _find_avatar_col(header, rows)

    # 收集头像链接
    urls = []
    for r in rows:
        v = r[avatar_col] if avatar_col < len(r) else None
        v = str(v).strip() if v not in (None, "") else ""
        urls.append(v if v.startswith("http") else "")

    total = len(rows)
    with_avatar = sum(1 for u in urls if u)
    results = [None] * total  # 每行对应的 PNG 字节
    done = 0
    failed = 0

    # 并发下载 + 缩放
    def _work(idx_url):
        idx, url = idx_url
        if cancel and cancel():
            return idx, None
        data = _download(url)
        if data is None:
            return idx, None
        png = _to_png(data, avatar_size)
        if png is None:
            return idx, None
        return idx, png

    if with_avatar:
        if phase:
            phase(f"正在并发下载头像（{with_avatar:,} 个）...")
        tasks = [(i, u) for i, u in enumerate(urls) if u]
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futs = [ex.submit(_work, t) for t in tasks]
            for fut in as_completed(futs):
                idx, png = fut.result()
                done += 1
                if png is None:
                    failed += 1
                else:
                    results[idx] = png
                if progress and done % 50 == 0:
                    progress(done, done - failed)

    if phase:
        phase("正在生成 Excel 文件（嵌入头像）...")
    new_header = [h for i, h in enumerate(header) if i != avatar_col] + ["头像"]
    wb = Workbook()
    ws = wb.active
    ws.title = "数据"
    ws.append(new_header)
    for c in range(1, len(new_header) + 1):
        ws.cell(row=1, column=c).font = Font(bold=True)

    img_col_letter = get_column_letter(len(new_header))
    row_height = avatar_size * 0.75 + 6  # 像素 -> point，加边距

    for r_idx, row in enumerate(rows):
        _check_cancel(cancel)
        new_row = [v for i, v in enumerate(row) if i != avatar_col]
        ws.append(new_row)
        excel_row = r_idx + 2
        png = results[r_idx]
        if png is not None:
            img = XLImage(BytesIO(png))
            img.width = avatar_size
            img.height = avatar_size
            img.anchor = f"{img_col_letter}{excel_row}"
            ws.add_image(img)
        ws.row_dimensions[excel_row].height = row_height

    ws.column_dimensions[img_col_letter].width = avatar_size / 7 + 2
    wb.save(output_path)

    return {"total_rows": total, "with_avatar": with_avatar,
            "downloaded": with_avatar - failed, "failed": failed,
            "avatar_col": header[avatar_col], "output": output_path}


# --------------------------------------------------------------------------- #
# 6. 按国家拆分手机号（依据区号规则 area_code.RULES）
# --------------------------------------------------------------------------- #
_COUNTRY_RULES = None


def _country_rules():
    """加载区号规则：按首位数字分组、组内按区号从长到短排序（最长前缀优先）。"""
    global _COUNTRY_RULES
    if _COUNTRY_RULES is None:
        from phonetool.core.area_code import RULES
        by_first = {}
        for r in RULES:
            code_digits = r["code"].lstrip("+")
            by_first.setdefault(code_digits[0], []).append(
                (code_digits, set(r["lens"]), r["country"], r["code"]))
        for lst in by_first.values():
            lst.sort(key=lambda x: -len(x[0]))
        _COUNTRY_RULES = by_first
    return _COUNTRY_RULES


def _digits_only(s: str) -> str:
    """提取纯数字（全角转半角后保留 0-9），并以 00 开头时去掉 00 国际前缀。"""
    norm = unicodedata.normalize("NFKC", s)
    digits = "".join(ch for ch in norm if "0" <= ch <= "9")
    if digits.startswith("00"):
        digits = digits[2:]
    return digits


def match_country(raw: str):
    """把一行号码匹配到国家，返回 (country, code) 或 (None, None)。

    规则：去掉所有非数字字符（+ 号、空格、横杠、全角等）；若以 00 开头则去掉 00
    （国际前缀写法）；然后按区号从长到短匹配，且「去掉区号后的长度」必须在该
    区号的允许长度列表里。
    """
    digits = _digits_only(raw)
    if not digits:
        return None, None
    for code_digits, lens, country, code in _country_rules().get(digits[0], ()):
        if digits.startswith(code_digits):
            rest_len = len(digits) - len(code_digits)
            if rest_len in lens:
                return country, code
    return None, None


def _safe_filename(name: str) -> str:
    """把国家名转成合法的 Windows 文件名。"""
    return re.sub(r'[\\/:*?"<>|]', "_", name).strip() or "未知"


def split_by_country(input_path, output_dir, encoding="auto",
                     progress=None, cancel=None, phase=None):
    """按国家把 txt 手机号文件拆分为多个 txt（每个国家一个文件）。

    - 每行一个手机号（可带 +、空格等，自动去掉非数字，输出统一为纯数字）
    - 输出目录 output_dir 下生成 <国家名>.txt；匹配不上的写入 未匹配.txt
    - 不去重，原样拆分（每行一条）
    - 返回：{"total", "matched", "unmatched", "countries", "files", "output"}
    """
    if phase:
        phase("正在匹配国家...")
    _country_rules()
    os.makedirs(output_dir, exist_ok=True)

    buckets = {}      # country -> [纯数字号码, ...]
    unmatched = []
    total = 0
    matched = 0

    for line in iter_lines(input_path, encoding):
        _check_cancel(cancel)
        total += 1
        digits = _digits_only(line)
        if not digits:
            unmatched.append(line)          # 全是符号/文字的行，原样放未匹配
            continue
        country, _code = match_country(line)
        if country is None:
            unmatched.append(digits)
        else:
            buckets.setdefault(country, []).append(digits)
            matched += 1
        if progress and total % 200000 == 0:
            progress(total, matched)

    if phase:
        phase("正在写出各国文件...")
    files = []
    for country in sorted(buckets):
        _check_cancel(cancel)
        nums = buckets[country]
        fname = _safe_filename(country) + ".txt"
        _write_lines(os.path.join(output_dir, fname), nums)
        files.append((country, fname, len(nums)))

    if unmatched:
        _write_lines(os.path.join(output_dir, "未匹配.txt"), unmatched)
        files.append(("未匹配", "未匹配.txt", len(unmatched)))

    return {
        "total": total,
        "matched": matched,
        "unmatched": len(unmatched),
        "countries": len(buckets),
        "files": files,
        "output": output_dir,
    }


def _write_lines(path, lines):
    with open(path, "w", encoding=_OUT_ENCODING, buffering=1024 * 1024,
              newline="\n") as out:
        buf = []
        for s in lines:
            buf.append(str(s))
            if len(buf) >= _WRITE_BATCH:
                _write_buf(out, buf)
        if buf:
            _write_buf(out, buf)
