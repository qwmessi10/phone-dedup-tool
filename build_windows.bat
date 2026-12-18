@echo off
REM ============================================================
REM  Windows 一键打包脚本：把本项目打包成独立 exe
REM  使用方法：在本文件所在目录打开命令行，运行  build_windows.bat
REM ============================================================
chcp 65001 >nul
echo [1/3] 安装依赖...
pip install -r requirements.txt
pip install pyinstaller

echo [2/3] 清理旧构建...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del /q *.spec

echo [3/3] 打包为单文件 exe...
pyinstaller --noconfirm --clean --onefile --windowed --name "PhoneDedupTool" ^
  --hidden-import openpyxl --hidden-import xlrd ^
  --hidden-import requests --hidden-import PIL ^
  --exclude-module PIL.AvifImagePlugin ^
  main.py

echo.
echo 打包完成！exe 位于 dist\PhoneDedupTool.exe
echo 可将其重命名为任意中文名，例如"手机号去重工具.exe"。
pause
