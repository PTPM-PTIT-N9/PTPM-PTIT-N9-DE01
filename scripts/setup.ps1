$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$envPath = Join-Path $projectRoot ".env"
$examplePath = Join-Path $projectRoot ".env.example"

if (-not (Test-Path -LiteralPath $envPath)) {
    if (-not (Test-Path -LiteralPath $examplePath)) {
        throw "Could not find .env.example at $examplePath"
    }
    Copy-Item -LiteralPath $examplePath -Destination $envPath
}

$content = [System.IO.File]::ReadAllText($envPath)
$keyMatch = [System.Text.RegularExpressions.Regex]::Match($content, "(?m)^JWT_SECRET_KEY=(.*)$")
if ($keyMatch.Success -and -not [string]::IsNullOrWhiteSpace($keyMatch.Groups[1].Value)) {
    Write-Host ".env already has a JWT_SECRET_KEY; leaving it unchanged."
    Write-Host "Open .env to view the key for this machine."
    exit 0
}

$bytes = New-Object byte[] 48
$random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $random.GetBytes($bytes)
}
finally {
    $random.Dispose()
}

$jwtSecret = [Convert]::ToBase64String($bytes).TrimEnd([char[]]@("=")).Replace("+", "-").Replace("/", "_")
$updated = if ($keyMatch.Success) {
    [System.Text.RegularExpressions.Regex]::Replace($content, "(?m)^JWT_SECRET_KEY=.*$", "JWT_SECRET_KEY=$jwtSecret")
}
else {
    $content.TrimEnd() + "`r`nJWT_SECRET_KEY=$jwtSecret`r`n"
}

$utf8WithoutBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllText($envPath, $updated, $utf8WithoutBom)

Write-Host "Created .env with a unique JWT secret for this machine."
Write-Host "Open .env to view the key. Set DB_PASSWORD to this machine's MySQL password."
