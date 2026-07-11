$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

$PostgresBin = "C:\Program Files\PostgreSQL\18\bin"
$Createdb = Join-Path $PostgresBin "createdb.exe"
$Psql = Join-Path $PostgresBin "psql.exe"

if (!(Test-Path $Createdb)) {
    throw "Не найден createdb.exe по пути $Createdb. Проверь версию PostgreSQL."
}

$envPath = Join-Path $ProjectRoot ".env"
if (!(Test-Path $envPath)) {
    throw "Не найден .env. Скопируй .env.example в .env и заполни пароль/токен."
}

Get-Content $envPath | ForEach-Object {
    $line = $_.Trim()
    if ($line -and !$line.StartsWith("#") -and $line.Contains("=")) {
        $parts = $line.Split("=", 2)
        [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
    }
}

if (-not $env:DB_HOST) { $env:DB_HOST = "127.0.0.1" }
if ($env:DB_HOST -eq "localhost") { $env:DB_HOST = "127.0.0.1" }
if (-not $env:DB_PORT) { $env:DB_PORT = "5432" }
if (-not $env:DB_NAME) { $env:DB_NAME = "bars_db" }
if (-not $env:DB_USER) { $env:DB_USER = "postgres" }

$env:PGPASSWORD = $env:DB_PASSWORD

Write-Host "PostgreSQL: $($env:DB_USER)@$($env:DB_HOST):$($env:DB_PORT)/$($env:DB_NAME)"

try {
    & $Createdb -h $env:DB_HOST -p $env:DB_PORT -U $env:DB_USER $env:DB_NAME
    Write-Host "База создана: $env:DB_NAME"
}
catch {
    Write-Host "Если база уже существует, это нормально. Продолжаю..."
}

& $Psql -h $env:DB_HOST -p $env:DB_PORT -U $env:DB_USER -d $env:DB_NAME -f "schema.sql"
python import_products.py
& $Psql -h $env:DB_HOST -p $env:DB_PORT -U $env:DB_USER -d $env:DB_NAME -c "SELECT COUNT(*) FROM products;"
