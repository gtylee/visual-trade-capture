// The ticket HTML captures and removes the fragment in its head before loading
// page assets. Only the ciphertext is retained here and POSTed to the backend.
const cipherText = window.__VTC_PENDING_CIPHER || '';

const $ = (id) => document.getElementById(id);
const loading = $('ticketLoading');
const errorBox = $('ticketError');
const content = $('ticketContent');
const tradesHost = $('ticketTrades');
function node(tag, cls, text) {
  const result = document.createElement(tag);
  if (cls) result.className = cls;
  if (text !== undefined && text !== null) result.textContent = String(text);
  return result;
}
function display(value) { return value === null || value === undefined || value === '' ? '' : String(value); }

function renderTrade(trade, index, issues) {
  const card = node('article', 'panel ticket-trade');
  const heading = node('header', 'ticket-trade-title');
  const titleBlock = node('div');
  const productName = trade.product_type.replaceAll('_', ' ').toUpperCase();
  titleBlock.append(node('h2', '', `${productName} · ${trade.currency_pair || trade.instrument || `Trade ${index + 1}`}`));
  titleBlock.append(node('p', '', `Trade ID ${trade.trade_id} · ${trade.agreement_status.toUpperCase()}`));
  heading.append(titleBlock, node('span', 'badge good', 'Agreed · review required'));
  card.append(heading);

  const fieldGrid = node('div', 'ticket-fields');
  const ticketFields = [
    ...(trade.product_type === 'interest_rate_swap'
      ? [['instrument', 'Instrument']]
      : [['currency_pair', 'Currency pair']]),
    ['direction', trade.product_type === 'interest_rate_swap' ? 'Pay / receive fixed' : 'Buy / sell'],
    ['perspective', 'Perspective'], ['notional', 'Notional'], ['notional_currency', 'Notional currency'],
    ...(trade.product_type === 'fx_swap' ? [] : [[
      'price_rate_spread', trade.product_type === 'interest_rate_swap' ? 'Fixed rate (%)' : 'Price / rate',
    ]]),
    ['trade_date', 'Trade date'],
    ...(trade.product_type === 'fx_spot' ? [['settlement_date', 'Settlement date']] : []),
    ...(trade.product_type === 'fx_forward' ? [['tenor', 'Tenor'], ['maturity_date', 'Maturity date'], ['settlement_date', 'Settlement date']] : []),
    ...(trade.product_type === 'interest_rate_swap' ? [['tenor', 'Tenor'], ['effective_date', 'Effective date'], ['maturity_date', 'Maturity date']] : []),
    ['counterparty', 'Counterparty'],
  ];
  for (const [fieldName, standardLabel] of ticketFields) {
    const label = fieldName === 'price_rate_spread' && trade.product_type === 'interest_rate_swap'
      ? 'Fixed rate (%)' : standardLabel;
    const item = node('div', 'ticket-field');
    const fieldLabel = node('label', '', label);
    fieldLabel.htmlFor = `${trade.trade_id}-${fieldName}`;
    const input = node('input');
    input.id = fieldLabel.htmlFor;
    input.name = fieldName;
    input.value = display(trade[fieldName]);
    input.setAttribute('aria-label', `${label} for ${trade.trade_id}`);
    if (['trade_date', 'effective_date', 'maturity_date', 'settlement_date'].includes(fieldName)) input.placeholder = 'Not provided';
    if (fieldName === 'notional' || fieldName === 'price_rate_spread') input.inputMode = 'decimal';
    item.append(fieldLabel, input);
    if (trade.unresolved_fields?.includes(fieldName) || trade[fieldName] === null) {
      item.append(node('span', 'missing-tag', 'REVIEW'));
    }
    fieldGrid.append(item);
  }
  for (const [group, values] of Object.entries(trade.extensions || {})) {
    if (!values || typeof values !== 'object' || Array.isArray(values)) continue;
    for (const [field, value] of Object.entries(values)) {
      const item = node('div', 'ticket-field');
      const fieldLabel = node('label', '', `${group.replaceAll('_', ' ')} · ${field.replaceAll('_', ' ')}`);
      const input = node('input');
      input.id = `${trade.trade_id}-extension-${group}-${field}`;
      input.name = `extensions.${group}.${field}`;
      input.value = display(value);
      input.setAttribute('aria-label', `${group} ${field} for ${trade.trade_id}`);
      item.append(fieldLabel, input);
      fieldGrid.append(item);
    }
  }
  card.append(fieldGrid);

  const evidencePanel = node('section', 'ticket-evidence');
  evidencePanel.append(node('h3', '', 'Supporting source evidence'));
  const evidence = Object.entries(trade.field_evidence || {});
  if (evidence.length) {
    for (const [field, item] of evidence) {
      const row = node('div', 'evidence-row');
      row.append(node('b', '', field.toUpperCase()), document.createTextNode(` · “${item.quote || 'No quote supplied'}”`));
      if (item.source) row.append(document.createTextNode(` (${item.source})`));
      evidencePanel.append(row);
    }
  } else evidencePanel.append(node('div', 'evidence-row', 'No field evidence was supplied. Check the original source image.'));
  card.append(evidencePanel);

  const warningMessages = [...new Set([
    ...(trade.validation_warnings || []),
    ...(trade.unresolved_fields || []).map((field) => `Unresolved field: ${field}.`),
    ...issues.filter((issue) => issue.field && issue.message && (!issue.trade_id || issue.trade_id === trade.trade_id))
      .map((issue) => `${issue.severity.toUpperCase()}: ${issue.message}`),
  ])];
  if (warningMessages.length) {
    const warning = node('div', 'ticket-warning');
    warning.textContent = [...new Set(warningMessages)].join(' ');
    card.append(warning);
  }
  return card;
}

function render(payload) {
  loading.hidden = true;
  errorBox.hidden = true;
  content.hidden = false;
  tradesHost.replaceChildren();
  const result = payload.extraction;
  for (const [index, trade] of result.trades.entries()) {
    tradesHost.append(renderTrade(trade, index, payload.issues || []));
  }
  $('confirmTicket').addEventListener('click', () => {
    $('confirmMessage').hidden = false;
    $('confirmMessage').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    $('confirmTicket').textContent = 'Demo ticket accepted';
    $('confirmTicket').disabled = true;
  }, { once: true });
}

async function consume() {
  if (!cipherText) {
    loading.hidden = true;
    errorBox.hidden = false;
    errorBox.textContent = 'No encrypted trade payload was found in this link. Return to capture and create a new handoff.';
    return;
  }
  try {
    const response = await fetch('/api/consume', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: cipherText }),
    });
    const result = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'The encrypted payload was rejected. Create a new handoff.');
    render(result);
  } catch (error) {
    loading.hidden = true;
    errorBox.hidden = false;
    errorBox.textContent = error.message;
  }
}
consume();
