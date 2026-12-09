'use strict';
/* Casca web do Importador NetBox.
 *
 * Espelha a implementacao Qt removida (app/main_window.py, app/shell.py,
 * app/pages/*, app/ui/*, app/import_dialog.py, app/link_dialog.py, app/toast.py):
 * mesmos textos, mesmos estados, mesmas regras de interacao.
 *
 * A ponte Python -> JS usa uma fila que so descarrega depois de
 * `window.pywebview.api.ready()` (evaluate_js antes do load falha); ver
 * EventSink em app/web_api.py. Daqui, `api.*` e a API exposta pelo pywebview.
 */

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const api = () => window.pywebview.api;

/* ================================================================ TABELA */
/* Equivalente a app/ui/table.py (DataTable): busca, ordenacao por coluna,
   contador, estado vazio, pilula de situacao e ativacao por teclado. */
class DataTable {
  constructor(el, opts = {}) {
    this.el = el;
    this.columns = opts.columns || [];
    this.statusColumn = opts.statusColumn ?? null;
    this.compact = new Set(opts.compactColumns || []);
    this.ascending = opts.ascending ?? true;
    this.sortColumn = 0;
    this.rows = [];
    this.emptyText = opts.emptyText || 'Nada para mostrar.';
    this.emptyIcon = opts.emptyIcon || 'file';
    this.onActivate = opts.onActivate || null;
    this.onSelect = opts.onSelect || null;
    this.selected = null;
    this.maxHeight = opts.maxHeight || 430;

    el.innerHTML = `
      <div class="data-table">
        <div class="table-top" ${opts.hideSearch ? 'hidden' : ''}>
          <div class="search-wrap"><span class="search-ic"></span>
            <input class="field" type="search" placeholder="${esc(opts.searchPlaceholder || 'Buscar...')}"
                   aria-label="${esc((opts.searchPlaceholder || 'Buscar').replace(/[.]+$/, ''))}"></div>
          <span class="table-counter"></span>
        </div>
        <div class="table-box"><table class="grid"><thead><tr></tr></thead><tbody></tbody></table></div>
        <div class="table-empty" hidden><span class="empty-ic"></span><span class="empty-text"></span></div>
      </div>`;
    $('.search-ic', el).innerHTML = icon('search', 15);
    $('.empty-ic', el).innerHTML = icon(this.emptyIcon, 30);
    $('.empty-text', el).textContent = this.emptyText;
    this.searchInput = $('input', el);
    this.counter = $('.table-counter', el);
    this.box = $('.table-box', el);
    this.empty = $('.table-empty', el);
    this.thead = $('thead tr', el);
    this.tbody = $('tbody', el);
    this.box.style.maxHeight = `${this.maxHeight}px`;
    if (opts.hideSearch) $('.table-top', el).style.display = 'none';

    this.columns.forEach((title, idx) => {
      const th = document.createElement('th');
      th.textContent = title;
      if (this.compact.has(idx)) th.className = 'compact';
      th.addEventListener('click', () => this.onHeaderClick(idx));
      this.thead.appendChild(th);
    });
    this.searchInput.addEventListener('input', () => this.render());
    this.tbody.addEventListener('click', (ev) => {
      const tr = ev.target.closest('tr');
      if (tr) this.selectRow(tr, false);
    });
    this.tbody.addEventListener('dblclick', () => this.activateSelected());
    this.tbody.addEventListener('keydown', (ev) => {
      if (ev.key === 'Enter' || ev.key === ' ') { ev.preventDefault(); this.activateSelected(); }
    });
    this.render();
  }

  setRows(rows) { this.rows = rows || []; this.selected = null; this.render(); }
  setEmptyMessage(text, iconName) {
    this.emptyText = text; this.emptyIcon = iconName || this.emptyIcon;
    $('.empty-text', this.el).textContent = text;
    $('.empty-ic', this.el).innerHTML = icon(this.emptyIcon, 30);
  }
  selectedPayload() {
    if (!this.selected) return null;
    return this.selected.row.payload ?? null;
  }
  selectRow(tr, activate) {
    $$('tr.selected', this.tbody).forEach((n) => n.classList.remove('selected'));
    tr.classList.add('selected');
    tr.tabIndex = 0;
    this.selected = { tr, row: this.rows[Number(tr.dataset.idx)] };
    if (this.onSelect) this.onSelect(this.selectedPayload());
    if (activate) this.activateSelected();
  }
  activateSelected() {
    const payload = this.selectedPayload();
    if (payload !== null && payload !== undefined && this.onActivate) this.onActivate(payload);
  }
  onHeaderClick(idx) {
    if (idx === this.sortColumn) this.ascending = !this.ascending;
    else { this.sortColumn = idx; this.ascending = true; }
    this.render();
  }
  sortKey(row, col) {
    const cell = (row.cells || [])[col];
    if (!cell) return '';
    return cell.sort ?? cell.text ?? '';
  }
  render() {
    const term = (this.searchInput.value || '').trim().toLowerCase();
    const ordered = [...this.rows].map((row, i) => ({ row, i }));
    ordered.sort((a, b) => {
      const ka = this.sortKey(a.row, this.sortColumn);
      const kb = this.sortKey(b.row, this.sortColumn);
      let cmp = 0;
      if (typeof ka === 'number' && typeof kb === 'number') cmp = ka - kb;
      else cmp = String(ka).toLowerCase().localeCompare(String(kb).toLowerCase());
      return this.ascending ? cmp : -cmp;
    });
    const visible = term
      ? ordered.filter(({ row }) => (row.cells || []).map((c) => c.text || '').join(' ').toLowerCase().includes(term))
      : ordered;
    this.tbody.innerHTML = '';
    visible.forEach(({ row, i }) => {
      const tr = document.createElement('tr');
      tr.dataset.idx = i;
      (row.cells || []).forEach((cell, col) => {
        const td = document.createElement('td');
        if (cell.align === 'right') td.className = 'right';
        if (this.compact.has(col)) td.classList.add('compact');
        if (cell.kind && col === this.statusColumn) {
          td.innerHTML = `<span class="pill ${esc(cell.kind)}" title="${esc(cell.tip || cell.text || '')}">${esc(cell.text || '')}</span>`;
        } else {
          td.textContent = cell.text || '';
          if (cell.tip) td.title = cell.tip;
        }
        tr.appendChild(td);
      });
      this.tbody.appendChild(tr);
    });
    const total = this.rows.length;
    if (!total) this.counter.textContent = '';
    else if (term) this.counter.textContent = `${visible.length} de ${total} linhas`;
    else this.counter.textContent = `${total} ${total === 1 ? 'linha' : 'linhas'}`;
    this.box.hidden = total === 0;
    this.empty.hidden = total > 0;
    // Indicador de ordenacao no cabecalho.
    $$('th', this.thead).forEach((th, idx) => {
      const base = this.columns[idx];
      th.textContent = idx === this.sortColumn ? `${base} ${this.ascending ? '▲' : '▼'}` : base;
    });
  }
}

