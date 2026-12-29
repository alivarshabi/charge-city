@echo off
where cloudflared >nul 2>nul || (echo Installing cloudflared... & winget install --id Cloudflare.cloudflared & echo. & echo Close this window and open share-windows.bat again. & pause & exit /b)
echo Look for the https://....trycloudflare.com address below. That is the link to send.
cloudflared tunnel --url http://localhost:8000
pause
