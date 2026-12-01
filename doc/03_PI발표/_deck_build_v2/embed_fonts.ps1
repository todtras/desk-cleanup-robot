# Re-save a deck from PowerPoint with fonts embedded (Noto Sans KR).
#   .\embed_fonts.ps1                 -> full deck (*_v2.pptx)
#   .\embed_fonts.ps1 -Target summary -> summary deck (*_요약.pptx)
param([string]$Target = "v2")
$pattern = if ($Target -eq "summary") { "*" + [char]0xC694 + [char]0xC57D + ".pptx" } else { "*_v2.pptx" }
$deck = Get-ChildItem (Join-Path $PSScriptRoot "..") -Filter $pattern | Select-Object -First 1
$tmp  = [IO.Path]::Combine([IO.Path]::GetTempPath(), "embed_tmp.pptx")
$app = New-Object -ComObject PowerPoint.Application
$pr = $app.Presentations.Open($deck.FullName, $false, $false, $false)
$pr.SaveAs($tmp, 24, -1)   # 24 = pptx, -1 = embed TrueType fonts
$pr.Close()
if ($app.Presentations.Count -eq 0) { $app.Quit() }
Move-Item -Force $tmp $deck.FullName
"embedded: $($deck.FullName)"
