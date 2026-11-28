# DocBridge

**Mass Document Migration Tool for TOTVS Fluig**

Ferramenta desktop para migração, importação e carga em massa de documentos
para o TOTVS Fluig, permitindo transportar arquivos de diferentes sistemas de
origem, associar metadados, organizar documentos e acompanhar o processamento
das cargas.

`Document Migration` · `Bulk Upload` · `Metadata Mapping` · `TOTVS Fluig API`

> **Status:** especificação aprovada, implementação ainda não iniciada.
> Ver [docs/especificacao.md](docs/especificacao.md).

## O que o DocBridge vai fazer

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

## Documentação

- [Especificação técnica](docs/especificacao.md) — requisitos, arquitetura,
  telas, banco de controle e referência da API do Fluig.

## Licença

[MIT](LICENSE).
