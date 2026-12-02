const byId = id => document.getElementById(id);
const question = byId('question');
const topK = byId('top-k');
const router = byId('router');
const stateNames = { answer: '已引用条款', review: '建议人工复核', clarify: '需要补充产品' };
const pageIds = ['lab', 'evidence', 'eval', 'design'];
const pageSize = 5;
const compactLab = matchMedia('(max-width: 42rem)');
const scenarioNotes = {
  '直接查询': '比例与限制',
  '同义改写': '同义问题召回',
  '多条件': '验证 Top-K',
  '免责边界': '核对除外责任',
  '信息不足': '复核触发',
};
let worker;
let sequence = 0;
let metadata;
let lastRequest;
let lastResult;
let currentPage = 'lab';
let reports;
let evaluatedRoute;
let rowPage = 0;
let runningQuery = false;
let runningEval = false;
const waiting = new Map();

function node(tag, text = '', className = '') {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function selectTabs(list, onSelect) {
  const buttons = Array.from(list.querySelectorAll('[role=tab]'));
  for (const tab of buttons) {
    tab.addEventListener('click', () => onSelect(tab.getAttribute('aria-controls')));
  }
  list.addEventListener('keydown', event => {
    const index = buttons.indexOf(event.target);
    if (index === -1) return;
    const positions = {
      ArrowLeft: (index + buttons.length - 1) % buttons.length,
      ArrowRight: (index + 1) % buttons.length,
      Home: 0,
      End: buttons.length - 1,
    };
    if (!(event.key in positions)) return;
    event.preventDefault();
    const tab = buttons[positions[event.key]];
    onSelect(tab.getAttribute('aria-controls'));
    tab.focus();
  });
  return selected => {
    for (const tab of buttons) {
      const id = tab.getAttribute('aria-controls');
      const active = id === selected;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      byId(id).hidden = !active;
    }
  };
}

const markPage = selectTabs(document.querySelector('.tab-bar'), id => showPage(id, true));
const markEvidence = selectTabs(document.querySelector('.sub-tabs'), id => markEvidence(id));

function showPage(id, navigate = false) {
  if (!pageIds.includes(id)) return;
  const changed = id !== currentPage;
  currentPage = id;
  markPage(id);
  if (navigate && location.hash !== '#' + id) history.pushState(null, '', '#' + id);
  if (changed) window.scrollTo({ top: 0 });
  if (id === 'eval' && metadata && !reports && !runningEval) {
    byId('eval-router').checked = router.checked;
    void runEvaluation();
  }
}

const syncHash = () => showPage(location.hash.slice(1) || 'lab');
window.addEventListener('popstate', syncHash);
window.addEventListener('hashchange', syncHash);
for (const button of document.querySelectorAll('[data-page]')) {
  button.addEventListener('click', () => {
    showPage(button.dataset.page, true);
    if (button.dataset.page === 'evidence') markEvidence('trace');
    byId('tab-' + button.dataset.page).focus();
  });
}
syncHash();

function setLabPane(pane) {
  byId('lab').dataset.pane = pane;
  byId('lab-question').setAttribute('aria-pressed', String(pane === 'question'));
  byId('lab-result').setAttribute('aria-pressed', String(pane === 'result'));
}

byId('lab-question').addEventListener('click', () => setLabPane('question'));
byId('lab-result').addEventListener('click', () => setLabPane('result'));

function connectWorker() {
  worker = new Worker(new URL('./python-worker.js?v=5', import.meta.url), { type: 'module' });
  worker.addEventListener('message', ({ data: { id, result, error } }) => {
    const job = waiting.get(id);
    if (!job) return;
    clearTimeout(job.timeout);
    waiting.delete(id);
    if (error) job.reject(new Error(error));
    else job.resolve(result);
  });
  worker.addEventListener('error', () => {
    for (const job of waiting.values()) {
      clearTimeout(job.timeout);
      job.reject(new Error('The Python worker failed.'));
    }
    waiting.clear();
  });
}

function request(payload) {
  return new Promise((resolve, reject) => {
    const id = ++sequence;
    const timeout = setTimeout(() => {
      waiting.delete(id);
      reject(new Error('The Python worker timed out.'));
    }, 50000);
    waiting.set(id, { resolve, reject, timeout });
    worker.postMessage({ id, payload });
  });
}

function runtimeState(state, label) {
  byId('runtime').dataset.state = state;
  byId('runtime').textContent = label;
}

function fact(label, value) {
  const item = node('div');
  item.append(node('dt', label), node('dd', value));
  return item;
}

function clauseCard(clause, { scored = false, sourceLink = true } = {}) {
  const card = node('article', '', 'clause');
  const heading = node('div', '', 'clause-head');
  const code = node(sourceLink ? 'button' : 'span', clause.id, sourceLink ? 'code-label ref-link' : 'code-label');
  if (sourceLink) {
    code.type = 'button';
    code.setAttribute('aria-label', '查看 ' + clause.id + ' 原文');
    code.addEventListener('click', () => {
      showPage('evidence', true);
      markEvidence('policy');
      byId('source-select').value = clause.product;
      showPolicy(clause.id);
      byId('policy-record').focus({ preventScroll: true });
    });
  }
  heading.append(code, node('h3', clause.title));
  const terms = [clause.source, metadata.scenes[clause.scene], clause.attribute];
  if (scored) {
    terms.push('排序分 ' + clause.score.toFixed(3));
    if (clause.matched.length) terms.push('命中 ' + clause.matched.join('、'));
  }
  card.append(heading);
  if (scored) {
    const similarity = node('div', '', 'similarity');
    const meter = node('meter', '', 'metric-meter');
    meter.min = 0;
    meter.max = 1;
    meter.value = clause.similarity;
    meter.setAttribute('aria-label', '余弦相似度');
    similarity.append(node('span', '余弦相似度', 'minor'), meter, node('strong', clause.similarity.toFixed(3)));
    card.append(similarity);
  }
  const body = node('div', '', 'clause-body');
  const lines = clause.body.split('\n');
  for (const line of lines) {
    const paragraph = node('p');
    const parts = line.match(/^(保障责任|适用限制|免责条件)：(.*)$/);
    if (parts) {
      paragraph.append(node('strong', parts[1], 'clause-label'), node('span', parts[2]));
      paragraph.classList.add('condition');
    } else {
      paragraph.textContent = line;
    }
    body.append(paragraph);
  }
  card.append(body, node('p', terms.join(' · '), 'minor'));
  return card;
}

function showPolicy(preferredId) {
  const dossier = metadata.documents.find(item => item.product === byId('source-select').value);
  if (!dossier) return;
  const clauses = metadata.clauses.filter(item => item.product === dossier.product);
  const select = byId('clause-select');
  select.replaceChildren(...clauses.map(item => {
    const option = node('option', item.id + ' · ' + item.title);
    option.value = item.id;
    return option;
  }));
  const clause = clauses.find(item => item.id === preferredId) || clauses[0];
  select.value = clause.id;
  byId('policy-record').replaceChildren(clauseCard(clause, { sourceLink: false }));
  byId('source-raw').textContent = dossier.raw;
}

function selectClauses(picker, display, clauses, scored = false) {
  const buttons = clauses.map((clause, index) => {
    const button = node('button', clause.id, 'clause-option');
    button.type = 'button';
    if (scored) {
      button.append(node('span', clause.title, 'candidate-title'),
        node('span', (index + 1) + ' / ' + clauses.length, 'candidate-rank'));
    }
    button.addEventListener('click', () => select(index));
    return button;
  });
  function select(active) {
    for (const [index, button] of buttons.entries()) button.setAttribute('aria-pressed', String(index === active));
    display.replaceChildren(clauseCard(clauses[active], { scored }));
  }
  picker.replaceChildren(...buttons);
  display.replaceChildren();
  if (clauses.length) select(0);
}

function nextTopK() {
  return lastResult?.failureKind === '召回截断' && [5, 8].find(limit => limit > lastResult.topK);
}

function syncDraft() {
  if (!metadata) return;
  const input = question.value.trim();
  const stale = Boolean(lastRequest && (input !== lastRequest.question ||
    Number(topK.value) !== lastRequest.topK || router.checked !== lastRequest.route));
  for (const [index, button] of Array.from(byId('examples').children).entries()) {
    button.setAttribute('aria-pressed', String(input === metadata.examples[index].question));
  }
  byId('draft-status').textContent = stale ? '有待运行的改动' : '';
  byId('answer-outdated').hidden = !stale;
  const limit = nextTopK();
  byId('retry-top').hidden = !limit || stale;
  byId('retry-top').textContent = limit ? '改用 Top ' + limit + ' 并运行' : '';
}

function renderResult(result, input) {
  const label = result.product ? metadata.products[result.product] : '待确认';
  byId('status').textContent = stateNames[result.state];
  byId('status').dataset.state = result.state;
  byId('reason').textContent = result.reason;
  const citations = byId('citation-picker');
  selectClauses(citations, byId('references'), result.citations);
  citations.hidden = result.citations.length < 2;
  byId('handoff').hidden = result.state !== 'review';
  byId('handoff').open = false;
  byId('review-packet').textContent = [
    '问题：' + input, '归因：' + (result.failureKind || '无'), '产品：' + label,
    '候选：' + (result.candidates.map(item => item.id).join('、') || '无'), '原因：' + result.reason,
  ].join('\n');
  byId('answer-actions').hidden = false;
  const summary = byId('run-summary');
  summary.replaceChildren(fact('识别产品', label),
    fact('候选召回', result.candidates.length + ' 条 · Top ' + result.topK),
    fact('出处校验', result.citations.length ? result.citations.length + ' 条已核验' : stateNames[result.state]));

  byId('previous-question').textContent = input;
  byId('retrieval-size').textContent = result.candidates.length + ' 条候选';
  byId('route-trace').replaceChildren(
    fact('识别产品', label),
    fact('识别场景', result.requested.map(scene => metadata.scenes[scene]).join('、') || '未识别'),
    fact('候选范围', (result.route ? '路由后 ' : '全库 ') + result.poolSize + ' 条'),
    fact('证据状态', result.diagnosis),
  );
  selectClauses(byId('candidate-picker'), byId('retrieved'), result.candidates, true);
  byId('evidence-grid').hidden = !result.candidates.length;
  byId('retrieved-empty').hidden = Boolean(result.candidates.length);
  byId('retrieved-empty').textContent = '本次没有可展示的召回片段。';
  if (result.product) {
    byId('source-select').value = result.product;
    showPolicy();
  }
  const checks = result.checks;
  byId('guard-trace').replaceChildren(
    fact('路由判断', checks.routing), fact('召回相似度', checks.retrieval),
    fact('证据完整性', checks.evidence), fact('出处校验', checks.grounding),
  );
  byId('simulate-draft').disabled = Boolean(result.failureKind && !result.draft);
  byId('grounding-note').textContent = result.failureKind
    ? '本次归因：' + result.failureKind + '。' + result.reason
    : '可以模拟一条证据中不存在的草稿结论，查看校验如何拦截。';
  const fault = byId('fault-example');
  const rejected = result.draft?.find(quote =>
    result.context.passages.some(passage => passage.id === quote.id && passage.body !== quote.text)
  );
  fault.hidden = !rejected;
  fault.textContent = rejected ? '拦截的草稿句子：' + rejected.text.split('\n').at(-1) : '';
  byId('context-json').textContent = result.context
    ? JSON.stringify({ context: result.context, draft: result.draft || [], checks }, null, 2)
    : '确认产品后才会组装上下文。';
}

async function runQuestion(input = question.value, { simulated = false, compareFrom, showAnswer = false } = {}) {
  if (!metadata || runningQuery) return;
  const text = input.trim();
  if (!text) {
    question.setCustomValidity('请输入问题。');
    question.reportValidity();
    return;
  }
  const parameters = simulated
    ? { ...lastRequest, simulate: true }
    : { operation: 'ask', question: text, topK: Number(topK.value), route: router.checked };
  runningQuery = true;
  let failed = false;
  byId('run-query').disabled = true;
  byId('retry-top').disabled = true;
  const examples = Array.from(byId('examples').children);
  for (const button of examples) button.disabled = true;
  try {
    const result = await request(parameters);
    lastRequest = parameters;
    lastResult = result;
    renderResult(result, parameters.question);
    byId('context-panel').open = false;
    const comparison = byId('compare-result');
    comparison.hidden = !compareFrom;
    comparison.textContent = compareFrom ? 'Top ' + compareFrom.topK + ' → Top ' + result.topK +
      '，候选 ' + compareFrom.candidates.length + ' → ' + result.candidates.length +
      '，核验引用 ' + compareFrom.citations.length + ' → ' + result.citations.length + '。' : '';
    if (showAnswer && compactLab.matches && currentPage === 'lab') {
      const wasQuestion = byId('lab').dataset.pane === 'question';
      setLabPane('result');
      if (wasQuestion) {
        window.scrollTo({ top: 0 });
        byId('lab-result').focus({ preventScroll: true });
      }
    }
  } catch (error) {
    failed = true;
    console.error(error);
  } finally {
    byId('run-query').disabled = false;
    byId('retry-top').disabled = false;
    for (const button of examples) button.disabled = false;
    runningQuery = false;
    syncDraft();
    if (failed) byId('draft-status').textContent = '本次运行失败，请重试。';
  }
}

function runExample(text) {
  question.value = text;
  question.setCustomValidity('');
  syncDraft();
  void runQuestion(text, { showAnswer: true });
}

byId('query-form').addEventListener('submit', event => {
  event.preventDefault();
  void runQuestion(question.value, { showAnswer: true });
});
question.addEventListener('input', () => {
  question.setCustomValidity('');
  syncDraft();
});
topK.addEventListener('change', syncDraft);
router.addEventListener('change', syncDraft);
byId('source-select').addEventListener('change', () => showPolicy());
byId('clause-select').addEventListener('change', event => showPolicy(event.target.value));
byId('simulate-draft').addEventListener('click', () => void runQuestion(lastRequest.question, { simulated: true }));
byId('retry-top').addEventListener('click', () => {
  const limit = nextTopK();
  if (!limit) return;
  topK.value = String(limit);
  void runQuestion(question.value, { compareFrom: lastResult });
});

function metricCard(k, report) {
  const card = node('article', '', 'card');
  const counts = node('dl', '', 'metric-pair');
  counts.append(fact('必要证据命中', report.hits + ' / ' + report.retrievable), fact('额外片段', report.extra));
  const meter = node('meter', '', 'metric-meter');
  meter.min = 0;
  meter.max = report.total;
  meter.value = report.passes;
  meter.setAttribute('aria-label', 'Top ' + k + ' 答案判定通过');
  card.append(node('h2', 'Top ' + k), node('p', report.passes + ' / ' + report.total, 'metric-value'),
    node('p', '答案判定通过', 'minor'), meter, counts);
  return card;
}

function showRows() {
  const k = byId('eval-k').value;
  const rows = reports[k].rows;
  const start = rowPage * pageSize;
  const selected = rows.slice(start, start + pageSize);
  byId('eval-rows').replaceChildren(...selected.map(row => {
    const card = node('article', '', 'eval-row');
    const prompt = node('div');
    prompt.append(node('strong', row.input), node('span', row.group, 'minor'));
    const verdict = node('strong', row.passed ? '通过' : '未通过', row.passed ? 'pass' : 'miss');
    if (row.result.failureKind) verdict.append(node('span', row.result.failureKind, 'minor'));
    const replay = node('button', '复跑', 'button secondary');
    replay.type = 'button';
    replay.addEventListener('click', () => {
      showPage('lab', true);
      topK.value = k;
      router.checked = evaluatedRoute;
      runExample(row.input);
      question.focus({ preventScroll: true });
    });
    card.append(prompt, node('span', row.expected.join('、') || stateNames[row.state], 'minor'), verdict, replay);
    return card;
  }));
  byId('page-count').textContent = '第 ' + (rowPage + 1) + ' / ' + Math.ceil(rows.length / pageSize) + ' 页';
  byId('prev').disabled = rowPage === 0;
  byId('next').disabled = start + pageSize >= rows.length;
}

async function runEvaluation() {
  if (!metadata || runningEval) return;
  runningEval = true;
  byId('run-eval').disabled = true;
  const evalRouter = byId('eval-router');
  evalRouter.disabled = true;
  const route = evalRouter.checked;
  byId('eval-config').textContent = '正在运行 Python 评测';
  try {
    reports = await request({ operation: 'evaluate', route });
    evaluatedRoute = route;
    byId('metrics').replaceChildren(...Object.entries(reports).map(([k, result]) => metricCard(k, result)));
    byId('eval-config').textContent = route ? '测试设置 · 限定产品和场景' : '测试设置 · 全库检索';
    rowPage = 0;
    showRows();
    byId('eval-details').hidden = false;
  } catch (error) {
    byId('eval-config').textContent = '评测未完成，请重试。';
    console.error(error);
  } finally {
    runningEval = false;
    byId('run-eval').disabled = false;
    evalRouter.disabled = false;
  }
}

byId('run-eval').addEventListener('click', () => void runEvaluation());
byId('eval-router').addEventListener('change', () => void runEvaluation());
byId('eval-k').addEventListener('change', () => { rowPage = 0; showRows(); });
byId('prev').addEventListener('click', () => { rowPage -= 1; showRows(); });
byId('next').addEventListener('click', () => { rowPage += 1; showRows(); });

async function start() {
  byId('runtime-error').hidden = true;
  runtimeState('loading', '正在启动 Python');
  worker?.terminate();
  try {
    connectWorker();
    metadata = await request({ operation: 'metadata' });
    const options = metadata.documents.map(item => {
      const option = node('option', item.title);
      option.value = item.product;
      return option;
    });
    byId('source-select').replaceChildren(...options);
    showPolicy();
    byId('examples').replaceChildren(...metadata.examples.map(item => {
      const button = node('button');
      button.type = 'button';
      button.setAttribute('aria-label', item.label);
      button.append(node('strong', item.label), node('span', scenarioNotes[item.label]));
      button.addEventListener('click', () => runExample(item.question));
      return button;
    }));
    runtimeState('ready', 'Python 已就绪');
    byId('run-query').disabled = false;
    byId('run-eval').disabled = false;
    byId('eval-router').disabled = false;
    if (!question.value.trim()) question.value = metadata.examples[0].question;
    void runQuestion();
    syncDraft();
    if (currentPage === 'eval') {
      byId('eval-router').checked = router.checked;
      void runEvaluation();
    }
  } catch (error) {
    byId('runtime-error').hidden = false;
    runtimeState('error', 'Python 加载失败');
    console.error(error);
  }
}

byId('retry').addEventListener('click', () => void start());
void start();

