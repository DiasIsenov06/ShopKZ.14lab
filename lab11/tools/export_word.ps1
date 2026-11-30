param(
    [string]$InputDocx = (Join-Path $PSScriptRoot '..\ShopKZ_Lab11_Report_KZ.docx'),
    [string]$OutputPdf = (Join-Path $PSScriptRoot '..\ShopKZ_Lab11_Report_KZ.pdf')
)
$ErrorActionPreference = 'Stop'
$docxPath = [IO.Path]::GetFullPath($InputDocx)
$pdfPath = [IO.Path]::GetFullPath($OutputPdf)
$labPath = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$statusPath = Join-Path $labPath 'word-render-status.json'
$word = $null
$document = $null
$status = [ordered]@{status='failed'; source=$docxPath; output=$pdfPath; method='Fresh hidden Microsoft Word COM instance'; started_at_utc=[DateTime]::UtcNow.ToString('o')}
try {
    if (-not (Test-Path -LiteralPath $docxPath)) { throw 'Input DOCX does not exist.' }
    # New-Object requests a new Word automation server. Never GetActiveObject:
    # the user's existing Word session must not be closed or modified.
    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $document = $word.Documents.Open($docxPath, $false, $true, $false)
    $document.Repaginate()
    $status.pages = $document.ComputeStatistics(2)
    $document.ExportAsFixedFormat($pdfPath, 17)
    if (-not (Test-Path -LiteralPath $pdfPath)) { throw 'Word did not create the PDF.' }
    $status.status = 'passed'
    $status.bytes = (Get-Item -LiteralPath $pdfPath).Length
} catch {
    $status.error = $_.Exception.Message
    Write-Output $_.Exception.Message
} finally {
    if ($document) { $document.Close(0); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($document) }
    if ($word) { $word.Quit(0); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($word) }
    $status.finished_at_utc = [DateTime]::UtcNow.ToString('o')
    $status | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $statusPath -Encoding UTF8
}
$status | ConvertTo-Json -Depth 5
if ($status.status -ne 'passed') { exit 1 }
