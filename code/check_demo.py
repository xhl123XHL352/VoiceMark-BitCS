from playwright.sync_api import sync_playwright
from pathlib import Path
import json,sys
where=Path(__file__).resolve().parent
dest=Path(sys.argv[sys.argv.index('--demo')+1]).resolve() if '--demo' in sys.argv else where.parent/'02_VoiceMark_Demo.html'
errors=[]
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',headless=True,args=['--disable-gpu','--mute-audio'])
    page=b.new_page(viewport={'width':1366,'height':768},reduced_motion='reduce')
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:errors.append(r.url[:64]) if r.url.startswith('http') else None)
    page.goto(dest.as_uri())
    page.set_default_timeout(8000)
    page.wait_for_timeout(600)
    def capture(tag):
        page.wait_for_timeout(140)
        d=page.evaluate("()=>[document.documentElement.scrollWidth,document.documentElement.scrollHeight,document.querySelector('section.active').offsetHeight]")
        print(tag,d,errors,flush=True)
        if not 'nocapture' in sys.argv:
            page.screenshot(path=where/f'check{tag}.png',full_page=True)
    capture(0)
    page.locator('#openBench').click()
    assert page.locator('#keptN').inner_text()=='4,368'
    for n,expected in enumerate([['1,108','92','0','21'],['929','92','0','21'],['179','0','0','0']]):
        page.locator('#strata button').nth(n).click()
        for policy,fp in enumerate(expected):
            page.locator('#ruleOptions button').nth(policy).click()
            assert page.locator('#falseN').inner_text()==fp
    page.locator('#strata button').first.click()
    page.locator('#pubBench summary').click()
    assert '483 条' in page.locator('#pubMsg').inner_text()
    assert '1082 条' in page.locator('#pubMsg').inner_text()
    page.locator('#fromBench').click()
    assert page.locator('#putWM').is_disabled()
    page.keyboard.press('Escape')
    page.locator('#start').click()
    page.wait_for_function("document.querySelector('audio').currentTime>.08")
    page.locator('#play').click()
    capture(2)
    for j in range(1,page.locator('#engine option').count()):
        page.locator('#engine').select_option(index=j)
        page.wait_for_function("document.querySelector('audio').currentTime>.08")
        page.locator('#play').click()
        if j==1:assert page.locator('#bitn').inner_text()=='8 / 16'
        capture('eng'+str(j))
    for j in range(4):
        page.locator('#tracks button').nth(j).click()
        page.wait_for_function("document.querySelector('audio').readyState>=2 && !document.querySelector('audio').paused")
        page.locator('#play').click()
    page.locator('#sample').select_option(index=1)
    page.locator('#plot').click()
    assert page.evaluate("document.querySelector('audio').currentTime>0")
    for j in [1,3,4,5,6,7]:
        page.locator('#nav button').nth(j).click()
        capture(j)
        if j==1:page.locator('#steps button').last.click()
        if j==3:
            page.locator('#threshold').press('End')
            assert page.locator('#cut').inner_text()=='1.00'
            page.locator('#setChoice button').last.click()
        if j==4:
            page.locator('#which button').nth(1).click()
            page.locator('#e3_1').click()
            assert 'AudioSeal' in page.locator('#selName').inner_text()
        if j==5:
            for k in range(5):
                page.locator('#qlab button').nth(k).click()
                page.wait_for_function("document.querySelector('audio').readyState>=2 && !document.querySelector('audio').paused")
        if j==6:
            assert page.locator('#figure canvas').count()==5
            page.locator('#flens').press('End')
            page.locator('#scan').click()
            page.wait_for_function("Number(document.querySelector('#flens').value)<900")
            page.locator('#scan').click()
            assert page.locator('#scan').inner_text()=='自动扫读'
        if j==7:page.locator('#refSwitch button').last.click()
    page.keyboard.press('Home')
    assert page.locator('#current').inner_text()=='01'
    page.set_viewport_size({'width':390,'height':844})
    for i in [0,1,2,3,4,5,6,7]:
        page.locator('#nav button').nth(i).click()
        capture('m'+str(i))
    b.close()
assert not errors,errors
print('QA passed')
