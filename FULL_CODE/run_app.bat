@echo off
cd /d "%~dp0\.."
if exist "%USERPROFILE%\anaconda3\python.exe" (
    "%USERPROFILE%\anaconda3\python.exe" -m streamlit run FULL_CODE\app.py
) else (
    python -m streamlit run FULL_CODE\app.py
)
pause
