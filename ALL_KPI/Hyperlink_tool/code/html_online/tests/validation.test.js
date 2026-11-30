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
