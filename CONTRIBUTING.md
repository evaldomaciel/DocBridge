# Como contribuir com o DocBridge

Obrigado pelo interesse! Correções, melhorias, testes, documentação e relatos de
uso com o TOTVS Fluig são bem-vindos.

## Antes de começar

- **Bugs e ideias:** abra uma [issue](../../issues/new/choose) antes de escrever
  código, principalmente para mudanças grandes. Assim combinamos a abordagem e
  ninguém perde trabalho.
- **Falhas de segurança:** não abra issue pública. Siga o [SECURITY.md](SECURITY.md).
- **Idioma:** código, mensagens da interface, documentação, commits e
  discussões em português do Brasil.

## Fluxo de contribuição

1. Faça um **fork** do repositório e crie uma branch a partir da `main`:
   `feat/descricao-curta`, `fix/descricao-curta` ou `docs/descricao-curta`.
2. Prepare o ambiente (detalhes no [README](README.md#desenvolvimento-e-build)):

   ```bash
   python -m venv .venv
   # Windows: .\.venv\Scripts\Activate.ps1   ·   Linux: source .venv/bin/activate
   pip install -e ".[dev,build]"
   ```

3. Escreva o teste primeiro, veja falhar, implemente, veja passar:

   ```bash
   pytest
   ```

4. Abra o **pull request** para a `main` preenchendo o modelo.

Todo pull request passa por:

- **CI** (GitHub Actions): testes e geração dos pacotes Windows e Linux. Em
  contribuições de quem ainda não colaborou, o mantenedor libera a execução.
- **Revisão e aprovação do mantenedor** ([CODEOWNERS](.github/CODEOWNERS)).
  Nada entra na `main` sem aprovação.

O que acontece depois (revisão, integração e publicação de versões) está no
[manual de manutenção](docs/manutencao.md).

## Padrões do projeto

- **Testes:** toda mudança de comportamento vem com teste. Os testes não acessam
  a rede nem um Fluig real: use o `FakeFluig` de `tests/fakes.py` e, para a API,
  a biblioteca `responses`. Testes de interface usam `pytest-qt` com
  `QT_QPA_PLATFORM=offscreen`.
- **Núcleo separado da interface:** regras de negócio ficam em `src/docbridge/`
  (sem Qt); `src/docbridge/ui/` só monta telas e chama o núcleo.
- **Endpoints do Fluig** ficam todos em `src/docbridge/fluig/`. Se a mudança usa
  um endpoint novo, documente-o no apêndice da
  [especificação](docs/especificacao.md).
- **Commits** no estilo [Conventional Commits](https://www.conventionalcommits.org/pt-br/),
  em português: `feat: ...`, `fix: ...`, `docs: ...`, `test: ...`, `chore: ...`.

## Segurança e dados — regras que não se negociam

- **Nunca** coloque credenciais OAuth, tokens ou senhas em código, testes,
  banco, logs, configuração ou prints. Credenciais ficam só na memória ou no
  cofre do sistema operacional.
- Logs nunca gravam URL com *query string* (a assinatura OAuth vai nela).
- A verificação de certificado HTTPS fica sempre ligada.
- **Não use dados reais** em testes, exemplos, issues ou capturas de tela: nada
  de CNPJ, razão social, nomes de arquivos ou host de clientes. Use
  `https://fluig.example.com`, `01234567000100`, `98765432000199` e
  `servidor-origem`.
- Não envie bancos `.db`, relatórios ou logs de projetos reais.

## Licença

Ao contribuir, você concorda que sua contribuição é licenciada sob a
[licença MIT](LICENSE) do projeto.

## Conduta

Este projeto segue o [Código de Conduta](CODE_OF_CONDUCT.md). Ao participar,
você concorda em respeitá-lo.
