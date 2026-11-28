# Manual do usuário — DocBridge

O DocBridge envia documentos em massa para o GED do TOTVS Fluig a partir de um
arquivo CSV. Ele cria uma pasta por fornecedor (ou por qualquer chave que você
escolher), publica cada arquivo, pode ajustar as propriedades dos documentos e
guarda tudo num banco local, para retomar uma carga interrompida sem duplicar
documentos.

O trabalho segue 7 etapas, numeradas na coluna da esquerda da janela. O botão
**Avançar** só fica habilitado quando a etapa atual está completa.

## Antes de começar

### Onde guardar o projeto

Cada projeto é um arquivo `.db` (banco SQLite). Ao lado dele o DocBridge cria
as pastas `logs` e `relatorios`.

- Guarde o projeto num **disco local** da máquina que vai executar a carga.
  Em compartilhamento de rede o banco corrompe — o DocBridge recusa abrir
  projetos em caminhos de rede.
- O banco e os relatórios contêm CNPJ, nomes de fornecedores e de arquivos.
  Trate-os como dados internos: não publique em repositórios nem envie por
  e-mail sem necessidade.
- Use uma máquina **no cabo de rede** e desligue a hibernação durante a carga.

### Criar o aplicativo OAuth no Fluig

O DocBridge se conecta ao Fluig com OAuth 1.0. Peça ao administrador do Fluig:

1. Criar (ou indicar) um **usuário de integração** dedicado à carga, com
   permissão de gravação na pasta de destino. Evite usar o usuário
   administrador.
2. Em **Painel de Controle → OAuth Provider**, cadastrar um provedor/aplicativo
   e anotar a **Consumer key** e o **Consumer secret**.
3. Em **Painel de Controle → OAuth Aplicativos** (ou "Usuário aplicativo"),
   gerar o **Token** e o **Token secret** para o usuário de integração.

As quatro chaves são usadas na Tela 1. Elas nunca são gravadas no projeto, nos
logs ou em arquivos de configuração.

### Achar o id da pasta de destino

1. No GED do Fluig, navegue até a pasta onde as pastas dos fornecedores serão
   criadas.
2. Abra as **Propriedades** da pasta: o número exibido como código/id é o
   valor pedido. Ele também aparece na barra de endereço do navegador quando a
   pasta está aberta.
3. **Configure a segurança dessa pasta antes da carga.** As pastas criadas
   herdam a segurança dela — ajustar depois exige mexer em milhares de pastas.

### Montar o CSV

O CSV precisa ter **cabeçalho**. Os nomes das colunas são livres: na Tela 2
você diz qual coluna faz cada papel. Use **Gerar modelo de CSV…** para começar
de um arquivo pronto (separador `;`, UTF-8).

| Papel | Obrigatório | Exemplo de coluna | O que é |
|---|---|---|---|
| Pasta | Sim | `pasta` | Nome da pasta no GED (ex.: CNPJ). Uma pasta por valor distinto |
| Caminho do arquivo | Sim | `caminho_arquivo` | Caminho completo do arquivo na origem |
| Nome do arquivo | Sim | `nome_arquivo` | Nome com que o documento será publicado |
| Id de origem | Não | `id_origem` | Identificador no sistema de origem, para rastreio |
| Tamanho esperado | Não | `tamanho_arquivo` | Em bytes; confere se o arquivo em disco está inteiro |
| Data de expiração | Não | `data_expiracao` | Só é aplicada com a edição após publicar ligada |

Cuidados:

- **Excel apaga zeros à esquerda.** `01234567000100` vira `1234567000100` e a
  pasta seria criada com o nome errado. A validação avisa quando isso parece
  ter acontecido. Prefira editar o CSV num editor de texto.
- O caminho precisa valer **na máquina que executa a carga**. Um caminho
  `\\servidor-origem\Arquivos\...` só funciona no Windows; no Linux use o
  ponto de montagem (`/mnt/...`). No Linux, maiúsculas e minúsculas contam.
- Datas aceitam `dd/mm/aaaa` ou `aaaa-mm-dd`.

## Tela 1 — Conexão

- **Host do Fluig:** endereço completo, ex.: `https://fluig.example.com`.
- **Consumer key / Consumer secret / Token / Token secret:** as chaves do
  aplicativo OAuth.
- **Lembrar credenciais:** desmarcada, as chaves ficam só na memória e são
  pedidas de novo a cada abertura do projeto. Marcada, ficam no **cofre do
  sistema operacional** (Gerenciador de Credenciais no Windows; GNOME Keyring
  ou KWallet no Linux). **Esquecer credenciais** apaga do cofre.
- **Parâmetros do ambiente:** limite por arquivo (padrão 200 MB), workers,
  tentativas, itens por página e falhas seguidas para pausar. Valem só para
  este projeto.
- **Testar conexão** confere o acesso, compara o relógio da máquina com o do
  servidor (OAuth falha com relógio errado) e carrega as listas de tipos de
  documento e assuntos.

## Tela 2 — Importar CSV

1. **Pasta de destino (id):** informe o id e clique em **Verificar**. O botão
   confirma que a pasta existe e que o usuário tem acesso a ela, e mostra
   quantos documentos ela já tem. O Fluig não devolve o nome da pasta por
   esse caminho, então **confira o id no GED** antes de continuar.
2. **Escolher…** o CSV. O DocBridge detecta separador e codificação e mostra
   as primeiras linhas.
3. Em **Papel de cada coluna**, escolha a coluna de cada papel. Os
   obrigatórios estão marcados com `*`.

## Tela 3 — Propriedades dos documentos

- **Editar documento após publicar** desmarcado: os documentos ficam com as
  propriedades padrão do Fluig. É o modo mais rápido.
