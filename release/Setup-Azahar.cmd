@echo off
setlocal
cd /d "%~dp0"
echo PWP Swapper - Azahar EUR Welcome amiibo
echo Close Azahar and copy the contents of SD to your sdmc folder first.
echo Select your clean extracted romfs folder in the next window.
python "Azahar\azahar_live.py" --install --choose
if errorlevel 1 echo Setup did not finish. See INSTALL.txt and the message above.
pause
