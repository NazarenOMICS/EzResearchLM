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

function Announce-Path {
    # Escribir el PATH en el registro no le avisa a Windows: sin este mensaje, una terminal nueva puede seguir
    # sin ver «ez» hasta cerrar sesión. [Environment]::SetEnvironmentVariable sí avisa, pero expande los «%…%»
    # del PATH y por eso no se usa. Si el aviso falla, la instalación ya está hecha y no se toca.
    try {
        if (-not ('Win32.NativeMethods' -as [type])) {
            Add-Type -Namespace Win32 -Name NativeMethods -MemberDefinition @'
[DllImport("user32.dll", SetLastError = true, CharSet = CharSet.Auto)]
public static extern System.IntPtr SendMessageTimeout(System.IntPtr hWnd, uint Msg, System.UIntPtr wParam,
    string lParam, uint fuFlags, uint uTimeout, out System.UIntPtr lpdwResult);
'@
        }
        $done = [System.UIntPtr]::Zero
        # HWND_BROADCAST 0xffff, WM_SETTINGCHANGE 0x1A, SMTO_ABORTIFHUNG 0x2, 5 s
        [void][Win32.NativeMethods]::SendMessageTimeout([System.IntPtr]0xffff, 0x1A, [System.UIntPtr]::Zero,
            'Environment', 0x2, 5000, [ref]$done)
    } catch {
        Write-Host "No se pudo avisar del cambio de PATH: $_" -ForegroundColor Yellow
        Write-Host 'Si una terminal nueva no encuentra «ez», cierra la sesión de Windows y vuelve a entrar.' -ForegroundColor Yellow
    }
}

Need 'git' 'Instálalo desde https://git-scm.com/download/win y vuelve a correr este script.'
Need 'python' 'Instala Python 3.10 o superior desde https://www.python.org/downloads/windows/ y marca «Add python.exe to PATH».'

# Sin comillas dobles adentro: Windows PowerShell 5.1 se las saca al código que le pasa a Python, así que
# `print("%d.%d" % …)` le llega sin comillas y Python corta con SyntaxError. La persona veía ese error y después
# «You cannot call a method on a null-valued expression», que no dice qué hacer (Naza-PC, 2026-12-25).
$version = (& python -c 'import sys; print(sys.version_info[0], sys.version_info[1], sep=chr(46))').Trim()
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
            # Un usuario puede no tener PATH propio: ahí GetValue devuelve vacío y GetValueKind tira, así que el
            # tipo se decide sin preguntarle al registro y el valor nuevo es la carpeta sola.
            $raw = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
            $kind = if ($raw -match '%') { 'ExpandString' } elseif ($raw) { $key.GetValueKind('Path') } else { 'ExpandString' }
            if (($raw -split ';') -notcontains $scripts) {
                $key.SetValue('Path', (($raw.TrimEnd(';'), $scripts | Where-Object { $_ }) -join ';'), $kind)
                Announce-Path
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
        if (($raw -split ';') -contains $scripts) {
            Write-Host 'Desde una terminal nueva: ez setup --check' -ForegroundColor Green
        } else {
            # Si el PATH no se pudo escribir, decirle que escriba «ez» a secas es mandarla a un error.
            Write-Host "Mientras tanto, llámalo con su ruta: & `"$ez`" setup --check" -ForegroundColor White
        }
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