/* ================================================================= TOAST */
/* Mesmas regras de app/toast.py: duracao por gravidade, pausa no hover,
   botao de fechar sempre, acao opcional, maximo visivel com descarte do mais
   antigo. A cor do icone vem da classe `kind-*` (variaveis do tema). */
const TOAST_KINDS = {
  success: { glyph: '✓', duration: 4000, color: 'var(--success)' },
  error: { glyph: '×', duration: 9000, color: 'var(--danger)' },
  warning: { glyph: '!', duration: 6000, color: 'var(--warning)' },
  info: { glyph: 'i', duration: 4000, color: 'var(--info)' },
};
const toasts = new Map();

function toastNotify({ id, message, kind = 'info', duration_ms = null, action_label = null, action_id = null }) {
  const style = TOAST_KINDS[kind] || TOAST_KINDS.info;
  const duration = duration_ms === null || duration_ms === undefined ? style.duration : duration_ms;
  const box = $('#toasts');
  while (toasts.size >= 4) {
    const oldest = toasts.keys().next().value;
    toastCloseNow(oldest, true);
  }
  const el = document.createElement('div');
  el.className = 'toast';
  el.dataset.id = id;
  el.innerHTML = `
    <span class="toast-accent" style="background:${style.color}"></span>
    <span class="toast-icon" style="background:${style.color}">${style.glyph}</span>
    <span class="toast-text"></span>
    ${action_label ? '<button class="btn btn-primary toast-action"></button>' : ''}
    <button class="toast-close" aria-label="Fechar aviso">${icon('x', 14)}</button>`;
  $('.toast-text', el).textContent = message;
  const entry = { el, actionId: action_id, timer: null, duration, remaining: duration, startedAt: 0 };
  if (action_label) {
    const btn = $('.toast-action', el);
    btn.textContent = action_label;
    btn.addEventListener('click', () => { if (action_id) api().toast_action_clicked(id); });
    entry.actionButton = btn;
  }
  const startTimer = () => {
    entry.startedAt = Date.now();
    if (entry.duration > 0) entry.timer = setTimeout(() => toastDismiss(id), entry.remaining);
  };
  const pauseTimer = () => {
    if (entry.timer) { clearTimeout(entry.timer); entry.remaining -= Date.now() - entry.startedAt; }
  };
  el.addEventListener('mouseenter', pauseTimer);
  el.addEventListener('mouseleave', startTimer);
  $('.toast-close', el).addEventListener('click', () => toastDismiss(id));
  toasts.set(id, entry);
  box.appendChild(el);
  startTimer();
  return entry;
}

function toastDismiss(id) {
  const entry = toasts.get(id);
  if (!entry) return;
  if (entry.timer) clearTimeout(entry.timer);
  entry.el.classList.add('out');
  setTimeout(() => toastCloseNow(id, false), 130);
}

function toastCloseNow(id, silent) {
  const entry = toasts.get(id);
  if (!entry) return;
  if (entry.timer) clearTimeout(entry.timer);
  entry.el.remove();
  toasts.delete(id);
  if (!silent && entry.actionId) api().toast_dismissed(id);
  else if (entry.actionId) api().toast_dismissed(id);
}

function toastSetAction(id, label, enabled) {
  const entry = toasts.get(id);
  if (!entry || !entry.actionButton) return;
  if (label !== null && label !== undefined) entry.actionButton.textContent = label;
  if (enabled !== null && enabled !== undefined) entry.actionButton.disabled = !enabled;
}

/* ================================================================ MODAIS */
function alertModal(title, text) {
  return new Promise((resolve) => {
    $('#alert-title').textContent = title;
    $('#alert-text').textContent = text;
    const box = $('#modal-alert');
    box.hidden = false;
    const ok = $('#alert-ok');
    const done = () => { box.hidden = true; ok.removeEventListener('click', done); resolve(); };
    ok.addEventListener('click', done);
    ok.focus();
  });
}

function confirmModal(title, text, okLabel = 'Confirmar') {
  return new Promise((resolve) => {
    $('#confirm-title').textContent = title;
    $('#confirm-text').textContent = text;
    const okBtn = $('#confirm-ok');
    const cancelBtn = $('#confirm-cancel');
    okBtn.textContent = okLabel;
    const box = $('#modal-confirm');
    box.hidden = false;
    const done = (value) => {
      box.hidden = true;
      okBtn.removeEventListener('click', onOk);
      cancelBtn.removeEventListener('click', onCancel);
      resolve(value);
    };
    const onOk = () => done(true);
    const onCancel = () => done(false);
    okBtn.addEventListener('click', onOk);
    cancelBtn.addEventListener('click', onCancel);
    okBtn.focus();
  });
}

/* =============================================================== STEPPER */
const STEP_NAMES = ['Origem', 'Revisão', 'Envio', 'Resumo'];
function renderStepper(el, current) {
  el.innerHTML = '';
  STEP_NAMES.forEach((name, i) => {
    if (i > 0) {
      const line = document.createElement('span');
      line.className = `step-line${i <= current ? ' done' : ''}`;
      el.appendChild(line);
    }
    const dot = document.createElement('span');
    dot.className = `step-dot${i < current ? ' done' : ''}${i === current ? ' current' : ''}`;
    dot.textContent = i < current ? '✓' : String(i + 1);
    el.appendChild(dot);
    const label = document.createElement('span');
    label.className = `step-label${i === current ? ' current' : ''}`;
    label.textContent = name;
    el.appendChild(label);
  });
}

