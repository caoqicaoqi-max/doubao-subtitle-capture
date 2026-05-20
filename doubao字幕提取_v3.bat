@echo off
chcp 65001 >nul
cd /d "%~dp0"
title 豆包字幕提取 v3
echo 正在启动 v3.1（零GUI + 图像预处理 + 鼠标点选区域）...
python doubao_subtitle_capture_v3.py
pause
