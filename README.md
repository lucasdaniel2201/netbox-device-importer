# Importador de Câmeras para NetBox

[![Testes](https://github.com/lucasdaniel2201/netbox-device-importer/actions/workflows/tests.yml/badge.svg)](https://github.com/lucasdaniel2201/netbox-device-importer/actions/workflows/tests.yml)
[![Licença: MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-blue.svg)](LICENSE)
[![Plataforma: Windows 10/11](https://img.shields.io/badge/Windows-10%2F11-0078D6.svg)]()
[![Python 3.12 | 3.14](https://img.shields.io/badge/python-3.12%20%7C%203.14-blue.svg)]()

Registra em lote o parque de câmeras e switches no NetBox a partir de uma planilha, com prévia do que será criado antes de enviar qualquer coisa — e roda como aplicativo Windows instalável, sem precisar de Python.

App desktop em Python + pywebview (WebView2 sobre HTML/CSS/JS puro, sem build) que documenta câmeras e switches no **NetBox v4.3.6** usando a **API REST** (`/api/...`). Não há scraping: tudo é JSON sobre HTTP com um token de API.

**Projetos relacionados:** este app é o par do
[zabbix-camera-importer](https://github.com/lucasdaniel2201/zabbix-camera-importer),
que coloca o mesmo parque de câmeras para **monitorar** no Zabbix. Um registra o
que existe no NetBox; o outro garante que o que existe seja monitorado. A
planilha de entrada pode ser a mesma nos dois.

O app é pensado para usuário leigo: login por token, geração de planilha modelo com listas suspensas do próprio NetBox, prévia do que será criado antes de enviar qualquer coisa e relatórios da execução — numa interface em tema escuro ou claro, com navegação por páginas.

**Sumário**

- [Para quem vai usar](#para-quem-vai-usar)
- [Para quem vai mexer no código](#para-quem-vai-mexer-no-código)
- [Como usar](#como-usar)
- [Interface](#interface)
- [Links IP (blocos e endereço do link)](#links-ip-blocos-e-endereço-do-link)
- [Regras da importação](#regras-da-importação)
- [Relatórios](#relatórios)
- [Verificação de atualizações](#verificação-de-atualizações)
- [Arquitetura](#arquitetura)
- [Testes](#testes)
- [Rodar no Linux (para testar)](#rodar-no-linux-para-testar)
- [Build do executável](#build-do-executável)
- [Instalador e portátil](#instalador-e-portátil)
- [Ao lançar uma nova versão](#ao-lançar-uma-nova-versão)
- [Onde o app grava arquivos](#onde-o-app-grava-arquivos)
- [Limitações conhecidas](#limitações-conhecidas)
- [Status](#status)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Controle de versão](#controle-de-versão)
- [Licença](#licença)

## Para quem vai usar

Baixe o `ImportadorCamerasSetup-<versão>.exe` mais recente na página de **Releases** do repositório e execute. A instalação é **por usuário** (não pede administrador), cria atalho no Menu Iniciar e tem desinstalador.

Requisitos: Windows 10/11 x64 **com o runtime Microsoft Edge WebView2** (já vem no Windows 11 e no Windows 10 atualizado; sem ele, a janela não abre). Não precisa de Python instalado.

A mesma Release traz o **executável portátil** (`ImportadorCameras.exe`), para o caso de não dar para instalar. A escolha entre os dois está em *Instalador e portátil*, mais abaixo.

## Para quem vai mexer no código

```powershell
pip install -r requirements.txt
python -m app.web_main
```

Sem console — e sem ver traceback nem os logs `[netbox]`:

```powershell
pythonw run_app.py
```

Dependências: `openpyxl`, `requests`, `pywebview` (`requirements.txt`, com versão fixada). Em desenvolvimento, o WebView2 do sistema renderiza a interface.

Veja também [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) e o [Código de Conduta](CODE_OF_CONDUCT.md).

Para o lint (o CI roda exatamente este comando):

```powershell
pip install -r requirements-dev.txt
python -m ruff check .
```

Observação sobre certificado: quando o NetBox é acessado por IP interno com certificado autoassinado, a primeira tentativa de conexão falha e o app repete a conexão aceitando o certificado. Essa decisão fica registrada no schema do ambiente (não é escondida).

## Como usar

O app abre no **login por token**. Com token guardado, ele pula o login, conecta sozinho e abre a **visão geral** do ambiente.

| Login por token | Conectando e descobrindo | Visão geral |
| --- | --- | --- |
| ![Tela de login, com o campo de token](docs/screenshots/login.png) | ![Tela de carregamento com spinner](docs/screenshots/carregando.png) | ![Painel com os números do ambiente e as próximas ações](docs/screenshots/painel.png) |

### Login

- A URL do servidor é fixa no código (`app/config.py`). Só o **token de API** é informado na tela.
- O token fica guardado **cifrado pelo DPAPI do Windows** (`app/credentials.py`), amarrado à conta e à máquina do usuário. Copiar o arquivo para outra máquina não funciona. Nenhuma senha fica em disco.
- Com token guardado, o login é pulado e o app vai direto ao carregamento. O botão "Esquecer token guardado" apaga o token local.
- As permissões de API são as do dono do token; o app mostra quem é esse usuário no cabeçalho.
- Onde achar o token: no NetBox, clique no seu nome (canto superior direito) → Profile → API Tokens → Create.

### Interface

Depois de conectar, a janela tem **barra lateral**, **cabeçalho** e cinco páginas. A navegação não recarrega nada: cada página mantém seu estado (filtro, tabela, árvore expandida).

| Importação | Links IP | Configurações |
| --- | --- | --- |
| ![Página de importação de câmeras](docs/screenshots/importacao.png) | ![Página de links IP](docs/screenshots/links.png) | ![Configurações com o ambiente técnico](docs/screenshots/configuracoes.png) |

- **Visão geral**: tamanho do ambiente (sites, papéis, tipos de device, devices, IPs e prefixos), o próximo passo recomendado e as últimas execuções gravadas em disco.
- **Importação**: ponto de partida da importação de câmeras e switches — baixar o modelo e abrir o diálogo de importação.
- **Links IP**: o mesmo para o enlace de internet de cada site.
- **Histórico**: cada execução registrada em `reports/`, com tipo, contagens e situação. Duplo clique abre o JSON.
- **Configurações**: conexão, token (com a proteção em uso), aparência e o ambiente técnico (permissões do token, contagens, objetos e custom fields), com a opção de salvar o schema.

O **cabeçalho** mostra o estado da conexão, o título da página atual e as ações globais: atualizar o ambiente, alternar o tema e ver as iniciais do dono do token. O estado fica verde quando conectado e âmbar quando o certificado TLS foi aceito sem verificação.

**Tema claro e escuro**: a alternância está no ícone do cabeçalho e em Configurações → Aparência. A escolha é lembrada em `preferences.json` e vale para todas as telas.

![Painel no tema claro](docs/screenshots/painel-claro.png)

### Ambiente NetBox

Ao conectar, o app descobre o ambiente: sites, papéis (roles), tipos de device, fabricantes, contagens gerais, custom fields e o que o token pode fazer em cada endpoint. A visão geral resume os números; a árvore completa fica em **Configurações → Ambiente técnico**, com a opção de salvar o schema em JSON.

- **Baixar planilha modelo** (na visão geral): gera o `modelo_cameras_netbox.xlsx` com as listas de Site e Papel preenchidas a partir do NetBox.
- **Importar planilha**: abre o diálogo de importação com o fluxo em etapas.
- **Links IP**: gera o `modelo_links_netbox.xlsx` e abre a importação de links (blocos e endereço do link), que não passa pela importação de devices. O inventário de devices que os links usam é lido na primeira ação de links da sessão, com aviso na tela; ele não atrasa o login nem a importação de câmeras.

### Tempo de conexão

A descoberta pede só os campos que o app usa e não baixa o inventário inteiro de devices no login. Na instância de referência (7.153 sites, 5.549 devices, certificado autoassinado), o login caiu de **28,7 s para ~6,5 s**. A tela de carregamento mostra a etapa em andamento ("Lendo sites…", "Contando devices…", "Lendo permissões do token…") e o aviso de rede lenta só aparece se a descoberta ficar 6 s sem avançar.

O inventário de devices (id, nome e site) é a parte mais cara (~12 s nessa instância) e só é necessário para conferir o site dos links. Por isso ele é carregado sob demanda, na primeira ação de links da sessão; a página mostra "Carregando inventário de devices" e libera os botões ao terminar. Se a leitura falhar, o app avisa que a conferência de site será feita durante a importação.

### A planilha modelo

Colunas: Nome do host, Site, Papel (role), IP, Fabricante, Modelo, Firmware, Endereço MAC, Servidor (NVR), Descrição.

- **Nome do host**: obrigatório, até 64 caracteres (limite do campo no NetBox), sem duplicados.
- **Site**: obrigatório; sai como lista suspensa alimentada pela aba de apoio "Listas".
- **Papel**: opcional; em branco vale o papel padrão do app (`Camera`, em `app/import_plan.py`). Câmeras e switches podem ir no mesmo arquivo, com o papel por linha.
- **IP**: opcional; um device pode ficar documentado sem endereço (caso do switch sem IP).
- **Fabricante + Modelo**: compõem o device-type; se a combinação não existir no NetBox, o app oferece criar.
- **Firmware** e **Servidor (NVR)**: vão para o campo `comments` do device.
- **Endereço MAC** e **Descrição**: interface principal e descrição do device.

Aceita `.xlsx` (com listas suspensas) ou `.csv` (sem listas; o app avisa para conferir Site e Papel à mão).

### Diálogo de importação

O diálogo tem quatro etapas visíveis — **Origem**, **Revisão**, **Envio** e **Resumo** — e nada é gravado antes da confirmação.

![Diálogo de importação na etapa de revisão, com o plano linha a linha](docs/screenshots/dialogo-revisao.png)

1. **Origem**: arraste a planilha para a área ou escolha o arquivo (`.xlsx` ou `.csv`).
2. **Revisão**: o app valida linha a linha e monta o **plano**. Cada linha aparece como pronta, pendente de referência ou com erro, com busca e ordenação na tabela. Referências ausentes (fabricante, device-type) só são criadas com confirmação explícita — e, quando criar é o próximo passo obrigatório, esse é o botão principal da tela.
3. **Envio**: enquanto houver linha com erro, referência pendente ou campo obrigatório do NetBox sem valor, o botão de importar fica **bloqueado**. Durante a execução há barra de progresso por device e botão de cancelar.
4. **Resumo**: criados, atualizados, sem mudança, erros e avisos, com a tabela por linha, as primeiras mensagens de erro e o caminho do relatório.

## Links IP (blocos e endereço do link)

A documentação do parque de câmeras não é a mesma coisa que o **link de internet**
de cada site. O enlace tem três informações que não cabem na planilha de câmeras:
o bloco público entregue pelo provedor (normalmente `/30` ou `/31`), o bloco da
rede local e o endereço do roteador dentro do bloco público. Para isso existe uma
parte própria do app, no rodapé da tela de ambiente.

Cada linha da planilha de links vira até três objetos no NetBox:

| Coluna na planilha | Vira no NetBox |
| --- | --- |
| Bloco público | `ipam.prefix` com escopo no site (ex.: `203.0.113.240/30`) |
| Bloco LAN | `ipam.prefix` com escopo no site (ex.: `10.10.48.0/24`) |
| IP do link | `ipam.ip-address` (`203.0.113.241/30`) vinculado à interface do device |
| Device + Fabricante + Modelo + Papel do device | `dcim.device`, criado no site da linha **quando ainda não existir** |

**Bloco e IP não são a mesma coisa.** O bloco é a *faixa* que o provedor entregou
(`203.0.113.240/30` — quatro endereços); o IP do link é *o endereço do roteador*
dentro dela (`203.0.113.241/30`). Num `/31` a faixa tem dois endereços: um é do
provedor e o outro é o seu — por isso o prefixo documenta a faixa inteira e o IP
documenta só o seu lado. O NetBox guarda os dois como objetos diferentes, e o app
cria um de cada.

Colunas do `modelo_links_netbox.xlsx`:

- **Site** (obrigatório): lista suspensa com os sites do NetBox; os prefixos ficam com esse escopo.
- **Device** (obrigatório): nome do roteador. Se já existir no site da linha, o link usa esse device; se não existir, o app **cria** o device no site da linha (é o que permite subir o link numa planilha só). A lista suspensa traz os devices existentes, mas você pode digitar um nome novo. Neste NetBox o nome do device é único **dentro do site**, não no servidor inteiro (há vários "Mikrotik"): o site da linha desempata.
- **Fabricante / Modelo**: só usados quando o device precisa ser criado (o device-type é resolvido por essa dupla e criado se faltar). Numa planilha herdada, Modelo costuma ser a coluna "Equipamento".
- **Papel do device**: papel do device criado. Em branco vale `Roteador`.
- **Bloco público** (obrigatório): CIDR do bloco, `203.0.113.240/30`. Se a célula trouxer o **endereço do roteador** com a máscara — é o que a planilha real faz (`198.51.100.45/31`, `203.0.113.123/32`) —, o app grava o bloco como rede (`198.51.100.44/31`) e usa o endereço da célula como IP do link. Nada é descartado e nada é deduzido nesse caso.
- **Interface**: onde o IP do link é vinculado. Em branco vale `wan1`; se o device não tiver essa interface, ela é criada.
- **IP do link**: endereço do roteador dentro do bloco público. Preenchido, manda sobre a coluna do bloco. Em branco e sem endereço no bloco, o app **deduz** (primeiro utilizável em `/30`, o segundo endereço em `/31`) e mostra o aviso no plano.
- **Bloco LAN**: CIDR da rede local. Em branco, nenhum prefixo de LAN é criado.
- **Papel do prefixo**: papel (role) de IPAM, lista suspensa. Em branco, os prefixos ficam sem papel.
- **Adicionar ao Zabbix**: `0` ou `1`. O campo `add_to_zabbix` é **obrigatório** nesta instância; em branco, o app usa o valor observado num IP existente.
- **Descrição**: vai para os dois prefixos (o da LAN ganha o sufixo `(LAN)`) e para o IP.
- **Fornecedor / chamado**: vai para os `comments` do prefixo público.

O diálogo de links mostra o plano antes de enviar — bloco público, IP e situação
linha a linha — e, ao final, o resumo com o caminho do relatório.

## Regras da importação

**Idempotência.** Para cada objeto o app faz `GET` e decide: não existe → `POST` (criar); existe e está igual → nada (conta como "exists"); existe e difere → `PATCH` (atualizar). Vale para device, interface, IP e referências. Rodar a mesma planilha de novo não duplica nada.

**Custom fields obrigatórios.** O NetBox desta instância exige `Validavel` (device, booleano) e `add_to_zabbix` (IP address, select). Como a API não expõe as opções dos campos `select`, o valor de `add_to_zabbix` vem de amostragem de um IP existente. O que estiver declarado em `CUSTOM_FIELDS` (`app/config.py`) vence. Campo obrigatório sem valor bloqueia a importação com aviso antes do envio; o que for de fato enviado aparece no resumo do plano e no relatório.

**Rede em passos independentes.** A ordem é interface → IP → `primary_ip4` (no NetBox o IP só se vincula ao device por uma interface). Cada passo é independente de propósito: falha em um vira **aviso**, não erro — o device permanece gravado. O IP é opcional; sem IP, `primary_ip4` não é definido. A descrição do IP é o nome do device.

**Status.** Todo device é gravado com status `active`; o status não vem da planilha.

**Links IP.** Mesma idempotência: o prefixo é procurado por `prefix` e o IP por `address`. Três decisões específicas:

- **O escopo do prefixo segue a instância.** No NetBox 4.3 o campo `site` do prefixo virou o escopo genérico (`scope_type`/`scope_id`). O app lê o `OPTIONS` do endpoint e manda o formato que aquela versão aceita.
- **`primary_ip4` só é definido quando o device ainda não tem um.** O primário de um roteador costuma ser o IP de gerência (LAN); trocá-lo pelo IP do link tiraria o endereço de gerência em silêncio. Quando já existe, o IP do link é gravado e vinculado à interface, e a linha diz "primary_ip4 mantido".
- **Falha de prefixo é aviso, não erro.** Sem permissão de escrita em `ipam.prefix`, o IP do link ainda é criado; o que faltou aparece nos avisos da linha e no relatório. Device inexistente é erro da linha e não impede as outras.
- **Device: acha ou cria.** Se o nome existir no site da linha, o device é reaproveitado e nenhum PATCH é feito nele. Se não existir, o app cria fabricante e device-type que faltarem e depois o device (nome, site, papel, modelo). O plano mostra cada `vai criar: …` antes de enviar, e o resumo traz quantos devices foram criados.
- **Bloco LAN repetido é aviso, não erro.** O mesmo `/24` pode atender dois links do mesmo site (dois provedores) — na planilha real isso acontece. Bloco público e IP do link repetidos continuam sendo erro nas duas linhas.

## Relatórios

Cada importação grava três arquivos em `reports/` (`app/reports.py`). A de câmeras usa o prefixo `netbox-import-` e a de links, `netbox-links-`:

| Arquivo | Conteúdo |
| --- | --- |
| `netbox-import-<data-hora>.log` | Uma linha por device. |
| `netbox-import-<data-hora>.json` | Resumo da execução + resultado por linha, com o `X-Request-ID` de cada escrita (dá para auditar depois em `/api/extras/object-changes/`). |
| `netbox-import-<data-hora>.csv` | Resultado por linha, em planilha. |

## Verificação de atualizações

Ao abrir, o app consulta a **última Release publicada** deste repositório numa thread própria — a tela de login continua respondendo enquanto a consulta acontece. Se a versão da Release for **mais nova** que a do app, aparece um aviso no canto com o número da versão e o botão **Baixar e instalar**. Se for a mesma (ou mais antiga), nada aparece.

![Aviso de nova versão, com o botão de baixar](docs/screenshots/atualizacao.png)

O botão baixa o instalador em streaming (são ~57 MB, nunca inteiros na memória), mostra o progresso no próprio botão e, ao terminar, agenda o `Setup.exe` e **fecha o app**. O Inno Setup só começa depois que o processo some: com o app aberto o Windows mantém o `.exe` travado e o instalador falha ao substituí-lo ("sem permissão para mover o `.exe`"). Como essa é a única parte do app que baixa **e executa** um binário, a URL passa por validação antes de qualquer byte sair: só HTTPS, e só hosts do GitHub (`github.com`, `api.github.com` e subdomínios de `githubusercontent.com`, que é para onde o download de um asset redireciona). A Release que não tiver instalador anexado produz um aviso sem botão, apenas com o link.

A comparação quebra a versão em números (`1.10.0` → `(1, 10, 0)`) em vez de comparar o texto. Comparar texto diria que `"1.10.0"` é **menor** que `"1.9.0"` — e o aviso de atualização nunca apareceria justamente na passagem da 1.9 para a 1.10.

Quatro decisões que valem ser conhecidas:

- **Falha na checagem automática é silenciosa.** Sem internet é o caso normal do analista em campo, não um erro para ele ver. Quando a consulta não funciona, simplesmente não acontece nada: nenhum aviso de erro, nenhum log na cara do usuário.
- **Falha de uma ação sua não é.** Se o usuário clicou em baixar e algo deu errado, o erro aparece com a causa. O silêncio vale só para a consulta que acontece sozinha.
- **O app não se substitui.** Ele baixa, agenda o instalador e fecha; quem instala é o Inno Setup, com o usuário na frente. O app trocar o próprio `.exe` em execução exigiria um processo auxiliar (o Windows trava o arquivo em uso) — e é isso que o script de espera faz pelo Inno Setup, sem o app tocar no próprio arquivo.
- **O repositório precisa ser público** para a consulta funcionar sem autenticação: em repositório privado, essa rota responde `404` para quem não está autenticado. Embutir um token no `.exe` foi descartado — quem tem o executável extrai o token.

## Arquitetura

O princípio é simples: **a interface pede, o worker executa.** Nenhuma tela fala com a rede.

```
app/web/  (casca HTML/CSS/JS: login, páginas, diálogos, toasts)
     |
     |  window.pywebview.api.* chama metodos Python; eventos voltam por evaluate_js
     v
web_api.py — WebApi  (estado da sessão, roteamento de telas, serialização do plano)
     |
     |  submete pedidos a uma fila
     v
session.py — WebSession em SessionThread dedicada (mesma sessão HTTP)
     |
     v
netbox_client.py — NetBoxClient  --HTTP/JSON-->  NetBox (/api/...)

update_check.py — UpdateChecker  (thread propria, independente)
     |
     v
GitHub Releases API
```

- `app/web_api.py` nunca chama a rede diretamente: recebe as chamadas do JS, submete o pedido à thread da sessão e traduz os eventos de volta para a casca web. Ficou com o estado da sessão, o token e o roteamento entre login, carregamento e a casca. Os eventos que nascem antes de o JS sinalizar `api.ready()` ficam numa fila (`EventSink`) e são entregues nessa ordem — `evaluate_js` antes do load falha.
- `app/web/` é a casca: `index.html` (login, carregamento, barra lateral, cabeçalho, as cinco páginas e os dois diálogos de importação), `styles.css` (tradução dos tokens para variáveis CSS dos temas claro/escuro), `icons.js` (os mesmos desenhos, agora em SVG) e `app.js` (tabelas com busca/ordenação, stepper, toasts e o estado de cada diálogo — espelhando o comportamento que os widgets Qt tinham).
- `app/ui/tokens.py` continua sendo a fonte única da paleta dos dois temas; `tests/test_web_assets.py` cobra que as variáveis CSS de `app/web/styles.css` sejam exatamente esses valores.
- `app/session.py` tem o `WebSession`, uma classe pura (sem Qt) dona da única sessão HTTP; a `SessionThread` executa os pedidos um de cada vez, numa fila, e os resultados saem como eventos pelo sink da ponte web. Conexão, descoberta, provisionamento de referências e importação rodam todos nessa thread — nenhum outro código toca no cliente.
- `app/netbox_client.py` é o cliente REST: paginação, rate limit, esquema de token (`Token`/`Bearer`) e mensagens de erro legíveis.
- `app/import_plan.py` e `app/link_plan.py` são puros de propósito: transformam a planilha validada em payload sem tocar na rede, o que os torna testáveis offline.
- `app/provision.py` descobre o ambiente e faz os upserts; `app/reports.py` grava log, JSON e CSV no fim da importação.
- `app/history.py` lê os relatórios para a tela de Histórico. É puro e tolerante a arquivo corrompido.
- A verificação de atualizações usa uma **segunda thread** (`app/update_check.py`), independente da sessão do NetBox, disparada no boot.

## Testes

```powershell
python -m unittest discover -s tests
```

Usam apenas a stdlib (`unittest`) e rodam **sem rede**. Cobrem a leitura e validação da planilha, o plano de importação, o cliente HTTP, o provisionamento, a sessão, a checagem de atualizações, o download do instalador, credenciais, caminhos, o histórico, as preferências e a ponte web (controlador, fila de eventos e paridade da paleta com o CSS). Rode antes de alterar a importação, a planilha, os links, a interface ou a checagem de atualizações.

O CI roda essa suíte a cada push, em **Windows** (é obrigatório: a distribuição usa a DPAPI do Windows) nas versões 3.12 e 3.14 do Python, e o Ruff separadamente em Linux. A suíte inteira também passa no Linux, onde o app roda a partir do código-fonte. O estado está no badge no topo.

## Rodar no Linux (para testar)

A distribuição continua sendo o executável do Windows. No Linux o app roda a
partir do código-fonte, para testar planilha e plano sem gerar `.exe`:

1. `tools/rodar_linux.sh` (na primeira execução ele cria o `.venv` e instala `requirements.txt`).
2. Cole o token na tela de login e clique em **Entrar**.
3. Use **Links IP → Baixar modelo de links** e depois **Importar links**.

Para rodar só os testes: `tools/rodar_linux.sh --testes`.

Duas diferenças em relação ao Windows, ambas visíveis na tela:

- **Token guardado:** sem o DPAPI, o app tenta o chaveiro do sistema (`pip install keyring`) e, se não houver, grava um arquivo com permissão `0600` — a tela diz qual das duas proteções está em uso. Sem chaveiro, o token fica sem cifra, protegido só pela permissão do arquivo.
- **Relatórios:** vão para `reports/` na raiz do projeto (o `.gitignore` já exclui essa pasta).

## Build do executável

```powershell
pip install pyinstaller
python -m PyInstaller --clean --noconfirm ImportadorCameras.spec
```

Gera `dist\ImportadorCameras.exe`: arquivo único, sem console, com ícone da marca e metadados de `version_info.txt` (nome, versão, "L&K Tecnologia"). Os assets (logo `lk_white.png` e ícone `app_icon.ico` em `app/assets`; a casca web inteira em `app/web`, com a logo e a fonte Inter dentro dela) vão embutidos e são resolvidos por `app/paths.py`. O `.spec` exclui o PySide6 — a interface é pywebview sobre o WebView2 do sistema, então o executável não embute Qt (nem o runtime WebView2: ele é pré-requisito da máquina).

Atenção ao editar o `.spec`: não exclua da stdlib módulos que as dependências usam. `email` (usado por `requests`/`urllib3`) e `xml` (usado por `openpyxl`) já quebraram o executável quando foram excluídos.

## Instalador e portátil

A Release publica dois binários. **Use o instalador, salvo se não puder.**

| Binário | Quando usar |
| --- | --- |
| `ImportadorCamerasSetup-<versão>.exe` (instalador) | **Padrão.** Instala por usuário em `%LOCALAPPDATA%\Programs\Importador de Cameras`, sem pedir administrador; cria atalho no Menu Iniciar e, opcionalmente, na Área de Trabalho; instala o desinstalador e é atualizável por cima. |
| `ImportadorCameras.exe` (portátil) | Quando não der para rodar instalador (política da máquina) ou quando o app precisar rodar de pendrive / pasta de rede. Não cria atalho nem desinstalador: o arquivo roda de onde estiver. |

Nos dois casos os relatórios vão para uma pasta `reports\` gravável ao lado do executável; se essa pasta for somente leitura, o app passa a usar `%LOCALAPPDATA%\ImportadorNetBox`.

Para **gerar** os dois, requer o [Inno Setup](https://jrsoftware.org/isdl.php) (6 ou 7) — o executável vem do PyInstaller, acima:

```powershell
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" instalador.iss
```

O `instalador.iss` empacota o `dist\ImportadorCameras.exe` já gerado, por isso o PyInstaller roda primeiro.

## Ao lançar uma nova versão

1. Atualize `__version__` em `app/version.py` — é a versão que o app compara com a Release.
2. Atualize `AppVersion` no `instalador.iss`.
3. Atualize a versão no `version_info.txt`.
4. Registre a versão no `CHANGELOG.md`.
5. Gere o executável e o instalador.
6. Publique a Release no GitHub com os dois binários: é dela que o app lê a versão mais nova.

São três arquivos com a mesma versão porque cada um é lido por quem é diferente: o Python (`app/version.py`), o Inno Setup (`instalador.iss`) e o Windows (`version_info.txt`). Se você esquecer um deles, o `tests/test_version.py` falha e diz qual ficou para trás — é a trava contra o erro de lançamento mais provável.

**Nunca mude o `AppId`** do instalador: é ele que permite atualizar por cima e desinstalar corretamente.

O que não versionar: `build/` e `dist/` (artefatos). O `ImportadorCameras.spec` e o `instalador.iss` **são** versionados — são a configuração do build.

## Onde o app grava arquivos

| Conteúdo | Local |
| --- | --- |
| Relatórios (`reports/`) e `app_error.log` | Código-fonte: raiz do projeto. `.exe`: ao lado do executável; se a pasta não for gravável, `%LOCALAPPDATA%\ImportadorNetBox`. |
| Token guardado (`token.dat`, cifrado) | `%LOCALAPPDATA%\ImportadorNetBox`, sempre — nunca ao lado do `.exe`. |
| Preferências (`preferences.json`, só o tema) | `%LOCALAPPDATA%\ImportadorNetBox` (no Linux, `$XDG_DATA_HOME` ou `~/.local/share/ImportadorNetBox`). |

Resolvido por `app/paths.py`.

## Limitações conhecidas

- **Runtime WebView2 é pré-requisito:** a interface é pywebview sobre o WebView2 do sistema (Windows 11 e Windows 10 atualizado já o trazem). Sem o runtime, a janela não abre — instale o Evergreen Bootstrapper da Microsoft. O `.exe` portátil continua funcionando sem instalação do app, mas não dispensa esse runtime.
- **Arrastar arquivo para a área de soltar:** o WebView2 não expõe ao JS o caminho local do arquivo arrastado, então soltar a planilha na área de origem abre o seletor de arquivos nativo (o mesmo do botão "Escolher planilha") em vez de ler o arquivo direto.
- **MAC em interface de template**: quando o device-type já cria a interface do device por template, atualizar o MAC pode falhar com um erro de validação do NetBox (`poe_type` sem `poe_mode`). É limitação do NetBox, não do app: o passo vira aviso no relatório e não impede a criação do IP.

## Status

- **Pronto:** login por token cifrado, descoberta do ambiente, planilha modelo com listas suspensas, plano de importação com prévia, importação idempotente (device, interface, IP e `primary_ip4`), relatórios em log/JSON/CSV, instalador Inno Setup e portátil, e a verificação de atualizações — que avisa, baixa o instalador e o abre.
- **Interface:** navegação em páginas (visão geral, importação, links IP, histórico e configurações), temas escuro e claro, design system centralizado e fluxo de importação em quatro etapas com revisão obrigatória antes do envio.
- **Fora do escopo, por decisão de projeto:** o app **não** instala sozinho, sem ninguém na frente, e não substitui o próprio `.exe` em execução. Isso exigiria um processo auxiliar, porque o Windows trava o arquivo em uso.
- **Plataforma:** Windows 10/11 x64 na distribuição. Em Linux o app roda do código-fonte para teste (`tools/rodar_linux.sh`); no Linux o token é protegido pelo chaveiro do sistema ou por permissão de arquivo `0600`, nunca pelo DPAPI.
- **Device criado pelo link** recebe apenas nome, site, papel, device-type e os custom fields do deployment: firmware, MAC e NVR não vêm da planilha de links (esses campos são da importação de câmeras). O que falta aparece no relatório.

## Estrutura do projeto

| Caminho | Função |
| --- | --- |
| `run_app.py` | Ponto de entrada do executável (usado pelo PyInstaller) e do `pythonw run_app.py`. |
| `requirements.txt` | Dependências Python, com versão fixada (`openpyxl`, `requests`, `pywebview`). |
| `requirements-dev.txt` | Dependência de desenvolvimento (`ruff`). |
| `pyproject.toml` | Configuração do Ruff (lint). |
| `ImportadorCameras.spec` | Configuração do build do PyInstaller. |
| `instalador.iss` | Configuração do instalador (Inno Setup 6). |
| `version_info.txt` | Metadados do `.exe` (nome, versão, empresa). |
| `LICENSE` | Licença do projeto (MIT). |
| `CHANGELOG.md` | Histórico de mudanças por versão. |
| `README.md` | Este arquivo. |
| `app/` | Código do aplicativo (módulos abaixo). |
| `app/assets/` | Identidade do build/instalador: logo `lk_white.png` e ícone `app_icon.ico`. A logo e a fonte Inter da interface ficam em `app/web/assets/`. |
| `tests/` | Testes automatizados (`unittest`), rodam sem rede. |
| `tools/screenshots.py` | Utilitário de desenvolvimento que gera as telas deste README abrindo a janela real (precisa de display). |
| `tools/rodar_linux.sh` | Roda o app (ou a suíte, com `--testes`) no Linux a partir do código-fonte. |
| `docs/screenshots/` | As imagens usadas neste README. |
| `reports/` | Relatórios gerados a cada importação (não versionado). |

Módulos de `app/`:

| Módulo | Função |
| --- | --- |
| `app/web_main.py` | Ponto de entrada: janela pywebview (1280x880, mínima 960x600), tema salvo; falhas sem console vão para `app_error.log`. |
| `app/web_api.py` | Controlador da ponte web: estado da sessão, token, temas, abertura de arquivos/modelos e serialização de snapshot, planos e resumos para o JS. |
| `app/web/` | Casca web (HTML/CSS/JS puro): login, carregamento, barra lateral, cabeçalho, as cinco páginas, os diálogos de importação de câmeras e de links, toasts e modais de confirmação/alerta. |
| `app/session.py` | `WebSession` + `SessionThread`: thread única que detém a sessão HTTP; conecta, descobre o ambiente, provisiona referências, executa a importação e grava os relatórios. Emite eventos por callback (sem Qt). |
| `app/netbox_client.py` | Cliente REST: paginação, rate limit, esquema de token `Token`/`Bearer` e mensagens de erro legíveis. |
| `app/provision.py` | Descoberta do ambiente (snapshot), criação de referências e upserts de device, interface, IP e `primary_ip4`. |
| `app/import_plan.py` | Plano de importação: planilha validada → payload por device; resolve referências e custom fields. Não fala com a rede (testável offline). |
| `app/link_sheet.py` | Leitura e validação da planilha de links IP (CIDR, IP dentro do bloco, duplicidades) e geração do modelo com listas suspensas. |
| `app/link_plan.py` | Plano de links: planilha validada → prefixos e IP do link, com o escopo no formato da instância. Não fala com a rede. |
| `app/spreadsheet.py` | Leitura e validação de `.xlsx`/`.csv` e geração do modelo com listas suspensas de Site e Papel. |
| `app/reports.py` | Grava log, JSON e CSV em `reports/`. |
| `app/history.py` | Lê os relatórios JSON para a página de Histórico (tolerante a arquivo corrompido). |
| `app/credentials.py` | Guarda o token cifrado com o DPAPI do Windows (`token.dat`). |
| `app/preferences.py` | Preferências locais pequenas (`preferences.json`), hoje só o tema. |
| `app/config.py` | Configuração fixa do deployment: URL do NetBox e `CUSTOM_FIELDS`. |
| `app/paths.py` | Caminhos no código-fonte e no `.exe` (assets embutidos, pastas graváveis). |
| `app/theme.py` | Paleta ativa (de `app/ui/tokens.py`) e troca de tema; a casca web consome os mesmos tokens como variáveis CSS. |
| `app/version.py` | Versão do aplicativo em Python (`__version__`), usada na checagem de atualizações. |
| `app/updater.py` | Comparação de versões (`parse_version`, `ha_atualizacao`) e leitura da última Release no GitHub. Não fala com a interface (testável offline). |
| `app/update_check.py` | `UpdateChecker`: roda a checagem em thread própria e avisa por callback. Falha silenciosa sem internet. |
| `app/update_download.py` | `UpdateDownloader`: baixa o instalador em streaming, com progresso, e agenda a instalação para depois que o app fecha. Valida que a URL é HTTPS e de um host do GitHub antes de baixar. |

A camada de apresentação web:

| Caminho | Função |
| --- | --- |
| `app/web/index.html` | Login, carregamento, casca (barra lateral/cabeçalho), as cinco páginas e os dois diálogos de importação. |
| `app/web/styles.css` | Folha de estilos: variáveis CSS dos dois temas (iguais a `app/ui/tokens.py`, cobrado por teste) e os componentes visuais. |
| `app/web/app.js` | Tabelas (busca, ordenação, pílula de situação), stepper, toasts, modais e o estado de cada tela/diálogo. |
| `app/web/icons.js` | Ícones SVG no mesmo traço dos desenhos anteriores, coloridos por `currentColor`. |
| `app/web/assets/` | Logo e fonte Inter que a casca carrega (o servidor local do pywebview só serve arquivos dentro de `app/web/`). |

## Controle de versão

O projeto está sob git. O `.gitignore` exclui `reports/`, `app_error.log`, `__pycache__/`, `.commandcode/`, `build/`, `dist/`, planilhas de teste (`teste_importacao_*.xlsx`) e os logos locais de clientes. Nenhuma credencial é versionada: o token fica cifrado na pasta de dados do usuário.

## Licença

MIT — veja [LICENSE](LICENSE).

## Autor

**Lucas Daniel Santos** — Analista de Implantação | Infraestrutura e Automação

- Site: [lucasdaniel2201.github.io](https://lucasdaniel2201.github.io)
- GitHub: [@lucasdaniel2201](https://github.com/lucasdaniel2201)
- LinkedIn: [lucas-santos](https://www.linkedin.com/in/lucas-santos-a620011b9)