/* ====================================================== PAGINAS DE FLUXO */
/* Texto identico a app/pages/workflow_page.py (ImportPage / LinksPage). */
const WORKFLOW = {
  cam: {
    page: 1,
    title: 'Importar câmeras e switches',
    subtitle: 'Uma planilha por vez. O app lê, valida e mostra o plano completo antes de gravar qualquer objeto no NetBox.',
    primaryLabel: 'Importar planilha', primaryIcon: 'import', primaryAction: 'open-import',
    secondaryLabel: 'Baixar planilha modelo', secondaryIcon: 'download', secondaryAction: 'download-template',
    steps: [
      ['Origem', 'Escolha o arquivo .xlsx ou .csv. As listas de Site e Papel vêm do NetBox.'],
      ['Revisão', 'Cada linha aparece como pronta, pendente de referência ou com erro — com busca e ordenação na tabela.'],
      ['Envio', 'O botão de importar só libera quando não há erro, referência pendente ou campo obrigatório sem valor. O progresso é por device.'],
      ['Resumo', 'Criados, atualizados, sem mudança, erros e avisos, com o caminho do relatório em log, JSON e CSV.'],
    ],
    notes: [
      ['success', 'Idempotente', 'Cada objeto passa por GET antes de POST ou PATCH: rodar a mesma planilha de novo não duplica nada.'],
      ['success', 'Rede em passos independentes', 'Interface, IP e primary_ip4 são etapas separadas. Falha em uma vira aviso e o device permanece gravado.'],
      ['warning', 'Referências só com confirmação', 'Fabricante e device-type ausentes não são criados em silêncio: o app pede confirmação e mostra o que vai criar.'],
    ],
    needsInventory: false,
  },
  lnk: {
    page: 2,
    title: 'Links IP por site',
    subtitle: 'Bloco público, bloco LAN e o endereço do roteador no enlace. O device é reaproveitado quando existe e criado quando não existe.',
    primaryLabel: 'Importar links', primaryIcon: 'link', primaryAction: 'open-link-import',
    secondaryLabel: 'Baixar modelo de links', secondaryIcon: 'download', secondaryAction: 'download-link-template',
    steps: [
      ['Origem', 'Planilha de links com Site, Device, Bloco público, Interface e IP do link.'],
      ['Revisão', 'O plano mostra prefixo, IP e situação linha a linha — inclusive IP deduzido, que aparece como aviso.'],
      ['Envio', 'Prefixos, interface e IP são escritos de forma idempotente; falha de prefixo vira aviso e não impede o IP.'],
      ['Resumo', 'Links criados, atualizados e com aviso, devices criados e o relatório próprio da importação de links.'],
    ],
    notes: [
      ['success', 'Escopo no formato da instância', 'O app lê o OPTIONS do endpoint e usa scope_type/scope_id ou site, conforme a versão do NetBox.'],
      ['success', 'primary_ip4 preservado', 'O IP do link não troca o endereço de gerência: o primário só é definido quando o device ainda não tem um.'],
      ['warning', 'Bloco LAN repetido é aviso', 'Dois links do mesmo site podem compartilhar o mesmo /24. Bloco público e IP repetidos, não.'],
    ],
    needsInventory: true,
  },
};

function bannerHtml(kind, title, text) {
  const icons = { info: 'info', success: 'check', warning: 'alert', danger: 'x' };
  return `<div class="banner ${kind}"><span class="banner-icon">${icon(icons[kind] || 'info')}</span>
    <div><div class="banner-title">${esc(title)}</div><div class="banner-text">${esc(text)}</div></div></div>`;
}

function buildWorkflowPages() {
  for (const [key, spec] of Object.entries(WORKFLOW)) {
    const col = $(`#page-${spec.page}`);
    const invBanner = spec.needsInventory
      ? `<div id="${key}-inv-banner" hidden>${bannerHtml('info', 'Carregando inventário de devices', 'Serve para conferir o site de cada link existente. A importação de câmeras não depende disso.')}</div>` : '';
    col.innerHTML = `
      <div class="card"><div class="hero-row">
        <div class="grow"><div class="card-title">${esc(spec.title)}</div>
        <div class="card-subtitle" style="margin-top:2px">${esc(spec.subtitle)}</div></div>
        <button class="btn" data-action="${spec.secondaryAction}"><span data-icon="${spec.secondaryIcon}" data-icon-size="16"></span>${esc(spec.secondaryLabel)}</button>
        <button class="btn btn-primary" data-action="${spec.primaryAction}"><span data-icon="${spec.primaryIcon}" data-icon-size="16"></span>${esc(spec.primaryLabel)}</button>
      </div></div>
      <div id="${key}-session-banner">${bannerHtml('info', 'Conecte-se ao NetBox', 'As ações desta página ficam disponíveis depois que o ambiente for lido.')}</div>
      ${invBanner}
      <div class="card"><div class="card-title">Como funciona</div>
        <div class="card-subtitle">Quatro etapas, com revisão antes de qualquer escrita.</div><hr class="divider">
        ${spec.steps.map(([t, x], i) => `
          <div class="step-list-row"><span class="step-dot">${i + 1}</span>
            <div class="grow"><div class="row-title-bold">${esc(t)}</div><div class="row-text-faint">${esc(x)}</div></div></div>`).join('')}
      </div>
      <div class="card"><div class="card-title">O que o app garante</div>
        <div class="card-subtitle">Regras aplicadas pelo plano, não pela tela.</div><hr class="divider">
        ${spec.notes.map(([kind, t, x]) => `
          <div class="step-list-row"><span style="color:var(--${kind === 'success' ? 'success' : 'warning'})">${icon(kind === 'success' ? 'check' : 'alert', 18)}</span>
            <div class="grow"><div class="row-title-bold">${esc(t)}</div><div class="row-text-faint">${esc(x)}</div></div></div>`).join('')}
      </div>`;
  }
  paintIcons(document);
}

function setWorkflowReady(ready) {
  for (const key of Object.keys(WORKFLOW)) {
    const page = WORKFLOW[key].page;
    $(`#${key}-session-banner`).hidden = ready;
    $$(`#page-${page} [data-action]`).forEach((b) => { b.disabled = !ready; });
    if (key === 'lnk') setInventoryLoading(false);
  }
  $('#refresh-btn').disabled = !ready;
  $$('#page-0 [data-action]').forEach((b) => { b.disabled = !ready; });
}

function setInventoryLoading(loading) {
  const banner = $('#lnk-inv-banner');
  if (banner) banner.hidden = !loading;
  const page = $('#page-2');
  if (page) $$('#page-2 [data-action]').forEach((b) => {
    b.disabled = loading || banner === null ? b.disabled : b.disabled;
  });
  // Os botoes de links ficam segurados enquanto o inventario carrega (Qt:
  // WorkflowPage._update_actions). O clique inicial nao e bloqueado porque o
  // banner so aparece depois do pedido.
  if (page) $$('#page-2 [data-action]').forEach((b) => { if (loading) b.disabled = true; });
}

