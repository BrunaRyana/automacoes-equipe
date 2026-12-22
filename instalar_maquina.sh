#!/usr/bin/env bash
# Instala as ferramentas da equipe neste Mac ou Linux. Não pede nem grava senha ou token:
# o login do GitHub é o do Git desta máquina (veja docs/INSTALAR_EM_OUTRA_MAQUINA.md).
#
# Uso:  bash instalar_maquina.sh [pasta]      (padrão: ~/rayana-equipe)
set -u
BASE="${1:-$HOME/rayana-equipe}"
CONTA="https://github.com/BrunaRyana"
FALHAS=()
falhou() { echo "  FALHOU: $1"; FALHAS+=("$1"); }

echo "Pasta: $BASE"
mkdir -p "$BASE" || { echo "Não consegui criar $BASE"; exit 1; }
for p in git python3; do command -v $p >/dev/null || { echo "Falta instalar: $p"; exit 1; }; done
python3 -c 'import sys; sys.exit(sys.version_info < (3, 9))' || { echo "Python 3.10 ou mais novo é necessário (3.9 também funciona)"; exit 1; }

echo "1) Baixando os dois repositórios"
for r in automacoes-equipe automacoes-equipe-conteudo; do
  if [ -d "$BASE/$r/.git" ]; then
    git -C "$BASE/$r" pull -q --ff-only || falhou "atualizar $r (git pull)"
  elif [ -e "$BASE/$r" ]; then
    falhou "$BASE/$r já existe e não é cópia do Git (não copio por cima)"
  else
    git clone -q "$CONTA/$r.git" "$BASE/$r" || falhou "baixar $r (convite aceito? login do GitHub feito?)"
  fi
done
APP="$BASE/automacoes-equipe"; CONT="$BASE/automacoes-equipe-conteudo"
[ -f "$APP/requirements.txt" ] || { echo "Sem o repositório principal, paro aqui."; printf '  - %s\n' "${FALHAS[@]}"; exit 1; }

echo "2) Ambiente Python"
cd "$APP"
[ -x .venv/bin/python ] || python3 -m venv .venv || falhou "criar .venv"
.venv/bin/python -m pip install -q --upgrade pip >/dev/null 2>&1
.venv/bin/python -m pip install -q -r requirements.txt || falhou "instalar requirements.txt"

echo "3) config/.env (só caminhos; nenhuma senha)"
TESES="$CONT/teses_equipe_limpo"; MODELOS="$CONT/modelos_equipe/pecas"; TIMBRADO="$CONT/modelos_equipe/TIMBRADO.docx"
if [ -f config/.env ]; then
  echo "  config/.env já existe: mantido como está"
else
  cp config/.env.example config/.env
  python3 - "$TESES" "$TIMBRADO" "$MODELOS" <<'PY'
import sys
from pathlib import Path
p = Path('config/.env'); t = p.read_text('utf-8')
for nome, valor in zip(('ESC_TESES_DIR', 'ESC_TIMBRADO_DOCX', 'ESC_MODELOS_PECAS_DIR'), sys.argv[1:]):
    t = t.replace(f'{nome}=\n', f'{nome}="{valor}"\n')
p.write_text(t, 'utf-8')
PY
fi
chmod 600 config/.env 2>/dev/null

echo "4) Testes"
export PYTHONDONTWRITEBYTECODE=1 ESC_TESES_DIR="$TESES" ESC_TIMBRADO_DOCX="$TIMBRADO" ESC_MODELOS_PECAS_DIR="$MODELOS"
rodar() { if "$@" > "${TMPDIR:-/tmp}/teste_equipe.log" 2>&1; then echo "  ok: $NOME"; else falhou "teste $NOME"; tail -5 "${TMPDIR:-/tmp}/teste_equipe.log"; fi; }
NOME=conferidor rodar .venv/bin/python automacoes/testes/teste_conferir_padrao.py
NOME=controladoria rodar .venv/bin/python automacoes/testes/teste_controladoria.py
NOME=classificador rodar sh -c 'cd SISTEMA/backend && ../../.venv/bin/python -m app.controladoria_motor.classificador | tail -1 | grep -Eq "^([0-9]+)/\1$"'
NOME="avisos das teses" rodar .venv/bin/python automacoes/testes/teste_teses_avisos.py

echo
if [ ${#FALHAS[@]} -eq 0 ]; then
  echo "máquina pronta"
  echo "Para usar: cd \"$APP\" && set -a && . config/.env && set +a && claude"
else
  echo "O que falhou:"; printf '  - %s\n' "${FALHAS[@]}"; exit 1
fi
