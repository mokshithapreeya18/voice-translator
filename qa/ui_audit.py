"""QA: real-browser audit of the home screen at 5 sizes, in both modes: overflow, console errors, axe-core (contrast, labels), tap target size."""
import json, sys
from playwright.sync_api import sync_playwright
AXE = open('/tmp/axe/node_modules/axe-core/axe.min.js').read()
SIZES = [('tablet',768,1024),('mobile',390,844),('small',320,568),('tiny',280,520)]
report = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for name,w,h in SIZES:
        ctx = b.new_context(viewport={'width':w,'height':h}, has_touch=(w<800))
        ctx.add_init_script("localStorage.setItem('langChosen','1');localStorage.setItem('uiLanguage','en')")
        pg = ctx.new_page(); errs=[]
        pg.on('console', lambda m, e=errs: e.append(m.text[:160]) if m.type=='error' else None)
        pg.on('pageerror', lambda x, e=errs: e.append('PAGEERROR '+str(x)[:160]))
        pg.goto('http://localhost:5199/'); pg.wait_for_timeout(2200)
        for mode in ['One device','Two devices']:
            try: pg.get_by_role('button',name=mode).click(timeout=3000); pg.wait_for_timeout(500)
            except Exception as ex: pass
            try:
                pg.get_by_placeholder('So they know who is speaking').fill('Mokshitha',timeout=800); pg.get_by_role('button',name='Continue').click(timeout=800); pg.wait_for_timeout(400)
            except Exception: pass
            over = pg.evaluate("""()=>{const W=document.documentElement.clientWidth;const bad=[];
              for(const e of document.querySelectorAll('body *')){const r=e.getBoundingClientRect();const cs=getComputedStyle(e);
                if(cs.display==='none'||cs.visibility==='hidden'||r.width===0)continue;
                if(r.right>W+1||r.left<-1){ if(!e.closest('[aria-hidden=true]')) bad.push((e.tagName+'.'+(e.className||'')).toString().slice(0,50)+' '+Math.round(r.left)+'..'+Math.round(r.right))}}
              return {hscroll: document.documentElement.scrollWidth>W+1, count:bad.length, sample:bad.slice(0,5)}}""")
            small = pg.evaluate("""()=>[...document.querySelectorAll('button,a,input,select,[role=button]')].filter(e=>{const r=e.getBoundingClientRect();const cs=getComputedStyle(e);return cs.display!=='none'&&r.width>0&&(r.height<36||r.width<36)&&!e.closest('[aria-hidden=true]')}).map(e=>(e.getAttribute('aria-label')||e.innerText||e.className||e.tagName).toString().slice(0,30)+' '+Math.round(e.getBoundingClientRect().width)+'x'+Math.round(e.getBoundingClientRect().height)).slice(0,8)""")
            pg.add_script_tag(content=AXE) if not pg.evaluate("!!window.axe") else None
            ax = pg.evaluate("""async()=>{const r=await axe.run(document,{runOnly:['wcag2a','wcag2aa']});return r.violations.map(v=>({id:v.id,impact:v.impact,n:v.nodes.length,ex:v.nodes[0].html.slice(0,90)}))}""")
            pg.screenshot(path=f'/home/claude/qa/ui_{name}_{mode[:3]}.png')
            report[f'{name}/{mode}']={'overflow':over,'small_targets':small,'axe':ax}
        report[f'{name}/console']=errs[:6]
        ctx.close()
    b.close()
json.dump(report,open('/home/claude/qa/ui_audit.json','w'),indent=1)
for k,v in report.items(): print(k, json.dumps(v)[:900])