/* ===================================================== DIALOGOS DE IMPORT */
const dialogs = {
  cam: { step: 0, busy: false, planTable: null, summaryTable: null },
  lnk: { step: 0, busy: false, planTable: null, summaryTable: null },
};
const PLAN_COLUMNS = {
  cam: { columns: ['Linha', 'Nome', 'Site', 'Tipo', 'Situação'], status: 4, search: 'Buscar por nome ou site', empty: 'Carregue uma planilha para ver o plano.' },
  lnk: { columns: ['Linha', 'Site', 'Device', 'Bloco público', 'IP do link', 'Situação'], status: 5, search: 'Buscar por site ou IP', empty: 'Carregue uma planilha de links para ver o plano.' },
};

function dialogEls(kind) {
  const id = (n) => `#${kind}-${n}`;
  return {
    overlay: $(`#modal-${kind}`),
    sheetLabel: $(id('sheet-label')),
    chips: $(id('chips')),
    planLabel: $(id('plan-label')),
    fieldsLabel: $(id('fields-label')),
    tableBox: $(kind === 'cam' ? '#cam-plan-table' : '#lnk-plan-table'),
    progressDetail: $(id('progress-detail')),
    progress: $(id('progress')),
    status: $(id('status')),
    back: $(id('back')), novo: $(id('new')), close: $(id('close')),
    provision: $(id('provision')), importBtn: $(id('import')),
    cancelRun: $(id('cancel-run')),
    summaryBanner: $(id('summary-banner')),
    summaryTitle: $(id('summary-title')),
    summaryText: $(id('summary-text')),
    summaryNotes: $(id('summary-notes')),
    summarySamples: $(id('summary-samples')),
    summaryDetails: $(kind === 'cam' ? '#cam-summary-details' : '#lnk-summary-details'),
    reportLabel: $(id('report-label')),
    openFolder: $(id('open-folder')),
  };
}

