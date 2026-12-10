# Run on a 64-bit Windows build machine, never on an end user's PC.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Set-Location (Join-Path $PSScriptRoot '..')
function Run([string]$command,[string[]]$arguments) {
    & $command @arguments
    if ($LASTEXITCODE -ne 0) { throw "$command exited with $LASTEXITCODE" }
}
# Keep PyInstaller's spec on the source drive; hosted checkouts and TEMP may live on different drives.
$work = Join-Path (Get-Location).Path ('.qa/ntk-wordstream-' + [guid]::NewGuid().ToString('N'))
$source = (Get-Location).Path
$payload = Join-Path $source 'desktop/payload'
$frontend = Join-Path $source 'dist'
$engine = Join-Path $payload 'engine'
$notices = Join-Path $payload 'notices'
New-Item -ItemType Directory -Force $work,$engine,$notices | Out-Null
try {
    $whisper = Join-Path $work 'whisper'
    $build = Join-Path $work 'whisper-build'
    Run 'git' @('clone','--depth','1','--branch','v1.8.3','https://github.com/ggml-org/whisper.cpp.git',$whisper)
    $sourceCommit = (git -C $whisper rev-parse HEAD)
    if ($LASTEXITCODE -ne 0 -or $sourceCommit -ne '2eeeba56e9edd762b4b38467bab96c2517163158') {
        throw 'Whisper.cpp v1.8.3 did not resolve to the pinned source commit.'
    }
    # Use a self-contained CPU runner and MSVC runtime (no CUDA, dev tools or VC++ setup for users).
    Run 'cmake' @('-S',$whisper,'-B',$build,'-A','x64','-DBUILD_SHARED_LIBS=OFF','-DGGML_STATIC=ON','-DGGML_NATIVE=OFF','-DGGML_AVX=OFF','-DGGML_AVX2=OFF','-DGGML_FMA=OFF','-DGGML_F16C=OFF','-DGGML_OPENMP=OFF','-DCMAKE_POLICY_DEFAULT_CMP0091=NEW','-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded','-DWHISPER_BUILD_TESTS=OFF','-DWHISPER_BUILD_EXAMPLES=ON','-DWHISPER_BUILD_SERVER=OFF')
    Run 'cmake' @('--build',$build,'--config','Release','--target','whisper-cli','--parallel','4')
    $native = @(Get-ChildItem $build -Recurse -Filter whisper-cli.exe)
    if ($native.Count -ne 1) { throw 'Missing or ambiguous native Whisper.cpp CLI.' }
    Copy-Item $native[0].FullName (Join-Path $engine 'whisper-cli.exe') -Force
    Copy-Item (Join-Path $whisper 'LICENSE') (Join-Path $notices 'Whisper.cpp-MIT.txt') -Force
    $license = Join-Path $notices 'Whisper-Model-MIT.txt'
    Invoke-WebRequest -Uri 'https://raw.githubusercontent.com/openai/whisper/v20250625/LICENSE' -OutFile $license
    if ((Get-Content $license -Raw) -notmatch 'MIT License.*(?s:.)*Copyright \(c\) 2022 OpenAI') {
        throw 'Could not verify the expected upstream Whisper model licence text.'
    }

    $model = Join-Path $engine 'ggml-base-q5_1.bin'
    $digest = '422F1AE452ADE6F30A004D7E5C6A43195E4433BC370BF23FAC9CC591F01A8898'
    if (!(Test-Path $model) -or (Get-FileHash $model -Algorithm SHA256).Hash -ne $digest) {
        $staged = Join-Path $work 'model.bin'
        Invoke-WebRequest -Uri 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base-q5_1.bin' -OutFile $staged
        if ((Get-FileHash $staged -Algorithm SHA256).Hash -ne $digest) { throw 'Speech model checksum mismatch.' }
        Copy-Item $staged $model -Force
    }

    Run 'python' @('-m','pip','install','--disable-pip-version-check','pyinstaller==6.19.0')
    Run 'python' @('-m','PyInstaller','--noconfirm','--clean','--onefile','--console','--noupx',
        '--name','wordstream-backend','--distpath',$payload,'--workpath',(Join-Path $work 'pyinstaller-work'),
        '--specpath',$work,'--add-data',("${frontend};dist"),(Join-Path $source 'desktop_backend.py'))
    Run 'python' @('desktop/copy-licenses.py',$notices)
    Copy-Item 'desktop/THIRD-PARTY.md' $notices -Force
    # Published 2.13.0 crate licenses are checked into desktop/ for deterministic offline packaging.
    foreach ($name in @('Tauri-LICENSE-MIT.txt','Tauri-LICENSE-APACHE-2.0.txt')) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $name) -Destination $notices -Force
    }

    if (!(Test-Path (Join-Path $payload 'wordstream-backend.exe'))) { throw 'The packaged Python helper is missing.' }
} finally {
    Remove-Item $work -Recurse -Force -ErrorAction SilentlyContinue
}
