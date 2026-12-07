# Contribuindo

Obrigado pelo interesse em contribuir. Este documento descreve como preparar o ambiente, rodar os testes e enviar mudanças.

## Pre-requisitos

- Windows 10/11 x64 (a distribuicao depende da DPAPI do Windows).
- Python 3.12 ou 3.14.
- Git.

## Preparando o ambiente

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

## Rodando o app

```powershell
.venv\Scripts\python.exe -m app.main
```

Sem console (sem traceback nem logs `[netbox]`):

```powershell
pythonw run_app.py
```

## Testes e lint

A suíte roda sem rede e leva cerca de 12 segundos:

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests
```

O CI roda exatamente este comando de lint:

```powershell
.venv\Scripts\ruff.exe check .
```

Ambos precisam passar antes de enviar um PR. Testes de interface usam `QT_QPA_PLATFORM=offscreen` (já configurado no CI).

## Estilo de codigo

- Siga o padrão existente: 4 espaços, linha de até 100 caracteres (configurado em `pyproject.toml`).
- Ruff é a única ferramenta de lint; não adicione outras.
- Textos de interface e comentários em pt-BR.
- Não use `ruff format` sobre o código existente (gera diff enorme e impossível de revisar).

## Commits

- Um assunto por commit, em pt-BR, no imperativo.
- Nunca commitar artefatos de build (`build/`, `dist/`) nem `reports/`, `app_error.log` ou `.venv/` (já estão no `.gitignore`).
- Nenhuma credencial é versionada: o token fica cifrado na pasta de dados do usuário.

## Versao

A versão vive em três arquivos mantidos em sincronia manual:

1. `app/version.py` (`__version__`)
2. `instalador.iss` (`#define AppVersion`)
3. `version_info.txt` (`filevers`/`prodvers` e as strings `FileVersion`/`ProductVersion`)

`tests/test_version.py` falha se algum divergir. Ao lançar uma versão nova, atualize os três e registre a mudança em `CHANGELOG.md`.

## Enviando um PR

1. Crie uma branch a partir de `main`.
2. Faça mudanças pequenas e focadas.
3. Rode testes e lint.
4. Abra o PR descrevendo o problema e a solução. Use o template em `.github/PULL_REQUEST_TEMPLATE.md`.

## Reportando bugs

Use o template de issue em `.github/ISSUE_TEMPLATE/bug_report.md`. Inclua a versão do app, o sistema operacional e, se possível, o relatório JSON gerado em `reports/`.
