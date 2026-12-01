const $ = (id) => document.getElementById(id);
const els = {
  scenarioSelect: $('scenarioSelect'), messages: $('messages'), category: $('scenarioCategory'), count: $('scenarioCount'),
  captureChat: $('captureChat'), captureScreen: $('captureScreen'), upload: $('imageUpload'), previewWrap: $('previewWrap'),
  preview: $('capturePreview'), captureStatus: $('captureStatus'), extract: $('extractButton'), extractStatus: $('extractStatus'),
  resultEmpty: $('resultEmpty'), resultContent: $('resultContent'), openTicket: $('openTicket'), linkStatus: $('linkStatus'),
  provider: $('providerBadge'), modal: $('captureModal'), video: $('screenVideo'), stage: $('screenStage'), layer: $('selectionLayer'),
  useRegion: $('useRegion'),
};
let scenarios = [];
let currentImage = null;
let extraction = null;
let screenStream = null;
let dragStart = null;
let selectedRect = null;
let activeProvider = 'mock';
let activeModel = '';

function providerLabel(provider) {
  if (provider === 'mock') return 'Mock provider';
  if (provider === 'ollama') return `Ollama${activeModel ? ` · ${activeModel}` : ''}`;
  return 'OpenAI-compatible provider';
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function formatText(value) {
  if (value === null || value === undefined || value === '') return 'Missing';
  if (typeof value === 'object') return JSON.stringify(value);
  return String(value);
}

function renderScenario(scenario) {
  els.messages.replaceChildren();
  const counterparty = scenario.messages.find((message) => message.sender !== 'You')?.sender || 'Synthetic counterparty';
  $('chatTitle').textContent = counterparty;
  els.category.textContent = scenario.category;
  els.count.textContent = `${scenario.messages.length} messages`;
  for (const [index, message] of scenario.messages.entries()) {
    const mine = message.sender === 'You';
    const row = el('div', `message ${mine ? 'mine' : 'other'}`);
    const avatar = el('span', 'msg-avatar', mine ? 'Y' : message.sender.slice(0, 1));
    const body = el('div', 'bubble-wrap');
    const meta = el('div', 'msg-meta');
    meta.append(el('span', '', message.sender), el('span', '', message.time));
    body.append(meta, el('div', 'bubble', message.text));
    row.append(avatar, body);
    els.messages.append(row);
  }
  els.messages.scrollTop = els.messages.scrollHeight;
  clearImage();
  clearExtraction();
}

function currentScenario() {
  return scenarios.find((item) => item.id === els.scenarioSelect.value);
}

function drawChatImage(scenario) {
  const counterparty = scenario.messages.find((message) => message.sender !== 'You')?.sender || 'Synthetic counterparty';
  const width = 1200;
  const ctx = document.createElement('canvas').getContext('2d');
  const canvas = ctx.canvas;
  canvas.width = width;
  const pad = 42;
  const contentWidth = width - pad * 2;
  const font = '17px Arial';
  ctx.font = font;
  const wrapped = [];
  for (const message of scenario.messages) {
    const maxWidth = Math.floor(contentWidth * 0.78);
    const words = message.text.split(/\s+/);
    let line = '';
    const lines = [];
    for (const word of words) {
      const candidate = line ? `${line} ${word}` : word;
      if (ctx.measureText(candidate).width > maxWidth && line) {
        lines.push(line);
        line = word;
      } else line = candidate;
    }
    if (line) lines.push(line);
    wrapped.push({ ...message, lines });
  }
  const rowHeights = wrapped.map((message) => 56 + message.lines.length * 24);
  canvas.height = 132 + rowHeights.reduce((sum, height) => sum + height + 12, 0) + 25;
  const g = canvas.getContext('2d');
  g.fillStyle = '#0b1014'; g.fillRect(0, 0, width, canvas.height);
  g.fillStyle = '#11181e'; g.fillRect(0, 0, width, 76);
  g.strokeStyle = '#29343d'; g.beginPath(); g.moveTo(0, 76); g.lineTo(width, 76); g.stroke();
  g.fillStyle = '#202d24'; g.beginPath(); g.roundRect(pad, 22, 34, 34, 4); g.fill();
  g.fillStyle = '#bdd994'; g.font = 'bold 15px monospace'; g.fillText('J', pad + 13, 44);
  g.fillStyle = '#dce5ea'; g.font = 'bold 19px monospace'; g.fillText(counterparty, pad + 48, 38);
  g.fillStyle = '#8998a3'; g.font = '13px monospace'; g.fillText('PRIVATE CHAT · SYNTHETIC', pad + 48, 58);
  g.textAlign = 'center'; g.fillStyle = '#84939e'; g.font = '12px monospace';
  g.fillText('TUESDAY, 1 DECEMBER 2026 · DEMO ENVIRONMENT', width / 2, 105);
  let y = 125;
  for (let i = 0; i < wrapped.length; i++) {
    const message = wrapped[i];
    const mine = message.sender === 'You';
    g.font = font;
    const boxWidth = Math.min(Math.max(...message.lines.map((line) => g.measureText(line).width), 150) + 28, contentWidth * .8);
    const boxHeight = 38 + message.lines.length * 24;
    const x = mine ? width - pad - boxWidth : pad + 36;
    g.fillStyle = mine ? '#121b17' : '#11181e';
    g.strokeStyle = '#29343d';
    g.beginPath(); g.roundRect(x, y, boxWidth, boxHeight, 2); g.fill(); g.stroke();
    g.fillStyle = mine ? '#a8cc78' : '#667681'; g.fillRect(x, y, 3, boxHeight);
    g.textAlign = 'left'; g.fillStyle = '#8998a3'; g.font = '12px monospace';
    g.fillText(`${message.sender}  ·  ${message.time}`, x + 13, y + 17);
    g.fillStyle = mine ? '#dce5d8' : '#cbd5dc'; g.font = font;
    message.lines.forEach((line, lineIndex) => g.fillText(line, x + 13, y + 40 + lineIndex * 23));
    y += rowHeights[i] + 12;
  }
  return canvas.toDataURL('image/png');
}

function setImage(dataUrl, label) {
  currentImage = dataUrl;
  els.preview.src = dataUrl;
  els.previewWrap.hidden = false;
  els.captureStatus.textContent = label;
  els.captureStatus.classList.add('ready');
  els.extractStatus.textContent = 'Image ready. Extract when you are ready.';
  els.extractStatus.className = 'status-line';
  els.extract.disabled = false;
  clearExtraction();
}

function clearImage() {
  currentImage = null;
  els.preview.removeAttribute('src');
  els.previewWrap.hidden = true;
  els.captureStatus.textContent = 'No image captured';
  els.captureStatus.classList.remove('ready');
  els.extractStatus.textContent = 'Capture a source image, then extract.';
  els.extract.disabled = true;
}

function clearExtraction() {
  extraction = null;
  els.resultEmpty.hidden = false;
  els.resultContent.hidden = true;
  els.resultContent.replaceChildren();
  els.openTicket.disabled = true;
  els.linkStatus.textContent = '';
  els.provider.textContent = providerLabel(activeProvider);
  els.provider.className = 'badge neutral';
}

function renderExtraction(response) {
  extraction = response.extraction;
  els.resultEmpty.hidden = true;
  els.resultContent.hidden = false;
  els.resultContent.replaceChildren();
  els.provider.textContent = providerLabel(extraction.provider);
  els.provider.className = `badge ${extraction.trades.some((t) => t.agreement_status === 'agreed') ? 'good' : 'warn'}`;

  if (!extraction.trades.length) {
    const empty = el('div', 'no-trade', extraction.no_trade_reason || 'No agreed trade was found.');
    els.resultContent.append(empty);
  }
  extraction.trades.forEach((trade, index) => {
    const card = el('article', 'trade-result');
    const head = el('div', 'trade-result-head');
    const title = el('strong', '', `${trade.product_type.replaceAll('_', ' ').toUpperCase()} · ${trade.currency_pair || trade.instrument || 'Trade ' + (index + 1)}`);
    const status = el('span', `badge ${trade.agreement_status === 'agreed' ? 'good' : 'warn'}`, trade.agreement_status);
    head.append(title, status);
    const body = el('div', 'trade-result-body');
    const grid = el('div', 'economics-grid');
    const fields = [
      ['Direction', `${trade.direction} · ${trade.perspective}`],
      ['Notional', trade.notional == null ? null : `${trade.notional_currency || '?'} ${trade.notional}`],
      ['Trade date', trade.trade_date],
      ['Counterparty', trade.counterparty],
    ];
    if (trade.currency_pair) fields.splice(1, 0, ['Currency pair', trade.currency_pair]);
    if (trade.product_type === 'interest_rate_swap') {
      fields.splice(1, 0, ['Instrument', trade.instrument]);
      fields.push(['Fixed rate (%)', trade.price_rate_spread == null ? null : `${trade.price_rate_spread}%`]);
      fields.push(['Tenor', trade.tenor], ['Effective date', trade.effective_date], ['Maturity date', trade.maturity_date]);
    } else if (trade.product_type === 'fx_spot') {
      fields.push(['Price', trade.price_rate_spread], ['Settlement date', trade.settlement_date]);
    } else if (trade.product_type === 'fx_forward') {
      fields.push(['Forward rate', trade.price_rate_spread], ['Tenor', trade.tenor], ['Maturity date', trade.maturity_date], ['Settlement date', trade.settlement_date]);
    } else if (trade.product_type === 'fx_swap') {
      fields.push(['Near leg', legSummary(trade.extensions?.near_leg)], ['Far leg', legSummary(trade.extensions?.far_leg)]);
    }
    for (const [label, value] of fields) {
      const field = el('div', 'econ-field');
      field.append(el('label', '', label), el('span', '', formatText(value)));
      grid.append(field);
    }
    body.append(grid);
    const evidence = Object.entries(trade.field_evidence || {});
    if (evidence.length) {
      const block = el('div', 'evidence-block');
      const line = el('div');
      line.append(el('b', '', 'SOURCE EVIDENCE  '), document.createTextNode(evidence.map(([field, item]) => `${field}: “${item.quote}”`).join(' · ')));
      block.append(line); body.append(block);
    }
    const warnings = el('ul', 'warning-list');
    const tradeIssues = (response.issues || []).filter((issue) => !issue.trade_id || issue.trade_id === trade.trade_id);
    const warningItems = [
      ...(trade.validation_warnings || []),
      ...(trade.unresolved_fields || []).map((field) => `Unresolved: ${field}`),
      ...tradeIssues.map((issue) => `${issue.severity.toUpperCase()}: ${issue.message}`),
    ];
    [...new Set(warningItems)].forEach((warning) => warnings.append(el('li', '', warning)));
    if (warningItems.length) body.append(warnings);
    card.append(head, body);
    els.resultContent.append(card);
  });
  if (extraction.validation_warnings?.length && !extraction.trades.length) {
    const list = el('div', 'no-trade', extraction.validation_warnings.join(' '));
    els.resultContent.append(list);
  }
  const hasAgreed = extraction.trades.some((trade) => trade.agreement_status === 'agreed');
  const agreedIds = new Set(extraction.trades.filter((trade) => trade.agreement_status === 'agreed').map((trade) => trade.trade_id));
  const hasErrors = (response.issues || []).some((issue) => issue.severity === 'error' && (!issue.trade_id || agreedIds.has(issue.trade_id)));
  els.openTicket.disabled = !hasAgreed || hasErrors;
  els.extractStatus.textContent = hasAgreed ? `${extraction.trades.filter((t) => t.agreement_status === 'agreed').length} agreed trade(s) extracted. Verify the evidence.` : 'No confirmed trade is ready for a draft ticket.';
  els.extractStatus.className = `status-line ${hasAgreed ? 'success' : ''}`;
}

function legSummary(leg) {
  if (!leg) return null;
  return `${leg.direction || '?'} · ${leg.rate ?? '?'} · ${leg.date || '?'}`;
}

async function readError(response) {
  const body = await response.json().catch(() => ({}));
  if (typeof body.detail === 'string') return body.detail;
  if (body.detail?.message) return body.detail.message;
  return `Request failed (${response.status}).`;
}

els.scenarioSelect.addEventListener('change', () => renderScenario(currentScenario()));
els.captureChat.addEventListener('click', () => {
  const scenario = currentScenario();
  if (scenario) setImage(drawChatImage(scenario), 'Captured in browser');
});
els.upload.addEventListener('change', () => {
  const file = els.upload.files?.[0];
  if (!file) return;
  if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) {
    els.extractStatus.textContent = 'Choose a PNG, JPEG, or WebP image.';
    els.extractStatus.className = 'status-line error';
    return;
  }
  if (file.size > 6 * 1024 * 1024) {
    els.extractStatus.textContent = 'Image exceeds the 6 MB limit.';
    els.extractStatus.className = 'status-line error';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => setImage(reader.result, 'Uploaded image');
  reader.readAsDataURL(file);
  els.upload.value = '';
});
els.previewWrap.querySelector('#clearCapture').addEventListener('click', clearImage);
document.addEventListener('paste', (event) => {
  const file = [...(event.clipboardData?.items || [])].find((item) => item.type.startsWith('image/'))?.getAsFile();
  if (!file) return;
  event.preventDefault();
  if (file.size > 6 * 1024 * 1024) {
    els.extractStatus.textContent = 'Clipboard image exceeds the 6 MB limit.';
    els.extractStatus.className = 'status-line error';
    return;
  }
  const reader = new FileReader();
  reader.onload = () => setImage(reader.result, 'Clipboard image');
  reader.readAsDataURL(file);
});

function resetScreenCapture() {
  screenStream?.getTracks().forEach((track) => track.stop());
  screenStream = null;
  els.video.srcObject = null;
  els.modal.hidden = true;
  els.layer.replaceChildren();
  selectedRect = null;
  dragStart = null;
  els.useRegion.disabled = true;
}
async function beginScreenCapture() {
  if (!navigator.mediaDevices?.getDisplayMedia) {
    els.extractStatus.textContent = 'This browser does not support screen capture.';
    els.extractStatus.className = 'status-line error';
    return;
  }
  try {
    screenStream = await navigator.mediaDevices.getDisplayMedia({ video: { frameRate: 10 }, audio: false });
    els.video.srcObject = screenStream;
    await els.video.play();
    els.modal.hidden = false;
  } catch (error) {
    els.extractStatus.textContent = error.name === 'NotAllowedError' ? 'Screen capture permission was not granted.' : `Could not start capture: ${error.message}`;
    els.extractStatus.className = 'status-line error';
  }
}
els.captureScreen.addEventListener('click', beginScreenCapture);
for (const id of ['cancelScreen', 'cancelScreenBottom']) $(id).addEventListener('click', resetScreenCapture);
els.layer.addEventListener('pointerdown', (event) => {
  const bounds = els.layer.getBoundingClientRect();
  dragStart = { x: Math.max(0, Math.min(bounds.width, event.clientX - bounds.left)), y: Math.max(0, Math.min(bounds.height, event.clientY - bounds.top)) };
  els.layer.setPointerCapture(event.pointerId);
  els.layer.replaceChildren();
  selectedRect = null;
});
els.layer.addEventListener('pointermove', (event) => {
  if (!dragStart) return;
  const bounds = els.layer.getBoundingClientRect();
  const end = { x: Math.max(0, Math.min(bounds.width, event.clientX - bounds.left)), y: Math.max(0, Math.min(bounds.height, event.clientY - bounds.top)) };
  selectedRect = { x: Math.min(dragStart.x, end.x), y: Math.min(dragStart.y, end.y), width: Math.abs(end.x - dragStart.x), height: Math.abs(end.y - dragStart.y), bounds };
  const rect = el('div', 'selection-rect');
  Object.assign(rect.style, { left: `${selectedRect.x}px`, top: `${selectedRect.y}px`, width: `${selectedRect.width}px`, height: `${selectedRect.height}px` });
  els.layer.replaceChildren(rect);
  els.useRegion.disabled = selectedRect.width < 12 || selectedRect.height < 12;
});
els.layer.addEventListener('pointerup', () => { dragStart = null; });
els.useRegion.addEventListener('click', () => {
  if (!selectedRect) return;
  const videoRect = els.video.getBoundingClientRect();
  const sx = els.video.videoWidth / videoRect.width;
  const sy = els.video.videoHeight / videoRect.height;
  const canvas = document.createElement('canvas');
  canvas.width = Math.max(1, Math.round(selectedRect.width * sx));
  canvas.height = Math.max(1, Math.round(selectedRect.height * sy));
  canvas.getContext('2d').drawImage(els.video, selectedRect.x * sx, selectedRect.y * sy, canvas.width, canvas.height, 0, 0, canvas.width, canvas.height);
  const data = canvas.toDataURL('image/png');
  resetScreenCapture();
  setImage(data, 'Screen region captured');
});

els.extract.addEventListener('click', async () => {
  const scenario = currentScenario();
  els.extract.disabled = true;
  els.extractStatus.textContent = 'Reading the captured source…';
  els.extractStatus.className = 'status-line';
  try {
    const response = await fetch('/api/extract', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ scenario_id: scenario?.id, image_data_url: currentImage }),
    });
    if (!response.ok) throw new Error(await readError(response));
    renderExtraction(await response.json());
  } catch (error) {
    els.extractStatus.textContent = error.message;
    els.extractStatus.className = 'status-line error';
  } finally { els.extract.disabled = false; }
});

