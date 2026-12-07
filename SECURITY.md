# Segurança

## Reportando uma vulnerabilidade

Se você encontrou uma vulnerabilidade de segurança neste projeto, **não abra uma issue pública**. Envie um e-mail para o mantenedor (veja o perfil do GitHub) descrevendo:

- O problema e o impacto.
- Passos para reproduzir.
- Versão do app afetada.

Você receberá uma resposta em até 7 dias. Correções confirmadas serão publicadas em uma Release e creditadas (se desejar).

## Escopo

- O app guarda o token de API cifrado com o DPAPI do Windows (amarrado à conta e à máquina). Copiar o arquivo para outra máquina não funciona.
- Nenhuma senha é armazenada; a API do NetBox só aceita token.
- A única parte do app que baixa e executa um binário é a atualização automática, e a URL é validada (HTTPS, host do GitHub) antes de qualquer byte sair.
- O repositório precisa ser público para a checagem de atualizações funcionar sem autenticação; nenhum token é embutido no executável.

## Fora do escopo

- Instâncias do NetBox configuradas pelo usuário (URL fixa no código, `app/config.py`).
- Vulnerabilidades em dependências de terceiros: reporte ao projeto de origem; avisaremos quando houver atualização.
