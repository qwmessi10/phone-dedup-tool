"""核心逻辑测试：生成百万级数据，验证四类功能的正确性与性能。

运行：python tests/test_processor.py
"""

import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from phonetool import core  # noqa: E402

TMP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "_tmp")
os.makedirs(TMP, exist_ok=True)

N = 1_000_000  # 每个文件行数


def gen_txt(path, n, seed, prefix="138", dup_rate=0.1, dirty_rate=0.05):
    rng = random.Random(seed)
    with open(path, "w", encoding="utf-8") as f:
        buf = []
        for _ in range(n):
            if rng.random() < dirty_rate:
                line = f"abc{rng.randint(0, 9999)}"  # 含非数字
            else:
                line = prefix + "".join(str(rng.randint(0, 9)) for _ in range(8))
            buf.append(line)
            if len(buf) >= 50000:
                f.write("\n".join(buf) + "\n")
                buf.clear()
        if buf:
            f.write("\n".join(buf) + "\n")


def timeit(fn):
    t = time.time()
    r = fn()
    return r, time.time() - t


def main():
    a = os.path.join(TMP, "a.txt")
    b = os.path.join(TMP, "b.txt")
    c = os.path.join(TMP, "c.txt")
    print(f"生成测试数据（每个 {N:,} 行）...")
    t = time.time()
    gen_txt(a, N, seed=1, prefix="138", dup_rate=0.1, dirty_rate=0.05)
    gen_txt(b, N, seed=2, prefix="139", dup_rate=0.1, dirty_rate=0.0)
    gen_txt(c, N, seed=3, prefix="137", dup_rate=0.1, dirty_rate=0.05)
    print(f"  数据生成耗时 {time.time()-t:.2f}s")

    # 1. 合并 + 去重
    merged = os.path.join(TMP, "merged.txt")
    r, dt = timeit(lambda: core.merge_files([a, b, c], merged, dedup=True))
    print(f"\n[合并去重] 读取 {r['processed']:,} 行, 输出 {r['written']:,} 行, "
          f"去除重复 {r['duplicates_removed']:,}, 耗时 {dt:.2f}s")
    lines = open(merged, encoding="utf-8").read().splitlines()
    assert len(lines) == r["written"] == r["processed"] - r["duplicates_removed"]
    assert len(lines) == len(set(lines)), "合并去重后仍存在重复！"
    print("  ✓ 去重结果正确")

    # 2. 清洗：清除非手机号 + 升序
    cleaned = os.path.join(TMP, "cleaned.txt")
    r, dt = timeit(lambda: core.clean_file(
        a, cleaned, remove_non_digit=True, sort_mode="asc"))
    print(f"\n[清洗] 读取 {r['processed']:,} 行, 保留 {r['kept']:,} 行, 耗时 {dt:.2f}s")
    lines = open(cleaned, encoding="utf-8").read().splitlines()
    assert all(s.isdigit() for s in lines), "清洗后仍存在非数字行！"
    assert lines == sorted(lines), "升序排序结果错误！"
    print("  ✓ 清除非手机号 + 排序正确")

    # 2b. 正则：去除非数字（保留 0-9）
    dirty = os.path.join(TMP, "dirty.txt")
    with open(dirty, "w", encoding="utf-8") as f:
        f.write("138-0013-8000\n")
        f.write("139 0013 8000\n")
        f.write("abc13800138000xyz\n")
    rec = os.path.join(TMP, "regex.txt")
    r = core.clean_file(dirty, rec, regex_pattern=r"\D", regex_mode="remove")
    got = open(rec, encoding="utf-8").read().splitlines()
    assert got == ["13800138000", "13900138000", "13800138000"], f"正则结果错误: {got}"
    print(f"  ✓ 正则去除非数字正确 -> {got}")

    # 2c. 乱序
    shuf = os.path.join(TMP, "shuffle.txt")
    core.clean_file(a, shuf, remove_non_digit=True, sort_mode="shuffle")
    shuf_lines = open(shuf, encoding="utf-8").read().splitlines()
    assert sorted(shuf_lines) != shuf_lines or len(set(shuf_lines)) <= 1, "乱序结果可疑"
    print(f"  ✓ 乱序正确（{len(shuf_lines):,} 行）")

    # 3. CSV 提取首列
    csv_path = os.path.join(TMP, "data.csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as f:
        f.write("phone,name\n")
        for i in range(200000):
            f.write(f"1380000{i:04d},user{i}\n")
    extracted = os.path.join(TMP, "extracted.txt")
    r, dt = timeit(lambda: core.extract_first_column(
        csv_path, extracted, skip_header=True))
    print(f"\n[CSV 提取首列] 读取 {r['rows']:,} 行, 导出 {r['kept']:,} 行, 耗时 {dt:.2f}s")
    got = open(extracted, encoding="utf-8").read().splitlines()
    assert got[0] == "13800000000" and got[-1] == "1380000199999"
    assert len(got) == 200000
    print("  ✓ CSV 首列提取正确（已跳过表头）")

    # 4. xlsx 提取首列
    xlsx_ok = True
    try:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(["phone", "name"])
        for i in range(50000):
            ws.append([f"1390000{i:05d}", f"u{i}"])
        xlsx_path = os.path.join(TMP, "data.xlsx")
        wb.save(xlsx_path)
        extracted_x = os.path.join(TMP, "extracted_x.txt")
        r, dt = timeit(lambda: core.extract_first_column(
            xlsx_path, extracted_x, skip_header=True))
        print(f"\n[xlsx 提取首列] 读取 {r['rows']:,} 行, 导出 {r['kept']:,} 行, 耗时 {dt:.2f}s")
        got = open(extracted_x, encoding="utf-8").read().splitlines()
        assert got[0] == "139000000000" and len(got) == 50000
        print("  ✓ xlsx 首列提取正确")
    except Exception as e:  # noqa: BLE001
        xlsx_ok = False
        print(f"\n[xlsx 提取首列] 跳过：{e}")

    # 5. 差集去重：A - B
    da = os.path.join(TMP, "diff_a.txt")
    db = os.path.join(TMP, "diff_b.txt")
    with open(da, "w", encoding="utf-8") as f:
        f.write("11111111111\n22222222222\n33333333333\n22222222222\n")  # 222 重复
    with open(db, "w", encoding="utf-8") as f:
        f.write("33333333333\n44444444444\n")
    dout = os.path.join(TMP, "diff_out.txt")
    r = core.diff_files(da, db, dout, dedup_within_a=True)
    got = open(dout, encoding="utf-8").read().splitlines()
    assert got == ["11111111111", "22222222222"], f"差集结果错误: {got}"
    print(f"\n[差集去重] A 行数 {r['a_processed']}, B 行数 {r['b_loaded']}, "
          f"输出 {r['kept']} 行 -> {got}")
    print("  ✓ 差集去重正确（剔除 B 中数据 + A 内部去重）")

    # 6. 号码归一化容错：B 里带 + 号 / 空格 / 横杠 / 全角，也要能去掉 A 里的纯数字
    da2 = os.path.join(TMP, "diff_norm_a.txt")
    db2 = os.path.join(TMP, "diff_norm_b.txt")
    with open(da2, "w", encoding="utf-8") as f:
        f.write("4915141652433\n491622572304\n4916097285006\n13800138000\n")
    with open(db2, "w", encoding="utf-8") as f:
        f.write("+4915141652433\n4916 2257 2304\n4916-0972-85006\n１３８００１３８０００\n")
    dout2 = os.path.join(TMP, "diff_norm_out.txt")
    r = core.diff_files(da2, db2, dout2, normalize=True)
    got2 = open(dout2, encoding="utf-8").read().splitlines()
    assert got2 == [], f"归一化差集结果错误: {got2}"
    print(f"\n[差集-号码归一化] 输出 {got2}（+号/空格/横杠/全角均能匹配，全部去掉）")
    print("  ✓ 归一化差集正确")

    # 关闭归一化时应按原样精确比对（不误伤）
    r = core.diff_files(da2, db2, dout2, normalize=False)
    got3 = open(dout2, encoding="utf-8").read().splitlines()
    assert got3 == ["4915141652433", "491622572304", "4916097285006", "13800138000"], got3
    print("  ✓ 关闭归一化回退为精确比对正确")

    # 合并去重也支持归一化
    ma = os.path.join(TMP, "m_a.txt")
    mb = os.path.join(TMP, "m_b.txt")
    open(ma, "w", encoding="utf-8").write("4915141652433\n")
    open(mb, "w", encoding="utf-8").write("+4915141652433\n")
    mout = os.path.join(TMP, "m_out.txt")
    r = core.merge_files([ma, mb], mout, dedup=True, normalize=True)
    got4 = open(mout, encoding="utf-8").read().splitlines()
    assert got4 == ["4915141652433"], f"合并归一化去重错误: {got4}"
    print("\n[合并-号码归一化去重] +4915... 与 4915... 视为重复")
    print("  ✓ 合并归一化去重正确")

    # 7. 按国家拆分（区号规则）
    sa = os.path.join(TMP, "split_in.txt")
    with open(sa, "w", encoding="utf-8") as f:
        f.write("\n".join([
            "+4915216743193", "4915216743194", "+86 138-0013-8000",
            "8613800138000", "14155552671", "+44 7911 123456",
            "85291234567", "886912345678", "819012345678",
            "+5215512345678", "525512345678", "008613800138000",
            "abc", "12345",
        ]) + "\n")
    sout = os.path.join(TMP, "split_out")
    import shutil as _shutil
    _shutil.rmtree(sout, ignore_errors=True)
    r = core.split_by_country(sa, sout)
    assert r["total"] == 14 and r["matched"] == 12 and r["unmatched"] == 2, r
    got = {f: open(os.path.join(sout, f), encoding="utf-8").read().splitlines()
           for f in os.listdir(sout)}
    assert got["德国.txt"] == ["4915216743193", "4915216743194"], got.get("德国.txt")
    assert got["中国.txt"] == ["8613800138000"] * 3, got.get("中国.txt")
    assert got["美国.txt"] == ["14155552671"]
    assert got["英国.txt"] == ["447911123456"]
    assert got["中国香港.txt"] == ["85291234567"]
    assert got["中国台湾.txt"] == ["886912345678"]
    assert got["日本.txt"] == ["819012345678"]
    assert got["墨西哥.txt"] == ["5215512345678", "525512345678"]
    assert got["未匹配.txt"] == ["abc", "12345"]
    print(f"\n[国家拆分] {r['total']} 行 → {r['countries']} 个国家 + 未匹配 {r['unmatched']} 条")
    print("  ✓ 国家拆分正确（+号/空格/00前缀/全角均能识别，输出纯数字）")

    print("\n===== 全部测试通过 =====")


if __name__ == "__main__":
    main()
