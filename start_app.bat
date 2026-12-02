@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Creo l'ambiente Python del progetto...
    py -3 -m venv .venv
    if errorlevel 1 (
        echo Errore: Python 3 non trovato. Installa Python 3 e riprova.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import chess, streamlit.components.v2, psycopg" >nul 2>nul
if errorlevel 1 (
    echo Installo le dipendenze dell'app...
    ".venv\Scripts\python.exe" -m pip install -e .
    if errorlevel 1 (
        echo Errore durante l'installazione delle dipendenze.
        pause
        exit /b 1
    )
)

echo Avvio Blunder Preventer. Per chiudere l'app premi Ctrl+C.
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 (
    echo L'app si e' chiusa con un errore.
    pause
    exit /b 1
)
