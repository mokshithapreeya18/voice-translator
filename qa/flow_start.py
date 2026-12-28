"""QA: a real call attempt against the LOCAL backend that has NO API keys (the 'service unavailable' case), with a fake microphone."""
import sys, time
from playwright.sync_api import sync_playwright
mode = sys.argv[1] if len(sys.argv)>1 else 'One device'
with sync_playwright() as p:
    b = p.chromium.launch(args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream'])
    ctx = b.new_context(viewport={'width':1366,'height':768}, permissions=['microphone'])
    ctx.add_init_script("localStorage.setItem('langChosen','1');localStorage.setItem('uiLanguage','en')")
    pg = ctx.new_page(); logs=[]
    pg.on('console', lambda m: logs.append(f'{m.type}: {m.text[:140]}') if m.type in ('error','warning') and 'fonts' not in m.text and 'TUNNEL' not in m.text else None)
    pg.goto('http://localhost:5199/'); pg.wait_for_timeout(2000)
    pg.get_by_role('button',name=mode).click(); pg.wait_for_timeout(400)
    try:
        pg.get_by_placeholder('So they know who is speaking').fill('QA User',timeout=800); pg.get_by_role('button',name='Continue').click(timeout=800)
    except Exception: pass
    pg.wait_for_timeout(400)
    st = pg.locator('button.start')
    st.dblclick()   # double-click on purpose
    for i in range(13):
        pg.wait_for_timeout(2500)
        print(i, 'body text:', ' | '.join(pg.evaluate("()=>[...document.querySelectorAll('[role=status],[role=alert],.toast,.error,.notice,.warn')].map(e=>e.innerText.trim()).filter(Boolean)").__iter__())[:300])
    pg.screenshot(path=f'/home/claude/qa/flow_{mode[:3]}.png')
    print('console:', logs[:8])
    b.close()
