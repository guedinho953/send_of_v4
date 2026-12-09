@echo off
title 🚀 Send Of - Servidor Django
color 0A
echo ============================================
echo    🚀 LIGAR SERVIDOR DJANGO - SEND OF v4
echo ============================================
echo.

:: --- PASSO 1: PostgreSQL ---
echo [1/2] Subindo PostgreSQL...
wsl docker start pg_send_of 2>nul
if %ERRORLEVEL% NEQ 0 (
    echo [!] Container nao existe. Criando...
    wsl docker run -d --name pg_send_of ^
        -e POSTGRES_USER=send_of ^
        -e POSTGRES_PASSWORD=send_of ^
        -e POSTGRES_DB=sccj ^
        -v send_of_v4_pgdata:/var/lib/postgresql/data ^
        -p 5433:5432 ^
        postgres:16
    timeout /t 5 /nobreak >nul
)
timeout /t 4 /nobreak >nul
echo [OK] PostgreSQL rodando!
echo.

:: --- PASSO 2: Django ---
echo [2/2] Subindo Django...
echo.
wsl -d Ubuntu -- bash -l -c "cd ~/PythonProjects/send_of_v4 && source .venv/bin/activate && python manage.py runserver 0.0.0.0:8000"

echo.
echo ============================================
echo    ✅ Servidor iniciado em:
echo       http://localhost:8000
echo ============================================
pause