els.openTicket.addEventListener('click', async () => {
  if (!extraction) return;
  const destination = window.open('about:blank', '_blank');
  els.openTicket.disabled = true;
  els.linkStatus.textContent = 'Preparing the encrypted handoff…';
  els.linkStatus.className = 'link-status';
  try {
    const response = await fetch('/api/link', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ extraction }),
    });
    if (!response.ok) throw new Error(await readError(response));
    const handoff = await response.json();
    if (destination) {
      destination.opener = null;
      destination.location.href = handoff.url;
    } else {
      els.linkStatus.textContent = 'Popup was blocked. Use the ticket link below.';
      const link = el('a', '', 'Open encrypted trade ticket');
      link.href = handoff.url; link.target = '_blank'; link.rel = 'noopener';
      els.linkStatus.append(' ', link);
    }
  } catch (error) {
    destination?.close();
    els.linkStatus.textContent = error.message;
    els.linkStatus.className = 'link-status error';
    els.openTicket.disabled = false;
  }
});

async function initialize() {
  els.extract.disabled = true;
  try {
    const [scenarioResponse, healthResponse] = await Promise.all([fetch('/api/scenarios'), fetch('/api/health')]);
    if (!scenarioResponse.ok) throw new Error('Could not load the fictional scenarios.');
    scenarios = await scenarioResponse.json();
    const health = await healthResponse.json();
    activeProvider = health.provider;
    activeModel = health.model || '';
    els.provider.textContent = providerLabel(activeProvider);
    scenarios.forEach((scenario) => {
      const option = el('option', '', `${scenario.title} — ${scenario.category}`);
      option.value = scenario.id;
      els.scenarioSelect.append(option);
    });
    if (scenarios.length) renderScenario(scenarios[0]);
    els.provider.textContent = providerLabel(activeProvider);
  } catch (error) {
    els.extractStatus.textContent = error.message;
    els.extractStatus.className = 'status-line error';
  }
}
initialize();
