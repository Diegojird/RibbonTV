@echo off
setlocal
cd /d "%~dp0"
echo === RibbonTV v0.9.0-beta.1 - Obsidian Cinema ===
where py >nul 2>&1
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
%PY% --version || goto :error
%PY% -m venv .build-venv || goto :error
call ".build-venv\Scripts\python.exe" -m pip install --upgrade pip || goto :error
call ".build-venv\Scripts\python.exe" -m pip install -r requirements-windows-build.txt || goto :error

echo.
echo === Preparando Android SDK Platform-Tools (Google) ===
if not exist "platform-tools\adb.exe" (
  echo Descargando Platform-Tools oficiales de Google...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $zip=Join-Path (Get-Location) 'platform-tools-google.zip'; Invoke-WebRequest -Uri 'https://dl.google.com/android/repository/platform-tools-latest-windows.zip' -OutFile $zip; Expand-Archive -LiteralPath $zip -DestinationPath (Get-Location) -Force; Remove-Item -LiteralPath $zip -Force" || goto :error
)
if not exist "platform-tools\adb.exe" (
  echo ERROR: No se encontro platform-tools\adb.exe. No se entregara un paquete incompleto.
  goto :error
)

call ".build-venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean RibbonTV.spec || goto :error
if not exist "dist\RibbonTV\RibbonTV.exe" goto :error
xcopy /E /I /Y "platform-tools" "dist\RibbonTV\platform-tools" >nul || goto :error
if not exist "dist\RibbonTV\platform-tools\adb.exe" goto :error

echo.
echo EXITO: dist\RibbonTV\RibbonTV.exe
echo ADB incluido: dist\RibbonTV\platform-tools\adb.exe
echo Copia TODA la carpeta dist\RibbonTV para distribuirla.
pause
exit /b 0
:error
echo.
echo ERROR: Compilacion o preparacion de ADB incompleta. Revisa los mensajes anteriores.
pause
exit /b 1
