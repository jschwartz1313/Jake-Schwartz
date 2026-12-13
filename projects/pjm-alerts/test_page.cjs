// Offline integration tests against the generated page and published CSVs.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const {JSDOM} = require('jsdom');
const userEvent = require('@testing-library/user-event').default;
const axe = require('axe-core');
const base = 'https://jschwartz1313.github.io/Jake-Schwartz/projects/pjm-alerts/';
const html = fs.readFileSync('index.html','utf8');
const {window} = new JSDOM(html, {url:base, runScripts:'dangerously'});
const doc = window.document;
const byId = id => doc.getElementById(id);
const output = () => byId('winner').textContent;
function set(id,value) {
  byId(id).value = value;
  byId(id).dispatchEvent(new window.Event('input'));
}
// These two generated CSVs contain only unquoted identifiers and numeric fields.
function csv(file) {
  const [header,...rows]=fs.readFileSync(file,'utf8').trim().split(/\r?\n/);
  const keys=header.split(',');
  return rows.map(line=>{
    const fields=line.split(',');
    assert.equal(fields.length,keys.length);
    return Object.fromEntries(keys.map((key,i)=>[key,fields[i]]));
  });
}

async function run() {
  const user=userEvent.setup({document:doc,delay:null});
  const weekday=csv('results/costs.csv'), calendar=csv('results/calendar.csv');
  assert.equal(weekday.length,180);
  assert.equal(calendar.length,81);
  assert.match(output(),/All weekdays .*paced · 7.75/);
  let comparisons=0;
  for(const screen of ['weekday','actual','observed']){
    set('screen',screen);
    for(let i=0;i<weekday.length;i+=3) {
      const group=weekday.slice(i,i+3);
      const {budget,false_cost,unused_cost}=group[0];
      set('cap',budget);
      set('fc',false_cost);
      set('uc',unused_cost);
      const expected=group.map(x=>{
        const years=calendar.filter(t=>t.screen===screen && t.budget===budget && t.rule===x.rule);
        assert.deepEqual(years.map(t=>t.year),['2024','2025','2026']);
        const [hits,wrong,idle]=['hits','false_calls','unused'].map(k=>years.reduce((total,t)=>total+Number(t[k]),0));
        assert.equal(hits+wrong+idle,3*budget);
        const net=hits-wrong*false_cost-idle*unused_cost;
        if(screen==='weekday') assert.equal(net,Number(x.net));
        return [hits,wrong,idle,net];
      });
      const best=Math.max(...expected.map(x=>x[3]));
      const names=group.filter((_,k)=>expected[k][3]===best).map(x=>x.rule);
      if(screen==='weekday') assert.deepEqual(names,group.filter(x=>x.best_at_budget==='True').map(x=>x.rule));
      assert(output().includes(' · '+names.join(' + ')+' · '+best.toFixed(2)),output());
      const actual=[...doc.querySelectorAll('#rows tr')].map(tr=>[...tr.querySelectorAll('td')].map(td=>Number(td.textContent)));
      assert.deepEqual(actual,expected);
      assert.equal(output().includes('opting out'),best<=0);
      comparisons++;
    }
  }
  for(const [key,value] of [['uc','-1'],['fc',''],['fc','1000001']]) {
    byId('reset').click();
    set(key,value);
    assert.match(output(),/Enter both/);
    assert(byId('results').hidden && !byId('rows').children.length);
    assert.equal(byId(key).getAttribute('aria-invalid'),'true');
  }
  byId('reset').click();
  assert(!byId('results').hidden);
  assert.equal(byId('screen').value,'weekday');

  // Check the skip link and simulate the browser's transfer of focus to its fragment.
  await user.tab();
  assert.equal(doc.activeElement.hash,'#evidence');
  byId('evidence').focus();
  for(const id of ['screen','cap','fc','uc','demo']) {
    await user.tab();
    assert.equal(doc.activeElement.id,id);
  }
  await user.keyboard('{Enter}');
  assert.match(output(),/Actual dates .*Tie at this cap · fixed \+ monthly \+ paced · 6.00/);
  await user.tab({shift:true});
  assert.equal(doc.activeElement.id,'uc');
  await user.clear(byId('uc'));
  await user.keyboard('0.50');
  assert.match(output(),/Highest at this cap · fixed · 6.00/);
  await user.clear(byId('uc'));
  await user.keyboard('0');
  assert.match(output(),/Highest at this cap · monthly · 6.50/);
  await user.tab();
  await user.tab();
  assert.equal(doc.activeElement.id,'reset');
  await user.keyboard(' ');
  assert.match(output(),/All weekdays .*paced · 7.75/);
  await user.tab();
  assert.equal(doc.activeElement.localName,'summary');
  await user.selectOptions(byId('cap'),'4');
  await user.selectOptions(byId('screen'),'actual');
  assert.match(output(),/fixed \+ paced · 5.75/);
  await user.selectOptions(byId('screen'),'observed');
  assert.match(output(),/Observed dates .*Highest at this cap · paced · 7.00/);

  const ids=[...doc.querySelectorAll('[id]')].map(e=>e.id);
  assert.equal(ids.length,new Set(ids).size);
  let local=0;
  for(const link of doc.links) {
    const url=new URL(link.href);
    assert.equal(url.protocol,'https:');
    if(url.origin!==new URL(base).origin) continue;
    assert(url.pathname.startsWith('/Jake-Schwartz/'));
    const file='../../'+url.pathname.slice('/Jake-Schwartz/'.length);
    const source=fs.readFileSync(file.endsWith('/') ? file+'index.html' : file,'utf8');
    if(url.hash) assert(new JSDOM(source).window.document.getElementById(url.hash.slice(1)),url.href);
    local++;
  }
  assert(doc.querySelector('#code a[href*="replay.py#L"]'));
  assert(doc.querySelector('#code a[href="replay.py"][download]'));
  window.eval(axe.source);
  const report=await window.axe.run(doc,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
    rules:{'color-contrast':{enabled:false}}});
  assert.deepEqual(Array.from(report.violations,v=>[v.id,Array.from(v.nodes,n=>n.target.join(' '))]),[]);
  const fallback=new JSDOM(html).window.document;
  assert(fallback.querySelector('#calculator').hidden);
  assert.equal(fallback.querySelectorAll('#calendar > table tbody tr').length,9);
  assert.equal(fallback.querySelectorAll('details tbody tr').length,5);
  console.log(comparisons+' scenarios, keyboard paths, invalid values, '+local+' local links, semantic and no-script checks passed.');
  window.close();
}
run().catch(e=>{console.error(e);process.exitCode=1;});
