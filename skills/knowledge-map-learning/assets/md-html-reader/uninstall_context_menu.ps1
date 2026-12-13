# 移除 MdHtmlReader.exe 的右鍵選單與「開啟檔案」註冊項目
$ErrorActionPreference = "SilentlyContinue"

Remove-Item -Path "HKCU:\Software\Classes\Applications\MdHtmlReader.exe" -Recurse -Force
foreach ($ext in @(".md", ".markdown")) {
    Remove-Item -Path "HKCU:\Software\Classes\SystemFileAssociations\$ext\shell\MdHtmlReader" -Recurse -Force
}

Write-Host "已移除 Markdown HTML 閱讀器的右鍵選單設定。" -ForegroundColor Yellow