function initDialogs() {
  for (const kind of ['cam', 'lnk']) {
    const els = dialogEls(kind);
    const cfg = PLAN_COLUMNS[kind];
    dialogs[kind].planTable = new DataTable(els.tableBox, {
      columns: cfg.columns, statusColumn: cfg.status, searchPlaceholder: cfg.search,
      emptyText: cfg.empty, emptyIcon: kind === 'cam' ? 'file' : 'link', maxHeight: 520,
    });
    dialogs[kind].summaryTable = new DataTable(els.summaryDetails, {
      columns: ['Linha', 'Item', 'Resultado'], statusColumn: 2,
      searchPlaceholder: 'Filtrar linhas...', compactColumns: [2],
      emptyText: 'Nenhuma linha processada.', emptyIcon: 'file', hideSearch: true, maxHeight: 430,
    });
    renderStepper($(`[data-stepper="${kind}"]`), 0);
    $(`#${kind}-choose`).addEventListener('click', (ev) => { ev.stopPropagation(); pickSheet(kind); });
    const drop = $(`#${kind}-drop`);
    drop.addEventListener('click', () => pickSheet(kind));
    drop.addEventListener('keydown', (ev) => { if (ev.key === 'Enter' || ev.key === ' ') pickSheet(kind); });
    drop.addEventListener('dragover', (ev) => { ev.preventDefault(); drop.classList.add('drag'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('drag'));
    drop.addEventListener('drop', (ev) => {
      ev.preventDefault();
      drop.classList.remove('drag');
      // O WebView2 nao expoe o caminho local do arquivo arrastado ao JS;
      // abrir o seletor e o caminho equivalente (mesmo dialogo do botao).
      pickSheet(kind);
    });
    els.back.addEventListener('click', () => { if (!dialogs[kind].busy) goStep(kind, 0); });
    els.novo.addEventListener('click', () => goStep(kind, 0));
    els.close.addEventListener('click', () => closeDialog(kind));
    els.cancelRun.addEventListener('click', () => cancelRun(kind));
    els.importBtn.addEventListener('click', () => startImport(kind));
    if (els.provision) els.provision.addEventListener('click', () => provisionRefs(kind));
    els.openFolder.addEventListener('click', () => api().open_reports_folder());
  }
}

async function pickSheet(kind) {
  const view = await api().pick_sheet(kind);
  if (!view) return;
  renderPlan(kind, view);
  goStep(kind, 1);
}

function renderPlan(kind, view) {
  const els = dialogEls(kind);
  els.sheetLabel.textContent = view.sheet_label || 'Nenhuma planilha carregada.';
  els.chips.innerHTML = (view.chips || [])
    .filter((c) => c.visible)
    .map((c) => `<span class="badge ${esc(c.kind)}">${esc(c.text)}</span>`).join('');
  dialogs[kind].planTable.setRows(view.rows || []);
  els.planLabel.textContent = view.plan_label?.text || '';
  els.planLabel.className = `plan-label ${view.plan_label?.kind || ''}`;
  if (els.fieldsLabel) els.fieldsLabel.textContent = view.fields_label || '';
  els.importBtn.textContent = view.import_label || els.importBtn.textContent;
  els.importBtn.disabled = !view.import_enabled;
  if (els.provision) {
    els.provision.textContent = view.provision_label || 'Criar o que está faltando';
    els.provision.disabled = !view.provision_enabled;
    els.provision.className = view.provision_primary ? 'btn btn-primary' : 'btn';
  }
  dialogs[kind].refs = view.refs || [];
  updateDialogFooter(kind);
}

function goStep(kind, step) {
  dialogs[kind].step = step;
  for (let i = 0; i < 4; i++) {
    const pane = $(`[data-pane="${kind}-${i}"]`);
    if (pane) pane.hidden = i !== step;
  }
  renderStepper($(`[data-stepper="${kind}"]`), step);
  updateDialogFooter(kind);
}

function updateDialogFooter(kind) {
  const els = dialogEls(kind);
  const d = dialogs[kind];
  els.back.hidden = !(d.step === 1 && !d.busy);
  els.close.hidden = d.busy || d.step === 2;
  els.novo.hidden = !(d.step === 3 && !d.busy);
  if (els.provision) els.provision.hidden = !(d.step === 1 && !d.busy && (dialogs[kind].refs || []).length > 0);
  els.importBtn.hidden = !(d.step === 1 && !d.busy);
  els.cancelRun.hidden = !(d.step === 2 && d.busy);
  if (!d.busy) els.status.textContent = '';
}

function setDialogBusy(kind, busy) {
  dialogs[kind].busy = busy;
  const els = dialogEls(kind);
  els.cancelRun.disabled = false;
  els.close.disabled = busy;
  if (!busy) {
    els.progress.classList.remove('indeterminate');
    $('div', els.progress).style.width = '0%';
  }
  updateDialogFooter(kind);
}

async function provisionRefs(kind) {
  const refs = dialogs[kind].refs || [];
  if (!refs.length) return;
  const lista = refs.map((r) => `  • ${r.kind}: ${r.label}`).join('\n');
  const ok = await confirmModal(
    'Criar referências no NetBox',
    `Vou criar estes objetos antes de importar:\n\n${lista}\n\nConfirma?`,
  );
  if (!ok) return;
  setDialogBusy(kind, true);
  dialogEls(kind).status.textContent = 'Criando referências no NetBox...';
  await api().provision(kind);
}

async function startImport(kind) {
  setDialogBusy(kind, true);
  goStep(kind, 2);
  const els = dialogEls(kind);
  els.progressDetail.textContent = kind === 'cam'
    ? 'Conferindo e gravando cada device...'
    : 'Gravando prefixos, interface e IP de cada link...';
  await api().start_import(kind);
}

async function cancelRun(kind) {
  await api().cancel_import(kind);
  dialogEls(kind).cancelRun.disabled = true;
  dialogEls(kind).status.textContent = kind === 'cam'
    ? 'Cancelamento pedido: a execução para após o device atual.'
    : 'Cancelamento pedido: a execução para após o link atual.';
}

async function closeDialog(kind) {
  const d = dialogs[kind];
  if (d.busy) {
    const ok = await confirmModal('Importação em andamento', 'Há uma importação rodando. Cancelar e fechar?');
    if (!ok) return;
    await api().cancel_import(kind);
  }
  dialogEls(kind).overlay.hidden = true;
  await api().dialog_closed(kind);
  setDialogBusy(kind, false);
}

function openDialog(kind) {
  dialogEls(kind).overlay.hidden = false;
  goStep(kind, 0);
}

function renderSummary(kind, view) {
  const els = dialogEls(kind);
  for (const [key, val] of Object.entries(view.tiles || {})) {
    const tile = $(`[data-sum="${kind}-${key}"]`);
    if (tile) tile.textContent = String(val ?? 0);
  }
  els.summaryBanner.className = `banner ${view.banner?.kind || 'success'}`;
  $('.banner-icon', els.summaryBanner).innerHTML = icon(
    view.banner?.kind === 'danger' ? 'x' : view.banner?.kind === 'warning' ? 'alert' : 'check');
  els.summaryTitle.textContent = view.banner?.title || '';
  els.summaryText.textContent = view.banner?.text || '';
  els.summaryNotes.textContent = view.notes || '';
  els.summarySamples.textContent = view.samples_text || '';
  els.summarySamples.hidden = !view.samples_text;
  dialogs[kind].summaryTable.setRows(view.rows || []);
  els.summaryDetails.hidden = !(view.rows || []).length;
  if (els.summaryDetails.hidden) els.summarySamples.hidden = !view.samples_text;
  else els.summarySamples.hidden = true;
  els.reportLabel.textContent = view.report_label || '';
  els.openFolder.hidden = !view.has_report;
}

/* ============================================================ CASCA/SHELL */
const PAGE_META = [
  ['Visão geral', 'NETBOX / AMBIENTE', 'Ambiente, próximas ações e execuções recentes.'],
  ['Importação de câmeras', 'NETBOX / IMPORTAÇÃO', 'Planilha, revisão linha a linha e envio com relatório.'],
  ['Links IP', 'NETBOX / LINKS IP', 'Prefixos, IP do link e interface do roteador por site.'],
  ['Histórico', 'NETBOX / HISTÓRICO', 'Relatórios gravados nesta máquina, em ordem de execução.'],
  ['Configurações', 'NETBOX / CONFIGURAÇÕES', 'Conexão, token, aparência e o ambiente lido do NetBox.'],
];
let currentPage = 0;

function setPage(index, animate = true) {
  if (index < 0 || index > 4) return;
  currentPage = index;
  $$('.nav-item').forEach((b, i) => b.classList.toggle('active', i === index));
  $$('#page-scroll > .page-center').forEach((wrap, i) => { wrap.hidden = i !== index; });
  const [title, crumb, subtitle] = PAGE_META[index];
  $('#hdr-title').textContent = title;
  $('#hdr-breadcrumb').textContent = crumb;
  $('#hdr-subtitle').textContent = subtitle;
  $('#hdr-subtitle').hidden = !subtitle;
  if (animate) {
    const col = $(`#page-${index}`);
    col.classList.remove('page-anim');
    void col.offsetWidth;
    col.classList.add('page-anim');
  }
  $('#page-scroll').scrollTop = 0;
}

function avatarInitials(nome) {
  const limpo = (nome || '').trim();
  if (!limpo) return ['?', 'Token sem usuário identificado'];
  const partes = limpo.replace(/\./g, ' ').replace(/_/g, ' ').split(' ').filter(Boolean);
  const iniciais = (partes[0][0] + (partes[1] ? partes[1][0] : '')).slice(0, 2).toUpperCase();
  return [iniciais, `Token de: ${limpo}`];
}

function setConnectedUi(connected, versao = '', tls = true) {
  const badge = $('#conn-badge');
  const dot = $('#conn-dot');
  if (connected) {
    badge.textContent = tls ? `● Conectado · NetBox ${versao || '?'}` : '● Conectado · TLS não verificado';
    badge.className = `connection-badge on${tls ? '' : ' tls-bad'}`;
    dot.classList.add('on');
    $('#conn-title').textContent = `Conectado · NetBox ${versao || '?'}`;
    $('#conn-text').textContent = 'Sessão ativa nesta máquina';
    $('#logout-btn').hidden = false;
  } else {
    badge.textContent = 'Sem conexão';
    badge.className = 'connection-badge';
    dot.classList.remove('on');
    $('#conn-title').textContent = 'Desconectado';
    $('#conn-text').textContent = 'Configure o token para começar';
    $('#logout-btn').hidden = true;
  }
}

function applySnapshot(view) {
  if (!view) return;
  const { dashboard, settings } = view;
  // Painel
  for (const [key, val] of Object.entries(dashboard.stats || {})) {
    const tile = $(`#stat-${key}`);
    if (tile) tile.textContent = val === null || val === undefined ? '—' : String(val);
  }
  $('#env-version').textContent = dashboard.version || '—';
  $('#env-api').textContent = dashboard.api || '—';
  $('#env-user').textContent = dashboard.user || '—';
  $('#env-auth').textContent = dashboard.auth || '—';
  $('#env-tls').textContent = dashboard.tls_text || '—';
  const tlsBadge = $('#tls-badge');
  tlsBadge.textContent = dashboard.tls_badge?.text || '—';
  tlsBadge.className = `badge ${dashboard.tls_badge?.kind || 'neutral'}`;
  const warn = $('#dash-warning');
  if (dashboard.warning) {
    $('#dash-warning-title').textContent = dashboard.warning.title;
    $('#dash-warning-text').textContent = dashboard.warning.text;
    warn.hidden = false;
  } else warn.hidden = true;
  // Configuracoes
  $('#set-version').textContent = settings.version || '—';
  $('#set-api').textContent = settings.api || '—';
  $('#set-user').textContent = settings.user || '—';
  $('#set-auth').textContent = settings.auth || '—';
  $('#set-tls').textContent = settings.tls_text || '—';
  const connBadge = $('#settings-conn-badge');
  connBadge.textContent = settings.connected ? 'Conectado' : 'Desconectado';
  connBadge.className = `badge ${settings.connected ? 'success' : 'neutral'}`;
  $('#settings-refresh').disabled = !settings.connected;
  $('#settings-schema').disabled = !settings.connected;
  buildSettingsTree(settings);
}

const SET_LABELS = [
  ['sites', 'Sites'], ['locations', 'Locais'], ['regions', 'Regiões'],
  ['site_groups', 'Grupos de site'], ['racks', 'Racks'],
  ['device_roles', 'Papéis de device (roles)'], ['manufacturers', 'Fabricantes'],
  ['device_types', 'Tipos de device'], ['tags', 'Tags'], ['tenants', 'Tenants'],
];
const COUNT_LABELS = [
  ['devices', 'Devices'], ['interfaces', 'Interfaces'], ['ip_addresses', 'IPs'],
  ['prefixes', 'Prefixos'], ['journal_entries', 'Entradas de diário'],
];
const ENDPOINT_LABELS = [
  ['device', 'Devices'], ['device_type', 'Tipos de device'], ['manufacturer', 'Fabricantes'],
  ['device_role', 'Papéis (roles)'], ['site', 'Sites'], ['location', 'Locais'],
  ['tenant', 'Tenants'], ['interface', 'Interfaces'], ['ip_address', 'IPs'],
  ['prefix', 'Prefixos'], ['tag', 'Tags'],
];
const PREVIEW_LIMIT = 100;
let treeOpen = false;

function buildSettingsTree(settings) {
  const box = $('#settings-tree');
  box.innerHTML = '';
  const caps = settings.capabilities || {};
  const groups = [];
  if (Object.keys(caps).length) {
    groups.push(['Permissões do token (ações do OPTIONS)',
      ENDPOINT_LABELS.filter(([k]) => k in caps).map(([k, rotulo]) => {
        const acoes = caps[k] || [];
        return `${rotulo}: ${acoes.length ? acoes.join(', ') : 'SEM PERMISSÃO (nenhuma ação)'}`;
      })]);
  }
  groups.push(['Contagens', COUNT_LABELS.map(([k, rotulo]) => {
    const v = (settings.counts || {})[k];
    return `${rotulo}: ${v === null || v === undefined ? '—' : v}`;
  })]);
  for (const [key, rotulo] of SET_LABELS) {
    const itens = (settings.objects || {})[key] || [];
    const leaves = itens.slice(0, PREVIEW_LIMIT).map((item) => {
      const extra = item.manufacturer || item.site || item.tenant || '';
      let text = `${item.id}  ${item.label || ''}`;
      if (extra) text += `   [${extra}]`;
      return text;
    });
    if (itens.length > PREVIEW_LIMIT) leaves.push(`... e mais ${itens.length - PREVIEW_LIMIT} (veja no NetBox)`);
    groups.push([`${rotulo} (${itens.length})`, leaves]);
  }
  const campos = settings.custom_fields || [];
  groups.push([`Custom fields (${campos.length})`, campos.map((c) => {
    const tipos = (c.object_types || []).join(', ') || '—';
    return `${c.name} (${c.type}${c.required ? ' · obrigatório' : ''}) → ${tipos}`;
  })]);
  for (const [title, leaves] of groups) {
    const node = document.createElement('div');
    node.className = 'tree-node';
    const label = document.createElement('div');
    label.className = 'tree-label';
    label.innerHTML = `${icon('chevron_right', 12)}<strong></strong>`;
    $('strong', label).textContent = title;
    const kids = document.createElement('div');
    kids.className = 'tree-children';
    kids.hidden = true;
    leaves.forEach((leaf) => {
      const div = document.createElement('div');
      div.className = 'tree-leaf';
      div.textContent = leaf;
      kids.appendChild(div);
    });
    label.addEventListener('click', () => {
      kids.hidden = !kids.hidden;
      $('.ic', label).innerHTML = icon(kids.hidden ? 'chevron_right' : 'chevron_down', 12);
    });
    node.appendChild(label);
    node.appendChild(kids);
    box.appendChild(node);
  }
  filterTree($('#settings-tree-search').value || '');
}

function filterTree(termRaw) {
  const term = (termRaw || '').trim().toLowerCase();
  $$('#settings-tree .tree-node').forEach((node) => {
    let anyChild = false;
    $$('.tree-leaf', node).forEach((leaf) => {
      const match = !term || leaf.textContent.toLowerCase().includes(term);
      leaf.hidden = !match;
      if (match) anyChild = true;
    });
    const titleMatch = !term || $('.tree-label', node).textContent.toLowerCase().includes(term);
    node.hidden = !(titleMatch || anyChild);
    if (term && anyChild) $('.tree-children', node).hidden = false;
  });
}

function runRow(run) {
  return {
    cells: [
      { text: run.display_time, sort: run.timestamp },
      { text: run.kind_label },
      { text: String(run.total), sort: run.total, align: 'right' },
      { text: run.status_label, kind: run.status_kind, tip: run.result_label },
    ],
    payload: run.path,
  };
}

/* ============================================================== TELAS */
function showScreen(name) {
  $('#login-screen').hidden = name !== 'login';
  $('#loading-screen').hidden = name !== 'loading';
  $('#shell-screen').hidden = name !== 'shell';
  $('#toasts').style.top = name === 'shell' ? '88px' : '16px';
}

function setTheme(mode) {
  document.documentElement.dataset.theme = mode === 'light' ? 'light' : 'dark';
  const dark = document.documentElement.dataset.theme === 'dark';
  $('#seg-dark').setAttribute('aria-checked', String(dark));
  $('#seg-light').setAttribute('aria-checked', String(!dark));
  const themeBtn = $('#theme-btn');
  themeBtn.innerHTML = icon(dark ? 'sun' : 'moon');
  const label = dark ? 'Mudar para o tema claro' : 'Mudar para o tema escuro';
  themeBtn.title = label;
  themeBtn.setAttribute('aria-label', label);
}

function setSavedTokenUi(saved, protection, invalid = false) {
  $('#saved-block').hidden = !saved;
  if (saved) {
    $('#saved-note').textContent = invalid
      ? 'O token guardado nesta máquina não funcionou. Cole um token novo abaixo — ele substitui o antigo.'
      : `Já existe um token guardado nesta máquina (${protection}).`;
  }
  $('#settings-token-state').textContent = saved
    ? `Token guardado nesta máquina (${protection}). O login é automático.`
    : 'Nenhum token guardado nesta máquina.';
  $('#settings-token-path').hidden = !saved;
  $('#settings-forget').hidden = !saved;
}

function showLoginError(message) {
  const el = $('#login-error');
  el.textContent = message || '';
  el.hidden = !message;
  $('#token-input').classList.toggle('error', Boolean(message));
}
function clearLoginError() { showLoginError(''); }

function setLoginBusy(busy) {
  const btn = $('#login-button');
  btn.disabled = busy;
  btn.textContent = busy ? 'Conectando...' : 'Entrar';
  $('#token-input').disabled = busy;
}

function setRefreshing(busy) {
  $('#refresh-btn').disabled = busy;
  $('#refresh-btn').title = busy ? 'Atualizando o ambiente...' : 'Reler o ambiente do NetBox';
  $('#settings-refresh').disabled = busy;
  $('#settings-refresh-label').textContent = busy ? 'Atualizando...' : 'Atualizar ambiente';
}

/* ============================================================ EVENTOS */
window.__bridge = {
  dispatch(name, payload = {}) {
    switch (name) {
      case 'screen': showScreen(payload.name); break;
      case 'theme': setTheme(payload.mode); break;
      case 'login_saved': setSavedTokenUi(payload.saved, payload.protection, payload.invalid); break;
      case 'login_error': showLoginError(payload.message); break;
      case 'login_clear_error': clearLoginError(); break;
      case 'login_busy': setLoginBusy(payload.busy); break;
      case 'login_token_clear': $('#token-input').value = ''; break;
      case 'loading_stage': $('#loading-caption').textContent = payload.text; break;
      case 'loading_hint': $('#loading-hint').textContent = payload.text; break;
      case 'loading_reset':
        $('#loading-hint').textContent = '';
        $('#loading-title').textContent = 'Conectando ao NetBox';
        $('#loading-caption').textContent = 'Autenticando e descobrindo o ambiente…';
        break;
      case 'snapshot':
        applySnapshot(payload.view);
        setConnectedUi(true, payload.view?.dashboard?.version, payload.view?.dashboard?.tls_ok !== false);
        setWorkflowReady(true);
        break;
      case 'disconnected':
        setConnectedUi(false);
        setWorkflowReady(false);
        $('#settings-conn-badge').textContent = 'Desconectado';
        $('#settings-conn-badge').className = 'badge neutral';
        $('#settings-tree').innerHTML = '';
        break;
      case 'activity':
        activityTable.setRows((payload.runs || []).map(runRow));
        $('#dash-history-btn').hidden = !(payload.runs || []).length;
        break;
      case 'history': {
        const runs = payload.runs || [];
        historyTable.setRows(runs.map((run) => ({
          cells: [
            { text: run.display_time, sort: run.timestamp },
            { text: run.kind_label },
            { text: String(run.total), sort: run.total, align: 'right' },
            { text: String(run.created), sort: run.created, align: 'right' },
            { text: String(run.updated), sort: run.updated, align: 'right' },
            { text: String(run.errors), sort: run.errors, align: 'right' },
            { text: run.status_label, kind: run.status_kind, tip: run.result_label },
          ],
          payload: run.path,
        })));
        $('#history-detail').textContent = runs.length
          ? 'Selecione uma execução para ver o caminho do relatório. Enter ou duplo clique abre o JSON.'
          : `Nenhum relatório em ${payload.reports_dir || ''}. O primeiro aparece aqui ao terminar uma importação.`;
        break;
      }
      case 'inventory_loading': setInventoryLoading(payload.loading); break;
      case 'refreshing': setRefreshing(payload.busy); break;
      case 'toast': toastNotify(payload); break;
      case 'toast_action': toastSetAction(payload.id, payload.label, payload.enabled); break;
      case 'toast_close': toastCloseNow(payload.id, true); break;
      case 'user': {
        const [ini, tip] = avatarInitials(payload.name);
        const btn = $('#avatar-btn');
        btn.textContent = ini;
        btn.title = tip;
        break;
      }
      case 'plan': renderPlan(payload.kind, payload.view); break;
      case 'sheet_error':
        alertModal(payload.kind === 'cam' ? 'Planilha inválida' : 'Planilha de links inválida', payload.message);
        break;
      case 'progress': {
        const els = dialogEls(payload.kind);
        const bar = $('div', els.progress);
        bar.style.width = payload.total > 0 ? `${(payload.index * 100) / payload.total}%` : '0%';
        const labels = { created: 'criado', updated: 'atualizado', exists: 'sem mudança', error: 'erro' };
        els.progressDetail.textContent = `${payload.index} de ${payload.total}  ·  ${payload.name}  ·  ${labels[payload.status] || payload.status}`;
        break;
      }
      case 'import_done':
        setDialogBusy(payload.kind, false);
        renderSummary(payload.kind, payload.view);
        goStep(payload.kind, 3);
        break;
      case 'import_failed':
        setDialogBusy(payload.kind, false);
        goStep(payload.kind, 1);
        alertModal(payload.kind === 'cam' ? 'Falha na importação' : 'Falha na importação de links', payload.message);
        break;
      case 'provision_done':
        setDialogBusy(payload.kind, false);
        renderPlan(payload.kind, payload.view);
        if ((payload.created || []).length) {
          alertModal('Referências criadas', `Criado no NetBox: ${payload.created.join(', ')}`);
        }
        break;
      case 'provision_failed':
        setDialogBusy(payload.kind, false);
        alertModal('Falha ao criar referência', payload.message);
        break;
      case 'inventory_ready':
        if (payload.action === 'download_link_template') api().download_link_template_now();
        else if (payload.action === 'open_link_import') { api().open_link_import_now().then((ok) => { if (ok) openDialog('lnk'); }); }
        break;
      default: break;
    }
  },
};

/* ================================================================ INICIO */
let activityTable = null;
let historyTable = null;

async function init() {
  paintIcons(document);
  $('#token-eye').innerHTML = icon('eye', 16);
  buildWorkflowPages();
  setWorkflowReady(false);
  setPage(0, false);

  activityTable = new DataTable($('#activity-table'), {
    columns: ['Quando', 'Tipo', 'Linhas', 'Situação'], statusColumn: 3,
    searchPlaceholder: 'Buscar execução...', ascending: false, compactColumns: [2, 3],
    emptyText: 'Nenhuma importação ainda. Baixe o modelo e envie a primeira planilha.',
    emptyIcon: 'history', hideSearch: true, maxHeight: 300,
  });
  historyTable = new DataTable($('#history-table'), {
    columns: ['Quando', 'Tipo', 'Linhas', 'Criados', 'Atualizados', 'Erros', 'Situação'],
    statusColumn: 6, searchPlaceholder: 'Buscar por tipo ou data', ascending: false,
    compactColumns: [2, 3, 4, 5, 6], emptyText: 'Nenhuma importação registrada nesta máquina.',
    emptyIcon: 'history', maxHeight: 430,
    onActivate: (path) => api().open_report(path),
    onSelect: (path) => {
      if (path) $('#history-detail').textContent = `${path}   ·   Enter ou duplo clique abre o relatório JSON`;
    },
  });
  initDialogs();

  const state = await api().get_initial_state();
  document.documentElement.dataset.theme = state.theme_mode || 'dark';
  setTheme(state.theme_mode || 'dark');
  $('#brand-version').textContent = state.version ? `v${state.version}` : '';
  $('#login-footer-brand').textContent = `L&K Tecnologia  ·  versão ${state.version || ''}`;
  $('#about-title').textContent = `Importador NetBox · versão ${state.version || ''}`;
  $('#login-server-url').textContent = state.netbox_url || '';
  $('#loading-server').textContent = state.netbox_url || '';
  $('#set-server').textContent = state.netbox_url || '';
  if (state.token_path) $('#settings-token-path').textContent = state.token_path;
  setSavedTokenUi(Boolean(state.saved_token), state.protection_label || '');
  if (state.saved_token) $('#token-input').focus();

  wireEvents();
  await api().ready();
}

function wireEvents() {
  $('#login-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const token = $('#token-input').value.trim();
    if (!token) { showLoginError('Cole o token da API.'); return; }
    clearLoginError();
    await api().login(token);
  });
  $('#token-eye').addEventListener('click', () => {
    const input = $('#token-input');
    const showing = input.type === 'text';
    input.type = showing ? 'password' : 'text';
    const label = showing ? 'Mostrar o token' : 'Ocultar o token';
    const btn = $('#token-eye');
    btn.innerHTML = icon(showing ? 'eye' : 'eye_off', 16);
    btn.title = label;
    btn.setAttribute('aria-label', label);
  });
  $('#forget-token').addEventListener('click', () => api().forget_token());
  $('#settings-forget').addEventListener('click', () => api().forget_token());
  $('#open-token-page').addEventListener('click', () => api().open_token_page());

  $$('.nav-item').forEach((btn) => btn.addEventListener('click', () => setPage(Number(btn.dataset.page))));
  $('#avatar-btn').addEventListener('click', () => setPage(4));
  $('#logout-btn').addEventListener('click', () => api().logout());
  $('#settings-logout').addEventListener('click', () => api().logout());
  $('#refresh-btn').addEventListener('click', () => api().refresh_env());
  $('#settings-refresh').addEventListener('click', () => api().refresh_env());
  $('#theme-btn').addEventListener('click', () => api().toggle_theme());
  $('#seg-dark').addEventListener('click', () => api().set_theme('dark'));
  $('#seg-light').addEventListener('click', () => api().set_theme('light'));
  $('#settings-disclosure').addEventListener('click', () => {
    treeOpen = !treeOpen;
    $('#settings-technical').hidden = !treeOpen;
    $('#settings-disclosure-label').textContent = treeOpen ? 'Ocultar detalhes técnicos' : 'Mostrar detalhes técnicos';
    $('#settings-disclosure .ic, #settings-disclosure svg').outerHTML = icon(treeOpen ? 'chevron_down' : 'chevron_right', 14);
  });
  $('#settings-tree-search').addEventListener('input', (ev) => filterTree(ev.target.value));
  $('#hist-refresh').addEventListener('click', () => api().refresh_history());

  document.addEventListener('click', async (ev) => {
    const btn = ev.target.closest('[data-action]');
    if (!btn || btn.disabled) return;
    const action = btn.dataset.action;
    if (action === 'open-import') { const ok = await api().open_import(); if (ok) openDialog('cam'); }
    else if (action === 'open-link-import') { const ok = await api().open_link_import(); if (ok) openDialog('lnk'); }
    else if (action === 'download-template') await api().download_template();
    else if (action === 'download-link-template') await api().download_link_template();
    else if (action === 'save-schema') await api().save_schema();
    else if (action === 'open-settings') setPage(4);
    else if (action === 'open-history') setPage(3);
    else if (action === 'open-reports-folder') await api().open_reports_folder();
  });
  document.addEventListener('dragover', (ev) => ev.preventDefault());
  document.addEventListener('drop', (ev) => ev.preventDefault());
}

/* A API do pywebview so existe a partir de `pywebviewready` (confirmado no
   spike: em `load`, window.pywebview ainda e undefined). */
let __started = false;
async function startOnce() {
  if (__started) return;
  __started = true;
  await init();
}
window.addEventListener('pywebviewready', startOnce);
window.addEventListener('load', () => { if (window.pywebview && window.pywebview.api) startOnce(); });

