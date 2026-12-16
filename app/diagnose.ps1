# ComfyUI + MiniMax H3 客户环境一键体检脚本 (Windows PowerShell)
# 用法：右键“使用 PowerShell 运行”或复制到终端执行，报告将自动写入桌面并复制到剪贴板

$ErrorActionPreference = "SilentlyContinue"
$report = New-Object System.Collections.Generic.List[string]
$report.Add("========== ComfyUI 环境体检报告 ($(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) ==========")

# 1. 系统与路径检查
$os = Get-CimInstance Win32_OperatingSystem
$report.Add("[1. 系统与路径]")
$report.Add("OS: $($os.Caption) ($($os.Version))")
$report.Add("CurrentUser: $env:USERNAME | CurrentPath: $(Get-Location)")
if ("$(Get-Location)" -match '[^\x00-\x7F]' -or "$env:USERNAME" -match '[^\x00-\x7F]') {
    $report.Add("WARNING: 检测到中文或非ASCII路径/用户名，建议将 ComfyUI 放至纯英文短路径如 D:\ComfyUI")
}

# 2. GPU 与驱动
$report.Add("`n[2. 显卡与驱动]")
$smi = nvidia-smi --query-gpu=name,compute_cap,memory.total,memory.used,memory.free,driver_version --format=csv,noheader 2>&1
if ($LASTEXITCODE -eq 0) {
    $report.Add("NVIDIA GPU: $smi")
} else {
    $report.Add("ERROR: nvidia-smi 执行失败，可能未安装 N 卡驱动或非 NVIDIA 显卡")
    Get-CimInstance Win32_VideoController | ForEach-Object { $report.Add("VideoController: $($_.Name) / Driver: $($_.DriverVersion)") }
}

# 3. 内存与虚拟内存（页面文件）
$report.Add("`n[3. 内存与虚拟内存]")
$totalRAM = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$freeRAM = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
$report.Add("物理内存: 总计 ${totalRAM} GB | 当前可用 ${freeRAM} GB")
$pf = Get-CimInstance Win32_PageFileUsage
if ($pf) {
    foreach ($p in $pf) {
        $report.Add("页面文件: $($p.Name) | 已分配 $([math]::Round($p.AllocatedBaseSize/1024,1)) GB | 当前使用 $([math]::Round($p.CurrentUsage/1024,1)) GB")
    }
} else {
    $report.Add("WARNING: 未检测到固定页面文件（可能为系统自动管理或已关闭），建议给大空间盘手动设置 32~48GB 虚拟内存")
}

# 4. 磁盘空间
$report.Add("`n[4. 磁盘剩余空间]")
Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Free -gt 0 } | ForEach-Object {
    $report.Add("$($_.Name): 剩余 $([math]::Round($_.Free/1GB,1)) GB / 总计 $([math]::Round(($_.Used+$_.Free)/1GB,1)) GB")
}

# 5. 代理与干扰环境变量
$report.Add("`n[5. 代理与环境变量]")
$ieProxy = (Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings").ProxyEnable
$ieServer = (Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings").ProxyServer
$report.Add("系统代理开关: $ieProxy | 代理地址: $ieServer")
foreach ($v in @("HTTP_PROXY","HTTPS_PROXY","ALL_PROXY","NO_PROXY","PYTHONHOME","PYTHONPATH","CUDA_PATH","HF_ENDPOINT")) {
    $val = [Environment]::GetEnvironmentVariable($v)
    if ($val) { $report.Add("ENV $v = $val") }
}

# 6. VC++ 运行库检查
$report.Add("`n[6. VC++ 2015-2022 运行库]")
$vc = Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64"
if ($vc) { $report.Add("VC++ x64 Installed: $($vc.Installed) | Version: $($vc.Version)") }
else { $report.Add("WARNING: 未检测到 VC++ 2015-2022 x64 运行库，请先安装") }

# 7. 最近 5 条应用崩溃日志 (Event Viewer)
$report.Add("`n[7. 最近应用程序崩溃日志]")
$evts = Get-WinEvent -FilterHashtable @{LogName='Application'; Level=2} -MaxEvents 5
if ($evts) {
    foreach ($e in $evts) {
        $msg = ($e.Message -replace "`r`n", " ")
        if ($msg.Length -gt 180) { $msg = $msg.Substring(0, 180) + "..." }
        $report.Add("[$($e.TimeCreated.ToString('MM-dd HH:mm'))] $($e.ProviderName): $msg")
    }
} else {
    $report.Add("无近期严重应用报错")
}

$text = $report -join "`r`n"
Write-Output $text
try { $text | Set-Clipboard; Write-Host "`n>>> 体检报告已自动复制到剪贴板，可直接粘贴发送！ <<<" -ForegroundColor Green } catch {}
$outFile = Join-Path (Get-Location) "环境体检报告.txt"
$text | Out-File -FilePath $outFile -Encoding UTF8
Write-Host ">>> 同时已保存到: $outFile <<<" -ForegroundColor Cyan
