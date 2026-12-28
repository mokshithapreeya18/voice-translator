import json
from playwright.sync_api import sync_playwright
cases={
 'laptop speakers only':[('audiooutput','default','Default - Speakers (Realtek Audio)'),('audioinput','default','Default - Microphone Array')],
 'headphones default':[('audiooutput','default','Default - Headphones (WH-1000XM5)'),('audiooutput','x','Speakers (Realtek Audio)')],
 'bluetooth speaker':[('audiooutput','default','Default - JBL Flip 5 Speaker')],
 'headset mic only (mobile)':[('audioinput','default','Headset Microphone')],
 'speakers default, headphones listed':[('audiooutput','default','Default - Speakers (Realtek)'),('audiooutput','h','Headphones (USB)')],
 'no labels':[('audiooutput','default','')],
}
with sync_playwright() as p:
    b=p.chromium.launch(args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream'])
    for name,devs in cases.items():
        ctx=b.new_context(viewport={'width':1366,'height':768},permissions=['microphone'])
        js="localStorage.setItem('langChosen','1');localStorage.setItem('uiLanguage','en');const D=%s;navigator.mediaDevices.enumerateDevices=async()=>D.map(d=>({kind:d[0],deviceId:d[1],label:d[2]}));"%json.dumps(devs)
        ctx.add_init_script(js)
        pg=ctx.new_page(); pg.goto('http://localhost:5199/'); pg.wait_for_timeout(1500)
        try:
            pg.get_by_placeholder('So they know who is speaking').fill('QA',timeout=800); pg.get_by_role('button',name='Continue').click(timeout=800)
        except Exception: pass
        pg.locator('button.start').click(); pg.wait_for_timeout(2500)
        pg.get_by_role('button',name='Settings').first.click(); pg.wait_for_timeout(600)
        sw=pg.get_by_role('switch').first
        print(f'{name:40s} headphones switch =', sw.is_checked())
        if name=='headphones default':
            sw.click(); pg.wait_for_timeout(300); print('   after manual click ->', sw.is_checked(), '| Auto link:', pg.locator('.qo-auto').count())
            pg.locator('.qo-auto').click(); pg.wait_for_timeout(300); print('   after Auto ->', pg.get_by_role('switch').first.is_checked())
            pg.screenshot(path='/home/claude/out/preview_it_settings.png')
        ctx.close()
    b.close()
