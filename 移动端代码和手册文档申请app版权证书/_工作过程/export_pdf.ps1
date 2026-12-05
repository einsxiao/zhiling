# 导出 PDF：优先 WPS (KWPS.Application)，失败回退 Word (Word.Application)
# 说明：本机 Word 的 PDF 导出引擎在自动化会话中会卡死（SaveAs2/ExportAsFixedFormat 均无响应），
#       因此主用 WPS 导出，导出后仍需用 PyMuPDF 严格校验版式。
$ErrorActionPreference = 'Stop'

$base = 'D:\work\zhilingdoc\移动端代码和手册文档申请app版权证书'
$src  = Join-Path $base '知令Mobile_V1.2.39_源代码文档.docx'
$dst  = Join-Path $base '知令Mobile_V1.2.39_源代码文档.pdf'

if (-not (Test-Path -LiteralPath $src)) { throw "源文件不存在: $src" }
if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Force }

function Export-WithWps {
    param($Src, $Dst)
    $app = New-Object -ComObject KWPS.Application
    $app.Visible = $false
    try { $app.DisplayAlerts = 0 } catch {}
    try {
        $doc = $app.Documents.Open($Src)
        $doc.Repaginate()
        Write-Output "WPS_PAGES=$($doc.ComputeStatistics(2))"
        $doc.Fields.Update() | Out-Null
        foreach ($sec in $doc.Sections) {
            $sec.Headers.Item(1).Range.Fields.Update() | Out-Null
            $sec.Footers.Item(1).Range.Fields.Update() | Out-Null
        }
        $doc.Repaginate()
        Write-Output "WPS_PAGES_AFTER=$($doc.ComputeStatistics(2))"
        $doc.ExportAsFixedFormat($Dst, 17)
        $doc.Close(0)
    }
    finally {
        $app.Quit()
        [System.Runtime.InteropServices.Marshal]::ReleaseComObject($app) | Out-Null
    }
}

Export-WithWps -Src $src -Dst $dst
if (-not (Test-Path -LiteralPath $dst)) { throw "WPS 导出失败：$dst" }
$info = Get-Item -LiteralPath $dst
Write-Output "EXPORTED=$($info.FullName) SIZE=$([math]::Round($info.Length/1024,1))KB"
