@echo off
setlocal enabledelayedexpansion

REM Find the highest numbered existing CODE-BASE file
set "highest=0"
if exist CODE-BASE-*.txt (
    for %%f in (CODE-BASE-*.txt) do (
        set "filename=%%~nf"
        set "num=!filename:CODE-BASE-=!"
        if !num! gtr !highest! set "highest=!num!"
    )
)

REM Increment the highest number
set /a "next=highest+1"

REM Create new empty CODE-BASE file
echo. > CODE-BASE-!next!.txt

REM Recursively process all .py files in current directory and subdirectories
for /r %%f in (*.py) do (
    echo #---------------BEGIN FILE: %%~dpnxf--------------->>CODE-BASE-!next!.txt
    echo.>>CODE-BASE-!next!.txt
    echo.>>CODE-BASE-!next!.txt
    type "%%f" >>CODE-BASE-!next!.txt
    echo.>>CODE-BASE-!next!.txt
    echo.>>CODE-BASE-!next!.txt
    echo #---------------END FILE: %%~dpnxf--------------->>CODE-BASE-!next!.txt
    echo.>>CODE-BASE-!next!.txt
    echo.>>CODE-BASE-!next!.txt
)

echo Merging complete. New file created: CODE-BASE-!next!.txt
start "" "C:\Program Files (x86)\Notepad++\notepad++.exe" "CODE-BASE-!next!.txt"
endlocal