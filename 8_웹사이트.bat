@echo off
chcp 65001 >nul
cd /d "%~dp0"
py blog-studio\server.py
pause
