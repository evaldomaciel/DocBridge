# DocBridge

**Mass Document Migration Tool for TOTVS Fluig** · Open Source

Ferramenta desktop para migração, importação e carga em massa de documentos
para o TOTVS Fluig, permitindo transportar arquivos de diferentes sistemas de
origem, associar metadados, organizar documentos e acompanhar o processamento
das cargas.

`Document Migration` · `Bulk Upload` · `Metadata Mapping` · `TOTVS Fluig API`

Em resumo: a partir de um CSV, o DocBridge cria uma pasta por fornecedor (ou
outra chave escolhida), envia e publica os arquivos via API REST,
opcionalmente edita as propriedades de cada documento, permite **cargas
incrementais** (novos CSVs) e exporta o vínculo `documentId` ↔ pasta para
integração com outros sistemas (ex.: RM). Não é amarrado a um cliente.

Os números e exemplos deste documento vêm do **projeto de referência** que
originou a ferramenta (50.765 documentos, 28,5 GB, 8.793 fornecedores).

> Status: **especificação aprovada** (27/11/2026) — pronta para o plano de
> implementação. Todos os endpoints usados foram testados — ver [Apêndice — Referência da API do Fluig](#apêndice--referência-da-api-do-fluig).

## Requisitos

### Funcionais

| Id | Requisito | Como o desenho atende |
|---|---|---|
| RF01 | Carregar CSV | Tela 2: CSV com cabeçalho obrigatório, prévia e escolha da coluna de cada papel (seção 4) |
| RF02 | Gerar modelo de CSV para importar | Tela 2: botão **"Gerar modelo de CSV"** — salva um CSV (`;`, UTF-8 com BOM) com o cabeçalho sugerido e uma linha de exemplo: `pasta;caminho_arquivo;nome_arquivo;id_origem;tamanho_arquivo;data_expiracao`. As três primeiras colunas são obrigatórias; as demais, opcionais. Colunas extras (ex.: usadas em regras de classificação) são permitidas |
| RF03 | Opção de atualizar ou não os dados dos documentos enviados, com aviso de que a edição faz duas requisições seguidas por arquivo | Tela 3: caixa "Editar documento após publicar". Ao marcar, aviso: *"Com a edição ligada, cada arquivo exige duas requisições seguidas ao Fluig (envio + edição). O tempo estimado da carga passa de X para Y."* (seção 5, "Edição após publicar") |
| RF04 | De/para de tipo de documento | Tela 3: regras de classificação — coluna do CSV = valor → Tipo de documento = valor da lista do Fluig (também vale para os demais atributos) |
| RF05 | Configuração da autenticação OAuth 1.0 | Tela 1: host, consumer key/secret, token/secret, botão "Testar conexão" (seção 10) |
| RF06 | Validação de conflitos | Tela 4 (nomes duplicados no mesmo fornecedor → sufixo) e tela 5 (arquivo já enviado em carga anterior → substituir/acrescentar) |
| RF07 | Registro de importações | Tabela `carga` (arquivo, data, usuário, mapeamento, opções, pasta de destino), eventos e resultado por arquivo; tela 7 |
| RF08 | Continuar o processo de onde parou em caso de falha | Banco de controle com estado por arquivo; reabrir a carga e clicar Iniciar retoma só o que falta, sem duplicar (seção 6) |
| RF09 | Parâmetro com o id da pasta de destino, conhecido pelo usuário | Tela 2: campo **"Pasta de destino (id)"** por carga, com botão "Verificar" que busca a pasta no Fluig e mostra o nome e o caminho dela antes de continuar; ajuda na tela explicando onde ver o id no Fluig. Gravado em `carga.pasta_destino_id` |
| RF10 | Projetos separados | Menu **Projeto → Novo / Abrir**: cada projeto (cliente, ambiente) tem seu próprio banco de controle (`.db`), com host, pasta de destino padrão e histórico de cargas. Cargas de projetos diferentes nunca se misturam |
| RF11 | Testar conexão | Tela 1: confere OAuth, diferença de relógio com o servidor, acesso aos endpoints usados (inclusive os internos `/ecm/api/rest/...`) e às listas de tipos e assuntos |
| RF12 | Carga piloto | Tela 6: limite de N arquivos e/ou um fornecedor específico, para medir tempo e conferir o resultado no GED antes da carga completa |
| RF13 | Simulação (sem gravar no Fluig) | Importar + validar + conflitos + estimativa de tempo e volume, sem nenhuma requisição de escrita |
| RF14 | Pausar, parar e horário de parada | Tela 6: Pausar/Retomar, Parar (termina os envios em andamento) e "parar às HH:MM" |
| RF15 | Reprocessar falhas | Tela 7: reenviar só os arquivos em `FALHA` / `EDICAO_PENDENTE` de uma carga, sem reimportar o CSV |
| RF16 | Relatórios exportáveis | Rejeitados, renomeados por duplicidade, substituídos, remoções pendentes e resumo da carga — em CSV (`;`, UTF-8 com BOM) |
| RF17 | Exportar vínculo `documentId` ↔ chave da pasta | Tela 7: CSV com pasta, nome do arquivo, id de origem, `documentId`, versão e data de envio, para integração com outros sistemas (ex.: RM) — seção 9 |
| RF18 | Reconciliar | Tela 7: compara o banco com o conteúdo das pastas no Fluig e lista o que falta ou sobra |

### Não funcionais

| Id | Requisito | Como o desenho atende |
|---|---|---|
| RNF01 | Telas bem detalhadas para o usuário | Cada campo com rótulo, texto de ajuda e dica (tooltip); mensagens de erro dizendo o que fazer; resumo antes de cada ação que grava no Fluig |
| RNF02 | Tela se adequa à resolução do monitor | Layouts do Qt sem posições fixas; suporte a alta densidade (DPI) do sistema; tabelas com rolagem; mínimo suportado 1366×768 |
| RNF03 | Intuitiva | Fluxo em etapas numeradas (1 → 7), botão "Avançar" só habilitado quando a etapa está completa, valores padrão sensatos |
| RNF04 | Documentação de apoio | Manual do usuário (passo a passo das 7 telas, como criar o aplicativo OAuth no Fluig, como achar o id da pasta, como montar o CSV, o que fazer com rejeitados/falhas) acessível pelo menu Ajuda, além desta especificação técnica |
| RNF05 | Executável, sem instalação | PyInstaller no modo **pasta**: um `.zip` por sistema que o usuário descompacta e roda — no Windows, `DocBridge.exe` + pasta `_internal` com as bibliotecas; no Linux, o binário `DocBridge` + `_internal`. Sem Python instalado e sem privilégio de administrador. Arquivo único **não** é usado (abre mais devagar e aciona mais antivírus) |
| RNF06 | Credenciais OAuth não armazenadas na aplicação | Nada de credencial no código, no executável, no banco, nos logs ou em arquivo de configuração. Opção **"Lembrar credenciais"** guarda no cofre do sistema operacional, fora da aplicação (P35, seção 10) |
| RNF07 | Arquitetura para Windows e Linux | Python + PySide6 rodam nos dois; caminhos tratados com `pathlib`; nenhuma dependência exclusiva do Windows. **macOS fora do escopo**: app sem assinatura/notarização da Apple é bloqueado pelo Gatekeeper. Ver "Multiplataforma" abaixo |
| RNF08 | Parâmetros do ambiente configuráveis, sem recompilar | Limite de tamanho por arquivo (200 MB no projeto de referência), workers, tentativas e intervalo de retry, `pageSize` das listagens — por projeto, porque cada ambiente Fluig pode ser diferente |
| RNF09 | Desempenho e memória | Envio em *streaming* (arquivo de 200 MB não é carregado na memória); workers configuráveis; tela continua respondendo durante a carga; CSV de 100 mil linhas importado em poucos minutos |
| RNF10 | Confiabilidade: nunca duplicar | Estado gravado por arquivo antes e depois de cada requisição; retomada confere no Fluig antes de reenviar; queda de energia ou de rede não gera documento duplicado (seção 6) |
| RNF11 | Rastreabilidade | Cada carga registra usuário do sistema operacional, máquina, data, arquivo CSV (com hash), opções e resultado de cada arquivo |
| RNF12 | Segurança da comunicação e dos dados | HTTPS com verificação de certificado sempre ligada; logs sem segredos; banco e relatórios ficam na máquina do usuário (contêm CNPJ, razão social e nomes de arquivos — podem incluir dados pessoais, ex.: "RG CPF"), fora de repositórios |
| RNF13 | Manutenibilidade | Núcleo (CSV, banco, cliente da API, regras) separado da interface e coberto por testes automatizados; cada endpoint do Fluig isolado num único módulo — os internos (`/ecm/api/rest/...`) podem mudar numa atualização do Fluig |
| RNF14 | Idioma | Interface, mensagens e manual em português do Brasil |

### Multiplataforma — Windows e Linux

| | Windows 10/11 | Linux |
|---|---|---|
| Entrega | `.zip` com `DocBridge.exe` + `_internal\` | `.zip` (ou `.tar.gz`) com `DocBridge` + `_internal/`; opcionalmente AppImage |
| Onde gerar | Numa máquina Windows | Na distribuição **mais antiga** a atender (o binário depende da versão da glibc: gerado no Ubuntu 22.04 roda no 24.04, o contrário não) |
| Primeira execução | SmartScreen pode avisar "O Windows protegeu o computador" (exe sem assinatura digital) → "Mais informações" → "Executar assim mesmo" | `chmod +x DocBridge`; algumas distribuições precisam de pacotes do Qt (ex.: `libxcb-cursor0`) — listar no manual |
| "Lembrar credenciais" | Gerenciador de Credenciais do Windows | Secret Service (GNOME Keyring) ou KWallet |
| Tamanho aproximado | 80–120 MB descompactado (50–70 MB o `.zip`) | Parecido |

- **Executável:** o PyInstaller não gera executável de outro sistema — cada
  um é gerado no próprio sistema (automatizável em integração contínua).
- **Antivírus:** executáveis do PyInstaller às vezes geram falso positivo. Se
  acontecer no piloto, alternativas: assinatura digital do `.exe` ou trocar o
  empacotamento para Nuitka (seção 3).
- **Caminhos dos arquivos:** um CSV com `\\servidor\Arquivos\...` só funciona no
  Windows; no Linux o compartilhamento é montado em outro caminho
  (`/mnt/...`). O CSV precisa trazer o caminho válido no sistema onde a carga
  vai rodar — a aplicação não converte caminhos (P13, P36).
- **Maiúsculas/minúsculas:** no Linux o sistema de arquivos diferencia
  `Contrato.PDF` de `Contrato.pdf`; o caminho do CSV precisa estar exato.
- **Relógio:** OAuth depende da hora certa — o "Testar conexão" compara a hora
  local com a do servidor e avisa se houver diferença, em qualquer sistema.

## 1. Números que dimensionam a solução

| Item | Valor | Consequência |
|---|---|---|
| Arquivos | 50.765 | Precisa de controle por arquivo (não por lote) e retomada |
| Volume | 28,5 GB | Média **588,68 KB/arquivo**; o gargalo é o custo fixo por requisição, não banda |
| Fornecedores / pastas | 8.793 | 8.793 buscas + 8.793 `POST folders` + 50.765 uploads + 50.765 edições (opcionais) ≈ **119 mil requisições** com edição, ~68 mil sem |
| Limite de upload do Fluig | 200 MB por arquivo | Acima disso → `REJEITADO` na validação (limite configurável por projeto — RNF08) |
| Armazenamento disponível no Fluig | 200 GB | 28,5 GB ≈ 14% — cabe com folga |

### Medições reais (27/11/2026)

| Arquivo | Tempo | Máquina com upload de 500 Mbps |
|---|---|---|
| 185 MB | 50 s | ≈ 3,7 MB/s ≈ 30 Mbps → limitado pelo Fluig, não pelo link |
| 1 MB (1.053.231 bytes) | 1,18 s | |

Modelo que bate com as duas medições: **t ≈ 0,9 s fixo + tamanho ÷ 3,7 MB/s**.
No arquivo médio (588 KB): ≈ 1,06 s, dos quais ~85% é overhead fixo.

| Estimativa | Sequencial | 4 workers (se o servidor escalar linearmente) |
|---|---|---|
| Uploads: 50.765 × 0,9 s + 28,5 GB ÷ 3,7 MB/s | ≈ 14,9 h | ≈ 3,7 h |
| Pastas: 8.793 × (busca + criação) × 0,9 s | ≈ 4,4 h | ≈ 1,1 h |
| **Total sem edição** | **≈ 19 h** | **≈ 5 h** |
| Edição após publicar (opcional): 50.765 × 0,9 s | + 12,7 h | + 3,2 h |
| **Total com edição** | **≈ 32 h** | **≈ 8 h** |

A edição após publicar (seção 5) é opcional por carga; quando ligada, quase
dobra o número de requisições.

Como o custo dominante é fixo por requisição, paralelismo ajuda — mas o ganho
real só se confirma no piloto (medir com 1, 2 e 4 workers). A carga pode
durar mais de uma janela → retomada é requisito, não luxo.

## 2. Visão geral

```
 ┌───────────────────┐  1. importar CSV  ┌──────────────────────┐
 │ Arquivos de origem│ ────────────────► │                      │
 │ (pasta local ou   │  2. validar       │  banco do projeto    │──► 5. exportar vínculo
 │  de rede)         │ ────────────────► │  (SQLite)            │       (CSV para outros
 └───────────────────┘                   │  carga · fornecedor  │        sistemas, ex.: RM)
          ▲                              │  arquivo · evento    │
          │ lê bytes                     └──────────────────────┘
 ┌────────┴──────────┐  3. pastas / 4. envio + edição  ▲  │
 │  DocBridge        │ ────────────────────────────────┘  │ 6. reconciliar
 │  (janela PySide6  │ ──── HTTPS + OAuth 1.0 HMAC-SHA1 ──►  Fluig GED
 │   + workers)      │                                    │
 └───────────────────┘                                    │
          └── logs/carga-AAAAMMDD-HHMMSS.log (texto, auditoria)
```

Princípio central: **o banco de controle (SQLite) é a fonte da verdade do que foi
enviado**, não o arquivo de log. O log de texto serve para auditoria/diagnóstico;
retomada, relatório e exportação leem só o banco.

## 3. Tecnologia — Python + PySide6, empacotado com PyInstaller

| Opção | Prós | Contras |
|---|---|---|
| **Python 3.12 + PyInstaller (recomendado)** | `requests-oauthlib` assina OAuth 1.0 pronto; `sqlite3` nativo; `requests-toolbelt` faz multipart em *streaming* (não carrega o arquivo na memória); `concurrent.futures` para workers; gera uma pasta com o executável — a máquina não precisa de Python instalado | Antivírus às vezes implica com executável do PyInstaller (resolver com assinatura ou trocar para Nuitka) |
| PowerShell 5.1 | Já está no servidor | Sem `-Form` no `Invoke-RestMethod` (multipart manual), OAuth 1.0 escrito à mão, paralelismo ruim (sem `ForEach-Object -Parallel` no 5.1), SQLite exige DLL externa — vira um script frágil para dezenas de milhares de requisições |
| Go (binário nativo) | `.exe` pequeno, concorrência excelente, sem antivírus chato | Bibliotecas OAuth 1.0 menos maduras; ninguém do time mantém Go |
| Node.js (`pkg`) | Time já escreve JS | OAuth 1.0 e SQLite via libs nativas complicam o empacotamento |

**Empacotamento: PyInstaller no modo pasta** (decidido — P37; RNF05). Alternativa se houver
problema com antivírus: **Nuitka**, que compila o Python para código nativo —
executável abre mais rápido e costuma ter menos falso positivo, mas o build
leva de 15 a 45 min na primeira vez (contra 1–3 min do PyInstaller) e exige
compilador C na máquina de build. O custo é só de quem gera a versão, não do
usuário.

O binário é a forma de **distribuir**; a escolha relevante é a linguagem. Python
dá o melhor equilíbrio entre bibliotecas prontas e manutenção pelo time.

**Interface: janela gráfica, sem console** (decidido — P24). Toda a operação
(importar CSV, escolher colunas e tipo, decidir conflitos, acompanhar a carga,
exportar) é feita em telas — ver seção 5, "Telas". Biblioteca gráfica: **PySide6 (Qt)** (decidido — P27).

Regra de arquitetura: a janela **não faz trabalho pesado**. Upload, busca e
banco rodam em threads de trabalho; a janela só recebe eventos (progresso,
contadores, mensagens) por uma fila e se atualiza. Assim a tela não congela
durante horas de carga, e a lógica de carga pode ser testada sem a janela.

## 4. Entrada: de onde vêm CNPJ e nome do fornecedor

A ferramenta **não deve inferir fornecedor a partir de nome de arquivo solto**. A
entrada é um **manifesto** (CSV) exportado do sistema de origem — **decidido**.
No projeto de referência, o CSV sai de uma consulta SQL Server (`anexos_cadastro`)
do sistema de cadastro de fornecedores.

Colunas da consulta no projeto de referência: `empresa_id`, `cnpj`, `razao_social`,
`nome_fantasia`, `arquivo_id`, `nome_completo_arquivo`, `nome_arquivo`,
`tamanho_arquivo`, `flag_anexo_qualificacao`.

Exemplo do projeto de referência (o modelo padrão gerado pela ferramenta está em
RF02; os nomes de coluna não importam, porque são mapeados na tela 2):

```
cnpj;razao_social;arquivo_id;nome_arquivo;tamanho_arquivo;caminho_arquivo
01234567000100;FORNECEDOR EXEMPLO LTDA;3473;Contrato Social.pdf;191859;\\servidor-origem\Arquivos\0000003473$Contrato Social.pdf
```

Regras da origem dos arquivos:

- Na consulta, `nome_completo_arquivo` é o **caminho de origem na máquina de
  quem anexou** (`Z:\...`, `C:\Users\...`) — **não serve para a
  carga**.
- No servidor da aplicação de origem (no exemplo, `servidor-origem`, mapeado
  como `E:\Arquivos`), **todos os arquivos estão numa única pasta**, gravados como
  **`<id com 10 dígitos>$<nome do arquivo>`**. Ex.: `OC 184 - Lona.pdf` →
  `0000000188$OC 184 - Lona.pdf` (o nome é mantido exatamente, com hífen — P22).
  O prefixo com o id torna cada arquivo físico único, mesmo com nomes iguais.
- O nome físico **não está gravado no banco de origem** — a aplicação de origem
  o monta internamente. Por isso, montar o caminho completo de cada arquivo é
  tarefa de quem gera o CSV (no projeto de referência, o DBA ajusta a consulta).
- **Escopo da ferramenta:** ler o CSV e conferir se cada arquivo existe no
  caminho informado. A pasta de origem pode ter qualquer quantidade de arquivos
  (no projeto de referência, ~849 mil): a ferramenta **nunca lista nem varre a
  pasta de origem** — só abre os caminhos que estão no CSV.
- **Nome publicado no Fluig = `nome_arquivo` da consulta**, nunca o nome físico
  (o prefixo `0000000188$` não vai para o GED).
- **O caminho é usado exatamente como vem no CSV** (decidido — P13, P36),
  seja local ou de rede:

| Onde está o arquivo | Exemplo de caminho no CSV |
|---|---|
| Pasta local | `C:\Documentos\Fornecedores\0000000188$Contrato.pdf` |
| Compartilhamento de rede | `\\servidor-origem\Arquivos\0000000188$Contrato.pdf` |
| Unidade mapeada | `E:\Arquivos\0000000188$Contrato.pdf` (só se `E:` estiver mapeada na máquina que executa) |
| Linux (local ou compartilhamento montado) | `/mnt/arquivos/0000000188$Contrato.pdf` |

- **Quem gera o CSV é responsável por `caminho_arquivo` estar correto.**
  Recomendado: caminho UNC (`\\servidor-origem\...`) em vez da letra `E:` — a letra
  mapeada só existe na máquina onde foi criada. A ferramenta não tenta
  adivinhar nem corrigir caminhos. Caminhos `C:\` são tratados como locais da
  máquina que executa.
- A importação/validação tenta abrir cada caminho; se não encontrar, o arquivo
  fica `REJEITADO` com motivo **"documento não encontrado"** e entra no
  `rejeitados.csv` — não interrompe a carga.
- O id do sistema atual vai no CSV **só para rastreabilidade** (gravado como
  `id_origem`); o Fluig gera o próprio `documentId`.

O manifesto é importado para o SQLite e **congelado**: a carga só trabalha com o
que está no banco.

### Formato do CSV e escolhas do usuário na importação (decidido — P7, P8)

- **Cabeçalho obrigatório.** CSV sem cabeçalho (ou com nomes de coluna
  repetidos/vazios) é recusado na importação.
- A ferramenta não depende de nomes fixos de coluna: na importação, o usuário
  **seleciona qual coluna do CSV faz cada papel**:

| Papel | Obrigatório | Exemplo de coluna |
|---|---|---|
| **Nome da pasta** no GED | Sim | `cnpj` |
| **Caminho do arquivo** na origem | Sim | `caminho_arquivo` |
| **Nome do arquivo** publicado no Fluig | Sim | `nome_arquivo` |
| Id de origem (rastreabilidade) | Não | `arquivo_id` |
| Tamanho esperado (conferência) | Não | `tamanho_arquivo` |
| Data de expiração (só com edição ligada) | Não | `data_expiracao` |

- **Uma pasta por valor distinto da coluna escolhida** — na prática, uma por
  CNPJ; matriz e filiais ficam em pastas separadas, sem tratamento especial.
- **Editar documento após publicar** (sim/não) e, se sim, os valores da edição
  (tipo de documento, comentário, descrição da versão, palavras-chave, assunto,
  datas) — seção 5, "Edição após publicar". O tipo é escolhido numa lista de
  tipos **já cadastrados no Fluig**, buscada na API.
- As escolhas (mapeamento de colunas + opções de edição) ficam gravadas na
  tabela `carga`. A **linha original do CSV inteira** também é guardada (JSON),
  para que a exportação ao RM possa usar qualquer coluna depois.
- **Cuidado com o Excel:** se o CSV passar pelo Excel, CNPJ perde o zero à
  esquerda (`01234567000100` → `1234567000100`) e a pasta seria criada com o
  nome errado. A validação avisa quando a coluna de pasta tem valores
  numéricos com 13 dígitos (ou tamanhos diferentes entre si) e pede confirmação.
- O valor da coluna de pasta é usado com `trim`; vazio → linha `REJEITADO`.

### Carga inicial e cargas incrementais

- No projeto de referência, a consulta retorna ~76,4 mil linhas; após análise,
  a **carga inicial** é de 50.765 arquivos (CSV gerado pela equipe).
- O restante, se necessário, vai em **cargas incrementais**: um novo CSV
  importado no **mesmo banco do projeto** (RF10). Cada importação é registrada (tabela
  `carga`), e cada arquivo sabe de qual CSV veio.
- Fornecedor que já tem pasta no banco reaproveita o `folder_id` gravado — mas
  só depois de confirmar que a pasta ainda existe no Fluig (seção 5, "Pastas").
- Arquivo do novo CSV com o mesmo nome de um já enviado para o mesmo CNPJ gera
  **conflito**, e o usuário decide se substitui ou acrescenta (seção 5,
  "Conflito com arquivo já enviado").

### Execução a partir da máquina do usuário

- Pode rodar na máquina do usuário lendo do compartilhamento (3,7 MB/s × poucos
  workers é pouco para uma LAN).
- **O banco do projeto (SQLite) fica no disco local da máquina que executa, nunca no
  compartilhamento** — SQLite sobre SMB corrompe com travas de arquivo.
- Máquina no cabo (não Wi-Fi), sem hibernar durante a janela de carga.

## 5. Etapas da carga

| # | Etapa | O que faz | Toca no Fluig? |
|---|---|---|---|
| 1 | Importar | Importa um CSV com cabeçalho (inicial ou incremental); o usuário seleciona as colunas e as opções de edição; registra em `carga`, grava `fornecedor` e `arquivo` no SQLite com tamanho e SHA-256 | Sim (só leitura das listas de tipos e assuntos) |
| 2 | Validar | Valor da coluna de pasta preenchido e consistente (alerta de zero à esquerda perdido), arquivo existe e é legível ("documento não encontrado"), tamanho ≤ limite configurado (RNF08), tamanho em disco = tamanho esperado (se mapeado), nome duplicado no mesmo fornecedor (ver abaixo), datas de expiração válidas. Gera relatório de rejeitados **antes** de começar | Não |
| 3 | Pastas | Confere as pastas já gravadas e cria as que faltam, uma por fornecedor (`POST /folders/{parentId}`, alias = CNPJ); grava `folder_id` | Sim |
| 4 | Enviar | Upload + publicação (`POST /documents/upload/{fileName}/{folderId}/publish`), grava `document_id`, versão e `crc`; **se a carga tiver "editar após publicar" = sim**, em seguida edita o documento (`POST /ecm/api/rest/ecm/documentPublisher/editDocument`) | Sim |
| 5 | Exportar | Gera o CSV de vínculo `documentId` ↔ pasta (seção 9) | Não |
| 6 | Reconciliar | Lista o conteúdo das pastas no Fluig e compara com o banco (detecta órfãos/duplicados) | Sim (leitura) |
| — | Status | Resumo: total, enviados, pendentes, falhas, GB enviados, previsão de término (tela 6 e 7) | Não |

Pastas e Enviar rodam juntos no botão "Iniciar carga" (o worker garante a
pasta do fornecedor antes do primeiro arquivo dele).

### Telas (aprovado)

| # | Tela | O que tem |
|---|---|---|
| 1 | **Conexão** | Host do Fluig e credenciais OAuth 1.0 (consumer key/secret, token/secret); caixa **"Lembrar credenciais"** (desmarcada por padrão — guarda no cofre do sistema operacional, P35); botão "Testar conexão" (RF11) |
| 2 | **Importar CSV** | Botão **"Gerar modelo de CSV"**; campo **"Pasta de destino (id)"** com botão "Verificar" (mostra nome e caminho da pasta no Fluig); escolha do arquivo; detecção de separador e codificação; prévia das primeiras linhas; **listas de seleção para cada papel de coluna** (pasta, caminho, nome do arquivo, id de origem, tamanho, data de expiração) |
| 3 | **Propriedades dos documentos** | Caixa **"Editar documento após publicar"** e, se marcada, os parâmetros que serão gravados em todos os documentos da carga e as regras de classificação — detalhe abaixo |
| 4 | **Validação** | Totais (ok, rejeitados, avisos, renomeados por duplicidade, linhas atingidas por regra de classificação); tabela filtrável com motivo por linha ("documento não encontrado", acima do limite de tamanho, CNPJ com zero perdido, data de expiração inválida…); botão exportar rejeitados para CSV |
| 5 | **Conflitos** (só carga incremental) | Tabela com cada arquivo que já existe no fornecedor: pasta, nome, data do envio anterior, **ação por linha (Substituir / Acrescentar)**; botões "Substituir todos" e "Acrescentar todos" (aplicam à seleção ou ao filtro); só avança quando todos tiverem ação (decidido — P18) |
| 6 | **Execução** | Campos: workers, limite de arquivos (piloto), horário para parar; botões Iniciar / Pausar / Parar (parada limpa: termina os uploads em andamento); barra de progresso, contadores (enviados, falhas, pendentes, GB), velocidade, previsão de término e as últimas linhas do log |
| 7 | **Histórico e relatórios** | Cargas já importadas e o estado de cada uma; eventos (pastas não encontradas, remoções que falharam…); botões Exportar vínculo RM, Reconciliar, Reprocessar falhas |

#### Tela 3 — Propriedades dos documentos

**Caixa "Editar documento após publicar"** (sim/não). Desmarcada: os
documentos ficam com as propriedades padrão do Fluig e os campos abaixo ficam
desabilitados. Marcada: habilita os campos e mostra o tempo a mais estimado
(~0,9 s por documento).

**Parâmetros da carga** — um valor para todos os documentos da carga:

| Campo na tela | Tipo de controle | Vai para | Obrigatório |
|---|---|---|---|
| Tipo de documento | Lista (carregada do Fluig) | `documentTypeId` | Não — vazio mantém o padrão |
| Assunto | Lista (carregada do Fluig) | `infGeralVO.topicId` | Não |
| Comentário adicional | Texto multilinha | `infGeralVO.additionalComments` | Não |
| Descrição da versão | Texto | `infGeralVO.versionDescription` | Não |
| Palavras-chave (tags) | Texto | `infGeralVO.keyWord` | Não |
| Início de validade | Data (`dd/MM/aaaa`) | `infGeralVO.validationStartDate` | Não |
| Data de expiração | — (não é digitada) | `infGeralVO.expirationDate` + `expires` | Vem da coluna mapeada na tela 2, por linha (P32) |

Campo deixado em branco não é enviado ao Fluig.

**Regras de classificação** — grade em que cada linha é uma regra (P33):

| Coluna do CSV | Valor igual a | Atributo | Novo valor |
|---|---|---|---|
| `flag_anexo_qualificacao` | `1` | Assunto | Qualificação de Fornecedor |
| `flag_anexo_qualificacao` | `true` | Assunto | Qualificação de Fornecedor |

- **Coluna do CSV:** lista com as colunas do cabeçalho.
- **Atributo:** lista com os campos da tabela acima (exceto expiração).
- **Novo valor:** lista carregada do Fluig para tipo e assunto; texto ou data
  para os demais.
- Botões adicionar, remover, subir e descer (a ordem importa: para cada
  atributo vale a primeira regra que bater).

Ao avançar, a tela valida: datas válidas e tipo/assunto existentes no Fluig.
Coluna de expiração mapeada com a edição desmarcada gera aviso.

### Pastas no GED (decidido — P6)

- **Uma pasta por fornecedor, com o CNPJ como nome** (valor da coluna escolhida
  pelo usuário na importação), diretamente sob a **pasta de destino**
  informada pelo usuário na carga (RF09; no projeto de referência, `1104`). Filial = outro CNPJ = outra pasta.
- O `folder_id` gerado pelo Fluig é **gravado no SQLite** (`fornecedor.folder_id`).
- **A pasta é identificada pelo nome (CNPJ)** (decidido — P17). Antes de criar
  ou reaproveitar, a ferramenta **busca o CNPJ via API de busca**
  (`POST /api/public/2.0/search`, apêndice) para cada fornecedor da execução:

| Situação | Resultado da busca | Ação |
|---|---|---|
| Sem `folder_id` no banco (fornecedor novo ou retomada de `CRIANDO`) | Nenhum resultado exato | Cria a pasta e grava o `folder_id` |
| Sem `folder_id` no banco | 1 resultado exato | Reaproveita: grava o `id` encontrado; evento INFO `PASTA_REAPROVEITADA` |
| `folder_id` gravado | 1 resultado com o mesmo id | Segue |
| `folder_id` gravado | 1 resultado com **outro** id | Grava o novo id; evento AVISO *"Pasta {folder_id} definida anteriormente para o CNPJ {cnpj} não foi encontrada; usando pasta {id} encontrada pelo CNPJ"* |
| `folder_id` gravado | Nenhum resultado exato | Evento AVISO *"Pasta {folder_id} definida anteriormente para o CNPJ {cnpj} não foi encontrada no Fluig"* (log + banco); cria nova pasta e grava o novo `folder_id` (o anterior fica no evento) |
| Qualquer | **2 ou mais** resultados exatos | Não escolhe: evento ERRO `PASTA_DUPLICADA`, fornecedor fica `FALHA` para análise humana |
| Qualquer | Erro (500 `NotSupportedException`, timeout) ou `solrAvailable: false` | **Não cria pasta.** Retry com backoff; se persistir, fornecedor fica `FALHA`. Muitos seguidos → para a execução (Solr fora) |

- **Resultado exato** = `name` igual ao CNPJ, caractere por caractere. A busca
  é textual (Solr): pode trazer documentos cujo nome só *contém* o CNPJ (ex.:
  `CNPJ 01234567000100.pdf`) — esses são descartados. Como esses resultados
  ocupam vagas do `limit`, paginar pelo `offset` até `totalHits` (`limit` 10
  por página) — com `limit` 2, dois arquivos mais novos que *contêm* o CNPJ
  esconderiam a pasta.
- **Corpo da busca** (decidido — P23): `startPeriod`, `endPeriod` e `period`
  enviados como `null` (sem restrição de data); `ordering: "NEWEST"`.
- **Atraso de indexação:** a busca usa o Solr, que indexa de forma assíncrona;
  uma pasta recém-criada pode ainda não aparecer. Por isso: (1) o `folder_id` é
  gravado no banco **imediatamente** após o `POST`; (2) na retomada de
  `CRIANDO`, se a busca não achar, repete a busca algumas vezes (ex.: 3× em
  30 s) antes de criar.
- Custo: uma busca por fornecedor da execução. Na carga inicial são 8.793
  buscas a mais (o servidor respondeu em 3–5 ms; o custo real é a latência de
  rede, ~0,5–1 s cada).
- **Limitação conhecida (P34):** a busca não informa a pasta-pai. Se já existir
  uma pasta com o mesmo nome em outro lugar do GED, ela pode ser reaproveitada.
  Escolher a pasta de destino certa é responsabilidade do usuário.

### Edição após publicar (decidido — P25, P28, P29)

O upload com publicação não aceita propriedades: o documento nasce com o tipo
padrão (no teste, `Contratos`) e campos vazios. Para preenchê-los existe um
**parâmetro por carga: "Editar documento após publicar" (sim/não)**.

- **Não** → só upload + publicação. A carga fica ~12,7 h mais curta
  (sequencial), e os documentos ficam com as propriedades padrão.
- **Sim** → logo depois do upload, o `editDocument` (apêndice, `POST .../editDocument`)
  preenche:

| Campo | Onde vai no corpo | Observação |
|---|---|---|
| Tipo de documento | `documentTypeId` | Escolhido na lista de tipos cadastrados (API) |
| Comentário adicional | `infGeralVO.additionalComments` | |
| Descrição da versão | `infGeralVO.versionDescription` | |
| Palavras-chave | `infGeralVO.keyWord` | |
| Assunto | `infGeralVO.topicId` | Escolhido numa lista de assuntos buscada na API (P31) |
| Início de validade | `infGeralVO.validationStartDate` | Formato `dd/MM/aaaa` |
| Expiração | `infGeralVO.expirationDate` + `infGeralVO.expires` | **Vem do CSV**, por linha (ver abaixo) |

- **Origem dos valores** (decidido — P30, P32): tipo, assunto, comentário,
  descrição da versão, palavras-chave e início de validade são **digitados (ou
  escolhidos) na tela**, um valor para a carga inteira. A **data de expiração é
  a única que vem do CSV**, de uma coluna opcional escolhida no mapeamento.
- **Expiração por linha** (decidido — P32):
  - Coluna não mapeada, ou célula em branco → não envia `expirationDate` e não
    envia `expires` (o documento fica sem expiração).
  - Data preenchida → envia `expirationDate` (`dd/MM/aaaa`) e
    **`expires: true`** — o `expires` é calculado, nunca digitado.
  - Formatos aceitos no CSV: `dd/MM/aaaa` e `aaaa-MM-dd` (padrão de exportação
    do SQL Server, com ou sem hora). Data inválida ou anterior ao início de
    validade → linha `REJEITADO` na validação, com o motivo (não é ignorada em
    silêncio).
  - Se a coluna de expiração foi mapeada mas a edição está desligada, a tela
    avisa que as datas não serão aplicadas.

- **Corpo enviado** = os 7 campos obrigatórios (sem qualquer um deles o Fluig
  responde 500), tirados da resposta do upload, + `inheritSecurity: true` + os
  campos acima que estiverem preenchidos. Campo deixado em branco na tela não
  é enviado.

```json
{
  "companyId": 1,
  "documentId": 1240,
  "version": 1000,
  "parentDocumentId": 1239,
  "documentDescription": "teste.pdf",
  "documentType": "2",
  "principalFileName": "teste.pdf",
  "inheritSecurity": true,
  "documentTypeId": "Financeiro",
  "infGeralVO": {
    "documentId": 1240,
    "documentTypeId": "Financeiro",
    "additionalComments": "Carga histórica — id origem 3473",
    "versionDescription": "Carga inicial",
    "keyWord": "fornecedor",
    "topicId": 2,
    "validationStartDate": "27/11/2026",
    "expires": true,
    "expirationDate": "27/11/2030"
  }
}
```

- **Segurança herdada da pasta** (P28). A ferramenta não envia
  `securityPermissionVOs`, `publicDocument` nem outros campos da tela.
  `inheritSecurity: true` vai explícito para que um campo ausente não seja lido
  como `false`.
- **Conferência no piloto:** depois da edição, ler o documento e confirmar que
  os campos editados mudaram e que segurança herdada, `version`,
  `publicDocument` e `downloadEnabled` continuam como o upload deixou — em
  especial, que mandar `infGeralVO` **parcial** não apaga os campos não enviados.
- **Sucesso** = `msgId` começando com `Document Edited` e `documentId` igual ao
  enviado (vem como texto). A `version` continua a mesma (1000).
- **Falha na edição não reenvia o arquivo**: o documento já existe no Fluig;
  só a edição é repetida (estado `EDICAO_PENDENTE`, seção 6).
- A tela Propriedades dos documentos (tela 3) valida antes de começar: início de validade válido,
  tipo e assunto existentes; a validação das linhas confere as datas de
  expiração.
- **Regras de classificação (de-para)** (decidido — P33). Além dos valores
  digitados, a carga pode ter regras que **trocam o valor de um atributo
  conforme o conteúdo de uma coluna do CSV**:

  > Se a coluna **`flag_anexo_qualificacao`** for igual a **`1`**, então o
  > atributo **Assunto** = **Qualificação de Fornecedor** (`topicId` 2).

  - As regras são definidas **uma vez para a carga** (na tela 3, Propriedades dos documentos) e
    avaliadas **em cada linha** do CSV.
  - **Coluna:** escolhida entre as do cabeçalho do CSV.
  - **Condição:** "igual a" um valor digitado. Comparação sem diferenciar
    maiúsculas/minúsculas e sem espaços nas pontas (`True`, `true ` e `TRUE`
    batem). Para aceitar `1` e `true`, criam-se duas regras — o modelo final do
    CSV ainda não chegou.
  - **Atributo:** escolhido numa lista com os atributos da edição — tipo de
    documento, assunto, comentário adicional, descrição da versão,
    palavras-chave, início de validade.
  - **Valor:** para tipo de documento e assunto, escolhido na lista carregada do
    Fluig (nada de id digitado); para os demais, digitado.
  - **Ordem:** o valor da tela é o padrão; as regras são aplicadas na ordem da
    lista e, para cada atributo, **vale a primeira regra que bater**.
  - Regras só fazem sentido com "Editar documento após publicar" ligado; sem
    ele, a tela avisa.
  - **Na validação:** a tela mostra quantas linhas cada regra atingiu — regra
    com 0 linhas costuma indicar coluna ou valor errado (ex.: CSV com `true` e
    regra com `1`).
  - Os valores finais de cada arquivo (padrão + regras) são calculados na
    importação e gravados no banco, para que retomadas e reprocessamentos
    editem com exatamente os mesmos valores.

- **Conferência no piloto — notificações:** documentos históricos podem ter
  expiração já vencida. Verificar se o Fluig envia aviso de documento
  expirado/a expirar (`userNotify`, `notificationDays`) ao publicar ou editar —
  numa carga de 50 mil documentos isso pode virar uma enxurrada de e-mails.

### Nome duplicado no mesmo fornecedor (decidido — P9)

Na origem não ocorre (pasta única num servidor Windows), mas a ferramenta valida
assim mesmo, porque no Fluig vários arquivos caem na mesma pasta do fornecedor e
**o Fluig não bloqueia nomes repetidos**. Dois nomes colidem se forem iguais
após: ignorar maiúsculas/minúsculas (`casefold`), normalizar Unicode (NFC),
remover espaços/pontos finais.

Colisão → sufixo antes da extensão: `Contrato.pdf`, `Contrato (2).pdf`,
`Contrato (3).pdf`, `Contrato (4).pdf`… O primeiro (na ordem do CSV) mantém o
nome original. Na carga incremental, a numeração considera também os nomes já
publicados naquela pasta. Toda renomeação é registrada (`nome_original` ×
`nome_publicado`) e listada no relatório.

### Conflito com arquivo já enviado — carga incremental (decidido — P16)

A referência é o **SQLite**: na importação de um novo CSV, para cada linha a
ferramenta procura no banco um arquivo `ENVIADO` com **o mesmo CNPJ e o mesmo
nome** (mesma comparação da regra de duplicidade: sem diferenciar
maiúsculas/minúsculas, Unicode normalizado). Achou → **conflito**, e o usuário
é avisado e escolhe:

| Escolha | O que acontece |
|---|---|
| **Substituir** | Envia o arquivo novo com o mesmo nome e depois **remove o antigo** no Fluig (`DELETE /content-management/api/v2/documents/{documentId}`). O registro antigo fica `SUBSTITUIDO`, apontando para o novo |
| **Acrescentar** | Envia o arquivo novo com sufixo `(n)` (regra P9); o antigo permanece |

Regras:

- **A decisão é tomada antes do envio começar**, na tela Conflitos — nunca no
  meio do upload com os workers rodando (tela 5, decidido — P18).
- **Sempre pergunta**, mesmo que o conteúdo pareça igual: arquivos com o mesmo
  nome são considerados documentos diferentes (decidido — P19).
- **Removido vai para a lixeira do Fluig** e continua ocupando a cota até a
  lixeira ser esvaziada (P20). O relatório da execução soma o volume enviado à
  lixeira; após cargas incrementais com substituição, esvaziar a lixeira.
- **Ordem na substituição: envia o novo primeiro, remove o antigo depois.** Se
  o upload falhar, o antigo continua intacto. Por alguns instantes os dois
  existem na pasta (o Fluig permite nomes repetidos — apêndice).
- Resultado do `DELETE`:

| Status | Significado | Ação |
|---|---|---|
| 200 / 204 (corpo vazio) | Removido | Antigo → `SUBSTITUIDO`; evento `DOCUMENTO_REMOVIDO` |
| 404 (`Documento com id {0} não foi encontrado.`) | Já não existia no Fluig | Trata como removido; evento **AVISO** `DOCUMENTO_JA_REMOVIDO` |
| 500 (ex.: `... cannot be deleted because it is related to the Workflow Process ...`) | Bloqueio/permissão — o documento está preso a um processo | **Sem retry.** Novo fica `ENVIADO`, antigo fica `REMOCAO_FALHOU`; evento **ERRO** com o corpo da resposta; entra em `relatorios/remocoes-pendentes.csv` para ação humana |
| Timeout / erro de rede | Desconhecido | Retry com backoff; se esgotar, igual ao 500 |

- O corpo das respostas de erro **não é JSON válido** (`{Documento com id {0}
  ...}`, com o placeholder sem preencher): a decisão é pelo **status HTTP**; o
  corpo só é gravado como texto no evento.
- O `DELETE` só é feito em `documentId` que o próprio banco registrou como
  enviado pela ferramenta — nunca em documento encontrado só por nome.


## 6. Banco de controle (SQLite) e máquina de estados

```sql
CREATE TABLE carga (               -- cada CSV importado (inicial ou incremental)
  id INTEGER PRIMARY KEY, arquivo_csv TEXT, sha256_csv TEXT,
  linhas INTEGER, importada_em TEXT, usuario TEXT,
  pasta_destino_id INTEGER NOT NULL, -- id da pasta de destino no Fluig, informado pelo usuário (RF09)
  mapeamento      TEXT NOT NULL,    -- JSON: {"pasta":"cnpj","caminho":"caminho_arquivo","nome":"nome_arquivo",...}
  editar_apos_publicar INTEGER NOT NULL, -- 0 | 1
  edicao          TEXT              -- JSON: valores padrão da edição + regras de classificação; NULL se não edita
);

CREATE TABLE fornecedor (          -- uma linha por pasta no GED
  id              INTEGER PRIMARY KEY,
  pasta_destino_id INTEGER NOT NULL, -- pasta-pai no Fluig (da carga que criou)
  chave           TEXT NOT NULL,    -- valor da coluna de pasta (ex.: CNPJ) = nome da pasta no Fluig
  folder_id       INTEGER,          -- documentId da pasta no Fluig
  status          TEXT NOT NULL,    -- PENDENTE | CRIANDO | CRIADA | FALHA
  pasta_conferida_em TEXT,          -- última vez que a pasta foi vista no Fluig
  erro            TEXT,
  atualizado_em   TEXT,
  UNIQUE (pasta_destino_id, chave)
);

CREATE TABLE arquivo (
  id              INTEGER PRIMARY KEY,
  carga_id        INTEGER NOT NULL REFERENCES carga(id),
  id_origem       INTEGER,          -- id do arquivo no sistema atual (rastreabilidade)
  linha_csv       TEXT NOT NULL,    -- linha original do CSV (JSON cabeçalho → valor)
  fornecedor_id   INTEGER NOT NULL REFERENCES fornecedor(id),
  caminho_local   TEXT NOT NULL,
  nome_original   TEXT NOT NULL,
  nome_publicado  TEXT NOT NULL,    -- nome do CSV + sufixo (2), (3)… se colidir
  tamanho_bytes   INTEGER NOT NULL,
  sha256          TEXT NOT NULL,
  status          TEXT NOT NULL,    -- PENDENTE | ENVIANDO | EDICAO_PENDENTE | ENVIADO | FALHA | REJEITADO | SUBSTITUIDO | REMOCAO_FALHOU
  acao_conflito   TEXT,             -- NULL | SUBSTITUIR | ACRESCENTAR (escolha do usuário na carga incremental)
  substitui_id    INTEGER REFERENCES arquivo(id), -- registro antigo que este arquivo substitui
  removido_em     TEXT,             -- quando o DELETE do antigo foi confirmado
  tentativas      INTEGER NOT NULL DEFAULT 0,
  document_id     INTEGER,
  versao          INTEGER,
  crc_fluig       INTEGER,          -- crc retornado pelo Fluig no upload
  edicao_valores  TEXT,             -- JSON com os valores finais da edição deste arquivo (padrão + regras + expiração)
  editado_em      TEXT,             -- quando o editDocument foi confirmado (NULL se a carga não edita)
  http_status     INTEGER,
  erro            TEXT,
  enviado_em      TEXT,
  execucao_id     INTEGER,
  UNIQUE (fornecedor_id, caminho_local, carga_id)
);

CREATE TABLE execucao (
  id INTEGER PRIMARY KEY, iniciada_em TEXT, finalizada_em TEXT,
  carga_id INTEGER, acao TEXT, parametros TEXT, maquina TEXT, usuario TEXT
);

CREATE TABLE evento (               -- mensagens relevantes, espelhadas no log de texto
  id INTEGER PRIMARY KEY, execucao_id INTEGER, quando TEXT,
  nivel TEXT,                       -- INFO | AVISO | ERRO
  tipo TEXT,                        -- ex.: PASTA_NAO_ENCONTRADA, PASTA_CRIADA, ARQUIVO_RENOMEADO, DOCUMENTO_NAO_ENCONTRADO,
                                    --      CONFLITO_DECIDIDO, DOCUMENTO_REMOVIDO, PASTA_REAPROVEITADA, PASTA_DUPLICADA, DOCUMENTO_JA_REMOVIDO, REMOCAO_FALHOU
  fornecedor_id INTEGER, arquivo_id INTEGER,
  mensagem TEXT, dados TEXT         -- dados: JSON (ex.: {"folder_id_anterior":1239,"folder_id_novo":1301})
);
```

```
PENDENTE ──► ENVIANDO ──► EDICAO_PENDENTE ──► ENVIADO      (carga com edição)
                │      └───────────────────────► ENVIADO      (carga sem edição)
                │                  │
                │                  └── (edição falhou → fica EDICAO_PENDENTE; na próxima
                │                       rodada só repete o editDocument, sem reenviar)
                │
                ├──► FALHA      (erro transitório: timeout, 5xx, 429, rede → volta a PENDENTE na próxima rodada até N tentativas)
                └──► REJEITADO  (erro permanente: 4xx de validação, arquivo ilegível → exige ação humana)
```

- O status vai para `ENVIANDO` e é **commitado antes** da requisição; o
  resultado é commitado **imediatamente após** a resposta (um commit por
  arquivo; SQLite em `journal_mode=WAL`, um único thread escritor).
- **Retomar = iniciar de novo.** O botão Iniciar pega tudo da carga que não
  está `ENVIADO`/`REJEITADO`/`SUBSTITUIDO`.

### O caso perigoso: `ENVIANDO` órfão (duplicidade)

Se o processo morrer *depois* de o Fluig aceitar o upload e *antes* de gravar o
`document_id`, o arquivo fica `ENVIANDO` no banco mas já existe no GED. Reenviar
às cegas gera documento duplicado. Regra na retomada:

1. Para cada arquivo em `ENVIANDO`, listar os documentos da pasta do fornecedor
   no Fluig e procurar pelo `nome_publicado`.
2. Achou → grava o `document_id` encontrado e marca `ENVIADO` (sem reenviar).
3. Não achou → volta para `PENDENTE`.

Mesma lógica para pastas em `CRIANDO`: antes de criar, procurar pasta-filha com
o alias do CNPJ sob o `parentId` (seção 5, "Pastas no GED").

> Endpoint de listagem testado: `GET /content-management/api/v2/folders/{id}/documents`
> (ver apêndice). Comparar pelo `physicalFileName` (o `documentDescription` pode
> ser editado no GED). **O Fluig aceita dois documentos com o mesmo nome na mesma
> pasta** (o teste mostrou dois `teste.pdf` na pasta 1239) — ou seja, o próprio
> Fluig não impede duplicidade; a proteção é toda da ferramenta.

## 7. Comportamento de rede

- **Workers:** começar com 2–4, configurável. Subir só depois de medir no piloto
  e alinhar com a TOTVS Cloud (ambiente compartilhado — ver P3).
- **Limites não declarados (Solr / TOTVS Cloud):** não há limite de requisições
  definido, mas assumimos que pode haver. Freio por latência: se o tempo médio
  por arquivo subir muito acima da linha de base (~1 s no arquivo médio), reduzir
  workers automaticamente; voltar a subir quando estabilizar.
- **Retry:** backoff exponencial com jitter (2 s, 4 s, 8 s, 16 s, 32 s) para
  timeout, erro de conexão, 5xx e 429; máximo 5 tentativas por rodada. 4xx (exceto
  401/408/429) não tem retry → `REJEITADO`.
- **401 em sequência** (assinatura inválida, token revogado, relógio fora) →
  **parar a execução inteira**, não marcar milhares de arquivos como falha. Idem para
  "circuit breaker": N falhas seguidas de qualquer tipo pausam os workers.
- **Relógio:** OAuth 1.0 assina com `oauth_timestamp`; máquina com hora errada
  gera 401 em tudo. O "Testar conexão" avisa; corrigir com NTP (Windows:
  `w32tm /resync`; Linux: `timedatectl` / `chrony`).
- **Streaming:** o multipart é enviado lendo o arquivo do disco em blocos — nunca
  carregar o arquivo inteiro na memória.
- **Janela de execução:** campo "parar às HH:MM" na tela Execução — deixa de pegar
  arquivos novos no horário (rodar só fora do expediente) e encerra limpo.
- **Parada limpa:** botão Parar termina os uploads em andamento e para; fechar a
  janela durante a carga pede confirmação e faz a mesma parada limpa.
- **Nome do arquivo na URL** (decidido — P9b): o nome é mantido como está
  (acentos, espaços, hífens). A única codificação é a que o HTTP exige para o
  nome viajar na URL (ex.: espaço → `%20`, `#`, `?`, `%`); o Fluig decodifica e
  grava o nome original. Conferir no piloto que o `physicalFileName` publicado
  é idêntico ao `nome_arquivo` do CSV.

## 8. Log e evidência

- `logs/carga-AAAAMMDD-HHMMSS.log` — uma linha por evento (início/fim de
  arquivo, retry, erro com corpo da resposta), rotação por tamanho.
- O SQLite é o log estruturado; o texto é para leitura humana.
- Ao fim de cada execução: resumo na tela 7 e em `relatorios/resumo-<execucao>.txt`.
- `relatorios/rejeitados.csv` — o que precisa de ação humana, com o motivo.
- **Integridade (decidido — P10):** a ferramenta grava o `crc` que o Fluig
  retorna no upload (ex.: `2762158315`) em `crc_fluig`; não calcula CRC local.
  A integridade do lado da origem fica pelo SHA-256 gravado na importação. O
  Reconciliar pode comparar o `crc_fluig` com o CRC que aparece no `fileUrl`
  da listagem (apêndice).
- **Eventos:** mensagens relevantes (pasta não encontrada, pasta criada, arquivo
  renomeado por duplicidade, documento não encontrado na origem) vão **ao mesmo
  tempo** para o log de texto e para a tabela `evento`.

## 9. Exportação do vínculo (RF17)

Desacoplada da carga: é um `SELECT` no SQLite, pode ser gerada a qualquer momento
(inclusive parcial) e regerada quantas vezes for preciso. Serve para integrar
com outros sistemas (no projeto de referência, o RM).

```
pasta;nome_arquivo;nome_publicado;id_origem;document_id;versao;folder_id;enviado_em;sha256
```

- Na tela, o usuário pode acrescentar colunas do CSV original (guardado em
  `linha_csv`), ex.: razão social.
- CSV `;`, UTF-8 com BOM (abre direto no Excel), chave da pasta como texto (sem
  perder zero à esquerda).
- Só arquivos `ENVIADO`. A integração com o sistema de destino é desenho à parte.

## 10. Segurança e credenciais

- OAuth 1.0 com **usuário de integração dedicado** (não o `fluig` admin usado
  nos testes) — consumer key/secret + token/secret cadastrados em
  *Painel de Controle → OAuth Provider / Aplicativos*.
- **Credenciais não ficam armazenadas na aplicação** (RNF06): nem no código,
  nem no executável, nem no banco, nem nos logs, nem em arquivo de
  configuração. O que pode ser lembrado entre sessões é só o que não é
  segredo (host, workers).
- **"Lembrar credenciais"** (decidido — P35): caixa na tela 1, desmarcada por
  padrão. Marcada, as quatro chaves vão para o **cofre do sistema
  operacional** — Gerenciador de Credenciais (Windows) ou
  Secret Service/KWallet (Linux) — via biblioteca `keyring`, uma entrada por
  projeto. Desmarcada, ficam só na memória e são pedidas a cada abertura
  (inclusive para retomar uma carga). Botão "Esquecer credenciais" remove do
  cofre.
- **Logs sem segredos:** a assinatura OAuth vai na URL; o log grava só método,
  caminho e código HTTP — nunca a *query string*.
- Permissões: as pastas herdam segurança (`inheritSecurity: true`) da pasta de
  destino — **configurar a segurança da pasta de destino antes da carga**, não
  depois de milhares de pastas criadas.
- O banco do projeto e os relatórios contêm CNPJ, razão social e nomes de
  arquivos: ficam na máquina que executa, fora de repositórios (RNF12).

## 11. Roteiro de uso em um projeto

1. Criar o projeto (RF10), configurar conexão e testar (tela 1).
2. Configurar a segurança da pasta de destino no Fluig.
3. Desenvolver/validar contra **ambiente de homologação**, se existir.
4. **Piloto em produção** (RF12): ~50 fornecedores (~400 arquivos). Medir
   tempo por arquivo, conferir no GED (nome publicado, tipo, segurança herdada,
   versão, notificações de expiração), testar a retomada derrubando o processo
   no meio, testar a exportação.
5. Ajustar workers (P3) e rodar a carga completa em janelas.
6. Reconciliar + resumo final; arquivar o banco e os logs como evidência.
7. Exportar o vínculo e seguir para a integração com o sistema de destino.

## 12. Pendências / decisões em aberto

### Em aberto

| # | Pendência | Por que importa |
|---|---|---|
| P3 | Limite de requisições/concorrência aceito pela TOTVS Cloud; indexação (Solr) de ~50 mil documentos pesa no ambiente? Sem limite declarado — assumimos que pode existir | Define workers, freio por latência e janelas de execução |

### Respondidas

| # | Pergunta | Decisão |
|---|---|---|
| P1 | De onde vem o manifesto? | CSV exportado da consulta `anexos_cadastro` do sistema de origem (SQL Server). Nome publicado = `nome_arquivo`; id de origem só para rastreabilidade (seção 4) |
| P2 | Armazenamento do Fluig comporta a carga? | Sim: 200 GB disponíveis; a carga ocupa 28,5 GB (~14%) |
| P4 | Limite de upload do Fluig | 200 MB por arquivo; acima → `REJEITADO` |
| P5 | Existe endpoint para listar documentos de uma pasta? | Sim: `GET /content-management/api/v2/folders/{id}/documents?order=documentId&page=N&pageSize=N` (apêndice) |
| P5b | Paginação das listagens | `pageSize=1000`, percorrendo página a página até `totalpages` |
| P6 | Estrutura de pastas no GED | Uma pasta por fornecedor, nome = CNPJ, sob a raiz configurada. `folder_id` gravado no SQLite; a cada execução confere se a pasta existe — se não existir, registra evento (log + banco) "pasta definida anteriormente não encontrada" e cria nova (seção 5) |
| P7 | Matriz/filiais | Uma pasta por CNPJ; filial é outra pasta, sem tratamento especial. A coluna que define o nome da pasta é escolhida pelo usuário; CSV com cabeçalho obrigatório |
| P8 | Tipo de documento | Tipo previamente cadastrado no Fluig, escolhido pelo usuário numa lista obtida da API; um tipo por carga (CSV), aplicado com `editDocument` após o upload, quando a carga tiver edição ligada (P25, P29) |
| P9 | Nome repetido no mesmo fornecedor | Sufixo antes da extensão: `(2)`, `(3)`, `(4)`… comparando sem diferenciar maiúsculas/minúsculas (seção 5) |
| P9b | Acentos/caracteres especiais no nome | Mantém o nome original; só a codificação que o HTTP exige na URL |
| P10 | Integridade / CRC | Usar e gravar o `crc` retornado pelo Fluig; sem cálculo de CRC local |
| P11 | Onde estão os arquivos / quem executa? | Pasta única no servidor da aplicação de origem (ex.: mapeado como `E:\Arquivos`), nome físico `<id 10 dígitos>$<nome>`; a carga pode rodar da máquina do usuário. Caminhos `C:\` = locais da máquina que executa; não encontrado → "documento não encontrado". SQLite sempre em disco local |
| P12 | Quais arquivos entram? | A consulta retorna ~76,4 mil linhas; a carga inicial é de 50.765 arquivos (definidos em análise). O restante, se necessário, vai em cargas incrementais com novo CSV |
| P13 | Caminho de origem | Responsabilidade de quem gera o CSV: o caminho tem de estar correto no CSV. A ferramenta não corrige nem procura caminhos |
| P14 | Mesmo `nome_arquivo` em fornecedores diferentes é o mesmo arquivo físico? | Não: no servidor cada arquivo é gravado com prefixo do id (`0000000188$nome`), então são arquivos distintos, cada um vai para a pasta do seu CNPJ |
| P16 | Arquivo do CSV incremental que já foi enviado | O SQLite é a referência: mesmo CNPJ + mesmo nome já `ENVIADO` → aviso ao usuário: **substituir** (envia o novo e remove o antigo via `DELETE /documents/{id}`) ou **acrescentar** (sufixo `(n)`). Seção 5 |
| P17 | Como identificar a pasta do fornecedor no Fluig? | Pelo nome (CNPJ), via `POST /api/public/2.0/search`. Encontrou com outro id → reaproveita e registra evento; não encontrou → cria e registra evento (seção 5) |
| P18 | Como o usuário decide os conflitos | Na tela Conflitos (janela), por linha ou em massa, antes do envio |
| P19 | Mesmo nome e mesmo conteúdo: pular automaticamente? | Não. Mesmo nome = documentos diferentes; sempre pergunta (substituir/acrescentar) |
| P20 | DELETE manda para a lixeira? | Sim, e continua ocupando espaço até a lixeira ser esvaziada |
| P21 | Versionamento na substituição | Não: é carga histórica; substituição = remover + enviar |
| P22 | Nome físico na origem | `<id 10 dígitos>$<nome_arquivo>` exatamente, hífen incluído (o exemplo tinha erro de digitação). O caminho completo vem pronto no CSV |
| P23 | Filtro de período na busca | `startPeriod`, `endPeriod` e `period` = `null` |
| P24 | Interface | Janela gráfica, sem console |
| P25 | Como aplicar o tipo de documento | Não há como no upload. Após publicar, `POST /ecm/api/rest/ecm/documentPublisher/editDocument` com o `documentTypeId` escolhido (seção 5, "Edição após publicar") |
| P26 | Lista de tipos de documento aceita OAuth? | Sim (testado) |
| P27 | Biblioteca da janela | **PySide6 (Qt)**: tabelas grandes (rejeitados, conflitos) e atualização segura a partir das threads de trabalho; .exe ~80–100 MB, licença LGPL |
| P28 | Corpo do `editDocument` e segurança | Corpo mínimo (7 campos obrigatórios + `documentTypeId` + `inheritSecurity: true`); segurança herdada da pasta, sem enviar permissões. Aceita OAuth. Conferir no piloto que nada além do tipo muda |
| P29 | Edição após publicar | Parâmetro por carga (sim/não). Se sim, edita tipo, `additionalComments`, `versionDescription`, `keyWord`, `topicId`, `validationStartDate`, `expirationDate` (seção 5) |
| P30 | Origem dos valores da edição | Digitados/escolhidos na tela, um valor por carga — exceto a expiração (P32) |
| P31 | Lista de assuntos | `GET /ecm/api/rest/ecm/topic/list` (OAuth testado). Mostrar `description`, enviar `topicId` |
| P32 | Expiração | Vem de coluna opcional do CSV. Vazia/sem coluna → ignorada. Preenchida → `expirationDate` + `expires: true` calculado |
| P33 | Valor de atributo que depende de coluna do CSV (ex.: Qualificação de Fornecedor) | Regras de classificação (de-para) definidas por carga na tela: coluna = valor → atributo = valor; lista de atributos e de valores (tipos, assuntos) carregada do Fluig; primeira regra que bater vence (seção 5) |
| P34 | Mesmo CNPJ como pasta sob outra pasta de destino (outro projeto) | Não será tratado: considerado erro de uso. **Limitação conhecida:** a busca por nome não informa a pasta-pai; se existir pasta com o mesmo CNPJ em outro lugar do GED, ela pode ser reaproveitada. Cabe ao usuário escolher a pasta de destino certa |
| P35 | Guardar credenciais | Opção "Lembrar credenciais" (desmarcada por padrão), no cofre do sistema operacional |
| P36 | Caminhos entre Windows e Linux | Mantém P13: o CSV traz o caminho correto para o sistema onde a carga vai rodar; a aplicação não converte caminhos |
| P37 | Empacotamento | PyInstaller, modo pasta (`.exe` + `_internal`); Nuitka só se houver problema com antivírus. Windows e Linux; macOS fora do escopo |

---

## Apêndice — Referência da API do Fluig

Endpoints usados pela ferramenta, no formato de uma página Swagger: método,
caminho, parâmetros, corpo e respostas por código HTTP. Todos foram testados no
ambiente (27/11/2026).

### Convenções

| Item | Valor |
|---|---|
| URL base | `{{host-fluig}}` = `https://<ambiente>.fluig.cloudtotvs.com.br:10751` |
| Autenticação | **OAuth 1.0a, HMAC-SHA1**, com os parâmetros na *query string*: `oauth_consumer_key`, `oauth_token`, `oauth_signature_method`, `oauth_timestamp`, `oauth_nonce`, `oauth_version`, `oauth_signature`. Nenhum endpoint precisa de cookie de sessão (`JSESSIONID`) |
| Cabeçalhos | `Accept: application/json` em todas; `Content-Type: application/json` quando o corpo é JSON |
| Sucesso | A ferramenta trata qualquer `2xx` como sucesso; os códigos abaixo são os observados |
| Tipos | Alguns ids e contadores vêm como **texto** (`"1239"`, `"2"`) — indicado em cada endpoint |

### Resumo

| Método | Caminho | Para quê | Seção |
|---|---|---|---|
| `POST` | `/content-management/api/v2/folders/{parentId}` | Criar pasta do fornecedor | 5 — Pastas no GED |
| `POST` | `/api/public/2.0/search` | Buscar pasta pelo nome (CNPJ) | 5 — Pastas no GED |
| `GET` | `/content-management/api/v2/folders/{folderId}/documents` | Listar documentos de uma pasta | 6 — Retomada; Reconciliar |
| `POST` | `/content-management/api/v2/documents/upload/{fileName}/{parentId}/publish` | Enviar e publicar arquivo | 5 — Enviar |
| `POST` | `/ecm/api/rest/ecm/documentPublisher/editDocument` | Editar documento após publicar | 5 — Edição após publicar |
| `DELETE` | `/content-management/api/v2/documents/{documentId}` | Remover documento (substituição) | 5 — Conflito com arquivo já enviado |
| `GET` | `/ecm/api/rest/ecm/crud/list/dm.business.DocumentTypeBI` | Listar tipos de documento | 4 — Escolhas na importação |
| `GET` | `/ecm/api/rest/ecm/topic/list` | Listar assuntos | 4 — Escolhas na importação |

---

### `POST` /content-management/api/v2/folders/{parentId}

**Criar pasta.** Cria uma pasta filha de `parentId`.

**Parâmetros**

| Nome | Em | Tipo | Obrigatório | Descrição |
|---|---|---|---|---|
| `parentId` | path | inteiro | sim | `documentId` da pasta-pai (raiz da carga, hoje `1104`) |

**Corpo** — `application/json`

```json
{
  "alias": "01234567000100"
}
```

| Campo | Tipo | Descrição |
|---|---|---|
| `alias` | texto | Nome da pasta (valor da coluna de pasta do CSV — o CNPJ) |

**Respostas**

`200` — pasta criada (resumido)

```json
{
  "documentId": 1239,
  "version": 1000,
  "companyId": 1,
  "documentDescription": "01234567000100",
  "parentDocumentId": 1104,
  "documentType": "1",
  "inheritSecurity": true,
  "deleted": false,
  "uuid": "9C01495E-E19B-40F9-B606-EBEDA39C763E"
}
```

- `documentId` é o id da pasta → gravar em `fornecedor.folder_id`.
- `documentType: "1"` = pasta.

---

### `POST` /api/public/2.0/search

**Buscar pasta pelo nome.** Busca textual (Solr) por documentos e pastas.

**Corpo** — `application/json`

```json
{
  "searchType": "DOCUMENT",
  "pattern": "01234567000100",
  "startPeriod": null,
  "endPeriod": null,
  "period": null,
  "ordering": "NEWEST",
  "limit": "10",
  "offset": "0"
}
```

| Campo | Tipo | Descrição |
|---|---|---|
| `searchType` | texto | Sempre `DOCUMENT` |
| `pattern` | texto | Texto buscado — o CNPJ |
| `startPeriod`, `endPeriod`, `period` | nulo | Sempre `null` (sem filtro de data — P23) |
| `ordering` | texto | `NEWEST` |
| `limit` | texto | Itens por página — `"10"` |
| `offset` | texto | Deslocamento para paginar até `totalHits` |

**Respostas**

`200` — encontrado

```json
{
  "content": {
    "timeElapsed": 3,
    "totalHits": 1,
    "offset": 2,
    "items": [
      {
        "DOCUMENT": [
          {
            "id": "1239",
            "name": "01234567000100",
            "createDate": "2026-11-27 11:53:35",
            "lastUpdateDate": "2026-11-27 11:53:35"
          }
        ]
      }
    ],
    "solrAvailable": true
  },
  "message": { "message": "OK", "detail": "OK", "type": "INFO", "errorCode": null }
}
```

`200` — nada encontrado (`items` traz um objeto vazio, não uma lista vazia)

```json
{
  "content": {
    "timeElapsed": 5,
    "totalHits": 0,
    "offset": 2,
    "items": [ {} ],
    "solrAvailable": true
  },
  "message": { "message": "OK", "detail": "OK", "type": "INFO", "errorCode": null }
}
```

`500` — erro

```json
{
  "code": "NotSupportedException",
  "message": "",
  "detailedMessage": "",
  "helpUrl": null,
  "details": []
}
```

- `id` vem como **texto** → converter para inteiro.
- Só vale resultado com `name` **exatamente** igual ao CNPJ; a busca também
  devolve itens cujo nome apenas contém o texto.
- O resultado não diz se o item é pasta nem qual é a pasta-pai.
- `solrAvailable: false` → tratar como erro.

---

### `GET` /content-management/api/v2/folders/{folderId}/documents

**Listar documentos de uma pasta.**

**Parâmetros**

| Nome | Em | Tipo | Obrigatório | Descrição |
|---|---|---|---|---|
| `folderId` | path | inteiro | sim | Pasta a listar |
| `order` | query | texto | não | Campo de ordenação — `documentId` |
| `page` | query | inteiro | não | Página, começa em **1** |
| `pageSize` | query | inteiro | não | Itens por página — a ferramenta usa `1000` (P5b) |

**Respostas**

`200` — lista (resumido; exemplo com `pageSize=1`)

```json
{
  "totalpages": 2,
  "totalrecords": "2",
  "currpage": 1,
  "invdata": [
    {
      "documentId": 1240,
      "version": 1000,
      "documentType": "2",
      "documentDescription": "teste.pdf",
      "physicalFileName": "teste.pdf",
      "parentDocumentId": 1239,
      "size": 6.67572E-6,
      "mimeType": "application/pdf",
      "fileUrl": "https://<ambiente>/volume/stream/private/Rmx1aWc=/<base64>.pdf"
    }
  ]
}
```

`500` — erro genérico (provavelmente `page` além da última)

```json
{
  "code": "IndexOutOfBoundsException",
  "message": "Oops, something went wrong! An unexpected error occurred. Contact your company administrator.",
  "detailedMessage": "",
  "helpUrl": null,
  "details": []
}
```

- Paginar de `page=1` até `totalpages`. `totalrecords` vem como **texto**.
- Comparar nomes por `physicalFileName` (`documentDescription` é editável).
- `size` está em **MB**, com casas decimais — só conferência aproximada.
- O `<base64>` do `fileUrl` decodifica para
  `?t=1&vol=Default&id=1240&ver=1000&file=teste.pdf&crc=167379534&size=7.0E-6&...`
  — traz o CRC (formato interno, usar só como conferência extra).
- O teste mostrou dois `teste.pdf` na mesma pasta: o Fluig **não bloqueia nome
  repetido**.
- Erro na listagem **nunca** significa "pasta vazia" (seção 6).

---

### `POST` /content-management/api/v2/documents/upload/{fileName}/{parentId}/publish

**Enviar e publicar arquivo** com as propriedades padrão da pasta.

**Parâmetros**

| Nome | Em | Tipo | Obrigatório | Descrição |
|---|---|---|---|---|
| `fileName` | path | texto | sim | Nome publicado (`nome_publicado`), codificado só no que o HTTP exige (P9b) |
| `parentId` | path | inteiro | sim | Pasta do fornecedor (`folder_id`) |

**Corpo** — `multipart/form-data`

| Campo | Tipo | Descrição |
|---|---|---|
| `file` | binário | Conteúdo do arquivo, enviado em *streaming* |

**Respostas**

`200` — publicado (resumido)

```json
{
  "documentId": 1241,
  "version": 1000,
  "companyId": 1,
  "parentDocumentId": 1239,
  "documentDescription": "teste.pdf",
  "phisicalFile": "teste.pdf",
  "documentType": "2",
  "documentTypeId": "Contratos",
  "topicId": 1,
  "iconId": 67,
  "colleagueId": "fluig",
  "versionOption": "0",
  "volumeId": "Default",
  "inheritSecurity": true,
  "publicDocument": false,
  "validationStartDate": 1795791654436,
  "crc": 2762158315,
  "phisicalFileSize": 0.011181831,
  "uuid": "34E609DB-6E83-4666-912F-EF4B999E83AC"
}
```

- Gravar `documentId`, `version` e `crc` (P10).
- `documentTypeId` e `topicId` são os padrões; a edição após publicar troca.
- Datas em milissegundos (`validationStartDate`).

---

### `POST` /ecm/api/rest/ecm/documentPublisher/editDocument

**Editar documento** (tipo, assunto, comentário, versão, palavras-chave,
validade, expiração). Usado só quando a carga tem "Editar documento após
publicar" ligado.

**Corpo** — `application/json`

```json
{
  "companyId": 1,
  "documentId": 1240,
  "version": 1000,
  "parentDocumentId": 1239,
  "documentDescription": "teste.pdf",
  "documentType": "2",
  "principalFileName": "teste.pdf",
  "inheritSecurity": true,
  "documentTypeId": "Financeiro",
  "infGeralVO": {
    "documentId": 1240,
    "documentTypeId": "Financeiro",
    "additionalComments": "Carga histórica",
    "versionDescription": "Carga inicial",
    "keyWord": "fornecedor",
    "topicId": 2,
    "validationStartDate": "27/11/2026",
    "expires": true,
    "expirationDate": "27/11/2030"
  }
}
```

| Campo | Tipo | Obrigatório | Origem |
|---|---|---|---|
| `companyId` | inteiro | **sim** | Resposta do upload |
| `documentId` | inteiro | **sim** | Resposta do upload |
| `version` | inteiro | **sim** | Resposta do upload |
| `parentDocumentId` | inteiro | **sim** | Resposta do upload |
| `documentDescription` | texto | **sim** | Resposta do upload |
| `documentType` | texto | **sim** | Resposta do upload (`"2"` = documento) |
| `principalFileName` | texto | **sim** | `phisicalFile` da resposta do upload |
| `inheritSecurity` | booleano | não | Sempre `true` — segurança herdada da pasta (P28) |
| `documentTypeId` / `infGeralVO.documentTypeId` | texto | não | Tela ou regra de classificação |
| `infGeralVO.additionalComments` | texto | não | Tela ou regra |
| `infGeralVO.versionDescription` | texto | não | Tela ou regra |
| `infGeralVO.keyWord` | texto | não | Tela ou regra |
| `infGeralVO.topicId` | inteiro | não | Tela ou regra (lista de assuntos) |
| `infGeralVO.validationStartDate` | texto `dd/MM/aaaa` | não | Tela ou regra |
| `infGeralVO.expirationDate` | texto `dd/MM/aaaa` | não | Coluna do CSV (P32) |
| `infGeralVO.expires` | booleano | não | Calculado: `true` quando há `expirationDate` |

**Não enviar:** `securityPermissionVOs`, `publicDocument` e os demais campos da
tela de edição — alterariam a segurança e a visibilidade do documento (P28).

**Respostas**

`200` — editado

```json
{
  "documentId": "1240",
  "version": "1000",
  "msgId": "Document Edited:teste.pdf"
}
```

`500` — falta algum campo obrigatório

- Sucesso = `msgId` começando com `Document Edited` e `documentId` igual ao
  enviado. `documentId` e `version` vêm como **texto**; a `version` não muda.

---

### `DELETE` /content-management/api/v2/documents/{documentId}

**Remover documento.** O documento vai para a **lixeira** e continua ocupando
espaço até ela ser esvaziada (P20).

**Parâmetros**

| Nome | Em | Tipo | Obrigatório | Descrição |
|---|---|---|---|---|
| `documentId` | path | inteiro | sim | Documento a remover — só ids gravados pela própria ferramenta |

**Corpo** — nenhum

**Respostas**

`200` ou `204` — removido (corpo vazio)

`404` — documento não existe (corpo em texto, não é JSON)

```text
{Documento com id {0} não foi encontrado.}
```

`500` — sem permissão ou documento bloqueado (corpo em texto, não é JSON)

```text
{Form 747 - <nome do formulário> cannot be deleted because it is related to the Workflow Process<id do processo> - 1}
```

- A decisão é pelo **código HTTP**; o corpo só é gravado no evento.

---

### `GET` /ecm/api/rest/ecm/crud/list/dm.business.DocumentTypeBI

**Listar tipos de documento** cadastrados (API interna do Fluig; aceita OAuth).

**Parâmetros**

| Nome | Em | Tipo | Obrigatório | Descrição |
|---|---|---|---|---|
| `page` | query | inteiro | não | Página, começa em **1** |
| `rows` | query | inteiro | não | Itens por página — `100` |
| `offset` | query | inteiro | não | `0` |
| `_search` | query | booleano | não | `false` |
| `sidx` | query | texto | não | Vazio |
| `sord` | query | texto | não | `asc` |

**Respostas**

`200` — lista

```json
{
  "recordsReturned": 3,
  "totalRecords": 3,
  "pageSize": 100,
  "invdata": [
    { "documentTypePK": { "companyId": 1, "typeId": "Contratos" }, "description": "Contratos" },
    { "documentTypePK": { "companyId": 1, "typeId": "Financeiro" }, "description": "Financeiro" },
    { "documentTypePK": { "companyId": 1, "typeId": "Geral" }, "description": "Genérico" }
  ],
  "totalpages": 1,
  "totalrecords": "3",
  "currpage": 1
}
```

- Mostrar `description`; gravar e enviar `documentTypePK.typeId` (podem ser
  diferentes: "Genérico" × `Geral`).
- Paginar por `page` até `totalpages`.

---

### `GET` /ecm/api/rest/ecm/topic/list

**Listar assuntos** (API interna do Fluig; aceita OAuth).

**Parâmetros** — nenhum obrigatório

**Respostas**

`200` — lista

```json
{
  "recordsReturned": 2,
  "totalRecords": 2,
  "startIndex": 0,
  "pageSize": 30,
  "invdata": [
    { "topicPK": { "companyId": 1, "topicId": 1 }, "description": "Diversos", "mandatory": false },
    { "topicPK": { "companyId": 1, "topicId": 2 }, "description": "Qualificação de Fornecedor", "mandatory": false }
  ],
  "totalpages": 1,
  "totalrecords": "2",
  "currpage": 0
}
```

- Mostrar `description`; enviar `topicPK.topicId` (inteiro).
- Aqui `currpage` começa em **0** (nas outras listagens, em 1). Com
  `totalpages` > 1, paginar.
