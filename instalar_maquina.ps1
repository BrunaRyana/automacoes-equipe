# Instala as ferramentas da equipe neste Windows. Não pede nem grava senha ou token:
# o login do GitHub é o do Git desta máquina (veja docs/INSTALAR_EM_OUTRA_MAQUINA.md).
#
# Uso (PowerShell):  powershell -ExecutionPolicy Bypass -File instalar_maquina.ps1 [-Base C:\caminho]
param([string]$Base = (Join-Path $HOME 'rayana-equipe'))
$ErrorActionPreference = 'Continue'
$Conta = 'https://github.com/BrunaRyana'
$Falhas = New-Object System.Collections.Generic.List[string]
function Falhou($m) { Write-Host "  FALHOU: $m"; $Falhas.Add($m) }

Write-Host "Pasta: $Base"
New-Item -ItemType Directory -Force -Path $Base | Out-Null
foreach ($p in 'git') { if (-not (Get-Command $p -ErrorAction SilentlyContinue)) { Write-Host "Falta instalar: $p"; exit 1 } }
$PyExe = $null; $PyArgs = @()
if (Get-Command py -ErrorAction SilentlyContinue) { $PyExe = 'py'; $PyArgs = @('-3') } elseif (Get-Command python -ErrorAction SilentlyContinue) { $PyExe = 'python' }
if (-not $PyExe) { Write-Host 'Falta instalar: Python 3.10 ou mais novo (marque "Add python.exe to PATH")'; exit 1 }
& $PyExe @PyArgs -c "import sys; sys.exit(sys.version_info < (3, 9))"; if ($LASTEXITCODE) { Write-Host 'Python 3.10 ou mais novo é necessário'; exit 1 }

Write-Host '1) Baixando os dois repositórios'
foreach ($r in 'automacoes-equipe', 'automacoes-equipe-conteudo') {
  $d = Join-Path $Base $r
  if (Test-Path (Join-Path $d '.git')) { git -C $d pull -q --ff-only; if ($LASTEXITCODE) { Falhou "atualizar $r (git pull)" } }
  elseif (Test-Path $d) { Falhou "$d já existe e não é cópia do Git (não copio por cima)" }
  else { git clone -q "$Conta/$r.git" $d; if ($LASTEXITCODE) { Falhou "baixar $r (convite aceito? login do GitHub feito?)" } }
}
$App = Join-Path $Base 'automacoes-equipe'; $Cont = Join-Path $Base 'automacoes-equipe-conteudo'
if (-not (Test-Path (Join-Path $App 'requirements.txt'))) { Write-Host 'Sem o repositório principal, paro aqui.'; $Falhas | % { "  - $_" }; exit 1 }

Write-Host '2) Ambiente Python'
Set-Location $App
$VPy = Join-Path $App '.venv\Scripts\python.exe'
if (-not (Test-Path $VPy)) { & $PyExe @PyArgs -m venv .venv; if ($LASTEXITCODE) { Falhou 'criar .venv' } }
& $VPy -m pip install -q --upgrade pip *> $null
& $VPy -m pip install -q -r requirements.txt; if ($LASTEXITCODE) { Falhou 'instalar requirements.txt' }

# atalho .venv/bin/python: os agentes chamam esse caminho (Git Bash do Claude Code e cmd)
$Bin = Join-Path $App '.venv\bin'
New-Item -ItemType Directory -Force -Path $Bin | Out-Null
[IO.File]::WriteAllText((Join-Path $Bin 'python'), "#!/bin/sh`nexec `"`$(dirname `"`$0`")/../Scripts/python.exe`" `"`$@`"`n")
[IO.File]::WriteAllText((Join-Path $Bin 'python.cmd'), "@`"%~dp0..\Scripts\python.exe`" %*`r`n")

Write-Host '3) config\.env (só caminhos; nenhuma senha)'
$Teses = Join-Path $Cont 'teses_equipe_limpo'; $Modelos = Join-Path $Cont 'modelos_equipe\pecas'; $Timbrado = Join-Path $Cont 'modelos_equipe\TIMBRADO.docx'
$Env1 = Join-Path $App 'config\.env'
if (Test-Path $Env1) { Write-Host '  config\.env já existe: mantido como está' }
else {
  $t = Get-Content (Join-Path $App 'config\.env.example') -Raw -Encoding UTF8
  $u = { param($c) $c -replace '\\', '/' }
  $t = $t -replace "(?m)^ESC_TESES_DIR=\r?$", "ESC_TESES_DIR=`"$(& $u $Teses)`""
  $t = $t -replace "(?m)^ESC_TIMBRADO_DOCX=\r?$", "ESC_TIMBRADO_DOCX=`"$(& $u $Timbrado)`""
  $t = $t -replace "(?m)^ESC_MODELOS_PECAS_DIR=\r?$", "ESC_MODELOS_PECAS_DIR=`"$(& $u $Modelos)`""
  [IO.File]::WriteAllText($Env1, $t)
}
# deixa as 3 pastas valendo para os próximos Terminais deste usuário
[Environment]::SetEnvironmentVariable('ESC_TESES_DIR', $Teses, 'User')
[Environment]::SetEnvironmentVariable('ESC_TIMBRADO_DOCX', $Timbrado, 'User')
[Environment]::SetEnvironmentVariable('ESC_MODELOS_PECAS_DIR', $Modelos, 'User')
$env:ESC_TESES_DIR = $Teses; $env:ESC_TIMBRADO_DOCX = $Timbrado; $env:ESC_MODELOS_PECAS_DIR = $Modelos
$env:PYTHONDONTWRITEBYTECODE = '1'; $env:PYTHONUTF8 = '1'

Write-Host '4) Testes'
function Rodar($nome, [string[]]$argumentos, [string]$pasta = $App, [string]$exigir = '') {
  Push-Location $pasta
  $saida = & $VPy @argumentos 2>&1 | Out-String; $cod = $LASTEXITCODE
  Pop-Location
  if ($exigir -and $saida -notmatch $exigir) { $cod = 1 }
  if ($cod -eq 0) { Write-Host "  ok: $nome" } else { Falhou "teste $nome"; ($saida.Trim() -split "`n" | Select-Object -Last 5) | % { "    $_" } }
}
Rodar 'conferidor' @('automacoes\testes\teste_conferir_padrao.py')
Rodar 'controladoria' @('automacoes\testes\teste_controladoria.py')
Rodar 'classificador' @('-m', 'app.controladoria_motor.classificador') (Join-Path $App 'SISTEMA\backend') '(?m)^(\d+)/\1\s*$'
Rodar 'avisos das teses' @('automacoes\testes\teste_teses_avisos.py')

Write-Host ''
if ($Falhas.Count -eq 0) { Write-Host 'máquina pronta'; Write-Host "Para usar: abra o Terminal na pasta $App e rode: claude" }
else { Write-Host 'O que falhou:'; $Falhas | % { Write-Host "  - $_" }; exit 1 }
