
$ErrorActionPreference = 'Stop'
$src = 'D:\work\zhilingdoc\移动端代码和手册文档申请app版权证书\_工作过程\_test_pipeline.docx'
$dst = 'D:\work\zhilingdoc\移动端代码和手册文档申请app版权证书\_工作过程\_test_pipeline.pdf'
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
