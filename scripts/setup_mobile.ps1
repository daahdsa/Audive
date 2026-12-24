$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$mobile = Join-Path $root 'mobile'
if (-not (Get-Command flutter -ErrorAction SilentlyContinue)) { throw 'Flutter is not in PATH.' }
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) ('audive_' + [Guid]::NewGuid().ToString('N'))
$utf8 = New-Object System.Text.UTF8Encoding($false)
try {
    if (!(Test-Path (Join-Path $mobile 'android')) -or !(Test-Path (Join-Path $mobile 'ios'))) {
        & flutter create --no-pub --platforms=android,ios --org com.audive --project-name audive $tmp
        if ($LASTEXITCODE -ne 0) { throw 'flutter create failed.' }
        foreach ($platform in @('android','ios','.metadata')) {
            $dest = Join-Path $mobile $platform
            if (!(Test-Path $dest)) { Copy-Item -LiteralPath (Join-Path $tmp $platform) -Destination $dest -Recurse }
        }
    }
    $manifest = Join-Path $mobile 'android/app/src/main/AndroidManifest.xml'
    $xml = [System.IO.File]::ReadAllText($manifest)
    if ($xml -notmatch 'android.permission.INTERNET') { $xml = [regex]::Replace($xml, '(<manifest\b[^>]*>)', '$1' + "`r`n    <uses-permission android:name=`"android.permission.INTERNET`" />") }
    if ($xml -notmatch 'android:usesCleartextTraffic=') { $xml = $xml.Replace('<application', '<application android:usesCleartextTraffic="true"') }
    if ($xml -notmatch 'android:allowBackup=') { $xml = $xml.Replace('<application', '<application android:allowBackup="false"') }
    $xml = $xml.Replace('android:label="audive"','android:label="Audive"')
    [System.IO.File]::WriteAllText($manifest,$xml,$utf8)
    foreach ($gradle in @('android/app/build.gradle.kts','android/app/build.gradle')) {
        $path = Join-Path $mobile $gradle
        if (Test-Path $path) {
            $content = [System.IO.File]::ReadAllText($path)
            $content = $content.Replace('minSdk = flutter.minSdkVersion','minSdk = 29').Replace('minSdkVersion flutter.minSdkVersion','minSdkVersion 29')
            [System.IO.File]::WriteAllText($path,$content,$utf8)
        }
    }
    $appConfig = Join-Path $mobile 'config/app.json'
    if (!(Test-Path $appConfig)) { Copy-Item (Join-Path $mobile 'config/app.example.json') $appConfig }
    Push-Location $mobile
    try {
        & flutter pub get
        if ($LASTEXITCODE -ne 0) { throw 'flutter pub get failed.' }
    } finally { Pop-Location }
    Write-Host 'Mobile setup finished. Edit mobile/config/app.json before running on a physical phone.'
} finally { if (Test-Path $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force } }
