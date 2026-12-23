# 手机号数据去重过滤工具

一个用于**海量手机号数据去重、清洗、提取**的 Windows 桌面软件。界面现代简洁，针对**百万级**数据做了深度性能优化。

> 项目仓库：https://github.com/qwmessi10/phone-dedup-tool
> 客户直接下载 exe：https://github.com/qwmessi10/phone-dedup-tool/releases/download/latest/PhoneDedupTool.exe

## 功能一览

| 功能 | 说明 |
| --- | --- |
| **合并文件** | 导入 N 个 txt 合并成一个大 txt，可勾选「是否去重」（去重时保留首次出现顺序） |
| **清洗整理** | 单个文件：正则清洗、号码排序（升/降序）、随机乱序、清除非手机号（删除含非数字字符的行） |
| **提取首列** | 导入 xlsx / csv / xls，导出第一列生成新的 txt |
| **差集去重** | 导入两个文件：A（待去重）+ B（总库），输出 A 中剔除 B 已存在数据后的结果（差集） |
| **头像嵌入** | 导入含「头像」列的 csv/xlsx，自动下载所有头像并嵌入最后一列，删除原链接列 |

## 界面

左侧深色导航 + 右侧圆角卡片式内容区，支持**拖拽导入**文件、输出路径自动生成、实时进度显示、随时取消。

## 运行方式（Windows）

### 方式一：直接运行源码（需装 Python）

1. 安装 [Python 3.10+](https://www.python.org/downloads/)（勾选 *Add to PATH*）；
2. 在本目录打开命令行，执行：
   ```bat
   pip install -r requirements.txt
   python main.py
   ```

### 方式二：打包成独立 exe

双击运行 `build_windows.bat`，打包完成后 exe 位于 `dist\PhoneDedupTool.exe`（可重命名为中文名，如「手机号去重工具.exe」），无需安装 Python 即可直接运行。

### 方式三（推荐给客户）：直接下载已打包好的 exe

本项目已接入 **GitHub Actions 云端自动打包**（`.github/workflows/build.yml`）：每次推送代码到 `main` 分支，都会自动在云端 Windows 环境构建出 exe 并发布，客户无需安装任何环境，下载双击即用。

**客户下载地址：**

```
https://github.com/qwmessi10/phone-dedup-tool/releases/download/latest/PhoneDedupTool.exe
```

**客户下载地址：**

```
https://github.com/qwmessi10/phone-dedup-tool/releases/download/latest/PhoneDedupTool-win64.zip
```

**使用方式（重要）：**
1. 下载 `PhoneDedupTool-win64.zip` 后**完整解压**到一个文件夹（不要直接在压缩包里双击）；
2. 进入解压出的 `PhoneDedupTool` 文件夹，双击 `PhoneDedupTool.exe` 即可运行；
3. 整个文件夹请**不要拆开**（`_internal` 等文件夹必须和 exe 放在一起）。

> 说明：软件采用「文件夹版」打包，启动时**无需解压临时文件**，可避免被杀毒软件拦截导致
> 「Failed to extract ... return code -3」的启动报错。首次运行若 SmartScreen 弹窗，
> 点「更多信息 → 仍要运行」即可。

## 性能说明（实测，macOS / Python 3.13）

| 操作 | 数据量 | 耗时 |
| --- | --- | --- |
| 合并 + 去重 | 300 万行 | 约 1.4 s |
| 清洗（清除非手机号 + 升序） | 100 万行 | 约 0.9 s |
| CSV 提取首列 | 20 万行 | 约 0.1 s |
| xlsx 提取首列 | 5 万行 | 约 1.0 s |

核心优化手段：

1. **流式读取**——逐行迭代，不把整个文件一次性读进内存；
2. **`set()` 去重**——O(1) 判定，只占用去重所需的最小内存；
3. **分块写出**——攒满 2 万行再写一次盘，大幅减少磁盘 IO；
4. **1MB 读缓冲** + `newline` 统一，避免逐字节调用开销；
5. **xlsx 流式读取**——`openpyxl read_only` 模式，不整表载入；
6. **后台线程**——耗时处理放 QThread，界面不卡顿，可随时取消。

> 内存参考：1000 万行去重约占用 1~2 GB 内存（`set` 结构开销），20 GB 以上内存的机器可轻松处理数千万行。若单机内存不足且需处理上亿行，可后续扩展为「外部归并排序 / 分桶」方案。

## 关于「正则清空号码（0-9 去掉）」的说明

这条需求存在两种理解，本工具做成**可配置**，两种都能覆盖：

- **去除非数字、保留 0-9**（手机号清洗常用）→ 点预设按钮「去除非数字（保留 0-9）」，正则填 `\D`、模式选「移除匹配内容」；
- **去除数字 0-9** → 点预设按钮「去除数字（0-9）」，正则填 `[0-9]`、模式选「移除匹配内容」。

也可以自定义任意正则，并选择「移除匹配内容」或「只保留匹配内容」两种模式。

## 注意事项

- 输入 txt 编码自动检测（UTF-8 / GBK / UTF-16），输出统一为 **UTF-8**；
- 空行会被自动跳过；
- **Excel 中若手机号被存成「数字」格式**，可能丢失前导 0 或变成科学计数法，无法还原。建议导出前将该列设为「文本」格式；
- 差集去重默认会同时对 A 文件内部去重，保证结果每行唯一（可在界面取消勾选）。

## 项目结构

```
phone-tool/
├── main.py                     # 程序入口
├── requirements.txt            # 依赖
├── build_windows.bat           # Windows 一键打包脚本
├── phonetool/
│   ├── core/processor.py       # 核心处理逻辑（纯函数，无 UI 依赖）
│   └── ui/
│       ├── main_window.py      # 主窗口与四个功能页
│       ├── workers.py          # 后台线程封装
│       └── styles.py           # QSS 样式
└── tests/test_processor.py     # 核心逻辑与性能测试
```
