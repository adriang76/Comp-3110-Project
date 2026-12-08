'use strict';

const $ = (id) => document.getElementById(id);
let resultData = null;
let selectedOldLine = 1;
let lastRequest = null;

const statusLabels = {
  same: 'Exact',
  shifted: 'Exact, shifted',
  modified: 'Modified',
  unresolved: 'Unresolved',
  added: 'Unmapped new',
};
const demoLabels = {
  calculator: 'Calculator — moved methods',
  counter: 'Counter — reorder and edit',
  ValidAnagram: 'Valid Anagram',
  mincostclimbingstairs: 'Min Cost Climbing Stairs',
  perfectsquares: 'Perfect Squares',
};
const percent = (value) => value == null ? '—' : `${(100 * value).toFixed(0)}%`;

function element(tag, text = null, className = '') {
  const node = document.createElement(tag);
  if (text !== null) node.textContent = String(text);
  if (className) node.className = className;
  return node;
}

function makeClickable(node, callback) {
  node.tabIndex = 0;
  node.addEventListener('click', callback);
  node.addEventListener('keydown', (event) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      callback();
    }
  });
}

async function runComparison(payload, title) {
  lastRequest = { payload, title };
  $('message').className = '';
  $('message').textContent = 'Running eight Git diff judges…';
  $('compare').disabled = $('demo').disabled = true;
  try {
    const response = await fetch('/api/compare', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ...payload, strategy: $('strategy').value }),
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || 'Comparison failed.');
    resultData = body;
    selectedOldLine = body.mappings.find((mapping) => mapping.status === 'modified')?.old
      || body.mappings.find((mapping) => mapping.status === 'shifted')?.old
      || 1;
    $('result-title').textContent = title;
    $('results').hidden = false;
    $('message').textContent = 'Comparison complete.';
    renderResults();
  } catch (error) {
    $('message').className = 'error';
    $('message').textContent = error.message || 'Comparison failed.';
  } finally {
    $('compare').disabled = $('demo').disabled = false;
  }
}

$('form').addEventListener('submit', (event) => {
  event.preventDefault();
  runComparison({ old_url: $('old').value, new_url: $('new').value }, 'GitHub file comparison');
});

$('demo').addEventListener('click', () => {
  const name = $('sample').value;
  const label = demoLabels[name] || name;
  runComparison({ sample: name }, label);
});

async function loadDemos() {
  try {
    const response = await fetch('/api/datasets');
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || 'Unable to list dataset examples.');
    $('sample').replaceChildren();
    for (const name of body.datasets) {
      const option = element('option', demoLabels[name] || name);
      option.value = name;
      $('sample').append(option);
    }
    $('sample').disabled = body.datasets.length === 0;
    $('demo').disabled = body.datasets.length === 0;
  } catch (error) {
    $('message').className = 'error';
    $('message').textContent = error.message || 'Unable to load offline demonstrations.';
  }
}
loadDemos();

$('strategy').addEventListener('change', () => {
  if (lastRequest) runComparison(lastRequest.payload, lastRequest.title);
});
$('filter').addEventListener('change', renderTable);

function renderResults() {
  const counts = { same: 0, shifted: 0, modified: 0, unresolved: 0 };
  resultData.mappings.forEach((mapping) => { counts[mapping.status] += 1; });
  const stats = [
    ['Old lines', resultData.old_line_count],
    ['Accepted mappings', resultData.old_line_count - resultData.unresolved_count],
    ['Mapping coverage', percent(resultData.mapping_coverage)],
    ['Exact, shifted', counts.shifted],
    ['Unresolved', resultData.unresolved_count],
    ['Engine time', `${resultData.elapsed_ms} ms`],
  ];
  $('stats').replaceChildren();
  for (const [label, value] of stats) {
    const card = element('div', null, 'stat');
    card.append(element('span', label), element('strong', value));
    $('stats').append(card);
  }
  renderCode();
  renderTable();
  renderInspector();
}

