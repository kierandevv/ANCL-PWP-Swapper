@echo off
setlocal
cd /d "%~dp0"
echo PWP Swapper - Azahar Live setup
echo Close Azahar and copy the contents of SD to your sdmc folder first.
echo Choose your title ID, then its clean extracted romfs folder.
python "Azahar\azahar_live.py" --install --choose
if errorlevel 1 echo Setup did not finish. See INSTALL.txt and the message above.
pause
