"""核心数据处理模块（对外暴露处理函数）。"""

from phonetool.core.processor import (
    Cancelled,
    clean_file,
    diff_files,
    embed_avatars,
    extract_first_column,
    iter_lines,
    merge_files,
    sniff_encoding,
)

__all__ = [
    "Cancelled",
    "clean_file",
    "diff_files",
    "embed_avatars",
    "extract_first_column",
    "iter_lines",
    "merge_files",
    "sniff_encoding",
]
