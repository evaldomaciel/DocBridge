# Manual de operação do DocBridge

Guia passo a passo para fazer uma carga de documentos no TOTVS Fluig com o
DocBridge, da instalação até a conferência final. As imagens usam dados
fictícios.

> O mesmo conteúdo, em versão resumida e sem imagens, fica dentro do
> aplicativo, no menu **Ajuda → Manual do usuário** (tecla **F1**).

## Sumário

1. [Como o DocBridge funciona](#1-como-o-docbridge-funciona)
2. [Preparação](#2-preparação)
3. [Abrir o DocBridge e criar um projeto](#3-abrir-o-docbridge-e-criar-um-projeto)
4. [Etapa 1: Conexão](#4-etapa-1-conexão)
5. [Etapa 2: Importar CSV](#5-etapa-2-importar-csv)
6. [Etapa 3: Propriedades dos documentos](#6-etapa-3-propriedades-dos-documentos)
7. [Etapa 4: Validação](#7-etapa-4-validação)
8. [Etapa 5: Conflitos (cargas complementares)](#8-etapa-5-conflitos-cargas-complementares)
9. [Etapa 6: Execução](#9-etapa-6-execução)
10. [Etapa 7: Histórico e relatórios](#10-etapa-7-histórico-e-relatórios)
11. [Roteiro recomendado para uma migração](#11-roteiro-recomendado-para-uma-migração)
12. [Problemas e soluções](#12-problemas-e-soluções)

---

## 1. Como o DocBridge funciona

Você descreve num **arquivo CSV** quais arquivos enviar e em qual pasta cada
um deve ficar. O DocBridge então:

1. cria no GED do Fluig **uma pasta para cada valor da coluna de pasta** (por
   exemplo, um código de cliente, de contrato ou de fornecedor), dentro de
   uma pasta de destino que você escolhe;
2. **envia e publica** cada arquivo na pasta certa;
3. se você quiser, **ajusta as propriedades** de cada documento (tipo,
   assunto, palavras-chave, validade etc.);
4. **registra tudo num projeto local**, para retomar uma carga interrompida
   sem duplicar documentos e para emitir relatórios depois.

O trabalho segue **7 etapas**, numeradas na coluna da esquerda da janela. O
botão **Avançar ▶** só fica disponível quando a etapa atual está completa.
Etapas que ainda não fazem sentido aparecem em cinza.

> Em algumas telas, a chave da pasta aparece com o nome **"fornecedor"**,
> como em "Fornecedor (piloto)". Nesses lugares, "fornecedor" quer dizer
> simplesmente **o valor da coluna de pasta**, seja ele qual for.

## 2. Preparação

### 2.1 Baixar e abrir o programa

1. Baixe o pacote do seu sistema na página de
   [Releases](https://github.com/evaldomaciel/DocBridge/releases) do repositório:
   - Windows 10/11: `DocBridge-<versão>-windows-x64.zip`
   - Linux: `DocBridge-<versão>-linux-x64.tar.gz`
2. Descompacte numa pasta local. **Não é preciso instalar nada.**
3. Abra o programa:
   - **Windows:** `DocBridge\DocBridge.exe`. Se aparecer o aviso "O Windows
     protegeu o computador", clique em **Mais informações → Executar assim
     mesmo**. O aviso aparece porque o executável não tem assinatura digital.
   - **Linux:** `./DocBridge/DocBridge`. Se faltar alguma biblioteca do Qt:
     `sudo apt install libegl1 libxkbcommon-x11-0 libxcb-cursor0`.

Mantenha o executável junto da pasta `_internal`. Copiar só o executável
não funciona.

### 2.2 Pedir o acesso ao administrador do Fluig

O DocBridge se conecta ao Fluig com **OAuth 1.0**. Peça ao administrador:

1. Um **usuário de integração** dedicado à carga, com permissão de gravação
   na pasta de destino. Evite usar o usuário administrador.
2. Em **Painel de Controle → OAuth Provider**: o cadastro de um aplicativo,
   com a **Consumer key** e o **Consumer secret**.
3. Em **Painel de Controle → OAuth Aplicativos** (ou "Usuário aplicativo"):
   o **Token** e o **Token secret** do usuário de integração.

Guarde as quatro chaves com segurança, porque elas dão acesso ao GED.

### 2.3 Escolher e preparar a pasta de destino

1. No GED do Fluig, escolha (ou crie) a pasta onde as novas pastas serão
   criadas.
2. Abra as **Propriedades** dessa pasta e anote o **código (id)**. O número
   também aparece na barra de endereço do navegador quando a pasta está
   aberta.
3. **Configure a segurança dessa pasta antes da carga.** As pastas criadas
   pelo DocBridge herdam a segurança dela. Ajustar depois significa mexer em
   cada pasta criada.

### 2.4 Montar o CSV

O CSV precisa ter **cabeçalho**. Os nomes das colunas são livres, porque na
etapa 2 você indica qual coluna faz cada papel. Para começar de um arquivo
pronto, use o botão **Gerar modelo de CSV…** na etapa 2 (separador `;`,
UTF-8).

| Papel | Obrigatório | Exemplo de coluna | O que é |
|---|---|---|---|
| Pasta | Sim | `pasta` | Nome da pasta no GED. Cada valor diferente vira uma pasta |
| Caminho do arquivo | Sim | `caminho_arquivo` | Caminho completo do arquivo na origem |
| Nome do arquivo | Sim | `nome_arquivo` | Nome com que o documento será publicado |
| Id de origem | Não | `id_origem` | Identificador no sistema de origem, para rastreio |
| Tamanho esperado | Não | `tamanho_arquivo` | Em bytes. Confere se o arquivo em disco está inteiro |
| Data de expiração | Não | `data_expiracao` | Só é aplicada com a edição após publicar ligada |

Você pode incluir **outras colunas** (como `categoria` no exemplo abaixo).
Elas servem para as regras de classificação (etapa 3) e podem sair no
relatório de vínculo (etapa 7).

Exemplo:

```csv
pasta;caminho_arquivo;nome_arquivo;categoria;id_origem
01234567000100;C:\Cargas\origem\0001.pdf;contrato-social.pdf;contrato;ORI-1001
01234567000100;C:\Cargas\origem\0002.pdf;certidao-negativa.pdf;certidao;ORI-1002
98765432000199;C:\Cargas\origem\0003.pdf;nota-fiscal-3310.pdf;nota;ORI-2002
```

Cuidados:

- **O Excel apaga zeros à esquerda.** `01234567000100` vira
  `1234567000100`, e a pasta seria criada com o nome errado. A validação
  avisa quando isso parece ter acontecido, mas o melhor é editar o CSV num
  editor de texto.
- O caminho precisa valer **na máquina que vai executar a carga**. Um caminho
  de rede `\\servidor-origem\Arquivos\...` só funciona no Windows. No Linux,
  use o ponto de montagem (`/mnt/...`), lembrando que lá maiúsculas e
  minúsculas fazem diferença.
- Datas aceitam `dd/mm/aaaa` ou `aaaa-mm-dd`.

## 3. Abrir o DocBridge e criar um projeto

![Tela inicial do DocBridge](imagens/00-inicio.png)

Cada **projeto** é um arquivo `.db` que guarda o endereço do Fluig, as
configurações e o histórico de todas as cargas. Normalmente se usa um
projeto por cliente e ambiente (homologação, produção).

- **Novo projeto…** cria o arquivo. Escolha uma pasta **num disco local**.
  O DocBridge recusa projetos em compartilhamentos de rede, porque o banco
  pode se corromper.
- **Abrir projeto…** continua um projeto existente. Os últimos projetos
  usados também ficam em **Projeto → Projetos recentes**.

Ao lado do `.db`, o DocBridge cria as pastas `logs` e `relatorios`. Esse
conjunto contém nomes de pastas e de arquivos. Trate-o como dado interno.

## 4. Etapa 1: Conexão

![Etapa 1 — Conexão preenchida e testada](imagens/01-conexao-testada.png)

1. Em **Host do Fluig**, informe o endereço completo, como
   `https://fluig.example.com`.
2. Preencha **Consumer key**, **Consumer secret**, **Token** e
   **Token secret**.
3. Escolha onde as chaves ficam guardadas:
   - **Lembrar credenciais** desmarcado: as chaves ficam só na memória e
     serão pedidas de novo na próxima vez que o projeto for aberto.
   - **Lembrar credenciais** marcado: as chaves vão para o **cofre do sistema
     operacional** (Gerenciador de Credenciais no Windows; GNOME Keyring ou
     KWallet no Linux). **Esquecer credenciais** apaga as chaves do cofre.

   Em nenhum dos casos as chaves são gravadas no projeto, nos logs ou em
   arquivos.
4. Clique em **Testar conexão**. Se der certo, aparecem:
   - **Conexão OK**;
   - quantos tipos de documento e assuntos foram encontrados (usados na
     etapa 3);
   - a **diferença de relógio** entre esta máquina e o servidor. O OAuth
     falha se o relógio estiver muito errado.
5. Se precisar, ajuste os **Parâmetros do ambiente**, que valem só para este
   projeto:

| Parâmetro | Padrão | Para que serve |
|---|---|---|
| Limite por arquivo | 200 MB | Arquivos maiores são rejeitados na validação |
| Workers (padrão) | 2 | Quantos envios simultâneos |
| Tentativas | 5 | Quantas vezes repetir um envio que falhou por rede |
| Itens por página | 1000 | Tamanho das listagens feitas no Fluig |
| Falhas seguidas para pausar | 20 | Interrompe a carga se o servidor parecer fora do ar |

6. Clique em **Avançar ▶**.

## 5. Etapa 2: Importar CSV

![Etapa 2 — Pasta de destino verificada e CSV carregado](imagens/02-importar-csv.png)

1. Em **Pasta de destino (id)**, digite o id anotado na preparação e clique
   em **Verificar**. O DocBridge confirma que a pasta existe, que o usuário
   tem acesso a ela e quantos documentos ela já tem. **O Fluig não informa o
   nome da pasta por esse caminho, então confira no GED que o id é o da pasta
   certa.**
2. Em **CSV com cabeçalho**, clique em **Escolher…** e selecione o arquivo.
   O DocBridge detecta sozinho o separador e a codificação e mostra as
   primeiras linhas.
3. Em **Papel de cada coluna**, confira qual coluna faz cada papel. Os papéis
   obrigatórios estão marcados com `*`. Quando os nomes das colunas são os do
   modelo, o DocBridge já os preenche sozinho.
4. Clique em **Avançar ▶**.

## 6. Etapa 3: Propriedades dos documentos

![Etapa 3 — Edição após publicar e uma regra de classificação](imagens/03-propriedades.png)

### Editar ou não os documentos

- **Editar documento após publicar desmarcado:** os documentos ficam com as
  propriedades padrão do Fluig. É o modo mais rápido.
- **Marcado:** depois de publicar, o DocBridge faz uma segunda chamada para
  gravar tipo de documento, assunto, comentário, descrição da versão,
  palavras-chave e datas de validade e expiração. A tela mostra quanto tempo
  isso acrescenta à carga. **Campo em branco não é enviado.**

Os valores do quadro **Parâmetros da carga** valem para todos os documentos.

### Regras de classificação (de-para)

Use as regras para dar valores diferentes conforme uma coluna do CSV. No
exemplo da imagem, todo documento com `categoria` = `contrato` recebe o tipo
de documento **Contratos**, e os demais ficam com **Financeiro**.

1. Na linha de baixo, escolha a **coluna do CSV**, digite o **valor** a
   comparar, escolha o **atributo** e o **novo valor**.
2. Clique em **Adicionar**.
3. Para cada atributo, vale **a primeira regra que combinar**. Use **Subir**
   e **Descer** para mudar a ordem, e **Remover** para apagar.

Ao clicar em **Avançar ▶**, o CSV é importado para o projeto. Nada é enviado
ao Fluig ainda.

## 7. Etapa 4: Validação

![Etapa 4 — Totais, simulação e situação de cada linha](imagens/04-validacao.png)

Esta etapa confere cada linha **sem gravar nada no Fluig**:

- **Totais:** linhas, aceitas, rejeitadas, renomeadas e conflitos.
- **Regras:** quantas linhas cada regra de classificação atingiu.
- **Simulação:** quantos arquivos, o volume, quantas pastas e o tempo
  estimado com e sem edição.

Situações possíveis de cada linha:

| Situação | Significado |
|---|---|
| **Aceita** | Será enviada |
| **Rejeitada** | Não será enviada. A coluna **Motivo** diz por quê: documento não encontrado, acima do limite, tamanho diferente do esperado, pasta vazia, data inválida, linha repetida |
| **Renomeada** | Outro arquivo com o mesmo nome vai para a mesma pasta. Este recebe o sufixo `(2)`, `(3)`… (na imagem, `Contrato-Social (2).pdf`) |
| **Aviso** | Por exemplo, uma pasta que parece ter perdido o zero à esquerda |

Use o filtro (**Todas as linhas**) e a busca para achar linhas específicas.
**Exportar rejeitados…** gera um CSV para você corrigir e importar depois.
**Rejeitados não impedem a carga dos demais.**

Clique em **Avançar ▶**. Se houver conflitos, você vai para a etapa 5. Se
não houver, vai direto para a etapa 6.

## 8. Etapa 5: Conflitos (cargas complementares)

![Etapa 5 — Decisão de conflitos](imagens/05-conflitos.png)

Esta etapa só aparece quando um arquivo do CSV novo tem **o mesmo nome de um
documento já enviado** para a mesma pasta numa carga anterior do projeto.
Para cada linha, escolha:

- **Substituir:** envia o novo e depois remove o antigo no Fluig. O antigo
  vai para a lixeira do Fluig e ocupa espaço até a lixeira ser esvaziada.
- **Acrescentar:** envia o novo com sufixo `(2)`, `(3)`… e mantém o antigo.

Os botões **…selecionados** agem sobre as linhas marcadas na tabela. Os
botões **…todos (do filtro)** agem sobre todas as linhas que aparecem com o
filtro atual. O contador no rodapé mostra quantas linhas já têm decisão.
**Só é possível avançar quando todas tiverem uma ação.**

## 9. Etapa 6: Execução

![Etapa 6 — Pronto para iniciar](imagens/06-execucao-pronta.png)

### Opções desta execução

| Opção | Para que serve |
|---|---|
| **Workers** | Quantos envios simultâneos. Comece com 2 e aumente se o servidor responder bem |
| **Limite de arquivos (piloto)** | Envia só os primeiros N arquivos, para conferir o resultado no GED antes da carga completa |
| **Fornecedor (piloto)** | Envia só os arquivos de uma pasta (um valor da coluna de pasta) |
| **Parar às** | Horário em que a carga para sozinha, por exemplo no fim da janela de manutenção |

### Rodar a carga

1. Clique em **Iniciar**. O DocBridge mostra um resumo e pede confirmação.
2. Acompanhe a barra de progresso, os contadores (enviados, falhas,
   pendentes, volume, velocidade e previsão de término) e o log:

![Etapa 6 — Carga em andamento](imagens/06-execucao-andamento.png)

3. Durante a carga:
   - **Pausar / Retomar** suspende sem perder nada.
   - **Parar** deixa terminar os envios em andamento e encerra de forma
     segura. Fechar a janela durante a carga faz a mesma coisa.
4. A carga também é interrompida sozinha em dois casos: depois de muitas
   falhas seguidas (servidor fora do ar, por exemplo) e se a credencial for
   recusada (HTTP 401). Resolva a causa e clique em **Iniciar** de novo.

![Etapa 6 — Carga concluída](imagens/06-execucao-concluida.png)

Ao terminar, um resumo da execução é gravado na pasta `relatorios`.

> **Carga interrompida?** Por queda de energia, falha de rede ou **Parar**:
> abra o projeto e clique em **Iniciar** de novo. O DocBridge confere no
> Fluig o que já foi enviado e **não duplica documentos**.

## 10. Etapa 7: Histórico e relatórios

![Etapa 7 — Histórico das cargas do projeto](imagens/07-historico.png)

A tabela de cima lista as cargas do projeto, da mais recente para a mais
antiga, com quantas linhas foram enviadas, quantas estão pendentes, quantas
falharam e quantas foram rejeitadas. Embaixo, a aba **Eventos** mostra o log
da carga selecionada, com filtro por nível.

| Botão | O que faz |
|---|---|
| **Continuar / reprocessar falhas** | Volta para a etapa 6 com a carga selecionada, para enviar os pendentes e tentar de novo os que falharam |
| **Exportar relatório…** | Gera o relatório escolhido na lista: rejeitados, renomeados, falhas e edições pendentes, substituídos ou remoções pendentes |
| **Resumo da última execução** | Grava o resumo em texto |
| **Exportar vínculo RM…** | Gera um CSV com o `documentId` de cada documento e a pasta dele, para integrar com o sistema de destino. Pode incluir colunas extras do CSV original |
| **Reconciliar** | Lista o conteúdo das pastas no Fluig e compara com o projeto |

### Reconciliação

![Etapa 7 — Reconciliação encontrando um documento que falta no Fluig](imagens/07-reconciliacao.png)

A reconciliação mostra as diferenças entre o que o projeto registrou e o que
está de fato no GED. Por exemplo, `FALTA_NO_FLUIG` aparece quando um
documento enviado foi apagado depois, direto no Fluig. Use **Exportar
divergências…** para guardar o resultado.

## 11. Roteiro recomendado para uma migração

1. Criar o projeto, preencher a conexão e testar (etapa 1).
2. Configurar a segurança da pasta de destino no Fluig.
3. Se existir um ambiente de **homologação**, fazer a carga completa nele
   primeiro.
4. Em produção, fazer um **piloto** com poucos arquivos ou uma só pasta
   (etapa 6). Conferir no GED o nome, o tipo, a segurança e a versão dos
   documentos. Testar a retomada: clicar em **Parar** no meio e depois em
   **Iniciar** de novo.
5. Ajustar os workers e rodar a carga completa, dividida em janelas de
   horário se for preciso (**Parar às**).
6. No fim, rodar **Reconciliar**, exportar o **vínculo**, e arquivar o `.db`,
   os `logs` e os `relatorios` como evidência da migração.

## 12. Problemas e soluções

| Situação | O que fazer |
|---|---|
| Teste de conexão falha com 401 | Confira as quatro chaves e o relógio da máquina (data, hora e fuso) |
| **Verificar** não encontra a pasta | Confira o id no GED e se o usuário de integração tem acesso a ela |
| Documento não encontrado | Confira o caminho e o acesso ao compartilhamento. Corrija o CSV e importe de novo |
| Acima do limite | Reduza o arquivo ou, se o Fluig aceitar, aumente o limite na etapa 1 |
| Zero à esquerda perdido | Refaça o CSV sem passar pelo Excel |
| Falha de rede ou tempo esgotado | Etapa 7 → **Continuar / reprocessar falhas** |
| Carga pausou por falhas seguidas | Veja o log, resolva a causa (servidor, rede) e clique em **Iniciar** |
| Edição pendente | O documento foi publicado, mas as propriedades não. Reprocessar refaz só a edição |
| Remoção pendente | Numa substituição, o documento antigo não foi removido. Remova pelo GED ou reprocesse |
| Linux: erro de biblioteca do Qt ao abrir | `sudo apt install libegl1 libxkbcommon-x11-0 libxcb-cursor0` |

Para pedir ajuda, rode o autodiagnóstico e anexe o relatório numa
[issue](https://github.com/evaldomaciel/DocBridge/issues/new/choose):

```bash
DocBridge --diagnostico diagnostico.txt
```

O relatório não contém credenciais nem dados dos seus projetos.

---

<sub>As imagens deste manual são geradas pelo script
[scripts/capturas_manual.py](../../scripts/capturas_manual.py), com o Fluig
simulado dos testes e dados fictícios. Rode o script de novo sempre que uma
tela mudar.</sub>
