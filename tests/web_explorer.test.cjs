const assert = require('node:assert/strict');
const vm = require('node:vm');
const script = require('node:fs').readFileSync(0, 'utf8');
const elements = {
  q: { value: '', addEventListener() {} },
  mode: { value: 'search' },
  type: { value: 'skill' },
  meta: { textContent: '' },
  results: {
    cards: [],
    set innerHTML(_) { this.cards = []; },
    appendChild(card) { this.cards.push(card); },
  },
};

const requests = new Map();
const ctx = vm.createContext({
  document: {
    getElementById: (id) => elements[id],
    createElement: () => ({
      querySelectorAll: () => [{ addEventListener() {} }, { addEventListener() {} }],
    }),
  },
  fetch: (url) => new Promise((resolve) => {
    requests.set(new URL(url, 'http://localhost').searchParams.get('q'), resolve);
  }),
});

(async () => {
  vm.runInContext(script.replace(/^init\(\);$/m, ''), ctx);
  elements.q.value = 'earlier';
  const earlier = vm.runInContext('runQuery()', ctx);
  elements.q.value = 'latest';
  const latest = vm.runInContext('runQuery()', ctx);

  const result = (id) => ({ ok: true, json: async () => ({ results: [{ id, path: id }] }) });
  requests.get('latest')(result('latest'));
  await latest;
  requests.get('earlier')(result('earlier'));
  await earlier;

  assert.equal(elements.results.cards.length, 1);
  assert.match(elements.results.cards[0].innerHTML, /latest/);
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
