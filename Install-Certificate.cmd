@echo off
chcp 65001 >nul
echo ==================================================
echo  ProvTool - install trusted certificate
echo ==================================================
echo.
echo This adds the ProvTool certificate to the current
echo user's Trusted Root and Trusted Publisher stores.
echo No administrator rights are required.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "certutil -user -addstore Root '%~dp0ProvTool.cer'; certutil -user -addstore TrustedPublisher '%~dp0ProvTool.cer'"
echo.
echo Done. Now ProvTool.exe will be shown as signed by
echo "ProvTool" instead of an unknown publisher.
echo.
pause
