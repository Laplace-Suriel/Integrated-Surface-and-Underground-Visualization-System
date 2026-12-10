param(
    [ValidateRange(1, 65535)]
    [int]$Port = 8000,
    [switch]$Reload,
    [string]$EnvironmentName = 'mine-backend',
    [string]$CondaExecutable
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
if (-not $CondaExecutable) {
    if ($env:CONDA_EXE -and (Test-Path -LiteralPath $env:CONDA_EXE)) {
        $CondaExecutable = $env:CONDA_EXE
    } else {
        $condaCommand = Get-Command conda.exe -ErrorAction SilentlyContinue
        if ($condaCommand) {
            $CondaExecutable = $condaCommand.Source
        } elseif (Test-Path -LiteralPath 'D:\Anaconda\Scripts\conda.exe') {
            $CondaExecutable = 'D:\Anaconda\Scripts\conda.exe'
        } else {
            throw 'Conda not found. Use an Anaconda PowerShell or pass -CondaExecutable.'
        }
    }
}

$serverArguments = @(
    '-m', 'uvicorn', 'backend.main:app',
    '--app-dir', $projectRoot,
    '--host', '127.0.0.1', '--port', "$Port"
)
if ($Reload) {
    $serverArguments += @('--reload', '--reload-dir', $PSScriptRoot)
}
& $CondaExecutable run --no-capture-output -n $EnvironmentName python @serverArguments
exit $LASTEXITCODE
