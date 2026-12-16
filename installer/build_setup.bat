@echo off
chcp 65001 >nul
set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
"%CSC%" /nologo /target:winexe /optimize+ /win32icon:"%~dp0..\launcher\app.ico" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /out:"%~dp0..\MiniMax_H3_Setup.exe" "%~dp0SetupForm.cs"
if %errorlevel%==0 (
    echo 编译成功: MiniMax_H3_Setup.exe
) else (
    echo 编译失败
)
pause
