const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

test('validation is hidden by default and requires the query and server switch', async () => {
  const html = fs.readFileSync(path.join(__dirname, '../static/viewer.html'), 'utf8');
  const js = fs.readFileSync(path.join(__dirname, '../static/js/viewer.js'), 'utf8');
  assert.match(html, /id='validateBtn'[^>]*hidden/);
  let requests = 0;
  const button = {hidden: true, disabled: true};
  const context = {document: {addEventListener() {}, getElementById() { return button; }},
    window: {location: {pathname: '/hyperlink/', search: ''}}, URLSearchParams,
    fetch: async () => { requests++; return {ok: true, json: async () => ({enabled: true})}; }};
  vm.createContext(context);
  vm.runInContext(js, context);
  await context.initializeValidation();
  assert.equal(requests, 0);
  context.window.location.search = '?dev_validate=1';
  await context.initializeValidation();
  assert.equal(requests, 1);
  assert.equal(button.hidden, false);
  assert.equal(button.disabled, true);
});

test('verified sorting keeps unknown logs last and preserves default recent order', () => {
  const js = fs.readFileSync(path.join(__dirname, '../static/js/viewer.js'), 'utf8');
  const sort = {value: 'score'};
  const context = {document: {addEventListener() {}, getElementById() { return sort; }}};
  vm.createContext(context);
  vm.runInContext(js, context);
  const order = vm.runInContext(`
    mappings = {unknown:{saved_id:1,last_used_at:'2026-03-01'},
      weak:{saved_id:2,last_used_at:'2026-02-01'}, best:{saved_id:3,last_used_at:'2026-01-01'}};
    verifiedValidation = {2:{score:0}, 3:{score:90}};
    const regular = getMappingEntries().map(([key]) => key).join(',');
    validateEnabled = true;
    [regular, getMappingEntries().map(([key]) => key).join(',')].join('|');`, context);
  assert.equal(order, 'unknown,weak,best|best,weak,unknown');
});
