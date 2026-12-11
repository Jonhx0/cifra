[CmdletBinding()]
param (
    [Parameter(Mandatory)]
    [string]$Python,

    [string]$CompiladorInno,

    [ValidatePattern('^\d+\.\d+\.\d+$')]
    [string]$Versao = '1.0.0',

    [switch]$SomentePortatil
)

$ErrorActionPreference = 'Stop'
$projeto = Split-Path -Parent $PSScriptRoot
$pythonExe = (Resolve-Path -LiteralPath $Python).Path

$infoPython = & $pythonExe -c 'import json, sys, sysconfig, PyInstaller; print(json.dumps(dict(base=sys.base_prefix, versao=list(sys.version_info[:2]), plataforma=sysconfig.get_platform(), pyinstaller=PyInstaller.__version__)))'
if ($LASTEXITCODE -ne 0) {
    throw 'Instale os requisitos de requirements-build.txt no ambiente de build.'
}
$infoPython = $infoPython | ConvertFrom-Json
if (($infoPython.versao -join '.') -ne '3.12' -or $infoPython.plataforma -ne 'win-amd64' -or $infoPython.pyinstaller -ne '6.22.3') {
    throw 'O build requer Python 3.12 para Windows x64 e PyInstaller 6.22.3.'
}
if (-not $SomentePortatil) {
    if (-not $CompiladorInno) {
        $CompiladorInno = Join-Path $projeto 'build\ferramentas\InnoSetup-7.1.1\ISCC.exe'
    }
    $isccExe = (Resolve-Path -LiteralPath $CompiladorInno).Path
    $versaoInno = & $isccExe --version
    if ($LASTEXITCODE -ne 0 -or $versaoInno -ne '7.1.1') {
        throw 'O build requer o compilador Inno Setup 7.1.1.'
    }
}

$intermediario = Join-Path $projeto ('build\distribuicao\' + [guid]::NewGuid())
$dist = Join-Path $projeto 'dist'
New-Item -ItemType Directory -Path $intermediario, $dist -Force | Out-Null

$tclAnterior = $env:TCL_LIBRARY
$tkAnterior = $env:TK_LIBRARY
$cacheAnterior = $env:PYINSTALLER_CONFIG_DIR
$tcl = Join-Path $infoPython.base 'tcl\tcl8.6'
$tk = Join-Path $infoPython.base 'tcl\tk8.6'
$recursos = Join-Path $projeto 'assets'
$icone = Join-Path $recursos 'cifra.ico'
$dadosTls = @()
$arquivosObrigatorios = @(
    'Cifra.exe', '_internal\_tcl_data\init.tcl', '_internal\_tk_data\tk.tcl',
    '_internal\customtkinter\assets\themes\blue.json', '_internal\certifi\cacert.pem',
    '_internal\assets\cifra.png', '_internal\assets\cifra.ico'
)
$pemRejeitadas = Join-Path $infoPython.base 'Lib\codex-rejected-cas.pem'
if (Test-Path -LiteralPath $pemRejeitadas -PathType Leaf) {
    # O ssl do runtime Codex carrega este PEM da mesma pasta que o módulo.
    $dadosTls = @('--add-data', "${pemRejeitadas}:.")
    $arquivosObrigatorios += '_internal\codex-rejected-cas.pem'
}

try {
    if ((Test-Path -LiteralPath (Join-Path $tcl 'init.tcl')) -and (Test-Path -LiteralPath (Join-Path $tk 'tk.tcl'))) {
        $env:TCL_LIBRARY = $tcl
        $env:TK_LIBRARY = $tk
    }
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $intermediario 'cache'

    $pastaPayload = Join-Path $intermediario 'aplicativo'
    & $pythonExe -m PyInstaller --noconfirm --windowed --onedir --noupx --name Cifra `
        --icon $icone --add-data "${recursos}:assets" `
        --collect-data customtkinter @dadosTls --distpath $pastaPayload `
        --workpath (Join-Path $intermediario 'pyinstaller') --specpath $intermediario `
        (Join-Path $projeto 'app.py')
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller falhou. Consulte $intermediario."
    }

    $payload = Join-Path $pastaPayload 'Cifra'
    foreach ($arquivo in $arquivosObrigatorios) {
        if (-not (Test-Path -LiteralPath (Join-Path $payload $arquivo) -PathType Leaf)) {
            throw "O aplicativo empacotado não contém $arquivo. Consulte $intermediario."
        }
    }

    $nomeZip = "Cifra-$Versao-Portatil-Windows-x64.zip"
    $artefatos = @($nomeZip)
    if (-not $SomentePortatil) {
        $nomeSetup = "Cifra-$Versao-Setup-Windows-x64"
        & $isccExe --quiet-progress "--define=CifraVersion=$Versao" "--define=CifraPayload=$payload" `
            "--output-dir=$intermediario" "--output-filename=$nomeSetup" `
            (Join-Path $PSScriptRoot 'Cifra.iss')
        if ($LASTEXITCODE -ne 0) {
            throw "Inno Setup falhou. Consulte $intermediario."
        }
        $artefatos += "$nomeSetup.exe"
    }

    $portatil = Join-Path $intermediario 'portatil'
    Copy-Item -LiteralPath $payload -Destination $portatil -Recurse
    New-Item -ItemType File -Path (Join-Path $portatil 'Cifra.portatil') | Out-Null
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'LEIA-ME-Portatil.txt') `
        -Destination (Join-Path $portatil 'LEIA-ME.txt')
    $zip = Join-Path $intermediario $nomeZip
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [IO.Compression.ZipFile]::CreateFromDirectory($portatil, $zip, 'Optimal', $false)

    foreach ($nome in $artefatos) {
        Move-Item -LiteralPath (Join-Path $intermediario $nome) -Destination (Join-Path $dist $nome) -Force
        Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $dist $nome)
    }
}
finally {
    $env:TCL_LIBRARY = $tclAnterior
    $env:TK_LIBRARY = $tkAnterior
    $env:PYINSTALLER_CONFIG_DIR = $cacheAnterior
}
