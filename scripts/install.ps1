<#
.SYNOPSIS
    Instala EZresearchLM en Windows con un solo comando.

.DESCRIPTION
    Las cinco líneas del instructivo tenían una trampa ya documentada: en una prueba (2026-10-19) el entorno se
    creó en la carpeta de arriba porque la terminal no estaba en el clon. Este script se para donde debe, deja
    el entorno dentro del clon, escribe el puntero de instalación y termina diciendo el comando exacto con el que
    se llama a EZ en esta máquina, porque su carpeta no queda en el PATH.

.PARAMETER Folder
    Dónde instalar. Por defecto, Documents\EZresearchLM.

.PARAMETER AddToPath
    Agrega la carpeta del entorno al PATH del usuario, para poder escribir «ez» a secas. Sin esto no se toca
    ninguna variable de entorno.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File install.ps1
#>
[CmdletBinding()]
param(
    [string]$Folder = (Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'EZresearchLM'),
    [switch]$AddToPath
)

$ErrorActionPreference = 'Stop'
$repository = 'https://github.com/NazarenOMICS/EzResearchLM.git'

function Need($name, $hint) {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
        throw "Falta $name. $hint"
    }
}

Need 'git' 'Instálalo desde https://git-scm.com/download/win y vuelve a correr este script.'
Need 'python' 'Instala Python 3.10 o superior desde https://www.python.org/downloads/windows/ y marca «Add python.exe to PATH».'

$version = (& python -c 'import sys; print("%d.%d" % sys.version_info[:2])').Trim()
if ([version]$version -lt [version]'3.10') {
    throw "Python $version es anterior a 3.10, que es lo que EZ necesita."
}

if (Test-Path (Join-Path $Folder 'AGENTS.md')) {
    Write-Host "Ya hay un EZ en $Folder; se actualiza." -ForegroundColor Cyan
    git -C $Folder pull --ff-only
} else {
    if ((Test-Path $Folder) -and (Get-ChildItem -Force $Folder | Select-Object -First 1)) {
        throw "$Folder existe y no está vacía. Elige otra carpeta con -Folder."
    }
    git clone $repository $Folder
}

# Todo lo que sigue ocurre dentro del clon: el entorno va ahí y no en la carpeta de arriba.
Push-Location $Folder
try {
    if (-not (Test-Path '.venv')) {
        & python -m venv .venv
    }
    $python = Join-Path $Folder '.venv\Scripts\python.exe'
    $ez = Join-Path $Folder '.venv\Scripts\ez.exe'
    & $python -m pip install --quiet --upgrade pip
    & $python -m pip install --quiet -c requirements.lock .
    if (-not (Test-Path $ez)) {
        throw "La instalación terminó sin dejar $ez. Revisa la salida de pip."
    }
    & $ez setup --check | Out-Null
    & $ez setup | Out-Null

    if ($AddToPath) {
        $scripts = Join-Path $Folder '.venv\Scripts'
        # El PATH del usuario se lee y se escribe CRUDO, sin expandir. [Environment]::GetEnvironmentVariable
        # devuelve el valor ya expandido, así que escribirlo de vuelta convierte «%USERPROFILE%\...» en una ruta
        # fija y rompe el PATH de quien use variables ahí. Por eso se lee del registro con
        # DoNotExpandEnvironmentNames y se conserva su tipo.
        $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
        try {
            $raw = $key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
            $kind = if ($raw -match '%') { 'ExpandString' } else { $key.GetValueKind('Path') }
            if (($raw -split ';') -notcontains $scripts) {
                $key.SetValue('Path', ($raw.TrimEnd(';') + ';' + $scripts), $kind)
                Write-Host 'Agregada al PATH del usuario. Abre una terminal nueva para que tome efecto.' -ForegroundColor Green
            } else {
                Write-Host 'Su carpeta ya estaba en el PATH del usuario.' -ForegroundColor Green
            }
        } catch {
            # Tocar el PATH nunca puede dejar la instalación por la mitad: si falla, EZ ya está instalado.
            Write-Host "No se pudo escribir el PATH del usuario: $_" -ForegroundColor Yellow
            Write-Host "Llámalo con su ruta: & `"$ez`" setup --check" -ForegroundColor White
        } finally {
            if ($key) { $key.Close() }
        }
        Write-Host 'Desde una terminal nueva: ez setup --check' -ForegroundColor Green
    } else {
        Write-Host ''
        Write-Host 'EZ quedó instalado. Su carpeta NO está en el PATH, así que «ez» a secas no se encuentra.' -ForegroundColor Yellow
        Write-Host 'Llámalo así (en PowerShell, con el & adelante):' -ForegroundColor Yellow
        Write-Host "  & `"$ez`" setup --check" -ForegroundColor White
        Write-Host 'Para poder escribir «ez» a secas, vuelve a correr este script con -AddToPath.'
    }
    Write-Host ''
    Write-Host 'Ahora vuelve a tu agente y pídele: «EZ, ayúdame a empezar».'
} finally {
    Pop-Location
}
