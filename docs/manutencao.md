# Manual de manutenção do DocBridge

Roteiro para quem mantém o repositório. Explica como revisar pull requests,
atualizar dependências, publicar uma versão e responder a relatos de
segurança. Quem só quer contribuir deve ler o [CONTRIBUTING.md](../CONTRIBUTING.md).
Quem usa o aplicativo deve ler o
[manual do usuário](../src/docbridge/resources/manual.md).

## Sumário

1. [Como o repositório está protegido](#1-como-o-repositório-está-protegido)
2. [Revisar e integrar pull requests](#2-revisar-e-integrar-pull-requests)
3. [Atualizações do Dependabot](#3-atualizações-do-dependabot)
4. [Publicar uma nova versão](#4-publicar-uma-nova-versão)
5. [Relatos de segurança](#5-relatos-de-segurança)
6. [Issues](#6-issues)
7. [Problemas comuns](#7-problemas-comuns)

---

## 1. Como o repositório está protegido

A regra **"Proteção da main"** está guardada em
[.github/rulesets/protecao-main.json](../.github/rulesets/protecao-main.json).
O GitHub **não aplica esse arquivo sozinho**: ele é importado em
**Settings → Rules → Rulesets → New ruleset → Import a ruleset**. Se você
alterar a regra no site, exporte-a de novo para o arquivo, para os dois não
ficarem diferentes.

O que a regra exige na `main`:

| Regra | Efeito |
|---|---|
| Sem exclusão e sem *force push* | Ninguém apaga a `main` nem reescreve o histórico dela. |
| Pull request obrigatório | Toda mudança entra por PR. |
| 1 aprovação do *code owner* | Quem aprova é o mantenedor, conforme o [CODEOWNERS](../.github/CODEOWNERS). |
| Aprovação depois do último *push* | Um *push* depois da aprovação anula a aprovação e exige outra. |
| Conversas resolvidas | Todos os comentários da revisão precisam estar resolvidos. |
| Checks obrigatórios | `build (windows-latest)` e `build (ubuntu-22.04)` precisam passar, e a branch precisa estar atualizada com a `main`. |

O papel de administrador do repositório pode passar por cima da regra, mas
**só dentro de um pull request**. É assim que o mantenedor integra os
próprios PRs, já que o GitHub não deixa o autor aprovar o próprio trabalho.
Use essa opção (**Merge without waiting for requirements to be met**) só
depois que os dois builds estiverem verdes.

## 2. Revisar e integrar pull requests

### Contribuições externas (forks)

1. Na primeira contribuição de alguém, o CI fica parado esperando
   autorização. Leia o diff **antes** de clicar em **Approve and run**, e
   confira principalmente mudanças em `.github/`, `scripts/` e
   `packaging/`, porque esses arquivos são executados no CI.
2. Confira o checklist do [modelo de PR](../.github/pull_request_template.md):
   - a mudança tem teste;
   - não aparece nenhuma credencial nem dado real (CNPJ, razão social, host,
     nomes de arquivos de clientes);
   - a documentação foi atualizada quando necessário;
   - os textos da interface estão em português do Brasil.
3. Se a mudança usa um endpoint novo do Fluig, ele precisa estar documentado
   no apêndice da [especificação](especificacao.md).
4. Se a branch estiver desatualizada, clique em **Update branch** e espere o
   CI rodar de novo.
5. Integre com **Squash and merge** quando o PR tiver commits de ajuste, ou
   com **Create a merge commit** quando os commits já contarem a história
   direito. A mensagem final segue o
   [Conventional Commits](https://www.conventionalcommits.org/pt-br/), em
   português.

### Mudanças do próprio mantenedor

Crie uma branch a partir da `main` atualizada (`feat/...`, `fix/...`,
`docs/...`, `chore/...`), rode `pytest` localmente, abra o PR e espere os dois
builds. Depois integre usando o *bypass* descrito na seção 1.

## 3. Atualizações do Dependabot

A configuração está em [.github/dependabot.yml](../.github/dependabot.yml).
Uma vez por mês, o Dependabot verifica:

- as bibliotecas Python do [pyproject.toml](../pyproject.toml), com no
  máximo 5 PRs abertos ao mesmo tempo;
- as *actions* do [workflow](../.github/workflows/build.yml).

Cada atualização chega como um PR separado. Se você integrar um de cada vez,
a regra de "branch atualizada" obriga a rodar o CI de novo a cada merge.
Fica mais rápido juntar tudo num PR só:

1. Crie a branch `chore/atualiza-dependencias` a partir da `main`.
2. Aplique à mão as mudanças de todos os PRs do Dependabot (veja a aba
   **Files changed** de cada um).
3. Atualize o ambiente e teste:

   ```bash
   pip install --upgrade -e ".[dev,build]"
   pytest
   python scripts/build.py
   ```

4. Abra o PR citando os números dos PRs do Dependabot que ele substitui.
5. Depois do merge, o Dependabot percebe que as versões já estão na `main`
   e fecha os PRs dele sozinho. Se algum continuar aberto, comente
   `@dependabot close`.

**Atenção às versões "major"** (por exemplo, PySide6 6 → 7 ou pytest 9 → 10).
Leia as notas da versão antes. Abra o aplicativo com `python -m docbridge` e
percorra as 7 telas, porque os testes automáticos não cobrem tudo o que é
visual.

Comandos úteis para comentar num PR do Dependabot: `@dependabot rebase`
atualiza o PR, `@dependabot recreate` refaz o PR do zero e
`@dependabot ignore this major version` deixa de sugerir aquela versão.

## 4. Publicar uma nova versão

As versões seguem o [SemVer](https://semver.org/lang/pt-BR/):
`MAIOR.MENOR.CORREÇÃO`.

- **CORREÇÃO** (0.1.0 → 0.1.1): só correções de bugs.
- **MENOR** (0.1.0 → 0.2.0): funcionalidades novas compatíveis com os
  projetos `.db` e os CSVs que já existem.
- **MAIOR** (0.x → 1.0.0): quebra de compatibilidade, ou a primeira versão
  considerada estável (depois do piloto num Fluig real).

### Passo 1: aumentar a versão

Num PR próprio (`chore: versão X.Y.Z`), altere a versão **nos dois lugares**:

- `__version__` em [src/docbridge/__init__.py](../src/docbridge/__init__.py);
- `version` em [pyproject.toml](../pyproject.toml).

O nome do pacote e a versão gravada no `.exe` são lidos do `__init__.py`.
Integre o PR e espere os builds da `main` ficarem verdes.

### Passo 2: criar a tag

A tag **precisa existir** antes de publicar a release. Sem ela, o GitHub
mostra o erro *"tag name can't be blank"*. Há duas formas de criar a tag:

**Pela linha de comando** (recomendado):

```bash
git switch main
git pull
git tag -a vX.Y.Z -m "DocBridge X.Y.Z"
git push origin vX.Y.Z
```

**Pelo site:** em **Releases → Draft a new release**, clique em
**Choose a tag**, digite `vX.Y.Z` e escolha
**Create new tag: vX.Y.Z on publish**, com **Target** em `main`.

O nome da tag é sempre `v` minúsculo seguido da versão (`v0.2.0`). O
workflow só reage a tags nesse formato (`v*`).

### Passo 3: esperar os pacotes

O *push* da tag dispara o workflow **testes e pacotes**. Na aba **Actions**,
abra a execução da tag. Quando ela terminar, baixe os dois itens em
**Artifacts**:

- `DocBridge-Windows`, que contém `DocBridge-X.Y.Z-windows-x64.zip`;
- `DocBridge-Linux`, que contém `DocBridge-X.Y.Z-linux-x64.tar.gz`.

O GitHub entrega cada item dentro de um `.zip` próprio. Descompacte para
obter o `.zip` e o `.tar.gz` de verdade. **Não gere os pacotes na sua
máquina para publicar**: o pacote de Linux precisa ser gerado no Ubuntu
22.04 do CI, para funcionar nas distribuições mais antigas.

Antes de publicar, descompacte o pacote de Windows, abra o `DocBridge.exe`
e confira se a versão em **Ajuda → Sobre o DocBridge** é a nova.

### Passo 4: publicar a release

1. Em **Releases → Draft a new release**, escolha a tag `vX.Y.Z`.
2. Título: `DocBridge X.Y.Z`.
3. Texto: use o modelo abaixo. O botão **Generate release notes** lista os
   PRs integrados e pode servir de ponto de partida.
4. Arraste os dois pacotes para a área de anexos.
5. Enquanto a versão não tiver passado por um piloto num Fluig real, marque
   **Set as a pre-release**.
6. Clique em **Publish release**.

Modelo de texto:

```markdown
# DocBridge X.Y.Z

Resumo em uma ou duas frases do que esta versão traz.

## Novidades
- ...

## Correções
- ...

## Atenção ao atualizar
- (mudanças de comportamento, se houver; ou remova esta seção)

## Download

| Sistema | Arquivo |
|---|---|
| Windows 10/11 (64 bits) | `DocBridge-X.Y.Z-windows-x64.zip` |
| Linux x64 (Ubuntu 22.04 ou mais recente) | `DocBridge-X.Y.Z-linux-x64.tar.gz` |

Não precisa instalar nada, nem ter o Python: basta descompactar e abrir o
executável. Mantenha a pasta `_internal` ao lado dele.
```

Ao escrever o texto, apresente o DocBridge como ferramenta de carga de
documentos em geral. A chave da pasta vem do CSV e pode ser qualquer coluna,
então não o descreva como uma ferramenta só de fornecedores.

### Corrigir uma release com problema

- **Faltou um pacote ou o texto está errado:** clique em **Edit** na
  release e corrija.
- **O pacote está com defeito:** não troque o arquivo de uma versão já
  publicada. Corrija pela `main` e publique uma versão de correção
  (`X.Y.Z+1`).
- **A tag foi criada no commit errado e ninguém baixou ainda:** apague a
  release, depois apague a tag (`git push origin :refs/tags/vX.Y.Z` e
  `git tag -d vX.Y.Z`) e refaça a partir do passo 2.

## 5. Relatos de segurança

Os relatos chegam em **Security → Advisories**, pelo relato privado descrito
no [SECURITY.md](../SECURITY.md).

1. Responda em até **7 dias**, que é o prazo prometido no SECURITY.md.
2. Reproduza o problema com dados fictícios. Se quem relatou mandou
   credenciais ou documentos reais, peça que revogue as credenciais e não
   guarde esse material.
3. Corrija no próprio *advisory* (**Start a temporary private fork**), para
   a correção não ficar pública antes da hora.
4. Publique uma versão de correção (seção 4) e, em seguida, publique o
   *advisory* dando o crédito a quem relatou, se a pessoa quiser.

As prioridades são as do escopo do SECURITY.md: vazamento de credenciais,
envio de dados para outro host, verificação HTTPS desligada, e duplicação ou
remoção indevida de documentos.

## 6. Issues

- Issues em branco estão desativadas, e toda issue usa um modelo: **bug** ou
  **melhoria** (veja [.github/ISSUE_TEMPLATE](../.github/ISSUE_TEMPLATE)).
- Num bug sem informação suficiente, peça o relatório do autodiagnóstico
  (`DocBridge --diagnostico diagnostico.txt`). Ele não contém credenciais.
- Se alguém publicar dado real (CNPJ, host, nomes de arquivos de clientes,
  prints com dados), edite a issue para apagar o dado e avise a pessoa.
  Se for uma credencial, peça que ela seja revogada imediatamente.
- Para mudanças grandes, combine a abordagem na issue antes de alguém
  escrever código.

## 7. Problemas comuns

| Sintoma | Causa e solução |
|---|---|
| *"tag name can't be blank"* ao publicar a release | A tag não foi escolhida. Veja o passo 2 da seção 4. |
| O botão de merge fica bloqueado mesmo com o CI verde | A branch está desatualizada (use **Update branch**), falta resolver uma conversa ou houve *push* depois da aprovação. |
| O CI do PR de um fork não roda | É a primeira contribuição da pessoa. Revise e clique em **Approve and run**. |
| Os PRs do Dependabot não fecharam depois do merge consolidado | Comente `@dependabot close` em cada um. |
| O build falha no Linux com erro do Qt (`xcb`) | Falta uma biblioteca de sistema no passo **Bibliotecas do Qt (Linux)** do workflow. Inclua o pacote `apt` que a mensagem de erro indicar. |
| O autodiagnóstico falha no `scripts/build.py` | O relatório aparece no log logo acima do erro. Normalmente falta um módulo ou recurso no [DocBridge.spec](../packaging/DocBridge.spec). |
