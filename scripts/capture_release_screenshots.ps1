$ErrorActionPreference = 'Stop'
$evidence = 'C:\Users\NguyenNhan\Desktop\A1\outputs\review2_release_gate_screenshots'
$screens = $evidence
New-Item -ItemType Directory -Path $screens -Force | Out-Null
$edge = 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
$profile = Join-Path $evidence 'edge-profile'
$edgeProcess = Start-Process $edge -ArgumentList @('--headless=new','--disable-gpu','--hide-scrollbars','--remote-debugging-port=9222',"--user-data-dir=$profile",'--window-size=1366,768','about:blank') -WindowStyle Hidden -PassThru

try {
  $target = $null
  for ($i=0; $i -lt 30 -and -not $target; $i++) {
    Start-Sleep -Milliseconds 200
    try { $targets = Invoke-RestMethod 'http://127.0.0.1:9222/json/list'; $target = @($targets)[0] } catch { }
  }
  if (-not $target) { throw 'Edge DevTools endpoint unavailable' }
  $socket = [System.Net.WebSockets.ClientWebSocket]::new()
  $socket.ConnectAsync([Uri]([string]$target.webSocketDebuggerUrl),[Threading.CancellationToken]::None).GetAwaiter().GetResult() | Out-Null
  $script:requestId = 0
  function Invoke-Cdp([string]$method,[hashtable]$params=@{}) {
    $script:requestId++
    $id = $script:requestId
    $payload = @{id=$id;method=$method;params=$params} | ConvertTo-Json -Compress -Depth 20
    $bytes = [Text.Encoding]::UTF8.GetBytes($payload)
    $socket.SendAsync([ArraySegment[byte]]::new($bytes),[Net.WebSockets.WebSocketMessageType]::Text,$true,[Threading.CancellationToken]::None).GetAwaiter().GetResult()
    do {
      $stream = [IO.MemoryStream]::new()
      do {
        $buffer = New-Object byte[] 65536
        $segment = [ArraySegment[byte]]::new($buffer)
        $received = $socket.ReceiveAsync($segment,[Threading.CancellationToken]::None).GetAwaiter().GetResult()
        $stream.Write($buffer,0,$received.Count)
      } while (-not $received.EndOfMessage)
      $message = [Text.Encoding]::UTF8.GetString($stream.ToArray()) | ConvertFrom-Json
      $stream.Dispose()
    } while ($message.id -ne $id)
    if ($message.error) { throw ($message.error | ConvertTo-Json -Compress) }
    return $message.result
  }
  function Open-Page([string]$path,[string]$name,[int]$waitMs=2000) {
    Invoke-Cdp 'Page.navigate' @{url="http://127.0.0.1:5173$path"} | Out-Null
    Start-Sleep -Milliseconds $waitMs
    $shot = Invoke-Cdp 'Page.captureScreenshot' @{format='png';fromSurface=$true;captureBeyondViewport=$false}
    [IO.File]::WriteAllBytes((Join-Path $screens "$name.png"),[Convert]::FromBase64String($shot.data))
    Write-Host "Captured $name.png"
  }
  Invoke-Cdp 'Page.enable' | Out-Null
  Invoke-Cdp 'Emulation.setDeviceMetricsOverride' @{width=1366;height=768;deviceScaleFactor=1;mobile=$false} | Out-Null

  # Set up state: live selection with authentic A3 run
  $selection = '{"datasetId":"A3_ACL_ABUSE_835df651ac2b71bf","scenarioId":"a3_acl_addmember","runId":"374793e88b5f43728c8642598ca789ce","seed":42,"artifactStatus":"ready"}'
  $initExpr = "localStorage.setItem('rladpath-source-mode','live');localStorage.setItem('rladpath-live-selection-v2',JSON.stringify($selection));localStorage.setItem('rladpath-display-mode','research');"
  Invoke-Cdp 'Page.navigate' @{url='http://127.0.0.1:5173/data'} | Out-Null
  Start-Sleep -Milliseconds 1500
  Invoke-Cdp 'Runtime.evaluate' @{expression=$initExpr} | Out-Null
  Start-Sleep -Milliseconds 500

  # 1. Data Page
  Open-Page '/data' '01-data-page' 2000

  # 2. Analysis Page
  Open-Page '/analysis' '02-analysis-page' 2000

  # 3. Results Page - Path Tab
  Open-Page '/results' '03-results-path' 2500

  # 4. Results Page - Choke Points Tab
  Invoke-Cdp 'Runtime.evaluate' @{expression="(()=>{const tabs=document.querySelector('.result-tabs');const b=tabs?.querySelectorAll('button')[1];b?.click();tabs?.scrollIntoView({block:'start'})})()"} | Out-Null
  Start-Sleep -Milliseconds 1200
  $shot = Invoke-Cdp 'Page.captureScreenshot' @{format='png';fromSurface=$true;captureBeyondViewport=$false}
  [IO.File]::WriteAllBytes((Join-Path $screens '04-results-choke-points.png'),[Convert]::FromBase64String($shot.data))
  Write-Host "Captured 04-results-choke-points.png"

  # 5. Results Page - Benchmark Tab
  Invoke-Cdp 'Runtime.evaluate' @{expression="(()=>{const tabs=document.querySelector('.result-tabs');const b=tabs?.querySelectorAll('button')[2];b?.click();tabs?.scrollIntoView({block:'start'})})()"} | Out-Null
  Start-Sleep -Milliseconds 1200
  $shot = Invoke-Cdp 'Page.captureScreenshot' @{format='png';fromSurface=$true;captureBeyondViewport=$false}
  [IO.File]::WriteAllBytes((Join-Path $screens '05-results-benchmark.png'),[Convert]::FromBase64String($shot.data))
  Write-Host "Captured 05-results-benchmark.png"

  # 6. Evidence Page
  Open-Page '/evidence' '06-evidence-page' 2500

  $socket.Dispose()
  Write-Host "All screenshots captured successfully in 1366x768!"
} finally {
  if ($edgeProcess -and -not $edgeProcess.HasExited) { Stop-Process -Id $edgeProcess.Id -Force }
}
