@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 goto python_fallback
py -3.11 iniciar.py %*
goto finished
:python_fallback
where python >nul 2>&1
if errorlevel 1 goto missing_python
python iniciar.py %*
goto finished
:missing_python
echo Instala Python 3.11 de 64 bits desde python.org y vuelve a abrir este archivo.
pause
exit /b 1
:finished
set "sena_exit=%errorlevel%"
if not "%sena_exit%"=="0" pause
exit /b %sena_exit%