- Marcado: cada documento recebe uma segunda requisição para gravar tipo de
  documento, assunto, comentário, descrição da versão, palavras-chave e datas
  de validade/expiração. A tela mostra quanto tempo isso acrescenta à carga.
  Campo deixado em branco não é enviado.
- **Regras de classificação:** troque um valor conforme uma coluna do CSV
  (ex.: se `categoria` = `contrato`, assunto = "Contratos"). Para cada
  atributo vale a **primeira** regra que bater; use **Subir/Descer** para
  ordenar.

Ao clicar em **Avançar**, o CSV é importado para o projeto.

## Tela 4 — Validação

Nada é enviado ainda. A tela mostra os totais e uma linha por arquivo:

- **Rejeitado:** não será enviado. Motivos comuns: documento não encontrado,
  acima do limite de tamanho, tamanho diferente do esperado, pasta vazia,
  data inválida, linha repetida no CSV.
- **Renomeado:** outro arquivo com o mesmo nome vai para a mesma pasta; este
  recebe o sufixo `(2)`, `(3)`…
- **Aviso:** ex.: CNPJ que parece ter perdido o zero à esquerda.

Use **Exportar rejeitados…** para corrigir o CSV e importá-lo de novo depois.
Rejeitados não impedem a carga dos demais.

## Tela 5 — Conflitos

Só aparece em cargas incrementais, quando um arquivo do CSV novo tem o mesmo
nome de um documento **já enviado** para a mesma pasta. Para cada linha:

- **Substituir:** envia o novo e depois remove o antigo no Fluig.
- **Acrescentar:** envia o novo com sufixo `(n)` e mantém o antigo.

Os botões agem sobre as linhas selecionadas ou sobre todas as do filtro. Só é
possível avançar depois de decidir todas.

## Tela 6 — Execução

- **Workers:** quantos envios simultâneos. Comece com 2 e aumente se o
  servidor responder bem.
- **Limite de arquivos (piloto)** e **Fornecedor (piloto):** enviam só uma
  parte, para conferir o resultado no GED antes da carga completa.
- **Parar às:** horário em que a carga para sozinha, ex.: fim da janela de
  manutenção.
- **Iniciar** mostra um resumo e pede confirmação.
- **Pausar/Retomar** suspende sem perder nada. **Parar** termina os envios em
  andamento e encerra limpo. Fechar a janela durante a carga também para
  limpo.
- A carga é interrompida sozinha depois de muitas falhas seguidas (ex.:
  servidor fora do ar; o número é configurado na Tela 1) e em caso de
  credencial recusada (401). Resolva a causa e clique em **Iniciar** de novo.

Ao terminar, um resumo da execução é gravado em `relatorios`. Se a carga for
interrompida (queda de energia, rede, Parar), basta abrir o projeto e iniciar
de novo: o DocBridge confere no Fluig o que já foi enviado e **não duplica**.

## Tela 7 — Histórico e relatórios

- Lista as cargas do projeto, da mais recente para a mais antiga, com o estado
  de cada uma, e os eventos da carga selecionada (filtráveis por nível).
- **Continuar / reprocessar falhas:** volta para a Tela 6 com a carga
  selecionada, para enviar os pendentes e tentar de novo os que falharam.
- **Exportar relatório…:** rejeitados, renomeados, falhas e edições pendentes,
  substituídos, remoções pendentes.
- **Exportar vínculo RM…:** CSV com o `documentId` de cada documento e a sua
  pasta, para integrar com o sistema de destino. Pode incluir colunas extras
  do CSV original.
- **Resumo da última execução:** grava o resumo em texto.
- **Reconciliar:** lista o conteúdo das pastas no Fluig e compara com o
  projeto (documento que falta no Fluig, documento a mais etc.).
  **Exportar divergências…** salva o resultado.

## O que fazer com rejeitados e falhas

| Situação | O que fazer |
|---|---|
| Documento não encontrado | Confira o caminho e o acesso ao compartilhamento; corrija o CSV e importe de novo |
| Acima do limite | Reduza o arquivo ou, se o Fluig aceitar, aumente o limite na Tela 1 |
| Zero à esquerda perdido | Refaça o CSV sem passar pelo Excel |
| Falha de rede ou tempo esgotado | Tela 7 → **Continuar / reprocessar falhas** |
| Credencial recusada (401) | Confira as chaves e o relógio da máquina na Tela 1 |
| Edição pendente | O documento foi publicado mas as propriedades não; reprocessar refaz só a edição |
| Remoção pendente | Na substituição, o antigo não foi removido; remova pelo GED ou reprocesse |

## Roteiro recomendado

1. Criar o projeto, preencher a conexão e testar (Tela 1).
2. Configurar a segurança da pasta de destino no Fluig.
3. Se existir, validar antes num ambiente de homologação.
4. Fazer um **piloto** em produção (poucos fornecedores), conferir no GED
   (nome, tipo, segurança, versão) e testar a retomada parando no meio.
5. Ajustar os workers e rodar a carga completa, em janelas se preciso.
6. Reconciliar, exportar o vínculo e arquivar o banco e os logs como
   evidência.

## Primeira execução

- **Windows:** o SmartScreen pode mostrar "O Windows protegeu o computador",
  porque o executável não tem assinatura digital. Clique em
  **Mais informações → Executar assim mesmo**.
- **Linux:** descompacte, dê permissão (`chmod +x DocBridge`) e execute.
  Algumas distribuições precisam de bibliotecas do Qt, ex.:
  `sudo apt install libxcb-cursor0 libegl1`.
- Mantenha o executável junto da pasta `_internal`: copiar só o executável
  não funciona.
