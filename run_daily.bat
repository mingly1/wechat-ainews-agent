@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================ >> output.log
echo [%DATE% %TIME%] Running AI news agent task
python -m ai_news_agent.main >> output.log 2>&1
echo [%DATE% %TIME%] Task finished >> output.log
echo ============================================ >> output.log
