# Test de haute disponibilité des deux orchestrateurs (étape 5). Usage : powershell -File backend\scripts\ha_check.ps1
# Lance des collectes réelles (OpenAlex, sans LLM) à travers Traefik. Le jeton est lu dans .env, jamais affiché.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$root = Split-Path (Split-Path $PSScriptRoot)
Set-Location $root
$tok = (Select-String -Path .env -Pattern "^SCIFORECAST_API_TOKEN=(.+)$").Matches[0].Groups[1].Value.Trim()
$h = @{Authorization = "Bearer $tok"}
$Base = "http://127.0.0.1:8078/api"
$body = '{"filters":{"query":"\"federated learning\" AND privacy","year_start":2017,"year_end":2025,"max_results":200}}'
function Post($path, $b) { Invoke-WebRequest -Method Post "$Base$path" -Headers $h -ContentType "application/json" -Body $b -UseBasicParsing }
function Code($script) { try { (& $script).StatusCode } catch { [int]$_.Exception.Response.StatusCode } }
function Job($id) { Invoke-RestMethod "$Base/jobs/$id" -Headers $h }
function Instance($since) {   # instance qui exécute : celle qui a accepté (202) le traitement lancé après $since
    foreach ($s in "api", "api2") { if (cmd /c "docker compose logs $s --since $since 2>&1" | Select-String "POST /(research-sessions|sessions/[^ ]+/pipeline) HTTP.*202") { return $s } }
}
$ok = 0; $ko = 0
function Check($cond, $msg) { if ($cond) { "OK    $msg"; $script:ok++ } else { "ECHEC $msg"; $script:ko++ } }

# 1. un traitement, vu et refusé en double depuis les deux instances
$j = (Post "/research-sessions" $body).Content | ConvertFrom-Json
Start-Sleep 1
$seen = 1..6 | ForEach-Object { (Job $j.id).status }
Check (($seen | Where-Object { $_ -in "queued", "running" }).Count -eq 6) "suivi depuis les deux instances (6 lectures, tourniquet) : $($seen -join ',')"
$codes = 1..4 | ForEach-Object { Code { Post "/research-sessions" $body } }
Check (($codes | Where-Object { $_ -eq 409 }).Count -eq 4) "second traitement refusé quelle que soit l'instance : $($codes -join ',')"

# 2. annulation reçue par n'importe quelle instance
1..2 | ForEach-Object { try { Post "/jobs/$($j.id)/cancel" "" | Out-Null } catch {} }
for ($i = 0; $i -lt 60; $i++) { Start-Sleep 2; $r = Job $j.id; if ($r.finished_at) { break } }
Check ($r.status -eq "cancelled") "annulation transmise : $($r.status)"

# 3. arrêt brutal de l'instance qui exécute, pendant un traitement long (étape Tendances de la session créée en 1, ~1 min)
$since = (Get-Date).ToUniversalTime().AddSeconds(-1).ToString("yyyy-MM-ddTHH:mm:ssZ")
$j2 = (Post "/sessions/$($j.session_id)/pipeline" '{"steps":["trends"]}').Content | ConvertFrom-Json
Start-Sleep 5
$r = Job $j2.id
Check ($r.status -eq "running") "traitement long en cours avant l'arrêt : $($r.status)"
$runner = Instance $since
cmd /c "docker compose kill $runner 2>&1" | Out-Null
"      instance arrêtée : $runner"
$codes = 1..6 | ForEach-Object { Start-Sleep 1; Code { Invoke-WebRequest "$Base/research-sessions" -Headers $h -UseBasicParsing } }
Check (($codes | Where-Object { $_ -eq 200 }).Count -ge 4) "l'autre instance répond (après retrait de l'instance arrêtée) : $($codes -join ',')"
$t0 = Get-Date
for ($i = 0; $i -lt 50; $i++) { Start-Sleep 5; try { $r = Job $j2.id; if ($r.status -eq "interrupted") { break } } catch {} }
Check ($r.status -eq "interrupted") "traitement de l'instance arrêtée marqué « interrupted » en $([int]((Get-Date) - $t0).TotalSeconds) s"
$c = Code { Post "/research-sessions" '{"filters":{"query":"\"federated learning\" AND privacy","year_start":2024,"year_end":2025,"max_results":3}}' }
Check ($c -eq 202) "nouveau traitement accepté (verrou libéré par PostgreSQL) : $c"

cmd /c "docker compose start $runner 2>&1" | Out-Null
for ($i = 0; $i -lt 30; $i++) { if ((docker inspect -f "{{.State.Health.Status}}" "sciforecastai-$runner-1") -eq "healthy") { break }; Start-Sleep 3 }
"      $runner redémarrée"
"$ok OK, $ko échec(s)"
exit $ko
