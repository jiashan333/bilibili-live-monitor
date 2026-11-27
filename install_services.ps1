# 以普通用户的应该只是，在后台运行几个程序，不依赖用户是否保持登录
# 但是注意WinSW需要管理员权限来安装Windows服务
# 使用不严谨但是应该可以work的方法: 启动时隐藏窗口

# 由于本脚本要以普通方式运行，我们使用启动路径

Write-Host "开始部署B站工具持久化服务..." -ForegroundColor Green

$scripts = @(
    @{Name="BiliDynamicMonitor"; Script="monitor_dynamics.py"; Desc="B站动态监控"},
    @{Name="BiliLiveMonitor"; Script="live_monitor.py"; Desc="B站直播监控"}
)

# 创建启动脚本
$startupDir = [Environment]::GetFolderPath("Startup")
$batchPath = "$env:USERPROFILE\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\start_bili_services.bat"

@"
@echo off
cd /d D:\claude\bilibili_monitor
start /B pythonw monitor_dynamics.py
start /B pythonw live_monitor.py
"@ | Set-Content -Path $batchPath -Encoding ASCII

Write-Host "已创建开机启动脚本: $batchPath" -ForegroundColor Yellow

# 现在立即启动服务
Write-Host "正在启动服务..." -ForegroundColor Green

# 检查是否已安装pythonw
$pythonw = Get-Command pythonw -ErrorAction SilentlyContinue
if (-not $pythonw) {
    Write-Host "pythonw 未找到，使用 python 代替" -ForegroundColor Yellow
    $pythonw = "python"
} else {
    $pythonw = "pythonw"
}

# 启动脚本（无窗口）
cd D:\claude\bilibili_monitor
Start-Process -FilePath $pythonw -ArgumentList "monitor_dynamics.py" -WindowStyle Hidden
Start-Process -FilePath $pythonw -ArgumentList "live_monitor.py" -WindowStyle Hidden

Write-Host "服务已启动！" -ForegroundColor Green
Write-Host "已添加开机自启（下次开机自动运行）" -ForegroundColor Yellow
Write-Host "`n当前运行的服务：" -ForegroundColor Cyan
Get-Process | Where-Object { $_.ProcessName -like "*python*" } | Select-Object Id, ProcessName, @{N="CommandLine";E={($_).CommandLine}}

# 等待3秒后验证
Start-Sleep -Seconds 3
Write-Host "`n验证日志：" -ForegroundColor Cyan
Get-Content D:\claude\bilibili_monitor\logs\monitor_dynamics.log -Tail 1 -ErrorAction SilentlyContinue
Get-Content D:\claude\bilibili_monitor\logs\live_monitor.log -Tail 1 -ErrorAction SilentlyContinue
