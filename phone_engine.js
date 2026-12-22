/* Sound Check phone engine: the same analysis as the Mac app, done in the browser from the device microphone. No server, no mixer, no internet. */
(function(){
const N=8192,NL=32768;let RATE=48000;const freqs=new Float64Array(N/2+1),freqsL=new Float64Array(NL/2+1);
function setRate(r){RATE=r;try{LD.setRate(r)}catch(e){}for(let i=0;i<=N/2;i++)freqs[i]=i*RATE/N;for(let i=0;i<=NL/2;i++)freqsL[i]=i*RATE/NL;mkWeights()}
let buf=new Float64Array(NL),on=false,pcmT=0,Lb=new Float64Array(0),Rb=null;
const log2=Math.log2,GRID=Array.from({length:400},(_,i)=>20*Math.pow(1000,i/399));
const r1=a=>Array.from(a,x=>Math.round(x*10)/10);
const median=a=>{const s=Array.from(a).sort((x,y)=>x-y),n=s.length;return n%2?s[(n-1)/2]:(s[n/2-1]+s[n/2])/2};
const interp=(x,xs,ys)=>{if(x<=xs[0])return ys[0];for(let i=1;i<xs.length;i++)if(x<=xs[i]){const t=(x-xs[i-1])/(xs[i]-xs[i-1]);return ys[i-1]+t*(ys[i]-ys[i-1])}return ys[ys.length-1]};
/* ---- FFT (two sizes: 8192 for the graph, 32768 for the low bands) ---- */
function mkFFT(n){const bits=Math.log2(n),hann=new Float64Array(n),rev=new Uint16Array(n),cosT=new Float64Array(n/2),sinT=new Float64Array(n/2);
 for(let i=0;i<n;i++){hann[i]=.5-.5*Math.cos(2*Math.PI*i/(n-1));let r=0,x=i;for(let b=0;b<bits;b++){r=(r<<1)|(x&1);x>>=1}rev[i]=r}
 for(let k=0;k<n/2;k++){cosT[k]=Math.cos(2*Math.PI*k/n);sinT[k]=-Math.sin(2*Math.PI*k/n)}
 const re=new Float64Array(n),im=new Float64Array(n);
 /* returns the amplitude spectrum, scaled so a full-scale sine reads 1 (peak) */
 return function(x,off,mic){for(let i=0;i<n;i++){re[rev[i]]=x[off+i]*hann[i];im[rev[i]]=0}
  for(let len=2;len<=n;len<<=1){const half=len>>1,step=n/len;for(let i=0;i<n;i+=len)for(let j=0;j<half;j++){const k=j*step,wr=cosT[k],wi=sinT[k],a=i+j,b=a+half,xr=re[b]*wr-im[b]*wi,xi=re[b]*wi+im[b]*wr;re[b]=re[a]-xr;im[b]=im[a]-xi;re[a]+=xr;im[a]+=xi}}
  const amp=new Float64Array(n/2+1);for(let i=0;i<=n/2;i++){amp[i]=Math.hypot(re[i],im[i])/(n/4)*(mic?mic[i]:1)}return amp}}
const fftS=mkFFT(N),fftL=mkFFT(NL);
/* ---- graph grid (keeps narrow peaks) ---- */
function toGrid(arr){const df=RATE/N,out=new Array(400);const edge=[];for(let i=0;i<399;i++)edge.push(Math.sqrt(GRID[i]*GRID[i+1]));const half=Math.sqrt(GRID[1]/GRID[0]);
 const lo=[GRID[0]/half,...edge].map(f=>Math.ceil(f/df-1e-9)),hi=[...edge,GRID[399]*half].map(f=>Math.ceil(f/df-1e-9));
 for(let i=0;i<400;i++){const p=GRID[i]/df,j=Math.min(N/2-1,Math.floor(p));out[i]=arr[j]+(arr[j+1]-arr[j])*(p-j);for(let k=lo[i];k<hi[i]&&k<=N/2;k++)if(arr[k]>out[i])out[i]=arr[k]}return out}
/* ---- analysis ---- */
let RING_DB=22;const RING_SECS=1.0,HOP=.05,DISP=-3.0103;let LIVE_TAU=.125,AVG_TAU=3;
const BAND_NOM=[20,25,31.5,40,50,63,80,100,125,160,200,250,315,400,500,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300,8000,10000,12500,16000,20000];
const BAND_C=BAND_NOM.map((_,i)=>1000*Math.pow(2,(i-17)/3));
let WA2,WC2;function mkWeights(){WA2=new Float64Array(N/2+1);WC2=new Float64Array(N/2+1);for(let i=0;i<=N/2;i++){const f2=Math.max(freqs[i],1e-3)**2,
 ra=12194**2*f2*f2/((f2+20.6**2)*Math.sqrt((f2+107.7**2)*(f2+737.9**2))*(f2+12194**2)),rc=12194**2*f2/((f2+20.6**2)*(f2+12194**2));
 WA2[i]=(ra*Math.pow(10,2/20))**2;WC2[i]=(rc*Math.pow(10,.06/20))**2}}
setRate(48000);
let track={},avg=null,cache=[0,null],S,cal={offset:null,limit:null,mic:null,micS:null,micL:null};
function fresh(){return{last:0,dt:0,live:null,liveL:null,avgP:null,avgL:null,Tavg:0,fz:null,fa:null,fc:null,sa:null,E:[0,0,0],T:0,amax:null,peak:0,bins:[],ret:null}}
S=fresh();
function resetState(){avg=null;track={};S=fresh();cache=[0,null];try{LD.reset()}catch(e){}}
function ema(old,nw,dt,tau){if(old==null||dt<=0)return Array.isArray(nw)||nw.length!=null?Float64Array.from(nw):nw;const a=1-Math.exp(-dt/tau);if(typeof nw==='number')return old+a*(nw-old);const o=old;for(let i=0;i<o.length;i++)o[i]+=a*(nw[i]-o[i]);return o}
function setCal(d){cal.offset=d.offset==null?null:+d.offset;cal.limit=d.limit==null?null:+d.limit;const p=d.mic;
 if(p&&p.length>=2){const q=p.slice().sort((a,b)=>a[0]-b[0]),xs=q.map(v=>v[0]),ys=q.map(v=>v[1]);
  cal.micS=Float64Array.from(freqs,f=>Math.pow(10,-interp(f,xs,ys)/20));cal.micL=Float64Array.from(freqsL,f=>Math.pow(10,-interp(f,xs,ys)/20));cal.mic=p}
 else{cal.micS=cal.micL=null;cal.mic=null}}
function analyse(){const now=Date.now();if(now-cache[0]>=HOP*1000||!S.avgP){cache=[now,_analyse()]}return cache[1]}
function _analyse(){if(!on&&S.live)return S.ret;
 const now=Date.now()/1000;let dt=S.last?now-S.last:0;if(dt>1){dt=1;track={}}S.last=now;S.dt=dt;
 const ampS=fftS(buf,NL-N,cal.micS),ampL=fftL(buf,0,cal.micL);const db=new Float64Array(N/2+1),pw=new Float64Array(N/2+1),pwL=new Float64Array(NL/2+1);
 for(let i=0;i<=N/2;i++){pw[i]=ampS[i]*ampS[i];db[i]=20*Math.log10(ampS[i]+1e-9)}for(let i=0;i<=NL/2;i++)pwL[i]=ampL[i]*ampL[i];
 S.live=ema(S.live,pw,dt,LIVE_TAU);S.liveL=ema(S.liveL,pwL,dt,LIVE_TAU);
 if(AVG_TAU>0){S.avgP=ema(S.avgP,pw,dt,AVG_TAU);S.avgL=ema(S.avgL,pwL,dt,AVG_TAU)}
 else if(!S.avgP||dt<=0){S.avgP=Float64Array.from(pw);S.avgL=Float64Array.from(pwL);S.Tavg=0}
 else{S.Tavg+=dt;const w=dt/S.Tavg;for(let i=0;i<pw.length;i++)S.avgP[i]+=w*(pw[i]-S.avgP[i]);for(let i=0;i<pwL.length;i++)S.avgL[i]+=w*(pwL[i]-S.avgL[i])}
 avg=Array.from(S.avgP,v=>10*Math.log10(v+1e-18));
 let m0=0,m1=0,m2=0;const i0=Math.ceil(10/(RATE/N));for(let i=i0;i<=N/2&&freqs[i]<20000;i++){m0+=pw[i];m1+=pw[i]*WA2[i];m2+=pw[i]*WC2[i]}m0/=3;m1/=3;m2/=3;
 S.fz=ema(S.fz,m0,dt,.125);S.fa=ema(S.fa,m1,dt,.125);S.fc=ema(S.fc,m2,dt,.125);S.sa=ema(S.sa,m1,dt,1);
 const af=10*Math.log10(S.fa+1e-18);if(S.amax==null||af>S.amax)S.amax=af;
 const nn=dt>0?Math.min(NL,Math.floor(dt*RATE)+1):Math.floor(HOP*RATE);let pk=0;for(let i=NL-nn;i<NL;i++){const v=Math.abs(buf[i]);if(v>pk)pk=v}S.peak=Math.max(S.peak,pk);
 if(dt>0){S.E[0]+=m0*dt;S.E[1]+=m1*dt;S.E[2]+=m2*dt;S.T+=dt;const sec=Math.floor(now),b=S.bins[S.bins.length-1];if(b&&b[0]===sec){b[1]+=m1*dt;b[2]+=dt}else S.bins.push([sec,m1*dt,dt]);while(S.bins.length&&S.bins[0][0]<sec-900)S.bins.shift()}
 const nw={},top=Math.floor(12000*N/RATE);
 for(let i=12;i<top;i++){if(db[i]<-55||db[i]<db[i-1]||db[i]<=db[i+1])continue;
  const around=[];for(let k=i-12;k<i-3;k++)around.push(db[k]);for(let k=i+4;k<i+13;k++)around.push(db[k]);
  if(db[i]-median(around)<RING_DB)continue;
  if(2*i+2<db.length){let m=-1e9;for(let k=2*i-2;k<=2*i+2;k++)m=Math.max(m,db[k]);if(m>db[i]-20)continue}
  let old=0;for(let k=i-1;k<=i+1;k++)if(track[k]){old=track[k];break}
  nw[i]=old||now}
 track=nw;const ring=Object.keys(track).filter(i=>now-track[i]>=RING_SECS).map(i=>({f:Math.round(freqs[i]),db:Math.round(db[i]+DISP),g:-6,q:8})).sort((a,b)=>b.db-a.db).slice(0,3);
 S.ret=[db,ring];return S.ret}
const liveDb=()=>Array.from(S.live,v=>10*Math.log10(v+1e-18)+DISP);
function bands(kind){const p=kind==='live'?S.live:S.avgP,pL=kind==='live'?S.liveL:S.avgL;if(!p)return[];
 const cs=new Float64Array(p.length+1),csL=new Float64Array(pL.length+1);for(let i=0;i<p.length;i++)cs[i+1]=cs[i]+p[i];for(let i=0;i<pL.length;i++)csL[i+1]=csL[i]+pL[i];
 const lowerBound=(f,x)=>{let a=0,b=f.length;while(a<b){const m=(a+b)>>1;if(f[m]<x)a=m+1;else b=m}return a};
 return BAND_C.map((c,k)=>{const lo=c/Math.pow(2,1/6),hi=c*Math.pow(2,1/6),L=c<400,f=L?freqsL:freqs,cc=L?csL:cs;let a=lowerBound(f,lo),b=lowerBound(f,hi);b=Math.max(b,a+1);
  return{f:BAND_NOM[k],db:Math.round(10*Math.log10((cc[Math.min(b,cc.length-1)]-cc[a])/3+1e-18)*10)/10}})}
function levels(){if(S.fz==null)return null;const d=v=>Math.round(10*Math.log10(v+1e-18)*10)/10;let Ta=0,Ea=0;for(const b of S.bins){Ta+=b[2];Ea+=b[1]}const T=S.T,b=bands('live');
 return{zf:d(S.fz),af:d(S.fa),cf:d(S.fc),as:d(S.sa),zeq:T>0?d(S.E[0]/T):null,aeq:T>0?d(S.E[1]/T):null,ceq:T>0?d(S.E[2]/T):null,aeq15:Ta>0?d(Ea/Ta):null,
  amax:Math.round(S.amax*10)/10,peak:Math.round(20*Math.log10(S.peak+1e-9)*10)/10,secs:Math.round(S.T*10)/10,b1k:b.length?b[17].db:null}}
/* ---- ring log ---- */
let ringlog={},session=Date.now();
function logRing(ring){const now=Date.now(),dt=S.dt;for(const r of ring){const k=Math.round(6*log2(r.f/20));const e=ringlog[k]||(ringlog[k]={f:r.f,n:0,db:-200,first:now});e.n+=dt;e.db=Math.max(e.db,r.db);e.f=r.f}}
const ringList=()=>Object.values(ringlog).sort((a,b)=>a.first-b.first).slice(0,12).map(e=>({f:e.f,db:e.db,secs:Math.round(e.n*10)/10,t:Math.round((e.first-session)/100)/10}));
/* ---- problems found ---- */
let issues={},ist={t0:null,last:0,dt:.2,hits:{},seen:new Set(),rms:[]};
function flag(key,title,detail,worst,need){need=need||0;ist.hits[key]=(ist.hits[key]||0)+ist.dt;ist.seen.add(key);if(ist.hits[key]<need)return;const now=Date.now();
 const e=issues[key]||(issues[key]={title,detail,first:now,secs:0,worst:worst==null?null:worst,last:now});e.secs+=ist.dt;e.last=now;e.detail=detail;if(worst!=null)e.worst=e.worst==null?worst:Math.max(e.worst,worst)}
function band(a,lo,hi){let s=0,n=0;for(let i=0;i<a.length;i++)if(freqs[i]>=lo&&freqs[i]<hi){s+=Math.pow(10,a[i]/10);n++}return 10*Math.log10((n?s/n:0)+1e-12)}
const ZONES=[['boom',80,200,7,'Boom'],['mud',200,500,6,'Mud'],['sib',5000,9000,8,'Sibilance']],NO_SIB=['overheads','hihat','percussion','toms','snare'];
function zoneProblems(target){const a=toGrid(avg),t=targetCurve(target,a),where='your mixer EQ for this channel';
 for(const [key,lo,hi,thr,label] of ZONES){if(key=='sib'&&NO_SIB.indexOf(target)>=0)continue;
  let sa=0,st=0,n=0,bi=-1,bv=-1e9;for(let i=0;i<400;i++){const f=GRID[i];if(f>=lo&&f<hi){sa+=Math.pow(10,a[i]/10);st+=Math.pow(10,t[i]/10);n++;if(a[i]>bv){bv=a[i];bi=i}}}
  const ex=10*Math.log10(sa/n)-10*Math.log10(st/n);if(ex<thr)continue;const f=GRID[bi],fr=f<1000?Math.round(f)+' Hz':(f/1000).toFixed(1)+' kHz';let txt;
  if(key=='boom')txt=ex.toFixed(0)+' dB too much low energy (80 to 200 Hz), strongest near '+fr+'. On the mixer: cut about 3 to 4 dB at '+fr+', Q 1.5, using '+where+'. If this is not a bass instrument, also raise the low cut to 100 Hz.';
  else if(key=='mud')txt=ex.toFixed(0)+' dB too much around 200 to 500 Hz, strongest near '+fr+'. On the mixer: cut about 3 dB at '+fr+', Q 1.2, using '+where+'. Check the microphone is not too close (proximity effect).';
  else txt=ex.toFixed(0)+' dB too much at 5 to 9 kHz, strongest near '+fr+' (harsh S and T sounds). On the mixer: cut about 3 dB at '+fr+', Q 2, using '+where+'. Moving the microphone slightly off axis helps more than EQ.';
  flag(key,label,txt,ex,4)}}
function scan(db,ring,target){if(!on)return;const now=Date.now()/1000;if(ist.t0==null)ist.t0=now;ist.dt=ist.last?Math.min(Math.max(now-ist.last,.05),1):.2;ist.last=now;ist.seen=new Set();
 let peak=0,sq=0;for(let i=NL-N;i<NL;i++){const v=Math.abs(buf[i]);if(v>peak)peak=v;sq+=buf[i]*buf[i]}const rms=Math.sqrt(sq/N),pdb=20*Math.log10(peak+1e-9),rdb=20*Math.log10(rms+1e-9);
 ist.rms.push([now,rdb]);ist.rms=ist.rms.filter(x=>now-x[0]<8);const w=ist.rms;
 if(peak>=.89)flag('clip','Clipping (distorted)','The signal hit '+pdb.toFixed(1)+' dBFS. Turn the gain down or move the microphone back.',pdb);
 let dmax=0;for(let i=NL-N+1;i<NL;i++){const d=Math.abs(buf[i]-buf[i-1]);if(d>dmax)dmax=d}
 if(dmax>.4&&rms<.1&&peak<.89)flag('crackle','Crackle or pops','Sudden clicks while the level is low. Often a loose or damaged cable, plug or microphone.',null,.3);
 if(w[w.length-1][0]-w[0][0]>=6){const top=Math.max(...w.map(x=>x[1]));
  if(top<-75)flag('dead','No signal','Silent. Check the microphone is plugged in, switched on, not muted and that the right input is chosen.');
  else if(top<-50)flag('quiet','Very quiet signal','The loudest it got was '+top.toFixed(0)+' dBFS. Move the microphone closer or raise the gain.',-top)}
 const ok=rdb>-70,h=freqs[1]-freqs[0];let humming=false;
 for(const f0 of[50,60]){let n=0;for(const k of[1,2,3,4]){const i=Math.round(k*f0/h),a=Math.max(db[i-1],db[i],db[i+1]),ar=[];for(let j=i-12;j<i-4;j++)ar.push(db[j]);for(let j=i+5;j<i+13;j++)ar.push(db[j]);if(a>-70&&a-median(ar)>=15)n++}
  if(n>=3){humming=true;flag('hum','Mains hum','Steady buzz at '+f0+' Hz and its harmonics. Usually a ground loop or a bad or unbalanced cable. Try another cable or socket, or a DI box.',null,3)}}
 if(avg&&ok){const mid=band(avg,1000,4000);
  if(mid>-70&&band(avg,8000,16000)-mid>-12)flag('hiss','Hiss / noisy microphone','A lot of energy at high frequencies, like hiss. A noisy or cheap microphone, a high gain setting or a bad cable.',null,5);
  const low=band(avg,20,60);if(!humming&&low>-65&&low>band(avg,200,2000)+3)flag('rumble','Low rumble','More energy below 60 Hz than in the middle. Handling noise, wind or stage vibration. Switch on the low cut (80 to 100 Hz).',null,3)}
 if(avg&&ok&&rdb>-55)zoneProblems(TARGETS[target]?target:'vocal');
 const fbh=ist.fbh||(ist.fbh={}),liveK={},nowS=Date.now()/1000;for(const r of(ring||[])){const k=Math.round(6*log2(r.f/20));liveK[k]=1;const h=fbh[k]||(fbh[k]={first:nowS,pts:[]});h.pts=h.pts.filter(p=>nowS-p[0]<4);h.pts.push([nowS,r.db]);
  const grow=r.db-Math.min(...h.pts.map(p=>p[1]))>=2,cut='cut '+r.f+' Hz by 6 dB, Q 8, using your mixer EQ for this channel';
  if(grow||RING_DB<20)flag('fb'+k,'Feedback at '+r.f+' Hz','Ringing at '+r.f+' Hz and getting louder. On the mixer: '+cut+'. If it comes back, lower this level by 1 to 2 dB or move the microphone.',r.db,0);
  else if(nowS-h.first>=6)flag('pf'+k,'Possible feedback at '+r.f+' Hz','A steady tone at '+r.f+' Hz that has not died away. If it is a held note, ignore this. If it is feedback: '+cut+'.',r.db,0)}
 for(const k of Object.keys(fbh))if(!liveK[k])delete fbh[k]
 if(cal.offset!=null&&cal.limit!=null){const lv=levels();if(lv&&lv.aeq15!=null&&lv.aeq15+cal.offset>cal.limit)flag('limit','Over the level limit','LAeq (15 min) is '+(lv.aeq15+cal.offset).toFixed(1)+' dB, above your limit of '+Math.round(cal.limit)+' dB. Turn the system down.',null,0)}
 for(const k of Object.keys(ist.hits))if(!ist.seen.has(k))ist.hits[k]=0}
const issueList=()=>{const t0=ist.t0||Date.now()/1000,now=Date.now();return Object.values(issues).sort((a,b)=>a.first-b.first).map(e=>({title:e.title,detail:e.detail,t:Math.round((e.first/1000-t0)*10)/10,secs:Math.round(e.secs*10)/10,now:now-e.last<3000,worst:e.worst==null?null:Math.round(e.worst*10)/10}))};
/* ---- tone advice ---- */
const TARGETS=__TARGETS__,HPF=__HPF__;
const TOO_MUCH=[[60,'sub-bass rumble'],[120,'boom'],[250,'boominess'],[500,'mud'],[1000,'boxiness'],[2000,'a nasal honk'],[4000,'harshness'],[8000,'edge and sibilance'],[1e9,'fizz']];
const TOO_LITTLE=[[120,'thin, without weight'],[250,'cold, without warmth'],[500,'lacking body'],[1000,'hollow'],[2000,'unclear'],[4000,'lacking presence'],[8000,'dull, without air'],[1e9,'dull']];
const zone=(t,f)=>t.find(x=>f<x[0])[1];
function thirdOctave(a){const out=[];for(let k=-14;k<=12;k++){const c=1000*Math.pow(2,k/3),lo=c/Math.pow(2,1/6),hi=c*Math.pow(2,1/6);let s=0,n=0;
 for(let i=0;i<a.length;i++)if(freqs[i]>=lo&&freqs[i]<hi){s+=Math.pow(10,a[i]/10);n++}
 if(!n){let b=0;for(let i=1;i<a.length;i++)if(Math.abs(freqs[i]-c)<Math.abs(freqs[b]-c))b=i;s=Math.pow(10,a[b]/10);n=1}
 out.push({f:Math.round(c),db:Math.round(10*Math.log10(s/n)*10)/10})}return out}
function targetCurve(name,a){const pts=TARGETS[name]||TARGETS.vocal,fx=pts.map(p=>Math.log(p[0])),fy=pts.map(p=>p[1]);
 const sh=GRID.map(f=>interp(Math.log(f),fx,fy)-3*log2(f/1000)),d=[];GRID.forEach((f,i)=>{if(f>=100&&f<=10000)d.push(a[i]-sh[i])});const off=median(d);return sh.map(v=>v+off)}
function advise(name){if(!on||!avg)throw new Error('Start listening first, then play or speak for 10 seconds.');
 const pts=TARGETS[name]||TARGETS.vocal,fx=pts.map(p=>Math.log(p[0])),fy=pts.map(p=>p[1]);
 const cs=Array.from({length:41},(_,i)=>100*Math.pow(2,i/6)),pw=avg.map(v=>Math.pow(10,v/10));
 const lv=cs.map(c=>{let s=0,n=0;for(let i=0;i<pw.length;i++)if(freqs[i]>=c/1.12&&freqs[i]<c*1.12){s+=pw[i];n++}return 10*Math.log10(s/Math.max(n,1)+1e-12)});
 if(Math.max(...lv)<-75)throw new Error('The signal is too quiet to judge.');
 let ex=cs.map((c,i)=>lv[i]+3*log2(c/1000)-interp(Math.log(c),fx,fy));const md=median(ex);ex=ex.map(v=>v-md);
 const out=[],e1=[...ex];
 for(let k=0;k<3;k++){const i=e1.indexOf(Math.max(...e1));if(e1[i]<3)break;const f=Math.round(cs[i]),g=-Math.round(Math.min(6,e1[i]*.6)*10)/10;
  out.push({f,g,q:2,kind:'cut',why:'About '+Math.round(e1[i])+' dB more energy than expected around '+f+' Hz. That usually sounds like '+zone(TOO_MUCH,f)+'.'});
  for(let j=Math.max(0,i-5);j<Math.min(41,i+6);j++)e1[j]=0}
 const lack=ex.map((v,i)=>(cs[i]<120||cs[i]>8000)?0:-v);
 for(let k=0;k<2;k++){const i=lack.indexOf(Math.max(...lack));if(lack[i]<4)break;const f=Math.round(cs[i]),g=Math.round(Math.min(4,lack[i]*.4)*10)/10;
  out.push({f,g,q:1.5,kind:'boost',why:'About '+Math.round(lack[i])+' dB less energy than expected around '+f+' Hz. The sound may feel '+zone(TOO_LITTLE,f)+'.'});
  for(let j=Math.max(0,i-5);j<Math.min(41,i+6);j++)lack[j]=0}
 const hp=HPF[name];if(hp){let lo=0,mid=0;for(let i=0;i<pw.length;i++){if(freqs[i]>=25&&freqs[i]<hp*.7)lo+=pw[i];if(freqs[i]>=250&&freqs[i]<1000)mid+=pw[i]}
  const ratio=10*Math.log10(lo/Math.max(mid,1e-12)+1e-12);
  if(ratio>-25)out.push({f:hp,g:0,q:.7,kind:'hpf',why:'There is a lot of energy below '+hp+' Hz ('+Math.round(ratio)+' dB compared with the mids). That is usually rumble or handling noise.'})}
 return out}
/* ---- loudness (ITU-R BS.1770-4 / EBU R128) and true peak ---- */
const LD=(function(){
 let rate=48000,hop=4800,stereo=false,B1,B2,pend,st,tail,z,hc=new Float64Array(800),hs=new Float64Array(800),tp=0,secs=0;
 const i0=x=>{let s=1,t=1;for(let k=1;k<40;k++){t*=(x/(2*k))*(x/(2*k));s+=t}return s},KER=new Float64Array(97);
 for(let n=-48;n<=48;n++){const x=n/4,sinc=n==0?1:Math.sin(Math.PI*x)/(Math.PI*x),t=n/48;KER[n+48]=sinc*i0(8*Math.sqrt(Math.max(0,1-t*t)))/i0(8)}
 function coefs(r){const f0=1681.974450955533,G=3.999843853973347,Q=.7071752369554196,K=Math.tan(Math.PI*f0/r),Vh=Math.pow(10,G/20),Vb=Math.pow(Vh,.4996667741545416),a0=1+K/Q+K*K;
  B1={b:[(Vh+Vb*K/Q+K*K)/a0,2*(K*K-Vh)/a0,(Vh-Vb*K/Q+K*K)/a0],a:[1,2*(K*K-1)/a0,(1-K/Q+K*K)/a0]};
  const g0=38.13547087602444,q2=.5003270373238773,k2=Math.tan(Math.PI*g0/r),c0=1+k2/q2+k2*k2;B2={b:[1,-2,1],a:[1,2*(k2*k2-1)/c0,(1-k2/q2+k2*k2)/c0]}}
 function reset(s){if(s!==undefined)stereo=s;const n=stereo?2:1;pend=Array.from({length:n},()=>[]);st=Array.from({length:n},()=>[0,0,0,0]);tail=Array.from({length:n},()=>new Float64Array(24));z=[];hc.fill(0);hs.fill(0);tp=0;secs=0}
 function setRate(r){rate=r;hop=Math.round(r*.1);coefs(r);reset()}
 const bq=(c,s,o,x)=>{const y=c.b[0]*x+s[o];s[o]=c.b[1]*x-c.a[1]*y+s[o+1];s[o+1]=c.b[2]*x-c.a[2]*y;return y};
 function doHop(){let e=0;for(let c=0;c<pend.length;c++){const x=pend[c].splice(0,hop),s=st[c];let sum=0;
   for(let i=0;i<x.length;i++){const y=bq(B2,s,2,bq(B1,s,0,x[i]));sum+=y*y}e+=sum/x.length;
   const seg=new Float64Array(tail[c].length+x.length);seg.set(tail[c]);seg.set(x,tail[c].length);
   for(let i=12;i<seg.length-12;i++)for(let p=0;p<4;p++){let v=0;for(let j=-12;j<=12;j++){const n=4*j+p;if(n<-48||n>48)continue;v+=seg[i-j]*KER[n+48]}if(Math.abs(v)>tp)tp=Math.abs(v)}
   for(let i=0;i<x.length;i++)if(Math.abs(x[i])>tp)tp=Math.abs(x[i]);tail[c]=seg.slice(seg.length-24)}
  z.push(e);secs+=hop/rate;if(z.length>30)z.shift();
  if(z.length>=4){const ms=(z[z.length-1]+z[z.length-2]+z[z.length-3]+z[z.length-4])/4,l=-.691+10*Math.log10(ms+1e-18);if(l>-70){const k=Math.min(799,Math.floor((l+70)*10));hc[k]++;hs[k]+=ms}}}
 function feed(L,R){const s=!!R&&R.length>0;if(s!==stereo)reset(s);const xs=s?[L,R]:[L],n=Math.min(...xs.map(x=>x.length));xs.forEach((x,c)=>{for(let i=x.length-n;i<x.length;i++)pend[c].push(x[i])});while(pend[0].length>=hop)doHop()}
 const lu=ms=>Math.round((-.691+10*Math.log10(ms+1e-18))*10)/10,mean=a=>a.reduce((p,q)=>p+q,0)/a.length;
 function values(){const m=z.length>=4?lu(mean(z.slice(-4))):null,s=z.length>=30?lu(mean(z)):null;let i=null,hcs=0,hss=0;for(let k=0;k<800;k++){hcs+=hc[k];hss+=hs[k]}
  if(hcs>0){const thr=-.691+10*Math.log10(hss/hcs+1e-18)-10,k0=Math.max(0,Math.ceil((thr+70)*10));let c=0,e=0;for(let k=k0;k<800;k++){c+=hc[k];e+=hs[k]}if(c>0)i=lu(e/c)}
  return{stereo,m,s,i,tp:tp>0?Math.round(20*Math.log10(tp+1e-9)*10)/10:null,secs:Math.round(secs*10)/10}}
 setRate(48000);
 return{feed,reset,setRate,values}})();
const corrOf=(a,b)=>{const n=Math.min(a.length,b.length,4800);if(n<480)return null;let ab=0,aa=0,bb=0;for(let i=1;i<=n;i++){const x=a[a.length-i],y=b[b.length-i];ab+=x*y;aa+=x*x;bb+=y*y}const d=Math.sqrt(aa*bb);return d>1e-9?Math.round(ab/d*100)/100:null};
/* ---- the "server" the page talks to ---- */
const NO=()=>{throw new Error('This phone version has no mixer, so this is only in the Mac app.')};
const roomIdle={state:'idle',left:0,result:null,error:null,cancel:false};
function lrLevels(){if(!on||Lb.length<480)return null;const lv=x=>{let s=0,n=Math.min(14400,x.length);for(let i=x.length-n;i<x.length;i++)s+=x[i]*x[i];let p=0;for(let i=Math.max(0,x.length-4800);i<x.length;i++){const v=Math.abs(x[i]);if(v>p)p=v}
 return{rms:Math.round(20*Math.log10(Math.sqrt(s/n)+1e-6)*10)/10,peak:Math.round(20*Math.log10(p+1e-6)*10)/10}};
 const st=!!Rb&&Rb.length>=480;return{stereo:st,corr:st?corrOf(Lb,Rb):null,l:lv(Lb),r:st?lv(Rb):null}}
function live(d){const [db,ring]=analyse();logRing(ring);try{scan(db,ring,d.target)}catch(e){}
 const m=Array(16).fill(null);if(on){let sq=0;for(let i=NL-4800;i<NL;i++)sq+=buf[i]*buf[i];m[0]=Math.round(20*Math.log10(Math.sqrt(sq/4800)+1e-6)*10)/10}
 const out={ok:true,mic:true,micon:on,room:roomIdle,meters:m,lr:lrLevels(),loud:on?LD.values():null,ringlog:ringList(),issues:issueList(),eq:GRID.map(()=>0),eqon:false,bands:[],avg:[],target:[],bars:[]};
 if(avg&&on){const a=toGrid(avg.map(v=>v+DISP));out.avg=r1(a);out.target=r1(targetCurve(TARGETS[d.target]?d.target:'vocal',a));out.bars=bands('avg');out.barslive=bands('live');out.levels=levels()}
 out.cal={offset:cal.offset,limit:cal.limit,on:cal.offset!=null,mic:!!cal.mic,avgtau:AVG_TAU,livetau:LIVE_TAU};return out}
const ROUTES={
 devices:()=>({devices:[]}),outdevs:()=>({devices:[]}),select:()=>({}),listen:()=>{throw new Error('Press the microphone button first.')},micmac:NO,
 reset:()=>{resetState();return{}},cal:d=>{setCal(d);return{}},avgtime:d=>{AVG_TAU=Math.max(0,+d.tau);S.avgP=S.avgL=null;cache[0]=0;return{}},liveresp:d=>{LIVE_TAU=Math.max(.05,+d.tau||.125);return{}},
 state:()=>{const [db,ring]=analyse();return{strips:[{id:'ch01',name:'Microphone',fader:.75,on:1,eq:[]}],ring,spectrum:r1(toGrid(S.live?liveDb():db))}},
 live,suggest:d=>({cuts:advise(d.target)}),preview:()=>({curve:GRID.map(()=>0)}),
 ringmode:d=>{RING_DB=d.on?14:22;track={};ringlog={};session=Date.now();return{}},
 issuesclear:()=>{issues={};ist.t0=Date.now()/1000;ist.hits={};return{}},
 micstop:()=>{on=false;return{}},
 pcm:d=>{const bin=atob(d.pcm),n=bin.length>>1;const rate=+d.rate||48000;if(Math.abs(rate-RATE)>1)setRate(rate);
  const now=Date.now(),fresh=!on||now-pcmT>2000;pcmT=now;
  if(fresh){buf=new Float64Array(NL);ist.rms=[];ist.hits={};ist.last=0;resetState()}
  const x=new Float64Array(n);for(let i=0;i<n;i++){let v=bin.charCodeAt(2*i)|(bin.charCodeAt(2*i+1)<<8);if(v&32768)v-=65536;x[i]=v/32768}
  if(n>=NL)buf.set(x.subarray(n-NL));else{buf.copyWithin(0,n);buf.set(x,NL-n)}
  const app=(old,add)=>{const o=new Float64Array(Math.min(14400,old.length+add.length)),k=o.length;const all=new Float64Array(old.length+add.length);all.set(old);all.set(add,old.length);o.set(all.subarray(all.length-k));return o};
  if(fresh){Lb=new Float64Array(0);Rb=null}Lb=app(Lb,x);
  if(d.pcm2){const b2=atob(d.pcm2),y=new Float64Array(b2.length>>1);for(let i=0;i<y.length;i++){let v=b2.charCodeAt(2*i)|(b2.charCodeAt(2*i+1)<<8);if(v&32768)v-=65536;y[i]=v/32768}Rb=app(Rb||new Float64Array(0),y)}else Rb=null;
  try{LD.feed(x,d.pcm2&&Rb?Rb.subarray(Rb.length-Math.min(Rb.length,x.length)):null)}catch(e){}
  on=true;return{}},
 gain:NO,gainset:NO,inspect:NO,noise:NO,roomstart:NO,roomstop:NO,applycuts:NO,undo2:NO,save:NO,saved:()=>({names:[]}),view:NO,compare:NO,applysaved:NO,export:NO};
const realFetch=window.fetch?window.fetch.bind(window):null;
window.fetch=function(url,opts){const u=String(url);if(u.indexOf('/api/')<0)return realFetch(url,opts);
 const name=u.replace(/^.*\/api\//,'');let body={};try{body=opts&&opts.body?JSON.parse(opts.body):{}}catch(e){}
 let out;try{out=ROUTES[name]?ROUTES[name](body):{}}catch(e){out={error:e.message}}
 return Promise.resolve({ok:true,json:()=>Promise.resolve(out)})};
window.SC_PHONE=true;
})();
