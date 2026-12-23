$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path $PSScriptRoot -Parent
Set-Location $ProjectRoot

$MsysRoot = if ($env:BUILDSIGHT_MSYS2_ROOT) {
    $env:BUILDSIGHT_MSYS2_ROOT
} else {
    "C:\msys64"
}
$Compiler = Join-Path $MsysRoot "ucrt64\bin\g++.exe"
$Archiver = Join-Path $MsysRoot "ucrt64\bin\ar.exe"
$RuntimeDir = Join-Path $MsysRoot "ucrt64\bin"
$BuildDir = "cpp\build"

if (-not (Test-Path $Compiler)) {
    throw "G++ compiler not found: $Compiler"
}

if (-not (Test-Path $Archiver)) {
    throw "Static library archiver not found: $Archiver"
}

New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null

$env:Path = "$RuntimeDir;$env:Path"

function Invoke-NativeBuild {
    param(
        [string]$Executable,
        [string[]]$Arguments,
        [string]$Description
    )

    Write-Host "`n$Description" -ForegroundColor Cyan

    $logName = [guid]::NewGuid().ToString("N")
    $stdout = Join-Path $BuildDir "$logName.stdout.log"
    $stderr = Join-Path $BuildDir "$logName.stderr.log"

    $resolvedExecutable = if ([System.IO.Path]::IsPathRooted($Executable)) {
        $Executable
    }
    else {
        Join-Path $ProjectRoot $Executable
    }

    $startParameters = @{
        FilePath = $resolvedExecutable
        WorkingDirectory = $ProjectRoot
        NoNewWindow = $true
        Wait = $true
        PassThru = $true
        RedirectStandardOutput = $stdout
        RedirectStandardError = $stderr
    }

    if ($null -ne $Arguments -and $Arguments.Count -gt 0) {
        $startParameters.ArgumentList = $Arguments
    }

    $process = Start-Process @startParameters

    if (Test-Path $stdout) {
        Get-Content $stdout
    }

    if (Test-Path $stderr) {
        Get-Content $stderr
    }

    Remove-Item $stdout, $stderr -Force -ErrorAction SilentlyContinue

    if ($process.ExitCode -ne 0) {
        throw "$Description failed with exit code $($process.ExitCode)."
    }

    Write-Host "SUCCESS: $Description" -ForegroundColor Green
}

$CommonFlags = @(
    "-std=c++20",
    "-Wall",
    "-Wextra",
    "-Wpedantic",
    "-Werror",
    "-Icpp/include"
)

Write-Host "`n=== 1. BUILD C++ CORE OBJECT ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Compiler `
    -Arguments ($CommonFlags + @(
        "-c",
        "cpp/src/geometry.cpp",
        "-o",
        "cpp/build/geometry.o"
    )) `
    -Description "Compile geometry core"

Write-Host "`n=== 1B. BUILD SPATIAL INDEX OBJECT ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Compiler `
    -Arguments ($CommonFlags + @(
        "-c",
        "cpp/src/spatial_index.cpp",
        "-o",
        "cpp/build/spatial_index.o"
    )) `
    -Description "Compile spatial index"

Write-Host "`n=== 2. BUILD STATIC LIBRARY ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Archiver `
    -Arguments @(
        "rcs",
        "cpp/build/libbuildsight_geometry.a",
        "cpp/build/geometry.o",
        "cpp/build/spatial_index.o"
    ) `
    -Description "Create static geometry library"

Write-Host "`n=== 3. BUILD C++ CORE TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Compiler `
    -Arguments ($CommonFlags + @(
        "cpp/tests/test_geometry.cpp",
        "cpp/build/libbuildsight_geometry.a",
        "-o",
        "cpp/build/test_geometry.exe"
    )) `
    -Description "Compile C++ core tests"

Write-Host "`n=== 3B. BUILD SPATIAL INDEX TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Compiler `
    -Arguments ($CommonFlags + @(
        "cpp/tests/test_spatial_index.cpp",
        "cpp/build/libbuildsight_geometry.a",
        "-o",
        "cpp/build/test_spatial_index.exe"
    )) `
    -Description "Compile spatial index tests"

Write-Host "`n=== 4. BUILD WINDOWS DLL ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Compiler `
    -Arguments ($CommonFlags + @(
        "-DBUILDSIGHT_GEOMETRY_EXPORTS",
        "-shared",
        "cpp/src/geometry.cpp",
        "cpp/src/geometry_c.cpp",
        "cpp/src/spatial_index.cpp",
        "cpp/src/spatial_index_c.cpp",
        "-static-libgcc",
        "-static-libstdc++",
        "-Wl,--out-implib,cpp/build/libbuildsight_geometry.dll.a",
        "-o",
        "cpp/build/buildsight_geometry.dll"
    )) `
    -Description "Build native geometry DLL"

Write-Host "`n=== 5. BUILD C API DLL TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Compiler `
    -Arguments ($CommonFlags + @(
        "cpp/tests/test_geometry_c.cpp",
        "-Lcpp/build",
        "-lbuildsight_geometry",
        "-o",
        "cpp/build/test_geometry_c_dll.exe"
    )) `
    -Description "Compile C API DLL tests"

Write-Host "`n=== 5B. BUILD SPATIAL C API TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable $Compiler `
    -Arguments ($CommonFlags + @(
        "cpp/tests/test_spatial_index_c.cpp",
        "-Lcpp/build",
        "-lbuildsight_geometry",
        "-o",
        "cpp/build/test_spatial_index_c_dll.exe"
    )) `
    -Description "Compile spatial C API DLL tests"

Write-Host "`n=== 6. RUN C++ CORE TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable "cpp/build/test_geometry.exe" `
    -Arguments @() `
    -Description "Run C++ core tests"

Write-Host "`n=== 6B. RUN SPATIAL INDEX TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable "cpp/build/test_spatial_index.exe" `
    -Arguments @() `
    -Description "Run spatial index tests"

Write-Host "`n=== 6C. RUN SPATIAL C API TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable "cpp/build/test_spatial_index_c_dll.exe" `
    -Arguments @() `
    -Description "Run spatial C API tests"

Write-Host "`n=== 7. RUN C API DLL TESTS ===" -ForegroundColor Cyan

Invoke-NativeBuild `
    -Executable "cpp/build/test_geometry_c_dll.exe" `
    -Arguments @() `
    -Description "Run C API DLL tests"

Write-Host "`n=== 8. VERIFY BUILD OUTPUTS ===" -ForegroundColor Cyan

$ExpectedFiles = @(
    "cpp/build/geometry.o",
    "cpp/build/spatial_index.o",
    "cpp/build/libbuildsight_geometry.a",
    "cpp/build/buildsight_geometry.dll",
    "cpp/build/libbuildsight_geometry.dll.a",
    "cpp/build/test_geometry.exe",
    "cpp/build/test_spatial_index.exe",
    "cpp/build/test_spatial_index_c_dll.exe",
    "cpp/build/test_geometry_c_dll.exe"
)

foreach ($file in $ExpectedFiles) {
    if (-not (Test-Path $file)) {
        throw "Expected build artifact missing: $file"
    }

    $item = Get-Item $file
    Write-Host "$($item.Name) - $($item.Length) bytes" -ForegroundColor Green
}

Write-Host "`nBUILD AND NATIVE TEST EXECUTION COMPLETED." -ForegroundColor Green
