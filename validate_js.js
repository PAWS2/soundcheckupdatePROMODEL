// Runs the phone engine on a raw int16 file and prints levels + bands as JSON. Used by validate.py.
global.window={};global.document={};const fs=require('fs');
const [,,eng,raw,avgTau]=process.argv;let now=1e6;Date.now=()=>now;global.atob=s=>Buffer.from(s,'base64').toString('binary');
eval(fs.readFileSync(eng,'utf8'));
const post=(n,b)=>window.fetch('/api/'+n,{body:JSON.stringify(b||{})}).then(r=>r.json());
(async()=>{const buf=fs.readFileSync(raw),n=buf.length>>1,chunk=2400;await post('avgtime',{tau:+avgTau});
 let j;for(let o=0;o+chunk<=n;o+=chunk){const b=Buffer.from(buf.buffer,buf.byteOffset+2*o,2*chunk).toString('base64');await post('pcm',{rate:48000,pcm:b});now+=50;j=await post('live',{target:'vocal'})}
 console.log(JSON.stringify({levels:j.levels,bars:j.bars,barslive:j.barslive,loud:j.loud}))})();
