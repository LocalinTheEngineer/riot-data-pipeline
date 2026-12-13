@echo off
REM Nightly job: make sure the database is up, then run the pipeline.
REM Output is appended to logs\pipeline.log
cd /d "%~dp0"
if not exist logs mkdir logs
echo ===== %date% %time% ===== >> logs\pipeline.log

REM Start Docker Desktop if the engine is not running yet
docker info >nul 2>&1
if errorlevel 1 (
    echo Starting Docker Desktop... >> logs\pipeline.log
    start "" "%LOCALAPPDATA%\Programs\DockerDesktop\Docker Desktop.exe"
)

REM Wait up to ~3 minutes for the engine
set /a tries=0
:wait_docker
docker info >nul 2>&1
if not errorlevel 1 goto docker_ready
set /a tries+=1
if %tries% geq 36 (
    echo Docker did not start, giving up. >> logs\pipeline.log
    exit /b 1
)
timeout /t 5 /nobreak >nul
goto wait_docker

:docker_ready
docker compose up -d >> logs\pipeline.log 2>&1
timeout /t 10 /nobreak >nul
".venv\Scripts\python.exe" -m src.pipeline --loop >> logs\pipeline.log 2>&1
