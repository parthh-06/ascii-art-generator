@echo off
setlocal
set "HERE=%~dp0"
if exist "%HERE%.venv\Scripts\python.exe" (
  set "PY=%HERE%.venv\Scripts\python.exe"
) else (
  if exist "%HERE%..\.venv\Scripts\python.exe" (
    set "PY=%HERE%..\.venv\Scripts\python.exe"
  ) else (
    set "PY=python"
  )
)
set "PYTHONPATH=%HERE%;%PYTHONPATH%"
if "%~1"=="" (
  "%PY%" -m termvid --help
  exit /b %ERRORLEVEL%
)
if exist "%~1" (
  "%PY%" -m termvid play %*
) else (
  "%PY%" -m termvid %*
)
