@echo off
setlocal enabledelayedexpansion

set "rootdir=C:\Users\freya\My Drive\DriveSyncFiles\Blue Prince"
set "outputfile=combine.txt"
SET "extensions=*.md"

>"%outputfile%" (
    for /r "%rootdir%" %%F in (%extensions%) do (
	echo %%~nxF
        type "%%F"
        echo.
        echo ------
        echo.
    )
)
    
echo Combined content written to %outputfile%