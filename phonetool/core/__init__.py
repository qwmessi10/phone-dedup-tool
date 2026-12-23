"""核心数据处理模块（对外暴露处理函数）。"""

from phonetool.core.processor import (
    Cancelled,
    clean_file,
    diff_files,
    embed_avatars,
    extract_first_column,
    iter_lines,
    match_country,
    merge_files,
    sniff_encoding,
    split_by_country,
)

__all__ = [
    "Cancelled",
    "clean_file",
    "diff_files",
    "embed_avatars",
    "extract_first_column",
    "iter_lines",
    "match_country",
    "merge_files",
    "sniff_encoding",
    "split_by_country",
]