function renderCode() {
  const oldContainer = $('old-lines');
  const newContainer = $('new-lines');
  const svg = $('connections');
  oldContainer.replaceChildren();
  newContainer.replaceChildren();
  svg.replaceChildren();

  const reverse = new Map(resultData.mappings
    .filter((mapping) => mapping.new > 0)
    .map((mapping) => [mapping.new, mapping]));
  const rowHeight = 26;
  const height = Math.max(resultData.old.length, resultData.new.length, 1) * rowHeight;
  svg.setAttribute('viewBox', `0 0 94 ${height}`);
  svg.style.height = `${height}px`;

  const makeLine = (text, number, status, oldLine = null) => {
    const row = element('div', null, `code-line ${status}`);
    row.append(element('span', number, 'number'), element('span', text || ' ', 'source'));
    row.title = text;
    if (oldLine !== null) {
      row.dataset.old = oldLine;
      makeClickable(row, () => selectLine(oldLine));
    }
    if (oldLine === selectedOldLine) row.classList.add('selected');
    return row;
  };

  resultData.old.forEach((line, index) => {
    const mapping = resultData.mappings[index];
    oldContainer.append(makeLine(line, index + 1, mapping.status, index + 1));
  });
  resultData.new.forEach((line, index) => {
    const mapping = reverse.get(index + 1);
    newContainer.append(makeLine(line, index + 1, mapping?.status || 'added', mapping?.old ?? null));
  });

  for (const mapping of resultData.mappings) {
    if (mapping.new < 1) continue;
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    const oldY = (mapping.old - 1) * rowHeight + rowHeight / 2;
    const newY = (mapping.new - 1) * rowHeight + rowHeight / 2;
    path.setAttribute('d', `M 0 ${oldY} C 47 ${oldY}, 47 ${newY}, 94 ${newY}`);
    path.setAttribute('class', `edge ${mapping.status}${mapping.old === selectedOldLine ? ' selected' : ''}`);
    path.dataset.old = mapping.old;
    path.addEventListener('click', () => selectLine(mapping.old));
    const title = document.createElementNS('http://www.w3.org/2000/svg', 'title');
    title.textContent = `${mapping.old} → ${mapping.new}`;
    path.append(title);
    svg.append(path);
  }
}

function renderTable() {
  if (!resultData) return;
  const body = $('mapping-body');
  body.replaceChildren();
  for (const mapping of resultData.mappings) {
    if ($('filter').value !== 'all' && $('filter').value !== mapping.status) continue;
    const row = element('tr', null, mapping.old === selectedOldLine ? 'selected' : '');
    row.dataset.old = mapping.old;
    row.append(
      element('td', mapping.old),
      element('td', mapping.new),
      element('td', statusLabels[mapping.status], `status ${mapping.status}`),
      element('td', percent(mapping.share)),
    );
    makeClickable(row, () => selectLine(mapping.old));
    body.append(row);
  }
}

function selectLine(oldLine) {
  selectedOldLine = oldLine;
  document.querySelectorAll('[data-old]').forEach((node) => {
    node.classList.toggle('selected', Number(node.dataset.old) === oldLine);
  });
  renderTable();
  renderInspector();
}

function csvField(value) {
  const text = value == null ? '' : String(value);
  return `"${text.replaceAll('"', '""')}"`;
}

$('csv').addEventListener('click', () => {
  if (!resultData) return;
  const rows = [['old_line', 'new_line', 'status', 'vote_share']];
  for (const mapping of resultData.mappings) {
    rows.push([mapping.old, mapping.new, mapping.status, mapping.share ?? '']);
  }
  const csv = rows.map((row) => row.map(csvField).join(',')).join('\r\n');
  const downloadUrl = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
  const link = element('a');
  link.href = downloadUrl;
  link.download = 'line-mappings.csv';
  link.click();
  setTimeout(() => URL.revokeObjectURL(downloadUrl), 1_000);
});

function renderInspector() {
  const root = $('inspector');
  root.replaceChildren();
  if (!resultData || resultData.mappings.length === 0) {
    $('selected-label').textContent = 'No lines';
    root.append(element('p', 'No old lines to inspect.'));
    return;
  }
  const mapping = resultData.mappings[selectedOldLine - 1];
  if (!mapping) return;
  $('selected-label').textContent = `OLD LINE ${mapping.old}`;

  const summary = element('div', null, 'line-summary');
  summary.append(
    element('span', `${mapping.old} → ${mapping.new}`),
    element('div', statusLabels[mapping.status]),
  );
  root.append(summary, element('div', resultData.old[mapping.old - 1], 'snippet'));
  if (mapping.new > 0) root.append(element('div', resultData.new[mapping.new - 1], 'snippet'));

  root.append(element('div', 'Candidate evidence', 'small'));
  for (const candidate of mapping.candidates) {
    root.append(element(
      'span',
      `New line ${candidate.line}: ${percent(candidate.share)} share · weight ${Number(candidate.weight).toFixed(3)}`,
      'candidate',
    ));
  }

  const heading = element('div', null, 'judge judge-head');
  heading.append(element('span', 'Judge'), element('span', 'Prediction'), element('span', 'Reliability / weight'));
  root.append(heading);
  for (const vote of mapping.votes) {
    const row = element('div', null, 'judge');
    row.append(
      element('span', vote.judge),
      element('span', vote.line ?? 'Abstain', vote.line === mapping.new ? 'winner' : ''),
    );
    const scores = element('div', `${percent(vote.reliability)} / ${percent(vote.weight)}`);
    const bar = element('div', null, 'bar');
    const fill = element('i');
    fill.style.width = `${Math.max(0, Math.min(1, vote.weight || 0)) * 100}%`;
    bar.append(fill);
    scores.append(bar);
    row.append(scores);
    root.append(row);
  }
  root.append(element(
    'p',
    `${resultData.strategy} strategy. Reliability values estimate judge-candidate correctness; normalized weight is not a calibrated mapping probability.`,
    'small',
  ));
}
