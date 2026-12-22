# Automações da equipe: Rayana Advocacia

Ferramentas para **formalizar peças** e **ler prazos**. Tudo que sai daqui é minuta ou cálculo **para conferência** da Dra. Bruna.

| Para | Use |
|---|---|
| Escrever minuta | agentes `peca-previdenciario`, `peca-trabalhista` e `peca-civel`, no Claude Code |
| Primeira correção | agente `revisor-pecas` |
| Colocar no timbrado | `.claude/skills/timbrado/montar_peca.py` |
| Conferir o padrão da casa | `automacoes/pecas/conferir_padrao.py` |
| Consultar teses | `SISTEMA/backend/app/juridico/teses.py` |
| Ver prazos do DJEN | `automacoes/controladoria/ler_prazos.py` (só mostra; não lança nada) |

- Começar: [docs/INSTALAR_EM_OUTRA_MAQUINA.md](docs/INSTALAR_EM_OUTRA_MAQUINA.md) (instaladores `instalar_maquina.sh` e `instalar_maquina.ps1`)
- Quem acessa o quê: [docs/ACESSOS_COLABORADORES.md](docs/ACESSOS_COLABORADORES.md)

## Regras

1. Nenhuma peça é protocolada e nenhum prazo é lançado sem o ok da Dra. Bruna.
2. Nome, documento ou processo de cliente **nunca** entra neste repositório. Peças prontas ficam no Drive.
3. Teses, timbrado e modelos em Word ficam no repositório privado `automacoes-equipe-conteudo`, não aqui.
4. Nunca copie uma pasta inteira por cima de outra. Para atualizar, use `git pull`.

Os agentes citam alguns arquivos que não fazem parte deste pacote (`pops/`, `automacoes/README.md`). Se precisar de um deles, peça à Dra. Bruna.
