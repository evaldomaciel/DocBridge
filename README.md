# DocBridge

**Mass Document Migration Tool for TOTVS Fluig**

Ferramenta desktop para migração, importação e carga em massa de documentos
para o TOTVS Fluig, permitindo transportar arquivos de diferentes sistemas de
origem, associar metadados, organizar documentos e acompanhar o processamento
das cargas.

`Document Migration` · `Bulk Upload` · `Metadata Mapping` · `TOTVS Fluig API`

> **Status:** versão 0.1.0 completa (núcleo, interface, manual e
> empacotamento), testada com um Fluig simulado; falta o piloto num ambiente
> Fluig real.
> Ver [docs/especificacao.md](docs/especificacao.md).

## O que o DocBridge faz

- Importar um **CSV** (com cabeçalho) que descreve os arquivos a enviar e
  mapear, na tela, qual coluna é a pasta, o caminho e o nome de cada arquivo.
- Gerar um **modelo de CSV** para facilitar a montagem da carga.
- Criar **uma pasta por chave** (ex.: CNPJ do fornecedor) dentro de uma pasta
  de destino escolhida no GED.
- **Enviar e publicar** os arquivos pela API REST do Fluig, com OAuth 1.0.
- Opcionalmente **editar as propriedades** de cada documento após a
  publicação: tipo de documento, assunto, comentário, descrição da versão,
  palavras-chave, validade e expiração — com **regras de classificação
  (de-para)** a partir das colunas do CSV.
- **Validar antes de enviar:** arquivos não encontrados, acima do limite de
  tamanho, nomes duplicados, datas inválidas.
- Tratar **cargas incrementais**: decidir, por arquivo ou em massa, se um
  documento já enviado deve ser substituído ou acrescentado.
- **Retomar** uma carga interrompida de onde parou, sem duplicar documentos.
- Registrar cada carga, exportar relatórios e o **vínculo `documentId` ↔
  pasta** para integração com outros sistemas.

## Plataformas

- Windows 10/11 e Linux.
- Distribuído como pasta portátil (`.zip`): descompactar e executar, sem
  instalação e sem Python instalado.

## Tecnologia

Python 3.12 · PySide6 (Qt) · SQLite · PyInstaller.

## Desenvolvimento e build

Pré-requisito: Python 3.12 ou mais recente.

### Preparar o ambiente

Windows (PowerShell):

```powershell
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev,build]"
```

Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e ".[dev,build]"
```

No Linux, o Qt precisa de algumas bibliotecas do sistema (Ubuntu/Debian):
`sudo apt install libegl1 libxkbcommon-x11-0 libxcb-cursor0`.

### Rodar os testes

```bash
pytest
```

### Abrir a aplicação sem gerar o executável

```bash
python -m docbridge
```

### Gerar o executável e o `.zip` para distribuir

Com o ambiente ativado, na raiz do projeto, um único comando gera o
executável **e** o pacote compactado:

```bash
python scripts/build.py
```

O script:

1. roda o PyInstaller com [packaging/DocBridge.spec](packaging/DocBridge.spec)
   (modo pasta, ícone, manual e versão do arquivo);
2. executa o autodiagnóstico no executável gerado e para se algo faltar;
3. compacta a pasta gerada no pacote para distribuir.

No fim, ele mostra onde gravou cada coisa:

```text
Pasta: C:\Projetos\Python\DocBridge\dist\DocBridge (128 MB)
Pacote: C:\Projetos\Python\DocBridge\dist\DocBridge-0.1.0-windows-x64.zip (53 MB)
```

| | Pasta gerada | Pacote para distribuir |
|---|---|---|
| Windows | `dist\DocBridge\DocBridge.exe` + `_internal\` | `dist\DocBridge-<versão>-windows-x64.zip` |
| Linux | `dist/DocBridge/DocBridge` + `_internal/` | `dist/DocBridge-<versão>-linux-x64.tar.gz` |

Dentro do pacote fica a pasta `DocBridge/`, com o executável e a pasta
`_internal`. Quem recebe só precisa descompactar e abrir o executável, sem
instalar nada. Distribua o pacote inteiro: o executável não funciona sem a
pasta `_internal` ao lado dele.

**Só o executável, sem o pacote:** `python scripts/build.py --sem-pacote`.

**Compactar à mão** a pasta `dist/DocBridge` já gerada (o resultado é o mesmo
do script):

```powershell
# Windows (PowerShell)
Compress-Archive -Path dist\DocBridge -DestinationPath dist\DocBridge-0.1.0-windows-x64.zip -Force
```

```bash
# Linux (tar preserva a permissão de execução, que o zip pode perder)
tar -czf dist/DocBridge-0.1.0-linux-x64.tar.gz -C dist DocBridge
```

**Nova versão:** altere `__version__` em
[src/docbridge/__init__.py](src/docbridge/__init__.py) e `version` em
[pyproject.toml](pyproject.toml); o nome do pacote e a versão do `.exe`
acompanham.

**Windows e Linux:** o PyInstaller não faz build cruzado. Gere o `.zip` do
Windows no Windows e o `.tar.gz` do Linux no Linux, de preferência na
distribuição mais antiga que precisa ser atendida (ex.: Ubuntu 22.04). O
workflow [.github/workflows/build.yml](.github/workflows/build.yml) roda os
testes e gera os dois pacotes no GitHub Actions: na execução do workflow,
baixe-os em **Artifacts** (`DocBridge-Windows` e `DocBridge-Linux`).

As pastas `build/` e `dist/` são geradas pelo build e podem ser apagadas.

### Autodiagnóstico

```bash
DocBridge --diagnostico diagnostico.txt
```

Não abre a janela: grava um relatório (versão, interface, certificados HTTPS,
SQLite e cofre de credenciais do sistema) e sai com código 0 se estiver tudo
certo. Útil para suporte; o relatório não contém credenciais nem dados de
projeto.

### Ícone

O ícone é desenhado por código. Para regerá-lo depois de alterar
[scripts/make_icon.py](scripts/make_icon.py):

```bash
python scripts/make_icon.py
```

## Documentação

- [Manual de operação](docs/manual/README.md) — passo a passo ilustrado de
  uma carga, da instalação à conferência final.
- [Manual do usuário](src/docbridge/resources/manual.md) — também no menu
  **Ajuda → Manual do usuário** (F1) da aplicação.
- [Especificação técnica](docs/especificacao.md) — requisitos, arquitetura,
  telas, banco de controle e referência da API do Fluig.
- [Manual de manutenção](docs/manutencao.md) — para mantenedores: revisão de
  pull requests, Dependabot, publicação de versões e relatos de segurança.

## Contribuindo

Contribuições são bem-vindas! Leia o [guia de contribuição](CONTRIBUTING.md)
antes de abrir um pull request. Todo pull request passa pelos testes
automáticos e pela aprovação do mantenedor antes de entrar na `main`.
Falhas de segurança: veja a [política de segurança](SECURITY.md).

## Licença

[MIT](LICENSE).
