# 使用 Windows 內建 .NET System.Drawing 生成高解析度抗鋸齒多尺寸 .ico 圖示
param(
    [string]$OutIco = (Join-Path $PSScriptRoot "app.ico"),
    [string]$PreviewPng = ""
)

$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing

function New-RoundedRectPath {
    param([float]$x, [float]$y, [float]$w, [float]$h, [float]$r)
    $path = New-Object System.Drawing.Drawing2D.GraphicsPath
    $d = $r * 2
    $path.AddArc($x, $y, $d, $d, 180, 90)
    $path.AddArc($x + $w - $d, $y, $d, $d, 270, 90)
    $path.AddArc($x + $w - $d, $y + $h - $d, $d, $d, 0, 90)
    $path.AddArc($x, $y + $h - $d, $d, $d, 90, 90)
    $path.CloseFigure()
    return $path
}

function Render-IconBitmap {
    param([int]$Size)
    $bmp = New-Object System.Drawing.Bitmap($Size, $Size, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::AntiAlias
    $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
    $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
    $g.TextRenderingHint = [System.Drawing.Text.TextRenderingHint]::AntiAliasGridFit
    $g.Clear([System.Drawing.Color]::Transparent)

    $s = [float]$Size
    $pad = $s * 0.04
    $bgW = $s - ($pad * 2)
    $radius = $s * 0.22

    # 1. 圓角漸層藍底 (#2563EB -> #1E40AF)
    $bgPath = New-RoundedRectPath -x $pad -y $pad -w $bgW -h $bgW -r $radius
    $p1 = New-Object System.Drawing.PointF($pad, $pad)
    $p2 = New-Object System.Drawing.PointF(($pad + $bgW), ($pad + $bgW))
    $c1 = [System.Drawing.Color]::FromArgb(255, 37, 99, 235)
    $c2 = [System.Drawing.Color]::FromArgb(255, 30, 64, 175)
    $bgBrush = New-Object System.Drawing.Drawing2D.LinearGradientBrush($p1, $p2, $c1, $c2)
    $g.FillPath($bgBrush, $bgPath)

    # 2. 中央白色折角文件輪廓
    $docL = $s * 0.21
    $docR = $s * 0.79
    $docT = $s * 0.16
    $docB = $s * 0.84
    $fold = $s * 0.17

    $docPts = @(
        (New-Object System.Drawing.PointF($docL, $docT)),
        (New-Object System.Drawing.PointF(($docR - $fold), $docT)),
        (New-Object System.Drawing.PointF($docR, ($docT + $fold))),
        (New-Object System.Drawing.PointF($docR, $docB)),
        (New-Object System.Drawing.PointF($docL, $docB))
    )
    $docBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(250, 255, 255, 255))
    $g.FillPolygon($docBrush, $docPts)

    # 折角陰影三角形
    $foldPts = @(
        (New-Object System.Drawing.PointF(($docR - $fold), $docT)),
        (New-Object System.Drawing.PointF(($docR - $fold), ($docT + $fold))),
        (New-Object System.Drawing.PointF($docR, ($docT + $fold)))
    )
    $foldBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 191, 219, 254))
    $g.FillPolygon($foldBrush, $foldPts)

    # 3. 文件上方極簡表格線條裝飾
    $linePen = New-Object System.Drawing.Pen([System.Drawing.Color]::FromArgb(255, 147, 197, 253), [Math]::Max(1.0, $s * 0.045))
    $linePen.StartCap = [System.Drawing.Drawing2D.LineCap]::Round
    $linePen.EndCap = [System.Drawing.Drawing2D.LineCap]::Round
    if ($Size -ge 24) {
        $g.DrawLine($linePen, [float]($s * 0.30), [float]($s * 0.33), [float]($s * 0.54), [float]($s * 0.33))
        $g.DrawLine($linePen, [float]($s * 0.30), [float]($s * 0.44), [float]($s * 0.68), [float]($s * 0.44))
    }

    # 4. 醒目 MD 徽章文字
    $fontSize = $s * 0.23
    $font = New-Object System.Drawing.Font("Segoe UI", $fontSize, [System.Drawing.FontStyle]::Bold, [System.Drawing.GraphicsUnit]::Pixel)
    $textBrush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::FromArgb(255, 30, 64, 175))
    $sf = New-Object System.Drawing.StringFormat
    $sf.Alignment = [System.Drawing.StringAlignment]::Center
    $sf.LineAlignment = [System.Drawing.StringAlignment]::Center
    $textRect = New-Object System.Drawing.RectangleF(($s * 0.20), ($s * 0.50), ($s * 0.60), ($s * 0.32))
    $g.DrawString("MD", $font, $textBrush, $textRect, $sf)

    $sf.Dispose(); $textBrush.Dispose(); $font.Dispose(); $linePen.Dispose()
    $foldBrush.Dispose(); $docBrush.Dispose(); $bgBrush.Dispose(); $bgPath.Dispose(); $g.Dispose()
    return $bmp
}

$sizes = @(256, 48, 32, 16)
$pngStreams = @()
foreach ($sz in $sizes) {
    $bmp = Render-IconBitmap -Size $sz
    if ($PreviewPng -and $sz -eq 256) {
        $bmp.Save($PreviewPng, [System.Drawing.Imaging.ImageFormat]::Png)
    }
    $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    $pngStreams += ,($ms.ToArray())
    $ms.Dispose()
    $bmp.Dispose()
}

# 寫入標準 Windows ICO 格式（PNG-encoded）
$fs = [System.IO.File]::Create($OutIco)
$bw = New-Object System.IO.BinaryWriter($fs)
$bw.Write([uint16]0)             # Reserved
$bw.Write([uint16]1)             # Type: 1 = ICON
$bw.Write([uint16]$sizes.Count)  # Image count

$offset = 6 + (16 * $sizes.Count)
for ($i = 0; $i -lt $sizes.Count; $i++) {
    $sz = $sizes[$i]
    $data = $pngStreams[$i]
    $dimByte = if ($sz -ge 256) { [byte]0 } else { [byte]$sz }
    $bw.Write($dimByte)              # Width
    $bw.Write($dimByte)              # Height
    $bw.Write([byte]0)               # ColorCount
    $bw.Write([byte]0)               # Reserved
    $bw.Write([uint16]1)             # Planes
    $bw.Write([uint16]32)            # BitCount
    $bw.Write([uint32]$data.Length)  # BytesInRes
    $bw.Write([uint32]$offset)       # ImageOffset
    $offset += $data.Length
}
foreach ($data in $pngStreams) {
    $bw.Write($data)
}
$bw.Flush()
$bw.Close()
$fs.Close()

Write-Host "已產出圖示：$OutIco（包含 $($sizes -join ', ') px）"
