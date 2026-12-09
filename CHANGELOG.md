# Changelog

Todas as mudanças notáveis deste projeto serão documentadas neste arquivo.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o [versionamento semântico](https://semver.org/lang/pt-BR/). A versão do aplicativo vive em três arquivos mantidos em sincronia: `app/version.py` (lido pelo Python), `instalador.iss` (lido pelo Inno Setup) e `version_info.txt` (lido pelo Windows). O teste `tests/test_version.py` falha se algum deles divergir dos outros dois.

## [1.4.0] - 2026-12-09

### Mudado

- **A interface migrou de Qt (PySide6) para pywebview (WebView2).** Mesmas telas, mesma paleta (os tokens de `app/ui/tokens.py` agora viram variáveis CSS em `app/web/styles.css`), mesmo fluxo e o mesmo núcleo Python — `netbox_client`, `provision`, planos de importação, planilhas, relatórios e credenciais não mudaram de comportamento. O que mudou foi a casca: `app/web/` (HTML/CSS/JS puro, sem build), a ponte `app/web_api.py` (`window.pywebview.api.*` chama o Python; eventos voltam por `evaluate_js`, com fila pré-`api.ready()`) e a sessão em thread (`WebSession`/`SessionThread`, sem sinais Qt). O executável caiu de ~50 MB para a faixa de ~14 MB por não embutir mais o Qt.
- **Pré-requisito novo:** o runtime **Microsoft Edge WebView2** precisa estar presente (já vem no Windows 11 e no Windows 10 atualizado; sem ele, a janela não abre). O seletor de arquivos continua nativo (diálogo do pywebview), mas **arrastar a planilha para a área de soltar abre o seletor em vez de ler o caminho** — o WebView2 não expõe ao JS o caminho local do arquivo arrastado.

## [1.3.2] - 2026-11-25

### Corrigido

- **"Failed to load Python DLL" na primeira abertura depois de instalar ou atualizar.** Fechar o aviso e abrir o app de novo funcionava, o que dava a impressão de instalação instável. Não era: o app é um executável *onefile* do PyInstaller e, enquanto roda, mantém no ambiente `_PYI_ARCHIVE_FILE`, `_PYI_APPLICATION_HOME_DIR` e `_PYI_PARENT_PROCESS_LEVEL` — o mecanismo pelo qual o bootloader reconhece os próprios processos filhos. Ao baixar e agendar a atualização, o Setup herdava essas variáveis e as repassava ao `.exe` que ele abre no `[Run]`. Como a atualização é por cima (mesmo caminho de arquivo), o `_PYI_ARCHIVE_FILE` herdado casava exatamente com o executável novo: o bootloader concluía que era o processo **filho** do app antigo, não extraía nada e tentava carregar `python312.dll` da pasta `_MEI` do app anterior, já apagada. O atalho funcionava por não carregar esse ambiente.

  Corrigido nas duas pontas, porque uma só não cobre quem já está em versão antiga:
  - `app/update_download.py`: o processo que agenda a instalação agora recebe o ambiente **sem** as variáveis do bootloader (`ambiente_sem_pyinstaller`), então a cadeia nem começa;
  - `instalador.iss`: o `[Run]` abre o app via `cmd` com `PYINSTALLER_RESET_ENVIRONMENT=1`, o mecanismo oficial do bootloader para ignorar o ambiente herdado. Isso protege quem atualiza **de** uma versão antiga, cujo código ainda repassa as variáveis.

  Reproduzido e verificado contra o `.exe` real instalado: com o ambiente herdado e a pasta `_MEI` ausente, o app morre com exatamente o texto do relato (`Failed to load Python DLL '...\_MEI00002c02\python312.dll'`); com `PYINSTALLER_RESET_ENVIRONMENT=1`, carrega. O valor com espaço (`1 `, que é o que `set VAR=1 &` grava no `cmd`) **não** funciona — o bootloader compara com `1` exato —, por isso o `set` no instalador usa aspas.

## [1.3.1] - 2026-11-25

### Corrigido

- **Janelinhas vazias piscando no centro da tela ao abrir o app.** Durante a montagem da interface, três ou quatro janelas minúsculas apareciam e sumiam em sequência, sem conteúdo. Não havia nada sendo executado: eram `QLabel`s que o Qt mostrava como janelas de verdade. O `SectionHeader` — usado nos 12 cards do app — criava o subtítulo, chamava `setVisible(True)` **antes** de o label entrar num layout e só então o adicionava. Um widget visível e sem pai é, para o Qt, uma janela de nível superior: ele a exibia de fato e a destruía no `addWidget` seguinte. A regra agora é usar `hide()` quando o conteúdo está vazio, nunca `setVisible(True)` em widget ainda solto. O mesmo padrão existia, adormecido, em `StatTile` e `Banner`, e foi corrigido junto para não voltar ao reordenar um construtor. Medido por instrumentação do evento `Show`: o app abria **13 janelas de nível superior** (a principal e 12 labels) e passou a abrir **1**.
- Teste novo `tests/test_sem_janelas_fantasma.py` monta a casca inteira e falha se qualquer widget se mostrar como janela — verificado contra o defeito real, não passou por acidente.

## [1.3.0] - 2026-11-25

### Adicionado

- **Passo a passo do token na tela de login.** A linha cinza "Profile → API Tokens → Create" virou uma lista numerada em quatro passos, para quem nunca mexeu na API do NetBox.
- **Botão "Abrir a página de tokens no navegador"**, que leva direto a `/user/api-tokens/add/` no servidor configurado. Como o usuário já tem a sessão do NetBox aberta no navegador, a página vem autenticada e ele só clica em Criar e copia — o app nunca pede a senha. Se o navegador não abrir, a URL aparece no aviso em vez de silêncio.

### Acessibilidade

- **Foco de teclado visível em todos os controles.** Botões tinham apenas troca de `border-color`, o que sumia no `ghost` (borda transparente) e sobre o acento do primário; agora o foco desenha um anel de 2px na cor de texto (15:1 no escuro, 17:1 no claro). Botões de ícone, itens de link e a linha selecionada da tabela também passaram a mostrar foco.
- **Tabela operável por teclado.** `Enter` e `Espaço` na linha selecionada fazem o mesmo que o duplo clique. Antes, abrir o relatório no Histórico exigia mouse. A dica na tela passou a citar as duas formas.
- **Nome acessível nos controles sem texto.** Botões só de ícone (atualizar, tema), o `X` de fechar toast e o campo de busca anunciam o que fazem; o campo de token ganhou nome e descrição. Nenhum dos dois existia antes.
- **Área clicável do fechar toast** subiu de 20×20 para 24×24 (piso do WCAG 2.5.8), e os botões principais de 36 para 40px.

### Corrigido

- **Aviso de token guardado encostava no passo a passo.** Em 1920×1080 com 125% de escala o texto "Já existe um token guardado" ficava a −3px da base do painel (sobreposto). Causa: o botão "Abrir página de tokens" tinha `minimumSizeHint` de 478px e empurrava o painel para 502px dentro de um cartão de 420 — o painel transbordava, o texto era medido numa largura falsa e o layout comprimia. Corrigido com largura fixa do cartão, política `Ignored` no botão e recálculo da altura dos passos na largura real. O teste `test_login_layout.py` agora também verifica esse espaçamento, nos quatro tamanhos de janela.
- **Texto do passo a passo se sobrepunha na tela de login.** O mesmo defeito do campo do servidor: o `QVBoxLayout` do cartão comprimia o painel abaixo da altura que o conteúdo pedia (214px onde precisava de 261), e as linhas de cada passo se cruzavam. O painel agora usa `SetMinimumSize` no layout e o formulário ficou rolável, então em janela baixa a tela rola em vez de espremer. Um teste novo (`tests/test_login_layout.py`) mede, em quatro tamanhos de janela, se algum texto com quebra de linha ficou menor que a altura necessária — é a trava contra a terceira reincidência.
- **Contraste abaixo do mínimo em texto pequeno.** `text_faint` (legendas e dicas, 11-12px) estava em 3,2-3,9:1 e passou a 4,7-5,2:1 nos dois temas. No tema claro, as cores semânticas de badge (sucesso, atenção, info) estavam entre 3,9 e 4,5:1 e agora passam de 4,6:1.
- **Toast usava a cor do tema escuro no tema claro.** A cor do tipo saiu do módulo e passou a vir da paleta ativa.
- **Quatro estados ativos ao mesmo tempo** na lista estática "Como funciona": as bolinhas eram todas `current`, o que esvaziava o significado do acento. Viraram neutras.
- **Mesmo conceito com dois nomes:** "Prefixos" no painel e "Prefixes" nas configurações; "IP addresses" e "IPs"; "Locations"/"Regions"/"Journal entries" sem tradução. Unificados em pt-BR.
- **Card de execuções vazio ocupava ~240px** no fim do painel; agora acompanha o conteúdo (200px) e não estica.
- **Tabela que ficava invisível** ao receber linhas depois de já ter passado pelo estado vazio (`maximumHeight` zerado por `fit_height`).

## [1.2.2] - 2026-11-24

### Corrigido

- **Atualização não conseguia substituir o `.exe`.** O app abria o `Setup.exe` com ele mesmo ainda aberto; o Windows trava o executável em uso e o Inno Setup falhava ao movê-lo ("sem permissão"). Agora o app **agenda** a instalação para depois de sair e **fecha sozinho**: um script em `%TEMP%` espera o processo terminar (`Wait-Process`) e só então abre o Setup.
- **Instalador fecha o app durante o upgrade.** `CloseApplications=force` no `.iss`: o Inno Setup usa o Restart Manager do Windows para encerrar o app antes de trocar o arquivo. Isso também resolve para quem ainda está na 1.2.0 ou 1.2.1, cuja lógica de fechar o app era falha — o próprio instalador cuida disso.

## [1.2.1] - 2026-11-24

### Corrigido

- **Listas suspensas do modelo não apareciam no Google Sheets.** A validação era gravada como `=Listas!$A$2:$A$…`, com `=` na frente. O Excel aceita e conserta ao salvar, mas o Google Sheets não interpreta essa forma e rebaixa a célula a texto livre — Site, Papel (role) e, no modelo de links, Device ficavam sem menu. A fórmula agora vai sem o `=`, no formato que os dois programas leem. Planilhas já importadas no Sheets precisam ser geradas de novo.
- **Ícones cortados em telas com escala do Windows acima de 100%.** O desenho era ampliado duas vezes (o `devicePixelRatio` era aplicado no pixmap e de novo na escala do `QPainter`), então o ícone era cortado na borda e sobrava um fragmento que parecia uma vírgula antes do texto na barra lateral e nos botões.
- **Campo do servidor com as duas linhas sobrepostas na tela de login.** Rótulo e URL viraram um único texto de duas linhas, com altura mínima fixa, em vez de duas `QLabel` empilhadas que dependiam da métrica da fonte.
- **Janela abrindo maior que a área útil da tela.** Em notebook com escala de 150%, o tamanho fixo de 1280×880 deixava a barra de título acima do topo do desktop, sem como arrastar, minimizar ou fechar. A janela agora se limita à área útil, centraliza e reduz o tamanho mínimo quando a tela é menor.
- **`(s)` vazando na interface.** Textos como `4 pronto(s)`, `2 referência(s) a criar` e `1 linha(s) ainda bloqueada(s)` passaram a concordar em número (`app/text.py`, `plural()`). O mesmo vale para o resumo, o diálogo de links e o histórico (`1 criado · 2 erros`).
- Mensagens de validação de planilha sem o `(s)`: "Coluna obrigatoria ausente" / "Colunas obrigatorias ausentes" e "Nome duplicado na linha:" / "nas linhas:".

### Removido

- Código morto sem nenhuma referência: aliases de cor legados do `theme.py` (`TEXT`, `CARD`, `ERROR`…), `build_dark_palette`, `current_mode`, `can_store`, `site_tenants`, `writable_optional_columns`, `CONTENT_MAX_WIDTH` e os componentes `EmptyState`, `field_label` e `spacer`.

## [1.2.0] - 2026-11-03

### Alterado

- **Interface reorganizada em casca e páginas.** A janela deixou de ser uma tela única com grupos empilhados: agora há barra lateral (Visão geral, Importação, Links IP, Histórico, Configurações), cabeçalho com título, migalha, estado da conexão e ações globais, e páginas independentes. Nenhuma lógica de negócio mudou de comportamento — `session.py`, `provision.py`, `import_plan.py`, `link_plan.py`, `link_sheet.py` e `spreadsheet.py` continuam sendo os donos das regras.
- **Design system centralizado** em `app/ui/` (tokens, folha de estilos, ícones desenhados e componentes). Nenhuma tela escreve cor literal: `theme.palette()` é a única fonte, e o QSS é gerado a partir dos tokens.
- **Tema claro e escuro**, com alternância no cabeçalho e nas Configurações. A escolha é lembrada em `preferences.json` (pasta de dados do usuário) e vale para todas as telas.
- **Fluxo de importação em quatro etapas visíveis** (Origem → Revisão → Envio → Resumo), com arrastar-e-soltar da planilha, busca e ordenação na tabela do plano, criação de referências como ação principal quando é o próximo passo obrigatório e resumo por linha ao final. O mesmo desenho foi aplicado aos links IP.
- **Nova página de Histórico**, que lê os relatórios JSON gravados em `reports/` e mostra execução, tipo, contagens e situação; duplo clique abre o relatório.
- **Configurações** reúnem conexão, token (com a proteção em uso), aparência e o ambiente técnico descoberto (permissões, contagens, objetos e custom fields).
- **Ícones desenhados com QPainter** em `app/ui/icons.py`, com um único estilo, em vez de misturar glifos e bibliotecas externas.
- **Conexão muito mais rápida.** A descoberta passou a pedir só os campos que o app usa (7.153 sites com payload completo eram 13 s), o inventário de devices saiu do login e é carregado apenas quando uma ação de links o exige, e a tela de carregamento mostra a etapa em andamento. Na instância de referência (7.153 sites, 5.549 devices), o login caiu de **28,7 s para ~6,5 s**; o inventário (~12,3 s) só é pago na primeira ação de links da sessão.

### Adicionado

- `app/history.py`: leitura dos relatórios (pura, testável offline; arquivo corrompido é ignorado).
- `app/preferences.py`: preferências locais pequenas (hoje, só o tema), com tolerância a arquivo corrompido.
- Resultado por linha no evento de conclusão da importação, usado pela tela de resumo (o arquivo de relatório continua com o mesmo formato).
- Testes do design system, da tabela, do fluxo em etapas, do histórico e das preferências (502 testes no total).
- Capturas novas em `docs/screenshots/` (login, carregamento, painel, importação, links, configurações, diálogo de revisão, tema claro e aviso de atualização).

### Corrigido

- A tela de login e o carregamento não exibem mais o servidor real nas capturas de tela do README (o endereço fictício é aplicado no módulo de cada página).
- Tabelas de poucas linhas não ficam mais com uma área vazia desproporcional: a altura acompanha o número de linhas.
- O aviso de rede lenta só aparece quando a descoberta fica 6 s sem avançar; cada etapa concluída reinicia a contagem.

## [1.1.0] - 2026-10-29

### Adicionado

- **Módulo de links IP**: uma parte própria do app para documentar o enlace de internet de cada site numa planilha só. Cada linha vira o prefixo do bloco público (escopo no site), o prefixo do bloco LAN, o `ipam.ip-address` do roteador na interface WAN e, **quando o device ainda não existir no site, o próprio device** — criando fabricante e device-type que faltarem.
- Planilha modelo de links (`modelo_links_netbox.xlsx`), com as colunas Site, Device, Bloco público, Interface, IP do link, Bloco LAN, Papel do prefixo, Adicionar ao Zabbix, Descrição e Fornecedor/chamado, e listas suspensas de Site e Papel alimentadas pelo NetBox.
- Validação de CIDR antes do envio: o bloco é normalizado para a rede (`...241/30` vira `...240/30`), o IP do link tem de pertencer ao bloco, rede/broadcast de /30 ou maior são recusados, e bloco ou IP repetido em duas linhas é erro nas duas.
- IP do link em branco é deduzido do bloco (primeiro utilizável em /30, o segundo endereço em /31), sempre com aviso no plano: nada é inventado em silêncio.
- Escrita idempotente do prefixo (`GET` por `prefix` → `POST`/`PATCH`), com o vínculo do site no formato da instância: `scope_type`/`scope_id` na 4.3+, `site` nas anteriores, decidido pelo `OPTIONS` do endpoint.
- Interface do link procurada **pelo nome** (`wan1` por padrão) e criada se faltar; `primary_ip4` só é definido quando o device ainda não tem um, para não trocar em silêncio o IP de gerência do roteador.
- Relatórios próprios da importação de links (`netbox-links-<data-hora>.log/.json/.csv`), com o `X-Request-ID` de cada escrita.
- Versão executável em Linux a partir do código-fonte (`tools/rodar_linux.sh`), para testar planilhas sem gerar o `.exe`: cria o `.venv`, instala as dependências e abre o app; `--testes` roda a suíte.
- Cofre do token com backend por plataforma: DPAPI no Windows, chaveiro do sistema (`keyring`) quando existir e, na falta dele, arquivo com permissão `0600`. A tela mostra qual proteção está em uso.

### Alterado

- Os testes de janela e de caminhos passam a rodar também no Linux (a suíte inteira roda lá; 429 testes).
- A pasta de dados do usuário segue o XDG no Linux (`$XDG_DATA_HOME` ou `~/.local/share/ImportadorNetBox`).

## [1.0.1] - 2026-09-28

### Alterado

- Publica a 1.0.1 para fechar o ciclo da verificação de atualizações: um app 1.0.0 instalado passa a avisar que existe a 1.0.1 e oferece o botão de baixar o instalador. Os binários da 1.0.0 foram gerados antes de a verificação de atualizações existir, então quem baixou a Release antiga não tinha o recurso.
- Atualiza a linha de copyright do `LICENSE` para o nome completo do autor.

## [1.0.0] - 2026-09-25

### Adicionado

- App desktop em Python + PySide6 que documenta câmeras e switches no NetBox via API REST (JSON sobre HTTP com token de API), sem scraping.
- Login por token de API: a URL do servidor é fixa no código e só o token é informado na tela. O token guardado fica cifrado pelo DPAPI do Windows, amarrado à conta e à máquina do usuário; com token guardado o login é pulado, e o botão "Esquecer token guardado" apaga o token local. O cabeçalho mostra quem é o dono do token.
- Descoberta do ambiente ao conectar: sites, papéis, tipos de device, fabricantes, contagens, custom fields e o que o token pode fazer em cada endpoint, com resumo na tela, painel "Detalhes técnicos (avançado)", opção de salvar o schema em JSON e botões "Atualizar" e "Sair".
- Geração da planilha modelo (`modelo_cameras_netbox.xlsx`) com as listas suspensas de Site e Papel preenchidas a partir do NetBox.
- Importação de planilhas `.xlsx` e `.csv`, com validação linha a linha e plano de importação antes do envio; referências ausentes (fabricante, device-type) só são criadas com confirmação explícita; botão de importar bloqueado enquanto houver linha com erro, referência pendente ou campo obrigatório sem valor; barra de progresso por device, botão de cancelar e resumo final com amostras dos erros e o caminho do relatório.
- Idempotência na escrita: cada objeto passa por `GET` antes de `POST` (criar) ou `PATCH` (atualizar); rodar a mesma planilha de novo não duplica nada.
- Suporte aos custom fields obrigatórios da instância (`Validavel` no device e `add_to_zabbix` no IP address), com o valor do campo `select` descoberto por amostragem de um IP existente.
- Rede em passos independentes (interface, depois IP, depois `primary_ip4`): falha em um passo vira aviso e o device permanece gravado. O IP é opcional e, sem ele, o `primary_ip4` não é definido.
- Todo device gravado com status `active`, que não vem da planilha.
- Relatórios de cada importação em `reports/`: log com uma linha por device, JSON com resumo e o `X-Request-ID` de cada escrita, e CSV com o resultado por linha.
- Reconexão aceitando o certificado quando o NetBox é acessado por IP interno com certificado autoassinado, decisão registrada no schema do ambiente.
- Verificação de atualizações ao abrir: o app conhece a própria versão (`app/version.py`) e consulta a última Release publicada numa thread própria, sem travar a interface. Havendo versão mais nova, aparece um aviso com o número da versão e o botão **Baixar e instalar**, que baixa o instalador em streaming, mostra o progresso e o abre para o Inno Setup fazer o upgrade por cima. A consulta automática falha em silêncio quando não há internet; a falha de um download pedido pelo usuário aparece na tela. Como essa é a única parte do app que baixa e executa um binário, a URL só é aceita se for HTTPS de um host do GitHub.
- Teste que falha se a versão divergir entre `app/version.py`, `instalador.iss` e `version_info.txt` (`tests/test_version.py`).
- CI no GitHub Actions (`.github/workflows/tests.yml`): suíte de testes em Windows (Python 3.12 e 3.14) e lint com Ruff em Linux.
- Distribuição em dois binários na Release: instalador Inno Setup 6 por usuário (sem administrador, atalho no Menu Iniciar, desinstalador, atualizável por cima) e executável portátil, gerado pelo PyInstaller como arquivo único, sem console, com ícone e metadados de versão.
- Suíte de 345 testes com `unittest` (apenas stdlib, roda sem rede) cobrindo a leitura e validação da planilha, o plano de importação, o cliente HTTP, o provisionamento, a sessão, a verificação de atualizações, o download do instalador, as credenciais, os caminhos e partes da interface.
- Tema escuro na identidade do NetBox, fonte Inter, notificações toast e tela de carregamento com spinner.

### Alterado

- Relatórios e log de erros passam para `%LOCALAPPDATA%\ImportadorNetBox` quando a pasta ao lado do executável não é gravável.

[1.4.0]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.3.2...v1.4.0
[1.3.2]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.3.1...v1.3.2
[1.3.1]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.2.2...v1.3.0
[1.2.2]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.2.1...v1.2.2
[1.2.1]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/lucasdaniel2201/netbox-device-importer/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/lucasdaniel2201/netbox-device-importer/releases/tag/v1.0.0
