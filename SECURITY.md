# Política de segurança

## Versões com suporte

Correções de segurança são feitas na versão mais recente publicada e na `main`.

## Como relatar uma vulnerabilidade

**Não abra issue pública** para falhas de segurança.

Use o relato privado do GitHub: aba **Security → Report a vulnerability** deste
repositório. Inclua:

- o que é possível fazer explorando a falha e em quais condições;
- passos para reproduzir (com dados fictícios: nunca envie credenciais, bancos
  ou documentos reais);
- versão do DocBridge e sistema operacional.

Você recebe uma resposta inicial em até 7 dias. A correção e a divulgação são
combinadas com quem relatou.

## Escopo

Interessam especialmente:

- vazamento de credenciais OAuth (código, banco, logs, configuração, executável);
- envio de dados para destinos diferentes do host configurado;
- desativação da verificação de certificado HTTPS;
- duplicação ou remoção indevida de documentos no Fluig.
