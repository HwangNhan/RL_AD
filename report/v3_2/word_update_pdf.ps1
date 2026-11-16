# Update every field of a .docx with Microsoft Word (COM): all fields, the Table of Contents and the Lists of Figures and
# Tables (twice, after repagination), save the .docx, and export a PDF/A with heading bookmarks.
# Never closes a Word instance or document that the user already had open.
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
    $doc = $word.Documents.Open($docxFull, $false, $false)
    $doc.Fields.Update() | Out-Null
    foreach ($t in $doc.TablesOfContents) { $t.Update() }
    foreach ($t in $doc.TablesOfFigures) { $t.Update() }
    $doc.Repaginate()
    foreach ($t in $doc.TablesOfContents) { $t.UpdatePageNumbers() }
    foreach ($t in $doc.TablesOfFigures) { $t.UpdatePageNumbers() }
    $doc.Repaginate()
    foreach ($t in $doc.TablesOfContents) { $t.UpdatePageNumbers() }
    foreach ($t in $doc.TablesOfFigures) { $t.UpdatePageNumbers() }
    $doc.Save()
    $doc.ExportAsFixedFormat($pdfFull, 17, $false, 0, 0, 0, 0, 0, $true, $true, 1, $true, $true, $true)
    $pages = $doc.ComputeStatistics(2)
    Write-Output ("pages=" + $pages + " toc=" + $doc.TablesOfContents.Count + " tof=" + $doc.TablesOfFigures.Count + " fields=" + $doc.Fields.Count + " ownInstance=" + ($ownProcess.Count -gt 0) + " userDocsOpen=" + $hadDocs)
}
finally {
    if ($doc -ne $null) { $doc.Close([ref]0) }
    if ($ownProcess.Count -gt 0 -and $hadDocs -eq 0) { $word.Quit([ref]0) }
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
