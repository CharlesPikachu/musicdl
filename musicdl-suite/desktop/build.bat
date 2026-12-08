@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Installing dependencies...
python -m pip install -r requirements.txt
echo Building Windows executable...
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "musicdl-client" ^
  --hidden-import PySide6.QtCore ^
  --hidden-import PySide6.QtWidgets ^
  app.py
echo.
echo Done. EXE is in dist\musicdl-client.exe
pause
