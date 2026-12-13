# 將 MdHtmlReader.exe 註冊到目前使用者的 .md 右鍵選單與「開啟檔案」清單（不需系統管理員權限）
$ErrorActionPreference = "Stop"

$exePath = Join-Path $PSScriptRoot "MdHtmlReader.exe"
if (-not (Test-Path $exePath)) {
    throw "找不到 MdHtmlReader.exe：$exePath"
}

$openCmd = "`"$exePath`" `"%1`""

# 1. 註冊到 Windows「開啟檔案 (Open With)」應用程式清單
$appBase = "HKCU:\Software\Classes\Applications\MdHtmlReader.exe"
New-Item -Path "$appBase\shell\open\command" -Force | Out-Null
Set-ItemProperty -Path $appBase -Name "FriendlyAppName" -Value "Markdown HTML 閱讀器"
Set-ItemProperty -Path "$appBase\shell\open" -Name "FriendlyAppName" -Value "Markdown HTML 閱讀器"
Set-ItemProperty -Path "$appBase\shell\open\command" -Name "(Default)" -Value $openCmd

$supportedBase = "$appBase\SupportedTypes"
New-Item -Path $supportedBase -Force | Out-Null
Set-ItemProperty -Path $supportedBase -Name ".md" -Value ""
Set-ItemProperty -Path $supportedBase -Name ".markdown" -Value ""

# 2. 註冊到 .md / .markdown 右鍵第一層選單「用 Markdown HTML 閱讀器開啟」
foreach ($ext in @(".md", ".markdown")) {
    $shellKey = "HKCU:\Software\Classes\SystemFileAssociations\$ext\shell\MdHtmlReader"
    $cmdKey = "$shellKey\command"
    New-Item -Path $cmdKey -Force | Out-Null
    Set-ItemProperty -Path $shellKey -Name "(Default)" -Value "用 Markdown HTML 閱讀器開啟"
    Set-ItemProperty -Path $shellKey -Name "Icon" -Value "`"$exePath`",0"
    Set-ItemProperty -Path $cmdKey -Name "(Default)" -Value $openCmd
}

Write-Host "註冊完成！現在對任何 .md 檔案按右鍵即可看到「用 Markdown HTML 閱讀器開啟」，也可在「開啟檔案」中找到它。" -ForegroundColor Green
