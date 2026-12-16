@echo off
chcp 65001 >nul
set "CSC=C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" (
    echo 未找到 .NET Framework 4.x 编译器: %CSC%
    pause
    exit /b 1
)
"%CSC%" /nologo /target:winexe /optimize+ /win32icon:"%~dp0app.ico" /reference:System.Windows.Forms.dll /out:"%~dp0..\MiniMax_H3_视频生成器.exe" "%~dp0Launcher.cs"
if %errorlevel%==0 (
    echo 编译成功: MiniMax_H3_视频生成器.exe
) else (
    echo 编译失败
)
pause
