# Export a .docx to PDF with Microsoft Word (COM). Never closes a Word instance or document that the user already had open.
param([Parameter(Mandatory = $true)][string]$Docx, [Parameter(Mandatory = $true)][string]$Pdf)
$ErrorActionPreference = 'Stop'
$docxFull = (Resolve-Path $Docx).Path
$pdfFull = [System.IO.Path]::GetFullPath($Pdf)
$before = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$word = New-Object -ComObject Word.Application
$after = @(Get-Process WINWORD -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
$ownProcess = @($after | Where-Object { $before -notcontains $_ })
$hadDocs = $word.Documents.Count
$word.Visible = $false
$word.DisplayAlerts = 0
$doc = $null
try {
    $doc = $word.Documents.Open($docxFull, $false, $true)       # ConfirmConversions=false, ReadOnly=true
    $doc.Repaginate()
    $pages = $doc.ComputeStatistics(2)                           # wdStatisticPages
    $doc.ExportAsFixedFormat($pdfFull, 17)                       # wdExportFormatPDF
    Write-Output "pages=$pages pdf=$pdfFull ownInstance=$($ownProcess.Count -gt 0) userDocsOpen=$hadDocs"
}
finally {
    if ($doc -ne $null) { $doc.Close([ref]0) }                        # close only the document opened here, without saving
    if ($ownProcess.Count -gt 0 -and $hadDocs -eq 0) { $word.Quit([ref]0) }
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
