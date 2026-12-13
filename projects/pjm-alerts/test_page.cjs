// Optional DOM integration test. Install jsdom 26 externally.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {JSDOM} = require('jsdom');
const {window} = new JSDOM(fs.readFileSync('index.html','utf8'), {runScripts:'dangerously'});
const doc = window.document;
const output = () => doc.querySelector('output').textContent;
function set(id, value) {
  const input = doc.getElementById(id);
  input.value = value;
  input.dispatchEvent(new window.Event('input'));
}
assert.match(output(), /paced · 7.75/);
const rows = fs.readFileSync('results/costs.csv','utf8').trim().split('\n').slice(1).map(x=>x.split(','));
assert.equal(rows.length,180);
for(let i=0;i<rows.length;i+=3){
  const [b,,,,,,,f,u] = rows[i];
  set('cap',b);
  set('fc',f);
  set('uc',u);
  const group = rows.slice(i,i+3);
  assert.deepEqual([...doc.querySelectorAll('#rows td:last-child')].map(x=>x.textContent),
                   group.map(x=>Number(x[9]).toFixed(2)));
  assert(output().includes(group.filter(x=>x[10]==='True').map(x=>x[1]).join(' + ')));
}
set('uc','-1');
assert.match(output(), /Enter both/);
for (const link of doc.links) if(!link.href.startsWith('https:')) assert(fs.existsSync(link.href),link.href);
console.log('All 60 cost scenarios, invalid input and local links passed.');
