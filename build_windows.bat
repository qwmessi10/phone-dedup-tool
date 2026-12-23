@echo off
REM ============================================================
REM  Windows 一键打包脚本：把本项目打包成文件夹版（onedir）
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

echo [3/3] 打包为文件夹版（onedir，启动无需解压，不会被杀软拦截）...
pyinstaller --noconfirm --clean --windowed --name "PhoneDedupTool" ^
  --hidden-import openpyxl --hidden-import xlrd ^
  --hidden-import requests --hidden-import PIL ^
  --exclude-module PIL.AvifImagePlugin ^
  main.py

echo.
echo 打包完成！程序位于 dist\PhoneDedupTool\ 文件夹内
echo 运行其中的 PhoneDedupTool.exe 即可（整个文件夹一起发给客户）。
pause
