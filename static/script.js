const queryInput = document.getElementById('query');
const topKGroup = document.getElementById('topKGroup');
const answerEl = document.getElementById('answer');
const resultsEl = document.getElementById('results');
const btnSearch = document.getElementById('btnSearch');
const btnAsk = document.getElementById('btnAsk');

let topK = 10;

topKGroup.addEventListener('click', (e) => {
  const btn = e.target.closest('.seg-option');
  if (!btn) return;
  topKGroup.querySelectorAll('.seg-option').forEach(b => b.classList.remove('seg-active'));
  btn.classList.add('seg-active');
  topK = Number(btn.dataset.value);
});

async function parseJsonSafe(res) {
  const text = await res.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

function setLoading(loading) {
  btnSearch.disabled = loading;
  btnAsk.disabled = loading;
}

function renderHits(hits) {
  resultsEl.innerHTML = hits.map(h => `
    <div class="hit">
      <div class="meta">
        <span>score: ${h.score.toFixed(3)}</span>
        <a href="${h.url}" target="_blank">${h.url}</a>
      </div>
      <div class="text">${h.text}</div>
    </div>
  `).join('');
}

async function doSearch() {
  const query = queryInput.value.trim();
  if (!query) return;

  setLoading(true);
  answerEl.innerHTML = '';
  answerEl.style.display = 'none';
  resultsEl.innerHTML = '';

  try {
    const res = await fetch('/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, top_k: topK }),
    });
    if (!res.ok) {
      const err = await parseJsonSafe(res);
      throw new Error(err?.detail || `HTTP ${res.status} ${res.statusText}`);
    }
    const data = await res.json();
    renderHits(data.results);
  } catch (e) {
    resultsEl.innerHTML = `<div class="error">Ошибка: ${e.message}</div>`;
  } finally {
    setLoading(false);
  }
}

async function doAsk() {
  const query = queryInput.value.trim();
  if (!query) return;

  setLoading(true);
  answerEl.innerHTML = '';
  answerEl.style.display = 'none';
  resultsEl.innerHTML = '';

  try {
    const res = await fetch('/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query, top_k: topK }),
    });
    if (!res.ok) {
      const err = await parseJsonSafe(res);
      throw new Error(err?.detail || `HTTP ${res.status} ${res.statusText}`);
    }
    const data = await res.json();
    answerEl.innerHTML = `<div class="answer">${marked.parse(data.answer)}</div>`;
    answerEl.style.display = 'block';
  } catch (e) {
    resultsEl.innerHTML = `<div class="error">Ошибка: ${e.message}</div>`;
  } finally {
    setLoading(false);
  }
}

btnSearch.addEventListener('click', doSearch);
btnAsk.addEventListener('click', doAsk);
queryInput.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    doSearch();
  }
});
