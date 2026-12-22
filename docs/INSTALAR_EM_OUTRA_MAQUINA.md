# Instalar em outra máquina

Faça um passo por vez. Antes de começar, a Dra. Bruna precisa ter liberado seu acesso aos dois repositórios no GitHub.

## 1. Instalar os programas

| Programa | Onde |
|---|---|
| Python 3.10 ou mais novo | https://www.python.org/downloads/ |
| Git | https://git-scm.com/downloads |
| Claude Code | https://code.claude.com/docs (entre com a conta indicada pela Dra. Bruna) |

**Windows:** instale antes o WSL (abra o PowerShell como administrador e rode `wsl --install`). Faça todos os passos, inclusive instalar o Git, o Python e o Claude Code, dentro do Ubuntu que ele abre. Os agentes usam caminhos de Mac e Linux.

Confira no Terminal:

```
python3 --version
git --version
claude --version
```

## 2. Fazer o login no GitHub (uma vez por máquina)

Aceite os dois convites que chegaram por e-mail (`automacoes-equipe` e `automacoes-equipe-conteudo`). O instalador usa o login que o Git desta máquina já tem; ele **não** pede nem grava senha ou token.

- **Windows:** o Git para Windows abre a janela de login do GitHub na primeira vez. Entre com a **sua** conta.
- **Mac e Linux:** instale o GitHub CLI (https://cli.github.com), rode `gh auth login` e depois `gh auth setup-git`.

## 3. Rodar o instalador

O instalador baixa os dois repositórios lado a lado em `rayana-equipe`, na sua pasta de usuário. Depois cria o ambiente, instala o que falta e monta o `config/.env` com os caminhos das teses, do timbrado e dos modelos. Por fim, roda os 4 testes.

**Mac e Linux**, no Terminal:

```
git clone https://github.com/BrunaRyana/automacoes-equipe.git ~/rayana-equipe/automacoes-equipe
bash ~/rayana-equipe/automacoes-equipe/instalar_maquina.sh
```

**Windows**, no PowerShell:

```
git clone https://github.com/BrunaRyana/automacoes-equipe.git $HOME\rayana-equipe\automacoes-equipe
powershell -ExecutionPolicy Bypass -File $HOME\rayana-equipe\automacoes-equipe\instalar_maquina.ps1
```

No Windows ele também cria o atalho `.venv/bin/python`, o caminho que os agentes usam.

No fim deve aparecer **máquina pronta**. Se aparecer "O que falhou", mande a lista para a Dra. Bruna. Rodar de novo é seguro: ele atualiza com `git pull` e não apaga o `config/.env` que já existe.

## 4. Completar o `.env`

Abra `config/.env`. Os três caminhos já vêm preenchidos. Peça à Dra. Bruna só estes dois valores:

| Variável | O que é |
|---|---|
| `PRAZOS_OABS` | OAB acompanhada no DJEN, no formato `numero/UF` |
| `ESC_CIDADE_ESCRITORIO` | cidade do escritório, para o feriado municipal |

Nenhuma senha ou token entra nesse arquivo. Se alguém pedir para colocar token do Asaas, do Infinitum ou de outro sistema, não coloque e avise a Dra. Bruna.

## 5. Usar

**Mac e Linux:** a cada Terminal novo, carregue o `.env` antes de abrir o Claude Code:

```
cd ~/rayana-equipe/automacoes-equipe
set -a; source config/.env; set +a
claude
```

**Windows:** o instalador já deixou as pastas gravadas no seu usuário. Abra um Terminal novo na pasta `automacoes-equipe` e rode `claude`.

## 6. Instalar à mão (se o instalador falhar)

1. Baixe os dois repositórios na mesma pasta com `git clone`.
2. Em `automacoes-equipe`, rode `python3 -m venv .venv` e `.venv/bin/pip install -r requirements.txt`.
3. Copie `config/.env.example` para `config/.env` e preencha os caminhos: `ESC_TESES_DIR` aponta para `automacoes-equipe-conteudo/teses_equipe_limpo`, `ESC_MODELOS_PECAS_DIR` para `modelos_equipe/pecas` e `ESC_TIMBRADO_DOCX` para `modelos_equipe/TIMBRADO.docx`.
4. Com o `.env` carregado, rode os testes: `teste_conferir_padrao.py`, `teste_controladoria.py` e `teste_teses_avisos.py`, todos em `automacoes/testes/`. Cada um deve terminar com `TUDO OK`.

As teses e os modelos vêm do repositório `automacoes-equipe-conteudo`. Não os copie do Drive, nem os envie a ninguém, nem os edite.

## 7. Atualizar

```
git -C ~/rayana-equipe/automacoes-equipe pull
git -C ~/rayana-equipe/automacoes-equipe-conteudo pull
```

Ou rode o instalador de novo.

**Nunca copie a pasta inteira por cima de outra**, nem de um computador para outro, nem do Drive, nem de pen drive. Isso apaga correções mais novas e pode levar junto o `.env` e dados de cliente. Máquina nova começa do passo 1. Se o `git pull` der erro, pare e avise a Dra. Bruna.
