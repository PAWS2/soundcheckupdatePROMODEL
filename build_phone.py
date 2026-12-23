"""Builds the phone version: one page that listens with the phone's microphone and analyses it on the phone. Output goes to the folder given on the command line (or ./phone).
The same files are used by the phone web app (GitHub Pages) and by the Android app, which packs them inside itself (android/app/src/main/assets/www)."""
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
# Inside the Android app the page is shown by Android's web view, which does not save files that the page makes itself.
# The app (android/.../MainActivity.java) offers window.SCAndroid.saveFile(name, mime, base64). This small script, which does nothing in
# any other browser, sends those saves to the app, and stops the report's pop-up window (the page then saves the report instead).
android_shim = ('<script>(function(){if(!window.SCAndroid)return;try{'
    'var bad=function(){alert("Sound Check could not save that file.")};'
    'var send=function(name,blob){var r=new FileReader();r.onload=function(){var s=String(r.result||""),i=s.indexOf(",");'
    'window.SCAndroid.saveFile(String(name||"SoundCheck-file.txt"),blob.type||"application/octet-stream",i<0?"":s.slice(i+1))};r.onerror=bad;r.readAsDataURL(blob)};'
    'var click=HTMLAnchorElement.prototype.click;'
    'HTMLAnchorElement.prototype.click=function(){var a=this,h=String(a.href||"");'
    'if(a.hasAttribute("download")&&h.indexOf("blob:")===0){fetch(h).then(function(r){return r.blob()}).then(function(b){send(a.getAttribute("download"),b)}).catch(bad);return}'
    'return click.apply(a,arguments)};'
    'var wopen=window.open;window.open=function(u){if(String(u||"").indexOf("blob:")===0)return null;return wopen.apply(window,arguments)};'
    '}catch(e){}})();</script>')
boot = ('<script>window.scShowUpd=function(){var m=document.getElementById("phoneNote");if(!window.__scUpd||!m||document.getElementById("phoneUpd"))return;'
        'var u=document.createElement("div");u.id="phoneUpd";u.style.cssText="margin-top:6px;color:#8ff0d6";'
        'u.textContent="A new version has been saved. Close Sound Check and open it again to use it.";m.append(u)};'
        'if(navigator.serviceWorker)navigator.serviceWorker.addEventListener("message",function(e){if(e.data==="sc-updated"){window.__scUpd=1;window.scShowUpd()}});'
        'document.addEventListener("DOMContentLoaded",()=>{document.body.classList.add("miconly");'
        'const n=document.createElement("div");n.id="phoneNote";'
        'const ok=window.isSecureContext&&navigator.mediaDevices;'
        'n.innerHTML=ok?"<b>Sound Check for phone.</b> Tap <b>Listen</b>, allow the microphone, then make some sound. Problems and tone advice appear below. Nothing is sent anywhere: it all runs on this phone.":'
        '"<b>The microphone is blocked on this address.</b> Open this page from its https address (the GitHub Pages link), not from a file or a plain http address.";'
        'document.body.insertBefore(n,document.body.firstChild);window.scShowUpd();'
        'if("serviceWorker"in navigator&&!/SoundCheckAndroid/.test(navigator.userAgent)&&(location.protocol=="https:"||location.hostname=="localhost"))navigator.serviceWorker.register("sw.js").catch(()=>{})});</script>')
page = page.replace("(30 s)", "(10 s)").replace("Check this channel (10 s)", "Check the sound (10 s)").replace("Check this channel", "Check the sound")
page = page.replace("<style>", head + android_shim + "<script>" + eng + "</script>" + css + boot + "<style>", 1)
os.makedirs(out, exist_ok=True)
open(os.path.join(out, "index.html"), "w").write(page)
json.dump({"name": "Sound Check", "short_name": "Sound Check", "description": "Listens to the room with your phone's microphone and tells you what to fix. Nothing leaves the phone.",
           "id": "./", "start_url": "./", "scope": "./", "display": "standalone", "lang": "en", "categories": ["music", "utilities"],
           "background_color": "#0c1114", "theme_color": "#0c1114",
           "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
                     {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                     {"src": "icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}]},
          open(os.path.join(out, "manifest.webmanifest"), "w"), indent=1)
open(os.path.join(out, "sw.js"), "w").write("""// Sound Check phone site: opens at once from the copy saved on the phone, then looks for a newer copy in the background.
// A newer copy is used the next time the app is opened (the page says so).
const C='soundcheck-phone-v4',F=['./','index.html','manifest.webmanifest','icon-180.png','icon-192.png','icon-512.png'];
self.addEventListener('install',e=>{e.waitUntil(caches.open(C).then(c=>c.addAll(F)).then(()=>self.skipWaiting()))});
self.addEventListener('activate',e=>{e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x!==C).map(x=>caches.delete(x)))).then(()=>self.clients.claim()))});
const sig=r=>r&&(r.headers.get('etag')||r.headers.get('last-modified'));
self.addEventListener('fetch',e=>{const q=e.request,u=new URL(q.url);
 if(q.method!=='GET'||u.origin!==self.location.origin)return;
 e.respondWith((async()=>{
  const c=await caches.open(C),key=q.mode==='navigate'?new Request(u.origin+u.pathname):q,hit=await c.match(key);
  const net=fetch(q).then(async r=>{
   if(r&&r.ok){const was=sig(hit),now=sig(r);await c.put(key,r.clone());
    if(hit&&was&&now&&was!==now){await new Promise(z=>setTimeout(z,1500));(await self.clients.matchAll({type:'window'})).forEach(x=>x.postMessage('sc-updated'))}}
   return r}).catch(()=>null);
  if(hit){e.waitUntil(net);return hit}
  return (await net)||(await c.match('index.html'))||Response.error()})())});
""")
for f in ("icon-180.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png"):
    if os.path.exists(f): shutil.copy(f, os.path.join(out, f))
print("built", out, len(page))
