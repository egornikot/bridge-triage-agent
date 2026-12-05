@echo off
REM Drawbridge one-click start (Windows). Needs Python 3.10+ and git.
cd /d %~dp0
if not exist .venv ( python -m venv .venv )
call .venv\Scripts\activate
pip install -q -r requirements.txt
if not exist Grokathon\data\bridges\bridges.sqlite ( git clone --depth 1 https://github.com/Enlaye/Grokathon.git )
if not exist .env ( copy .env.example .env >nul )
streamlit run app.py
