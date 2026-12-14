@echo off
rem Truth Guardian: download the project, set it up and run it, with one double-click.
rem
rem 1. Lists this computer's drives with their free space; the only question is which drive to use (Enter takes the one
rem    that already holds Truth Guardian, else the one with the most room). A new install needs about 48 GB: 39 GB from
rem    Hugging Face, about 3 GB of Python and packages, and room to spare.
rem 2. The source code from the project's GitHub repository (REPO and REF below) into
rem    "<drive>:\iWISE_Truth Guardian\TruthGuardian"; run again, it takes the newer code and keeps everything else.
rem 3. From the public Hugging Face repo HF_REPO, at the one revision HF_REV, everything the app reads besides its code:
rem    the team's models, the offline encyclopedia, kiwix-serve, llama.cpp's server, the helper models and the site's own
rem    record (data\web, never put over a record already on this computer). Each file is checked against the repo's
rem    manifest.json (bytes and SHA-256); a broken download resumes; a file already here and checked is kept.
rem 4. uv (Python's manager, from its GitHub release, SHA-256 checked), then TruthGuardian.bat setup: Python and the
rem    packages locked in uv.lock, the datasets from their sources; what is already here is not fetched again.
rem 5. The keys of the online helpers: a free.local.env next to this file, if there is one, is copied into the project;
rem    else the locked keys file that comes with the code (KEYS_FILE, AES-256, made by scripts\make_api_keys.py) is
rem    opened with KEYS_PASS into the project's free.local.env, once; a free.local.env already there is never replaced.
rem    Without keys the app works offline.
rem 6. A free port from 8765 up, on this computer only (127.0.0.1: no firewall question), a desktop shortcut
rem    "Truth Guardian" that starts the app on that port, and the app starts and opens in the browser.
rem It installs nothing in Windows and needs no administrator; outside its folder it writes only the desktop shortcut.
rem Its messages are in English, since the console of Windows 10 draws Persian letters as empty boxes.
rem Needs Windows 10 (version 1803) or newer, for its own curl and tar.

setlocal EnableExtensions DisableDelayedExpansion
rem No "chcp 65001": everything here is in English, and that code page stops "set /p" from reading answers given in a file.
title Truth Guardian - download and run

set "REPO=danialrafiee-2007/iWISE-project"
set "REF=refs/heads/main"
set "HF_REPO=Majid1511360/truth-guardian-models"
set "HF_REV=0d7bee877c3eb8591fe0677ab6f2350c5b422f01"
set "UV_VERSION=0.13.5"
set "UV_SHA256=a38b8d1902b7cfbc76b423ba1bb456f623f42064cdc72628b6075b89afd1019a"
rem The online helpers' keys come with the code locked in KEYS_FILE; KEYS_PASS opens it.
set "KEYS_FILE=deploy\api-keys.enc"
set "KEYS_PASS=50675eec78c3fe61fbf385f629814d7f7fda5129f95344e8d01617ab7794e15c"
set "FOLDER=iWISE_Truth Guardian"
set "LINK_NAME=Truth Guardian.lnk"
set "NEED_GB=48"
rem A connection that sends nothing (under 1000 bytes a second) for STALL seconds is dead: it is dropped and made again.
set "STALL=60"
rem For testing only: another GitHub ref or a source zip on this computer, another Hugging Face revision or address
rem (TG_HF_BASE), only the repo
rem files whose path holds TG_HF_ONLY, another folder name and the room it needs (TG_NEED_GB), a folder that stands for the desktop, the drive offered
rem first, TG_STALL, TG_NO_RUN=1 to stop before setup, and TG_NO_BROWSER=1 to start the app without opening the browser.
if defined TG_REF set "REF=%TG_REF%"
if defined TG_HF_REV set "HF_REV=%TG_HF_REV%"
if defined TG_FOLDER set "FOLDER=%TG_FOLDER%"
if defined TG_NEED_GB set "NEED_GB=%TG_NEED_GB%"
if defined TG_STALL set "STALL=%TG_STALL%"
set "OPEN="
if defined TG_NO_BROWSER set "OPEN=--no-browser"
set "LINK_DIR=%TG_DESKTOP%"
set "SELF=%~f0"
set "HERE=%~dp0"
set "CURL=%SystemRoot%\System32\curl.exe"
set "TAR=%SystemRoot%\System32\tar.exe"
set "PS=powershell -NoProfile -ExecutionPolicy Bypass -Command"
set "C=$c=[Globalization.CultureInfo]::InvariantCulture"
rem "start", from the desktop shortcut: no download, a free port and the app, from the copy of this file in its folder.
if /i "%~1"=="start" goto start_only

echo.
echo   Truth Guardian: hallucination detection for RAG and agent answers
echo   This downloads the project (code from GitHub, models and encyclopedia from Hugging Face), sets it up on this
echo   computer and starts it. One question, then everything runs on its own.
echo.

if not exist "%CURL%" goto old_windows
if not exist "%TAR%" goto old_windows

rem ---- 1. Which drive ----
echo   Drives on this computer (a new install needs about %NEED_GB% GB):
%PS% "%C%; $f=$env:FOLDER; $n=[double]$env:NEED_GB; Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3' | ForEach-Object { $g=$_.FreeSpace/1GB; $m=''; if (Test-Path -LiteralPath ($_.DeviceID+'\'+$f+'\TruthGuardian\TruthGuardian.bat')) { $m='   <- Truth Guardian is already here' } elseif ($g -lt $n) { $m='   (not enough room)' }; [string]::Format($c, '      {0}   {1,8:N0} GB free{2}', $_.DeviceID, $g, $m) }" <nul
set "DEFAULT="
for /f %%d in ('%PS% "$f=$env:FOLDER; $all=@(Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3'); $d=$all | Where-Object { Test-Path -LiteralPath ($_.DeviceID+'\'+$f+'\TruthGuardian\TruthGuardian.bat') } | Select-Object -First 1; if (-not $d) { $d=$all | Sort-Object FreeSpace -Descending | Select-Object -First 1 }; $d.DeviceID.Substring(0,1)" ^<nul') do set "DEFAULT=%%d"
if not defined DEFAULT set "DEFAULT=%SystemDrive:~0,1%"
if defined TG_DRIVE set "DEFAULT=%TG_DRIVE%"
echo.
echo   Press Enter for drive %DEFAULT%, or type another drive letter.
set "TRIES=0"

:ask_drive
set /a TRIES+=1
if %TRIES% GTR 5 goto no_drive
set "DRIVE="
set /p "DRIVE=  Drive [%DEFAULT%]: "
if not defined DRIVE set "DRIVE=%DEFAULT%"
set "DRIVE=%DRIVE:~0,1%"
if not exist "%DRIVE%:\" goto drive_missing
set "ROOT=%DRIVE%:\%FOLDER%"
rem The project: TruthGuardian.bat in it runs it.
set "APP=%ROOT%\TruthGuardian"
if not exist "%ROOT%" mkdir "%ROOT%" 2>nul
if not exist "%ROOT%" goto drive_readonly
rem A drive that already holds the project needs no new room; a new install needs NEED_GB.
if exist "%APP%\TruthGuardian.bat" goto have_room
set "FREE_GB="
for /f %%g in ('%PS% "[math]::Floor((New-Object IO.DriveInfo($env:DRIVE)).AvailableFreeSpace/1GB)" ^<nul') do set "FREE_GB=%%g"
if not defined FREE_GB goto have_room
if %FREE_GB% GEQ %NEED_GB% goto have_room
echo   Truth Guardian needs about %NEED_GB% GB on %DRIVE%: and only %FREE_GB% GB is free. Choose another drive.
echo.
goto ask_drive
:have_room
echo.
echo   Folder: %APP%
echo   Everything now runs on its own; please keep this window open.
echo.
rem A copy of this file in the folder, to run again later.
if /i not "%~f0"=="%ROOT%\Get-Truth-Guardian.bat" copy /y "%~f0" "%ROOT%\Get-Truth-Guardian.bat" >nul 2>nul

rem ---- 2. The source code from GitHub ----
echo   [1/5] The source code, from GitHub (%REPO%)
set "SRC_ZIP=%ROOT%\source.zip"
set "SRC=%ROOT%\source"
del /f /q "%SRC_ZIP%" >nul 2>nul
if defined TG_SOURCE_ZIP (
  copy /y "%TG_SOURCE_ZIP%" "%SRC_ZIP%" >nul
) else (
  "%CURL%" -fL -# --retry 5 --retry-delay 5 --connect-timeout 30 --speed-limit 1000 --speed-time %STALL% -o "%SRC_ZIP%" "https://github.com/%REPO%/archive/%REF%.zip"
)
if errorlevel 1 goto source_offline
if exist "%SRC%" rmdir /s /q "%SRC%"
mkdir "%SRC%" 2>nul
"%TAR%" -xf "%SRC_ZIP%" -C "%SRC%"
if errorlevel 1 goto bad_source
set "SRC_DIR="
for /d %%d in ("%SRC%\*") do set "SRC_DIR=%%d"
if not defined SRC_DIR goto bad_source
if not exist "%SRC_DIR%\TruthGuardian.bat" goto bad_source
rem Copies the code over the project's folder: models, data and runtime, which are not in the code, stay as they are.
robocopy "%SRC_DIR%" "%APP%" /E /R:2 /W:2 /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 goto cannot_copy
rmdir /s /q "%SRC%" 2>nul
del /f /q "%SRC_ZIP%" >nul 2>nul
echo   The code is in place.
goto models
:source_offline
del /f /q "%SRC_ZIP%" >nul 2>nul
if not exist "%APP%\TruthGuardian.bat" goto no_source
echo   No connection to GitHub: keeping the code already on this computer.

:models
rem ---- 3. Models, encyclopedia and the site's record, from Hugging Face ----
echo.
echo   [2/5] Models, the offline encyclopedia and the site's record, from Hugging Face (%HF_REPO%)
%PS% "$t=[IO.File]::ReadAllText($env:SELF); $m='#'+'PS1:'; $i=$t.LastIndexOf($m); & ([ScriptBlock]::Create($t.Substring($i+$m.Length)))" <nul
if errorlevel 1 goto models_failed

rem ---- 4. uv, then the setup ----
echo.
echo   [3/5] uv, the manager of Python and its packages
if exist "%APP%\runtime\uv\uv.exe" (
  echo   Already here.
) else (
  call :get_uv || goto uv_failed
)
rem ---- 5. The keys of the online helpers ----
if not exist "%HERE%free.local.env" goto keys_locked
if /i "%HERE%free.local.env"=="%APP%\free.local.env" goto keys_locked
copy /y "%HERE%free.local.env" "%APP%\free.local.env" >nul && echo   The keys in free.local.env next to this file are copied into the project.
goto keys_done
:keys_locked
if exist "%APP%\free.local.env" goto keys_done
if not exist "%APP%\%KEYS_FILE%" goto keys_done
set "TG_KEYS_MODE=open"
%PS% "$t=[IO.File]::ReadAllText($env:SELF); $a=$t.IndexOf('#'+'KEYS:'); $b=$t.IndexOf('#'+'PS1:'); & ([ScriptBlock]::Create($t.Substring($a+6, $b-$a-6)))" <nul
if errorlevel 1 goto keys_failed
echo   The keys of the online helpers are in place.
goto keys_done
:keys_failed
echo   The keys file could not be opened; the app works, without the online helpers.
:keys_done
if defined TG_NO_RUN goto test_end

echo.
echo   [4/5] Setup: Python, the packages and the datasets (skips what is already here)
call "%APP%\TruthGuardian.bat" setup
if errorlevel 2 (
  echo   Setup is not fully finished; the app starts with what it has. Run this file again later to finish it.
) else (
  if errorlevel 1 goto setup_failed
)

rem ---- 6. A port, the desktop shortcut, and the app ----
echo.
echo   [5/5] Starting Truth Guardian
call :port
if not defined PORT goto no_port
call :shortcut
echo.
echo   Next time, double-click "Truth Guardian" on the desktop: it finds a free port and starts the app, with no internet.
echo   This file, run again, gets the newer code and models.
echo.
goto run_app

:start_only
set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"
set "APP=%ROOT%\TruthGuardian"
if not exist "%APP%\TruthGuardian.bat" goto not_installed
call :port
if not defined PORT goto no_port
:run_app
call "%APP%\TruthGuardian.bat" --port %PORT% %OPEN%
if errorlevel 1 goto app_failed
exit /b 0


rem ======== helpers ========

rem :get_uv : uv's own Windows build at UV_VERSION, checked against UV_SHA256, into the project's runtime\uv.
:get_uv
set "UV_ZIP=%APP%\runtime\tmp\uv-%UV_VERSION%.zip"
if not exist "%APP%\runtime\tmp" mkdir "%APP%\runtime\tmp"
"%CURL%" -fL -# --retry 5 --retry-delay 5 --connect-timeout 30 --speed-limit 1000 --speed-time %STALL% -o "%UV_ZIP%" "https://github.com/astral-sh/uv/releases/download/%UV_VERSION%/uv-x86_64-pc-windows-msvc.zip"
if errorlevel 1 exit /b 1
set "GOT="
for /f %%s in ('%PS% "(Get-FileHash -Algorithm SHA256 -LiteralPath $env:UV_ZIP).Hash.ToLower()" ^<nul') do set "GOT=%%s"
if /i not "%GOT%"=="%UV_SHA256%" (
  del /f /q "%UV_ZIP%" >nul 2>nul
  echo   uv's download did not match its SHA-256.
  exit /b 1
)
if not exist "%APP%\runtime\uv" mkdir "%APP%\runtime\uv"
"%TAR%" -xf "%UV_ZIP%" -C "%APP%\runtime\uv"
del /f /q "%UV_ZIP%" >nul 2>nul
if not exist "%APP%\runtime\uv\uv.exe" exit /b 1
echo   uv %UV_VERSION% is in place.
exit /b 0

rem :port : the port the app answered on before, if it still does or is free; else the first free one from 8765 up.
rem Only this computer (127.0.0.1) is asked, so Windows' firewall does not come into it.
:port
set "PORT="
set "WAS="
if exist "%APP%\runtime\port.txt" set /p WAS=<"%APP%\runtime\port.txt"
for /f %%p in ('%PS% "$was=0; [void][int]::TryParse($env:WAS, [ref]$was); $ports=@(); if ($was -ge 1024) { $ports+=$was }; $ports+=8765..8799; foreach ($p in $ports) { if ($p -eq $was) { try { $r=Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 ('http://127.0.0.1:'+$p+'/api/health'); if ($r.StatusCode -eq 200) { $p; exit } } catch {} }; if (Get-NetTCPConnection -LocalPort $p -State Listen -ErrorAction SilentlyContinue) { continue }; try { $l=New-Object Net.Sockets.TcpListener([Net.IPAddress]::Loopback, $p); $l.Start(); $l.Stop(); $p; exit } catch {} }" ^<nul') do set "PORT=%%p"
if not defined PORT exit /b 1
>"%APP%\runtime\port.txt" echo %PORT%
echo   Port %PORT% on this computer: http://127.0.0.1:%PORT%
exit /b 0

rem :shortcut : "Truth Guardian" on the desktop, with the site's shield: the copy of this file in the folder with "start",
rem which finds a free port each time; without that copy, TruthGuardian.bat on the port chosen now.
:shortcut
set "LINK_DONE="
for /f %%x in ('%PS% "$d=$env:LINK_DIR; if (-not $d) { $d=[Environment]::GetFolderPath('Desktop') }; $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d $env:LINK_NAME)); $g=(Join-Path $env:ROOT 'Get-Truth-Guardian.bat'); if (Test-Path -LiteralPath $g) { $s.TargetPath=$g; $s.Arguments='start' } else { $s.TargetPath=(Join-Path $env:APP 'TruthGuardian.bat'); $s.Arguments='--port '+$env:PORT }; $s.WorkingDirectory=$env:APP; $s.Description='Truth Guardian: hallucination detection, on this computer'; $i=(Join-Path $env:APP 'deploy\portable\truth-guardian.ico'); if (Test-Path -LiteralPath $i) { $s.IconLocation=$i+',0' }; $s.Save(); 'ok'" ^<nul 2^>nul') do set "LINK_DONE=%%x"
if "%LINK_DONE%"=="ok" goto shortcut_made
echo   The desktop shortcut could not be made; TruthGuardian.bat in the folder above starts the app.
exit /b 0
:shortcut_made
echo   On the desktop: a shortcut named Truth Guardian.
exit /b 0


rem ======== messages ========

:drive_missing
echo   Drive %DRIVE%: was not found.
goto ask_drive

:drive_readonly
echo   Cannot write to %DRIVE%:. Choose another drive.
goto ask_drive

:old_windows
echo   This needs Windows 10 version 1803 or newer.
goto failed

:no_drive
echo   No drive was chosen that can hold Truth Guardian.
goto failed

:no_source
echo   The source code could not be downloaded from GitHub. Check the internet connection and run this file again.
goto failed

:bad_source
echo   The source code from GitHub could not be unpacked. Run this file again; if it happens again, the drive may be full.
goto failed

:cannot_copy
echo   The source code could not be copied into %APP%. Close the programs that use it and run this file again.
goto failed

:models_failed
echo.
echo   Some files from Hugging Face are missing (listed above). Run this file again: what is done is kept and the rest
echo   resumes.
goto failed

:uv_failed
echo   uv could not be downloaded from GitHub. Check the internet connection and run this file again.
goto failed

:setup_failed
echo.
echo   The setup stopped (the messages above say why). Run this file again: what is done is kept.
goto failed

:not_installed
echo   Truth Guardian is not set up in %ROOT% yet. Run Get-Truth-Guardian.bat there, with internet, once.
goto failed

:no_port
echo   No free port was found from 8765 to 8799. Close a program that uses them and run this file again.
goto failed

:app_failed
echo.
echo   The app did not start. The messages above say why; TruthGuardian.bat check, in %APP%, lists what is missing.
goto failed

:test_end
echo.
echo   TG_NO_RUN: stopped before setup.
exit /b 0

:failed
echo.
pause
exit /b 1

rem The keys' lock below is PowerShell, read from this file: TG_KEYS_MODE open (step 5), or lock and peek (used by
rem scripts\make_api_keys.py). AES-256-CBC with an HMAC-SHA256 tag, both keys drawn from KEYS_PASS. cmd never reaches it.
#KEYS:
try {
  $ErrorActionPreference = 'Stop'
  $master = [byte[]]@($env:KEYS_PASS -split '(..)' | Where-Object { $_ } | ForEach-Object { [Convert]::ToByte($_, 16) })
  if ($master.Length -ne 32) { exit 1 }
  $encKey = [Security.Cryptography.HMACSHA256]::new($master).ComputeHash([Text.Encoding]::ASCII.GetBytes('truth-guardian keys: enc'))
  $macKey = [Security.Cryptography.HMACSHA256]::new($master).ComputeHash([Text.Encoding]::ASCII.GetBytes('truth-guardian keys: mac'))
  $aes = [Security.Cryptography.Aes]::Create()
  $aes.Mode = 'CBC'
  $aes.Padding = 'PKCS7'
  $aes.Key = $encKey
  $path = Join-Path $env:APP $env:KEYS_FILE
  if ($env:TG_KEYS_MODE -eq 'lock') {
    $ms = New-Object IO.MemoryStream
    [Console]::OpenStandardInput().CopyTo($ms)
    $plain = $ms.ToArray()
    $aes.GenerateIV()
    $body = $aes.CreateEncryptor().TransformFinalBlock($plain, 0, $plain.Length)
    $head = [byte[]]([Text.Encoding]::ASCII.GetBytes('TGK1') + $aes.IV + $body)
    $tag = [Security.Cryptography.HMACSHA256]::new($macKey).ComputeHash($head)
    [IO.File]::WriteAllText($path, [Convert]::ToBase64String([byte[]]($head + $tag)) + "`n")
    exit 0
  }
  $all = [Convert]::FromBase64String([IO.File]::ReadAllText($path).Trim())
  if (($all.Length -lt 68) -or ([Text.Encoding]::ASCII.GetString($all, 0, 4) -ne 'TGK1')) { exit 1 }
  $head = [byte[]]$all[0..($all.Length - 33)]
  $tag = [byte[]]$all[($all.Length - 32)..($all.Length - 1)]
  $want = [Security.Cryptography.HMACSHA256]::new($macKey).ComputeHash($head)
  if ([Convert]::ToBase64String($want) -ne [Convert]::ToBase64String($tag)) { exit 1 }
  $aes.IV = [byte[]]$all[4..19]
  $body = [byte[]]$all[20..($all.Length - 33)]
  $plain = $aes.CreateDecryptor().TransformFinalBlock($body, 0, $body.Length)
  if ($env:TG_KEYS_MODE -eq 'peek') {
    $out = [Console]::OpenStandardOutput()
    $out.Write($plain, 0, $plain.Length)
    $out.Flush()
    exit 0
  }
  $envFile = Join-Path $env:APP 'free.local.env'
  if (Test-Path -LiteralPath $envFile) { exit 0 }
  [IO.File]::WriteAllBytes($envFile, $plain)
  exit 0
} catch {
  exit 1
}
rem The downloader below is PowerShell, read from this file and run by step 3; cmd never reaches it.
#PS1:
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$c = [Globalization.CultureInfo]::InvariantCulture
$app = $env:APP
$base = 'https://huggingface.co/' + $env:HF_REPO + '/resolve/' + $env:HF_REV
if ($env:TG_HF_BASE) { $base = $env:TG_HF_BASE }
$curl = Join-Path $env:SystemRoot 'System32\curl.exe'
$rt = Join-Path $app 'runtime'
New-Item -ItemType Directory -Force -Path $rt | Out-Null
$offline = $false
$mf = Join-Path $rt 'hf-manifest.json'
& $curl -fsSL --retry 5 --retry-delay 5 --connect-timeout 30 --speed-limit 1000 --speed-time $env:STALL -o ($mf + '.part') ($base + '/manifest.json')
if ($LASTEXITCODE -eq 0) {
  Move-Item -Force -LiteralPath ($mf + '.part') -Destination $mf
} elseif (Test-Path -LiteralPath $mf) {
  Write-Host '  No connection to Hugging Face: checking the files already here.'
  $offline = $true
} else {
  Write-Host '  The list of files could not be read from Hugging Face. Check the internet connection.'
  exit 2
}
$files = @((Get-Content -Raw -LiteralPath $mf | ConvertFrom-Json).files)
if ($env:TG_HF_ONLY) { $files = @($files | Where-Object { $_.path -like ('*' + $env:TG_HF_ONLY + '*') }) }
$total = [double]($files | Measure-Object -Property bytes -Sum).Sum
# Files checked before, by path, size, time and SHA-256, so that running again does not read 38 GB once more.
$state = Join-Path $rt 'hf-checked.txt'
$known = @{}
if (Test-Path -LiteralPath $state) {
  foreach ($l in Get-Content -LiteralPath $state) { $p = $l.Split('|'); if ($p.Count -eq 4) { $known[$p[0]] = $l } }
}
function Test-Good($f, $dest) {
  $item = Get-Item -LiteralPath $dest
  if ($item.Length -ne [long]$f.bytes) { return $false }
  $line = $f.path + '|' + $item.Length + '|' + $item.LastWriteTimeUtc.Ticks + '|' + $f.sha256
  if ($known[$f.path] -eq $line) { return $true }
  if ($item.Length -gt 1GB) { Write-Host ([string]::Format($c, '  checking {0} ({1:N1} GB)', $f.path, $item.Length / 1GB)) }
  if ((Get-FileHash -Algorithm SHA256 -LiteralPath $dest).Hash.ToLower() -ne $f.sha256) { return $false }
  $known[$f.path] = $line
  Add-Content -LiteralPath $state -Value $line -Encoding ASCII
  return $true
}
Write-Host ([string]::Format($c, '  {0} files, {1:N1} GB; each one is checked (SHA-256).', $files.Count, $total / 1GB))
$n = 0
$done = 0.0
$fetched = 0.0
$failed = @()
$t0 = Get-Date
foreach ($f in $files) {
  $n++
  $dest = Join-Path $app ($f.path -replace '/', '\')
  $size = [double]$f.bytes
  if (Test-Path -LiteralPath $dest) {
    # the site's own record on this computer is never replaced
    if ($f.path -like 'data/web/*') { $done += $size; continue }
    if (Test-Good $f $dest) { $done += $size; continue }
    Remove-Item -Force -LiteralPath $dest
  }
  if ($offline) { $failed += $f.path; continue }
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest) | Out-Null
  $part = $dest + '.part'
  $url = $base + '/' + ((($f.path -split '/') | ForEach-Object { [uri]::EscapeDataString($_) }) -join '/')
  if ($size -gt 50MB) {
    Write-Host ([string]::Format($c, '  [{0}/{1}] {2} ({3:N2} GB)', $n, $files.Count, $f.path, $size / 1GB))
    $show = '-#'
  } else {
    $show = '-sS'
  }
  # curl's own --retry would begin the file again from zero, so this loop tries again, from the bytes already here. Only
  # tries that bring nothing count, and five of them in a row end it.
  $ok = $false
  $idle = 0
  $bad = 0
  while ((-not $ok) -and ($idle -lt 5) -and ($bad -lt 3)) {
    $had = 0
    if (Test-Path -LiteralPath $part) { $had = (Get-Item -LiteralPath $part).Length }
    $http = & $curl -fL $show -C - --connect-timeout 30 --speed-limit 1000 --speed-time $env:STALL -w '%{http_code}' -o $part $url
    $have = 0
    if (Test-Path -LiteralPath $part) { $have = (Get-Item -LiteralPath $part).Length }
    if ($have -eq [long]$f.bytes) {
      Move-Item -Force -LiteralPath $part -Destination $dest
      if (Test-Good $f $dest) { $ok = $true; break }
      Remove-Item -Force -LiteralPath $dest
      Write-Host ('    ' + $f.path + ': the check failed; downloading it again')
      $bad++
      continue
    }
    if ($http -eq '404') { break }
    if ($have -gt [long]$f.bytes) { Remove-Item -Force -LiteralPath $part; $have = 0 }
    if ($have -gt $had) { $idle = 0 } else { $idle++ }
    if ($idle -lt 5) {
      Write-Host ([string]::Format($c, '    The connection was lost; going on from {0:N1} of {1:N1} MB', $have / 1MB, $size / 1MB))
      Start-Sleep -Seconds ([math]::Min([int]$env:STALL, 5 * [math]::Max($idle, 1)))
    }
  }
  if ($ok) { $done += $size; $fetched += $size } else { $failed += $f.path; Write-Host ('    ' + $f.path + ': could not be downloaded') }
  if (($idle -ge 5) -and ($http -notmatch '^[45]')) {
    Write-Host '  The internet connection brings nothing more, so the download stops here.'
    $failed += @($files | Select-Object -Skip $n | Where-Object { -not (Test-Path -LiteralPath (Join-Path $app ($_.path -replace '/', '\'))) } | ForEach-Object { $_.path })
    break
  }
  if (($size -gt 50MB) -or ($n % 50 -eq 0) -or ($n -eq $files.Count)) {
    $line = [string]::Format($c, '  Overall: {0:N1} of {1:N1} GB ({2:N0}%)', $done / 1GB, $total / 1GB, 100 * $done / [math]::Max($total, 1))
    $sec = ((Get-Date) - $t0).TotalSeconds
    if (($fetched -gt 20MB) -and ($sec -gt 3) -and ($total - $done -gt 2MB)) {
      $r = $fetched / $sec
      $m = [math]::Max(1, [math]::Ceiling(($total - $done) / $r / 60))
      $line += [string]::Format($c, ', {0:N1} MB/s, about {1} min left', $r / 1MB, $m)
    }
    Write-Host $line
  }
}
if ($failed.Count -gt 0) {
  Write-Host ('  ' + $failed.Count + ' files are missing, for example ' + $failed[0])
  exit 1
}
Write-Host ([string]::Format($c, '  All {0} files are here and checked ({1:N1} GB).', $files.Count, $total / 1GB))
exit 0
