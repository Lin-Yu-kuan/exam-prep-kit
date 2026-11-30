$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$InstallDir = if ($env:EXAM_PREP_KIT_INSTALL_DIR) {
    $env:EXAM_PREP_KIT_INSTALL_DIR
} else {
    Join-Path $HOME '.gemini\config\plugins\exam-prep-kit'
}

$ZipUrl = if ($env:EXAM_PREP_KIT_ZIP_URL) {
    $env:EXAM_PREP_KIT_ZIP_URL
} else {
    'https://github.com/Lin-Yu-kuan/exam-prep-kit/archive/refs/heads/main.zip'
}

$SkipPip = ($env:EXAM_PREP_KIT_SKIP_PIP -eq '1')
$ProfilePath = Join-Path $HOME '.gemini\exam-prep-profile.md'

$TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("exam-prep-kit-install-" + [System.Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $TmpDir -Force | Out-Null

try {
    Write-Host '[1/4] 正在下載最新版國考備考實戰套件 (exam-prep-kit)...' -ForegroundColor Cyan
    $ZipFile = Join-Path $TmpDir 'exam-prep-kit.zip'

    if (Test-Path -LiteralPath $ZipUrl -PathType Leaf) {
        Copy-Item -LiteralPath $ZipUrl -Destination $ZipFile -Force
    } else {
        Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipFile -UseBasicParsing
    }

    Write-Host '[2/4] 正在解壓並安裝至 Antigravity 插件目錄...' -ForegroundColor Cyan
    $ExtractDir = Join-Path $TmpDir 'extracted'
    Expand-Archive -LiteralPath $ZipFile -DestinationPath $ExtractDir -Force

    $SourceRoot = $null
    if ((Test-Path -LiteralPath (Join-Path $ExtractDir 'plugin.json') -PathType Leaf) -and
        (Test-Path -LiteralPath (Join-Path $ExtractDir 'skills') -PathType Container)) {
        $SourceRoot = $ExtractDir
    } else {
        $CandidateDirs = Get-ChildItem -LiteralPath $ExtractDir -Directory
        foreach ($Dir in $CandidateDirs) {
            if ((Test-Path -LiteralPath (Join-Path $Dir.FullName 'plugin.json') -PathType Leaf) -and
                (Test-Path -LiteralPath (Join-Path $Dir.FullName 'skills') -PathType Container)) {
                $SourceRoot = $Dir.FullName
                break
            }
        }
    }

    if (-not $SourceRoot) {
        throw '下載的壓縮檔結構異常，找不到 plugin.json 或 skills 目錄，已保留原有設定未覆蓋。'
    }

    $ParentDir = Split-Path -Path $InstallDir -Parent
    if ($ParentDir -and -not (Test-Path -LiteralPath $ParentDir -PathType Container)) {
        New-Item -ItemType Directory -Path $ParentDir -Force | Out-Null
    }

    if (Test-Path -LiteralPath $InstallDir) {
        Remove-Item -LiteralPath $InstallDir -Recurse -Force
    }
    Copy-Item -LiteralPath $SourceRoot -Destination $InstallDir -Recurse -Force

    Write-Host '[3/4] 正在檢查 Python 與 PDF 解析環境 (pypdf)...' -ForegroundColor Cyan
    if ($SkipPip) {
        Write-Host '      已略過 Python / pypdf 環境檢查 (EXAM_PREP_KIT_SKIP_PIP=1)。' -ForegroundColor DarkGray
    } else {
        $PyCmd = $null
        $PyArgsPrefix = @()
        if (Get-Command python -ErrorAction SilentlyContinue) {
            $PyCmd = 'python'
        } elseif (Get-Command py -ErrorAction SilentlyContinue) {
            $PyCmd = 'py'
            $PyArgsPrefix = @('-3')
        }

        if (-not $PyCmd) {
            Write-Host '      提示：未偵測到 Python。知識地圖、申論解題與備考設定皆立即可用；若要使用選擇題 PDF 自動解析 (exam-forecast)，日後再安裝 Python 與 pypdf>=6,<7 即可。' -ForegroundColor Yellow
        } else {
            $HasPypdf = $false
            try {
                & $PyCmd @PyArgsPrefix -c "import pypdf" 2>$null | Out-Null
                if ($LASTEXITCODE -eq 0) {
                    $HasPypdf = $true
                }
            } catch {
                $HasPypdf = $false
            }

            if ($HasPypdf) {
                Write-Host '      已偵測到 pypdf，選擇題 PDF 解析環境就緒。' -ForegroundColor Green
            } else {
                Write-Host '      未偵測到 pypdf，嘗試自動安裝 pypdf>=6,<7...' -ForegroundColor DarkCyan
                $PipOk = $false
                try {
                    & $PyCmd @PyArgsPrefix -m pip install --user "pypdf>=6,<7"
                    if ($LASTEXITCODE -eq 0) {
                        $PipOk = $true
                    }
                } catch {
                    $PipOk = $false
                }

                if ($PipOk) {
                    Write-Host '      pypdf 安裝完成！' -ForegroundColor Green
                } else {
                    Write-Host '      提示：自動安裝 pypdf 未成功（不影響套件主體安裝）。知識地圖、申論解題與備考設定皆立即可用；若需解析選擇題 PDF，請手動執行 pip install "pypdf>=6,<7"。' -ForegroundColor Yellow
                }
            }
        }
    }

    $PluginMeta = Get-Content -LiteralPath (Join-Path $InstallDir 'plugin.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    $Version = if ($PluginMeta.version) { $PluginMeta.version } else { 'unknown' }

    Write-Host "[4/4] 安裝完成！(exam-prep-kit v$Version)" -ForegroundColor Green
    Write-Host "      安裝路徑：$InstallDir"
    Write-Host "      個人設定檔保存於：$ProfilePath（日後覆蓋更新不會洗掉）"
    Write-Host '      請打開 Antigravity（免重啟），直接輸入：「幫我設定我的個人備考檔案」即可開始使用！' -ForegroundColor Cyan
} finally {
    if (Test-Path -LiteralPath $TmpDir) {
        Remove-Item -LiteralPath $TmpDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
