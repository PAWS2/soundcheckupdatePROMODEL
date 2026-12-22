"""Builds the phone version: one page that listens with the phone's microphone and analyses it on the phone. Output goes to site/phone/ (or ./phone)."""
import re, os, sys, json, shutil
out = sys.argv[1] if len(sys.argv) > 1 else "phone"
src = open("soundcheck.py").read()
page = re.search(r'm\.PAGE = r"""(.*?)"""\n\nm\.run\(\)', src, re.S).group(1)
sim = open("demo_sim.js").read()
block = sim[sim.index("const TARGETS="):sim.index("const TOO_MUCH=")]
eng = open("phone_engine.js").read().replace("const TARGETS=__TARGETS__,HPF=__HPF__;", block)
head = ('<meta name="theme-color" content="#0c1114"><link rel="manifest" href="manifest.webmanifest">'
        '<link rel="icon" type="image/png" sizes="192x192" href="icon-192.png"><link rel="apple-touch-icon" href="icon-180.png"><meta name="apple-mobile-web-app-capable" content="yes">'
        '<meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-title" content="Sound Check">'
        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">')
css = ('<style>#lblDev,#lblInp,#inNote,#shareMenu,details.panel:not(#calPanel),#bRing,#inMenu:not(:has(#micSel:not([hidden]))){display:none!important}'
       '#phoneNote{background:#1d2a31;border:1px solid #2f4852;border-radius:8px;padding:10px 12px;margin:8px 0;line-height:1.4}'
       'body{padding-top:env(safe-area-inset-top)}</style>')
boot = ('<script>document.addEventListener("DOMContentLoaded",()=>{document.body.classList.add("miconly");'
        'const n=document.createElement("div");n.id="phoneNote";'
        'const ok=window.isSecureContext&&navigator.mediaDevices;'
        'n.innerHTML=ok?"<b>Sound Check for phone.</b> Tap <b>Listen</b>, allow the microphone, then make some sound. Problems and tone advice appear below. Nothing is sent anywhere: it all runs on this phone.":'
        '"<b>The microphone is blocked on this address.</b> Open this page from its https address (the GitHub Pages link), not from a file or a plain http address.";'
        'document.body.insertBefore(n,document.body.firstChild);'
        'if("serviceWorker"in navigator&&location.protocol.startsWith("http")&&location.protocol=="https:"||location.hostname=="localhost")navigator.serviceWorker.register("sw.js").catch(()=>{})});</script>')
page = page.replace("(30 s)", "(10 s)").replace("Check this channel (10 s)", "Check the sound (10 s)").replace("Check this channel", "Check the sound")
page = page.replace("<style>", head + "<script>" + eng + "</script>" + css + boot + "<style>", 1)
os.makedirs(out, exist_ok=True)
open(os.path.join(out, "index.html"), "w").write(page)
json.dump({"name": "Sound Check", "short_name": "Sound Check", "start_url": "./", "scope": "./", "display": "standalone",
           "background_color": "#0c1114", "theme_color": "#0c1114",
           "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"}, {"src": "icon-512.png", "sizes": "512x512", "type": "image/png"}]},
          open(os.path.join(out, "manifest.webmanifest"), "w"))
open(os.path.join(out, "sw.js"), "w").write("""const C='soundcheck-phone-v2',F=['./','index.html','manifest.webmanifest','icon-180.png','icon-192.png','icon-512.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(F)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
self.addEventListener('fetch',e=>{if(e.request.method!=='GET')return;e.respondWith(fetch(e.request).then(r=>{const c=r.clone();caches.open(C).then(x=>x.put(e.request,c));return r}).catch(()=>caches.match(e.request).then(r=>r||caches.match('index.html'))))});
""")
for n in (180, 192, 512):
    if os.path.exists(f"icon-{n}.png"): shutil.copy(f"icon-{n}.png", os.path.join(out, f"icon-{n}.png"))
print("built", out, len(page))
