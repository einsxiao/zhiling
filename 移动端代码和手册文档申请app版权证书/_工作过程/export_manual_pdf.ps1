# 由 gen_manual.py 自动生成：使用 WPS 导出 PDF 并更新域
$ErrorActionPreference = 'Stop'
$src = 'D:\work\zhilingdoc\移动端代码和手册文档申请app版权证书\知令Mobile_V1.2.39_软件操作说明书.docx'
$dst = 'D:\work\zhilingdoc\移动端代码和手册文档申请app版权证书\知令Mobile_V1.2.39_软件操作说明书.pdf'
if (-not (Test-Path -LiteralPath $src)) { throw "源文件不存在: $src" }
if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }

$app = New-Object -ComObject KWPS.Application
$app.Visible = $false
try { $app.DisplayAlerts = 0 } catch {}
try {
    $doc = $app.Documents.Open($src)
    $doc.Repaginate()
    Write-Output "PAGES_BEFORE=$($doc.ComputeStatistics(2))"
    $doc.Fields.Update() | Out-Null
    foreach ($sec in $doc.Sections) {
        $sec.Headers.Item(1).Range.Fields.Update() | Out-Null
        $sec.Footers.Item(1).Range.Fields.Update() | Out-Null
    }
    $doc.Repaginate()
    Write-Output "PAGES_AFTER=$($doc.ComputeStatistics(2))"
    $doc.ExportAsFixedFormat($dst, 17)
    $doc.Close(0)
} finally {
    $app.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
}
if (-not (Test-Path -LiteralPath $dst)) { throw "导出失败：$dst" }
Write-Output "EXPORTED=$dst"
