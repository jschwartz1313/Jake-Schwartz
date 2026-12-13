// Run from any directory. No server, live network or scripts in portfolio pages required.
const {JSDOM} = require('jsdom');
const userEvent = require('@testing-library/user-event').default;
const {getAllByRole} = require('@testing-library/dom');
const axe = require('axe-core');
const postcss = require('postcss');
const media = require('css-mediaquery');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const {execFileSync} = require('node:child_process');
const assert = require('node:assert/strict');
const root = path.resolve(__dirname, '../..');
const base = new URL('https://jschwartz1313.github.io/Jake-Schwartz/');
const entries = ['index.html', 'portfolio.html'];
const studies = ['pjm-peak-alerts.html', 'nyc-energy-benchmarking.html', 'pjm-interconnection-queue.html'];
const numbers = [
  ['4 of 5','4 of 5','1 call','3 calls'],
  ['19 of 20','13 of 20','19 of 20','18 of 20'],
  ['6.93%','1.50%','2.33%','0.25%']
];
const checks = [
  ['4/5 hours','2026-07-17','2026-07-16','Earlier blocked calls: 1','Earlier blocked calls: 3'],
  ['19/20','13/20','32/40','37 ranks changed','5 retained picks moved'],
  ['32/462','6.93%','7.79%','1.50%','1.68%','7/300','2.33%','0.25%']
];
const files = [...entries,...studies];
const read = file => fs.readFileSync(path.join(root,file),'utf8');
function fileOf(url) {
  assert(url.href.startsWith(base.href), url.href);
  return decodeURIComponent(url.pathname.slice(base.pathname.length)) || 'index.html';
}
function documentAt(file, width) {
  const dom = new JSDOM(read(file), {url:new URL(file,base).href,runScripts:'outside-only'});
  const doc = dom.window.document;
  // JSDOM has no layout engine. Select responsive rules for this CSS viewport explicitly.
  for (const node of doc.querySelectorAll('link[rel=stylesheet], style')) {
    const css = postcss.parse(node.href ? read(fileOf(new URL(node.href))) : node.textContent);
    css.walkAtRules('media', rule => {
      if (media.match(rule.params,{type:'screen',width:width+'px',height:'850px'})) rule.replaceWith(...rule.nodes);
      else rule.remove();
    });
    const style = doc.createElement('style');
    style.textContent = css.toString();
    node.replaceWith(style);
  }
  return dom;
}
function verifyDownloads(doc, i) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(),'energy-check-'));
  try {
    const links=doc.querySelectorAll('#code a[download]');
    assert.equal(links.length,2);
    for (const a of links) {
      const rel=fileOf(new URL(a.href));
      fs.copyFileSync(path.join(root,rel),path.join(dir,path.basename(rel)));
    }
    const [python,script,arg]=doc.querySelector('#code code').textContent.split(' ');
    assert.deepEqual([python,script],['python3','verify.py']);
    assert.equal(arg,['alerts','buildings','queue'][i]);
    const report=execFileSync('python3',['verify.py',arg],{cwd:dir,encoding:'utf8'});
    for (const part of checks[i]) assert(report.includes(part), part);
  } finally {
    fs.rmSync(dir,{recursive:true,force:true});
  }
}
async function run() {
  const count={links:0,fragments:0,viewports:0,keyboard:0,downloads:0,axe:0};
  const idMap=new Map();
  for(const file of files) {
    const dom=documentAt(file,390);
    const doc=dom.window.document;
    assert.equal(doc.querySelectorAll('h1').length,1);
    const ids=[...doc.querySelectorAll('[id]')].map(e=>e.id);
    assert.equal(ids.length,new Set(ids).size,file);
    idMap.set(file,new Set(ids));
    for(const attr of ['aria-labelledby','aria-controls','aria-describedby','for']) {
      for (const e of doc.querySelectorAll('['+attr+']')) {
        for (const id of e.getAttribute(attr).split(' ')) assert(doc.getElementById(id),file+' '+id);
      }
    }
    assert.equal(doc.querySelector('[tabindex]:not([tabindex="-1"]):not([tabindex="0"])'),null);
    dom.window.close();
  }
  assert(idMap.get('portfolio.html').has('pjm-peak-shaving'));
  for(const file of files) {
    const main=entries.includes(file);
    for(const width of [320,375,430,768,900,1024,1440]) {
      const {window:w}=documentAt(file,width);
      const doc=w.document;
      const style=q=>w.getComputedStyle(doc.querySelector(q));
      const cols=main ? '.directory' : '.methods';
      const wide=width>(main?880:720);
      assert.equal(style(cols).gridTemplateColumns,wide?'repeat('+(main?3:2)+', minmax(0, 1fr))':'minmax(0, 1fr)',file+' '+width);
      if(main && width<=960) assert.equal(style('body > header').position,'static');
      if(!main && width<=720) assert.equal(style('.rail').gridArea,'2 / 1 / 3 / 3');
      count.viewports++;
      if(width!==375 && width!==1440) { w.close(); continue; }
      if(width===375) {
        for(const el of doc.querySelectorAll('a[href],img[src]')) {
          const url=new URL(el.href||el.src);
          if(url.origin!==base.origin) {
            assert(['https:','mailto:'].includes(url.protocol), url.href);
            continue;
          }
          const local=fileOf(url);
          assert(fs.statSync(path.join(root,local)).isFile(),local);
          if(url.hash) {
            assert(idMap.get(local)?.has(url.hash.slice(1)),url.href);
            count.fragments++;
          }
          count.links++;
        }
        w.eval(axe.source);
        const result=await w.axe.run(doc,{runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21a','wcag21aa']},
          rules:{'color-contrast':{enabled:false}}});
        assert.deepEqual(Array.from(result.violations,v=>[v.id,Array.from(v.nodes,n=>n.target.join(' '))]),[],file+' '+JSON.stringify(result.violations.map(v=>[v.id,v.nodes.map(n=>n.target)])));
        count.axe++;
      }
      const user=userEvent.setup({document:doc,delay:null});
      const tab=async (selector,shift=false)=>{
        await user.tab({shift});
        assert(doc.activeElement.matches(selector),file+' expected '+selector+' got '+doc.activeElement.outerHTML.slice(0,130));
        count.keyboard++;
      };
      await tab('.skip-work');
      const skip=doc.activeElement;
      const jump=doc.querySelector(skip.hash);
      assert.equal(jump.getAttribute('tabindex'),'-1');
      // Native fragment focus is outside JSDOM. Check the link and start from its target.
      jump.focus();
      if(main) {
        const cards=doc.querySelectorAll('.directory article');
        assert.equal(cards.length,3);
        for (const [i,card] of [...cards].entries()) {
          const route=[...card.querySelectorAll('a')].map(a=>a.getAttribute('href'));
          assert.deepEqual(route,['','#evidence','#code'].map(fragment=>studies[i]+fragment));
          for (const href of route) await tab('a[href="'+href+'"]');
        }
        await tab('a[href="'+studies[2]+'#evidence"]',true);
      } else {
        const i=studies.indexOf(file);
        if(width===375){verifyDownloads(doc,i);count.downloads++;}
        for(const id of ['evidence','method','code']) {
          await tab('a[href="#'+id+'"]');
          assert.equal(doc.getElementById(id).tabIndex,-1);
        }
        await tab('#first');
        assert.deepEqual([...doc.querySelectorAll('.metric b')].map(e=>e.textContent),numbers[i]);
        assert.equal(getAllByRole(doc,'radio').length,2);
        assert.equal(style('.alternative').display,'none');
        await user.keyboard('{ArrowRight}');
        assert(doc.querySelector('#second').checked);
        assert(doc.querySelector('.baseline').matches('#second:checked ~ .baseline'));
        // JSDOM caches sibling styles when only the radio property changes.
        doc.querySelector('fieldset').setAttribute('data-test-refresh','1');
        assert.equal(style('.baseline').display,'none');
        assert.notEqual(style('.alternative').display,'none');
        await user.keyboard('{ArrowLeft}');
        assert(doc.querySelector('#first').checked);
        await tab('summary');
        await user.keyboard('{Enter}');
        // Some DOM versions do not implement native summary activation.
        if (!doc.querySelector('details').open) await user.click(doc.querySelector('summary'));
        assert(doc.querySelector('details').open);
        doc.querySelector('#code').focus();
        await tab('.downloads a[href^="https://github.com/"]');
        await tab('.downloads a[download]');
        await tab('.downloads a[download]:last-child');
        assert.equal(doc.querySelector('.return a').getAttribute('href'),'index.html#work');
        assert.equal(doc.querySelector('.return a:last-child').getAttribute('href'),studies[(i+1)%3]);
      }
      w.close();
    }
  }
  console.log('Passed',count);
}
run().catch(err=>{console.error(err); process.exitCode=1;});
