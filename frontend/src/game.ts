import { api, escapeHtml } from "./api";
import type { FeedbackKind, FeedbackReport, GameState, LeaderboardRow, LevelDef, PlayerRecord, ProgressStore, ScorePayload, ShopItem, World } from "./types";
import { genWeekly, isoWeekKey } from "./weekly";
import "./types";

function mustEl<T extends HTMLElement>(id: string): T {
  const node = document.getElementById(id);
  if (!node) throw new Error("Missing #" + id);
  return node as T;
}

/* ================= ECHO LINES ================= */
const cv=mustEl<HTMLCanvasElement>('c');
const ctxMaybe=cv.getContext('2d');
if(!ctxMaybe)throw new Error('Canvas unsupported');
const ctx=ctxMaybe;
let W=0,H=0;
function resize(){const d=Math.min(window.devicePixelRatio||1,2);W=innerWidth;H=innerHeight;
  cv.width=W*d;cv.height=H*d;cv.style.width=W+'px';cv.style.height=H+'px';ctx.setTransform(d,0,0,d,0,0);
  if(cur&&(state==='play'||state==='dead'||state==='win'))layout();}
cv.addEventListener('contextmenu',e=>e.preventDefault());

/* ---------- save / names / leaderboard ---------- */
const NAME_STORE='echolines.player';
let store: ProgressStore={stars:{},daily:{},weekly:{}};
let currentPlayer: PlayerRecord|null=null;
const gateEl=mustEl<HTMLElement>('gate');
const boardEl=mustEl<HTMLElement>('board');
const nameInput=mustEl<HTMLInputElement>('playerName');
const gateError=mustEl<HTMLElement>('gateError');
const boardList=mustEl<HTMLOListElement>('boardList');
const boardEmpty=mustEl<HTMLElement>('boardEmpty');
const feedbackEl=mustEl<HTMLElement>('feedback');
const feedbackBtn=mustEl<HTMLButtonElement>('feedbackBtn');
const feedbackForm=mustEl<HTMLFormElement>('feedbackForm');
const feedbackMessage=mustEl<HTMLTextAreaElement>('feedbackMessage');
const feedbackStatus=mustEl<HTMLElement>('feedbackStatus');
const shopEl=mustEl<HTMLElement>('shop');
const shopBalance=mustEl<HTMLElement>('shopBalance');
const shopColors=mustEl<HTMLElement>('shopColors');
const shopShapes=mustEl<HTMLElement>('shopShapes');
const shopStatus=mustEl<HTMLElement>('shopStatus');
let lastEchoesAwarded=0;
let overlayGuardUntil=0;
function overlayOpen(){return !gateEl.hidden||!boardEl.hidden||!feedbackEl.hidden||!shopEl.hidden;}
function guardOverlayClick(){overlayGuardUntil=performance.now()+450;}
function overlayClickGuarded(){return performance.now()<overlayGuardUntil;}
function syncFeedbackButton(){feedbackBtn.hidden=!currentPlayer||overlayOpen();}
function save(){try{localStorage.setItem(NAME_STORE,JSON.stringify({id:currentPlayer&&currentPlayer.id,name:currentPlayer&&currentPlayer.name}))}catch(e){}}
function totalStars(){return Object.values(store.stars).reduce((a,b)=>a+(Number(b)||0),0)}
function applyPlayer(p: PlayerRecord){
  currentPlayer=p;
  store.stars=p.stars||{};
  store.daily=p.daily||{};
  store.weekly=p.weekly||{};
  if(!currentPlayer.cosmetics)currentPlayer.cosmetics={color:'world',shape:'circle',owned:['world','circle']};
  if(typeof currentPlayer.echoes!=='number')currentPlayer.echoes=0;
  save();
}
async function submitName(name: string){
  const player=await api<PlayerRecord>('/api/players',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name})});
  applyPlayer(player);
  gateEl.hidden=true;
  gateError.textContent='';
  syncFeedbackButton();
}
async function submitScore(payload: ScorePayload){
  if(!currentPlayer)return;
  try{
    const player=await api<PlayerRecord>('/api/scores',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(Object.assign({playerId:currentPlayer.id},payload))});
    applyPlayer(player);
    lastEchoesAwarded=player.echoesAwarded||0;
  }catch(e){}
}
async function openLeaderboard(){
  guardOverlayClick();
  boardEl.hidden=false;
  boardList.innerHTML='';
  boardEmpty.hidden=true;
  try{
    const data=await api<{players:LeaderboardRow[]}>('/api/leaderboard');
    const rows=data.players||[];
    if(!rows.length){boardEmpty.hidden=false;return;}
    for(const row of rows){
      const li=document.createElement('li');
      li.innerHTML='<span><span class="rank">'+row.rank+'</span> '+escapeHtml(row.name)+'</span>'+
        '<span>'+(row.completionSeconds==null?'no time':row.completionSeconds.toFixed(1)+'s')+' · ★ '+row.totalStars+'</span>';
      boardList.appendChild(li);
    }
  }catch(e){
    boardEmpty.hidden=false;
    boardEmpty.textContent=e instanceof Error?e.message:'Leaderboard unavailable.';
  }
}
function switchPlayer(){
  currentPlayer=null;store={stars:{},daily:{},weekly:{}};
  boardEl.hidden=true;feedbackEl.hidden=true;shopEl.hidden=true;gateEl.hidden=false;state='menu';
  syncFeedbackButton();
  nameInput.focus();
}
function cosmeticHue(fallback: number){
  const color=currentPlayer?.cosmetics?.color||'world';
  const hues: Record<string, number>={cyan:190,gold:45,rose:330,lime:120,violet:280};
  return color!=='world'&&hues[color]!=null?hues[color]:fallback;
}
function traceSpark(x: number,y: number,r: number,shape: string){
  ctx.beginPath();
  if(shape==='square'){ctx.rect(x-r*0.72,y-r*0.72,r*1.44,r*1.44);return;}
  if(shape==='diamond'){ctx.moveTo(x,y-r);ctx.lineTo(x+r,y);ctx.lineTo(x,y+r);ctx.lineTo(x-r,y);ctx.closePath();return;}
  if(shape==='ring'){ctx.arc(x,y,r,0,Math.PI*2);ctx.arc(x,y,r*0.42,0,Math.PI*2,true);return;}
  if(shape==='star'){
    for(let i=0;i<10;i++){
      const ang=-Math.PI/2+i*Math.PI/5,rad=i%2===0?r:r*0.45;
      const px=x+Math.cos(ang)*rad,py=y+Math.sin(ang)*rad;
      if(i===0)ctx.moveTo(px,py);else ctx.lineTo(px,py);
    }
    ctx.closePath();return;
  }
  ctx.arc(x,y,r,0,7);
}
function renderShopItems(items: ShopItem[], slot: 'color'|'shape', host: HTMLElement){
  host.innerHTML='';
  const owned=new Set(currentPlayer?.cosmetics?.owned||[]);
  const equipped=slot==='color'?currentPlayer?.cosmetics?.color:currentPlayer?.cosmetics?.shape;
  for(const item of items.filter(row=>row.slot===slot)){
    const button=document.createElement('button');
    button.type='button';
    const have=owned.has(item.id)||item.cost===0;
    button.textContent=have?(item.id===equipped?item.name+' · on':item.name):item.name+' · '+item.cost;
    if(have)button.classList.add('owned');
    if(item.id===equipped)button.classList.add('equipped');
    button.addEventListener('click',()=>{void chooseCosmetic(item,have);});
    host.appendChild(button);
  }
}
async function openShop(){
  if(!currentPlayer)return;
  guardOverlayClick();
  shopEl.hidden=false;
  shopStatus.textContent='';
  shopStatus.classList.remove('ok');
  shopBalance.textContent=(currentPlayer.echoes||0)+' echoes';
  syncFeedbackButton();
  try{
    const data=await api<{items:ShopItem[]}>('/api/shop');
    renderShopItems(data.items||[],'color',shopColors);
    renderShopItems(data.items||[],'shape',shopShapes);
  }catch(err){
    shopStatus.textContent=err instanceof Error?err.message:'Shop unavailable.';
  }
}
function closeShop(){
  shopEl.hidden=true;
  syncFeedbackButton();
}
async function chooseCosmetic(item: ShopItem, owned: boolean){
  if(!currentPlayer||overlayClickGuarded())return;
  shopStatus.textContent='';
  shopStatus.classList.remove('ok');
  try{
    if(!owned){
      const bought=await api<PlayerRecord>('/api/shop/buy',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({playerId:currentPlayer.id,itemId:item.id})});
      applyPlayer(bought);
    }
    const body=item.slot==='color'
      ?{playerId:currentPlayer.id,color:item.id}
      :{playerId:currentPlayer.id,shape:item.id};
    const equipped=await api<PlayerRecord>('/api/shop/equip',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify(body)});
    applyPlayer(equipped);
    await openShop();
    shopStatus.classList.add('ok');
    shopStatus.textContent=item.name+' equipped.';
  }catch(err){
    shopStatus.textContent=err instanceof Error?err.message:'Could not update the shop.';
  }
}
function openFeedback(){
  if(!currentPlayer)return;
  guardOverlayClick();
  feedbackEl.hidden=false;
  feedbackStatus.textContent='';
  feedbackStatus.classList.remove('ok');
  feedbackMessage.value='';
  const bug=feedbackForm.querySelector<HTMLInputElement>('input[value="bug"]');
  if(bug)bug.checked=true;
  syncFeedbackButton();
  feedbackMessage.focus();
}
function closeFeedback(){
  feedbackEl.hidden=true;
  syncFeedbackButton();
}
async function submitFeedback(kind: FeedbackKind, message: string){
  if(!currentPlayer)throw new Error('Enter your player name before sending feedback.');
  return api<FeedbackReport>('/api/feedback',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({playerId:currentPlayer.id,kind,message})
  });
}
mustEl<HTMLFormElement>('nameForm').addEventListener('submit',async e=>{
  e.preventDefault();
  gateError.textContent='';
  try{await submitName(nameInput.value);}
  catch(err){gateError.textContent=err instanceof Error?err.message:'Enter a valid player name.';}
});
mustEl<HTMLButtonElement>('boardClose').addEventListener('click',()=>{if(overlayClickGuarded())return;boardEl.hidden=true;syncFeedbackButton();});
mustEl<HTMLButtonElement>('shopClose').addEventListener('click',()=>{if(overlayClickGuarded())return;closeShop();});
feedbackBtn.addEventListener('click',()=>{openFeedback();});
mustEl<HTMLButtonElement>('feedbackClose').addEventListener('click',()=>{if(overlayClickGuarded())return;closeFeedback();});
feedbackForm.addEventListener('submit',async e=>{
  e.preventDefault();
  feedbackStatus.textContent='';
  feedbackStatus.classList.remove('ok');
  const kindInput=feedbackForm.querySelector<HTMLInputElement>('input[name="feedbackKind"]:checked');
  const kind=(kindInput&&kindInput.value==='issue'?'issue':'bug') as FeedbackKind;
  try{
    const report=await submitFeedback(kind,feedbackMessage.value);
    feedbackStatus.classList.add('ok');
    feedbackStatus.textContent='Report saved. Status: '+report.status+'.';
    feedbackMessage.value='';
  }catch(err){
    feedbackStatus.textContent=err instanceof Error?err.message:'Could not send feedback.';
  }
});
try{
  const remembered=JSON.parse(localStorage.getItem(NAME_STORE)||'null');
  if(remembered&&remembered.name)nameInput.value=remembered.name;
}catch(e){}

/* ---------- audio ---------- */
let AC: AudioContext|null=null,master: GainNode|null=null,humGain: GainNode|null=null,humPan: StereoPannerNode|null=null;
// a looping, silent <audio> element: playing it inside a tap moves iPhones into "media playback" mode,
// so the game is heard even with the ring/silent switch on silent
let unlockEl: HTMLAudioElement|null=null;
function silentWav(){const n=800,b=new Uint8Array(44+n),v=new DataView(b.buffer);let o=0;
  const str=t=>{for(const ch of t)b[o++]=ch.charCodeAt(0)},u32=x=>{v.setUint32(o,x,true);o+=4},u16=x=>{v.setUint16(o,x,true);o+=2};
  str('RIFF');u32(36+n);str('WAVEfmt ');u32(16);u16(1);u16(1);u32(8000);u32(8000);u16(1);u16(8);str('data');u32(n);
  b.fill(128,44);let bin='';for(const x of b)bin+=String.fromCharCode(x);return 'data:audio/wav;base64,'+btoa(bin);}
function audioInit(e){
  const gesture=e&&e.isTrusted&&e.type!=='pointerdown';
  try{if(navigator.audioSession)navigator.audioSession.type='playback';}catch(err){}
  if(gesture&&!unlockEl){try{unlockEl=new Audio(silentWav());unlockEl.loop=true;unlockEl.setAttribute('playsinline','');
    const pr=unlockEl.play();if(pr)pr.catch(()=>{unlockEl=null;});}catch(err){unlockEl=null;}}
  if(AC){if(AC.state!=='running')AC.resume().catch(()=>{});return;}
  if(!gesture&&e)return; // create the context only inside a real tap/click/key, never on touch-down
  try{const Ctor=window.AudioContext||window.webkitAudioContext;if(!Ctor)return;AC=new Ctor();}catch(err){AC=null;return;}
  if(!AC)return;
  if(AC.state!=='running')AC.resume().catch(()=>{});
  master=AC.createGain();master.gain.value=0.6;master.connect(AC.destination);
  // hazard hum: low drone with tremolo, panned toward the nearest creature
  const o=AC.createOscillator();o.type='sine';o.frequency.value=46;
  const lfo=AC.createOscillator();lfo.frequency.value=4.7;
  const lg=AC.createGain();lg.gain.value=7;lfo.connect(lg);lg.connect(o.frequency);lfo.start();
  humGain=AC.createGain();humGain.gain.value=0;
  if(AC.createStereoPanner){humPan=AC.createStereoPanner();o.connect(humPan);humPan.connect(humGain);}
  else o.connect(humGain);
  humGain.connect(master);o.start();
  // ambient bed: two detuned low tones through a slowly breathing filter
  const amb=AC.createGain();amb.gain.value=0.07;
  const lp=AC.createBiquadFilter();lp.type='lowpass';lp.frequency.value=380;lp.Q.value=4;
  const flfo=AC.createOscillator();flfo.frequency.value=0.07;
  const fg=AC.createGain();fg.gain.value=220;flfo.connect(fg);fg.connect(lp.frequency);flfo.start();
  for(const [f,t] of [[55,'triangle'],[55.4,'sawtooth'],[82.4,'triangle']] as [number, OscillatorType][]){
    const a=AC.createOscillator();a.type=t;a.frequency.value=f;a.connect(lp);a.start();}
  lp.connect(amb);amb.connect(master);
  // iOS unlock: play one silent frame inside the gesture
  const sb=AC.createBufferSource();sb.buffer=AC.createBuffer(1,1,22050);sb.connect(AC.destination);sb.start(0);
}
// browsers only allow sound after a real gesture; touchend/click count on phones, pointerdown alone may not
for(const ev of ['pointerup','touchend','click','keydown'])addEventListener(ev,audioInit,{passive:true});
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&AC&&AC.state!=='running')AC.resume().catch(()=>{});});
function note(f0: number,f1: number,t0: number,dur: number,vol: number,type?: OscillatorType){
  if(!AC||!master)return;const t=AC.currentTime+t0;
  const o=AC.createOscillator(),g=AC.createGain();
  o.type=type||'sine';o.frequency.setValueAtTime(f0,t);
  o.frequency.exponentialRampToValueAtTime(Math.max(f1,1),t+dur);
  g.gain.setValueAtTime(vol,t);g.gain.exponentialRampToValueAtTime(0.0001,t+dur);
  o.connect(g);g.connect(master);o.start(t);o.stop(t+dur+0.05);
}
function sPing(){note(920,110,0,0.7,0.5);note(1380,165,0.02,0.5,0.18,'triangle');}
function sThud(){note(95,55,0,0.18,0.35,'square');}
function sCrash(){
  if(!AC||!master)return;
  const t=AC.currentTime,len=Math.floor(AC.sampleRate*0.4),buf=AC.createBuffer(1,len,AC.sampleRate),d=buf.getChannelData(0);
  for(let i=0;i<len;i++)d[i]=(Math.random()*2-1)*Math.pow(1-i/len,2);
  const s=AC.createBufferSource(),g=AC.createGain(),f=AC.createBiquadFilter();
  f.type='lowpass';f.frequency.setValueAtTime(3000,t);f.frequency.exponentialRampToValueAtTime(120,t+0.4);
  g.gain.value=0.7;s.buffer=buf;s.connect(f);f.connect(g);g.connect(master);s.start(t);
  note(160,40,0,0.5,0.5,'sawtooth');
}
function sWin(){note(392,392,0,0.15,0.3);note(523,523,0.13,0.15,0.3);note(784,784,0.26,0.5,0.35);note(1568,1568,0.26,0.6,0.12,'triangle');}

/* ---------- worlds & levels ---------- */
const WORLDS: World[]=[
  {name:'THE CAVES',hue:168},
  {name:'THE FLOODED CITY',hue:198},
  {name:'THE CLOCK TOWER',hue:38},
  {name:'THE DEEP TRENCH',hue:228},
  {name:'THE MIRROR',hue:282},
];
/* # wall  . floor  S start  E exit  H creature  X shifting wall  L fake wall  D invisible death */
const LEVELS: LevelDef[]=[
 {name:'First Light',w:0,pings:3,grid:[
  "#########","#S#.....#","#.#.###.#","#...#E#.#","#.###.#.#","#.....#.#","#########"]},
 {name:'The Deepening',w:0,pings:3,grid:[
  "###########","#S..#.....#","#.#.#.###.#","#.#...#E#.#","#.#.###.#.#","#...#...#.#","###.#.###.#","#.....#.H.#","###########"]},
 {name:'Drowned Plaza',w:1,pings:3,grid:[
  "#############","#S....#.....#","#.#.......#.#","#...X.X.X...#","#.#.......#.#","#...X.X.X...#","#.#.......#.#","#.....E.....#","#############"]},
 {name:'The False Wall',w:1,pings:2,grid:[
  "###########","#S..#..H..#","#.#.#.#L#.#","#.#...#E#.#","#.#.#L#.#.#","#...#...#.#","###.#.#L#.#","#.....#.H.#","###########"]},
 {name:'Clockwork',w:2,pings:2,grid:[
  "#############","#S....#..H..#","#.#.......#.#","#.H.#.#.#...#","#.#.......#.#","#...#.#.#.H.#","#.#.......#.#","#.....E.....#","#############"]},
 {name:'Escape Wheel',w:2,pings:2,grid:[
  "###########","#S..#..H..#","#.#.X.###.#","#.#...#E#.#","#.#.###.#.#","#...#...#.#","###X#.###.#","#.....#.H.#","###########"]},
 {name:'The Trench',w:3,pings:2,grid:[
  "#############","#S....#.....#","#.#.......#.#","#...#D#D#...#","#.#.......#.#","#...#D#D#...#","#.#.......#.#","#.....E.....#","#############"]},
 {name:'Pressure',w:3,pings:2,grid:[
  "###########","#S..#..H..#","#.#.X.###.#","#.#D..#E#.#","#.#.#L#.#.#","#.D.#...#.#","###.#.###.#","#.....#.H.#","###########"]},
 {name:'Silver Mirror',w:4,pings:2,mirror:true,grid:[
  "###########","#S..#.....#","#.#.#.###.#","#.#H..#E#.#","#.#.###.#.#","#...#...#.#","###.#.###.#","#.....#.H.#","###########"]},
 {name:'The Last Echo',w:4,pings:1,mirror:true,grid:[
  "#############","#S....#..H..#","#.#.......#.#","#...X.X.X...#","#.#.......#.#","#...#D#D#.H.#","#.#.......#.#","#.....E.....#","#############"]},
];

/* ---------- daily echo (seeded maze) ---------- */
function mulberry32(a){return function(){a|=0;a=a+0x6D2B79F5|0;let t=Math.imul(a^a>>>15,1|a);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296}}
function todayKey(){const d=new Date();return d.getFullYear()+'-'+String(d.getMonth()+1).padStart(2,'0')+'-'+String(d.getDate()).padStart(2,'0')}
function genDaily(){
  const key=todayKey();let seed=0;for(const ch of key)seed=(seed*31+ch.charCodeAt(0))|0;
  const rnd=mulberry32(seed),CW=13,CH=11;
  const g=Array.from({length:CH},()=>Array(CW).fill('#'));
  const stack=[[1,1]];g[1][1]='.';
  while(stack.length){
    const [r,c]=stack[stack.length-1];
    const dirs=[[0,2],[0,-2],[2,0],[-2,0]];
    for(let i=dirs.length-1;i>0;i--){const j=Math.floor(rnd()*(i+1));[dirs[i],dirs[j]]=[dirs[j],dirs[i]];}
    let moved=false;
    for(const [dr,dc] of dirs){const nr=r+dr,nc=c+dc;
      if(nr>0&&nr<CH-1&&nc>0&&nc<CW-1&&g[nr][nc]==='#'){g[nr][nc]='.';g[r+dr/2][c+dc/2]='.';stack.push([nr,nc]);moved=true;break;}}
    if(!moved)stack.pop();
  }
  g[1][1]='S';g[CH-2][CW-2]='E';
  // two creatures on random floor cells far from the start
  const floors: [number, number][]=[];for(let r=1;r<CH-1;r++)for(let c=1;c<CW-1;c++)if(g[r][c]==='.'&&(r+c)>8)floors.push([r,c]);
  for(let i=0;i<2&&floors.length;i++){const j=Math.floor(rnd()*floors.length);const [r,c]=floors.splice(j,1)[0];g[r][c]='H';}
  return{name:'Daily Echo · '+key,w:Math.floor(rnd()*5),pings:1,daily:true,grid:g.map(row=>row.join(''))};
}

/* ---------- game state ---------- */
let state: GameState='menu';           // menu | levels | play | dead | win
let cur: LevelDef|null=null,grid: string[][]|null=null,rows=0,cols=0,lit: Float32Array|null=null;
let player={x:1.5,y:1.5},hazards: {x:number,y:number}[]=[],xOn=false,pingsLeft=0,pingsUsed=0;
let rings: {x:number,y:number,r:number,max:number}[]=[],particles: {x:number,y:number,vx:number,vy:number,life:number,col:string}[]=[],trail: {x:number,y:number,t:number}[]=[],pingGlow=0,startT=0,endT=0,deadT=0,winStars=0,winTime=0;
let cs=32,ox=0,oy=0,toast: {text:string,t:number}|null=null,shake=0,deathCause='wall';
const keys: Record<string, boolean>={};

function hasChar(ch: string){if(!grid)return false;for(const row of grid)if(row.includes(ch))return true;return false;}
function chAt(x: number,y: number){const c=Math.floor(x),r=Math.floor(y);
  if(!grid||r<0||r>=rows||c<0||c>=cols)return'#';return grid[r][c];}
function solidAt(x,y){const ch=chAt(x,y);return ch==='#'||(ch==='X'&&xOn);}
function deadlyAt(x,y){return chAt(x,y)==='D';}

function layout(){
  const top=72,availH=H-top-24;
  cs=Math.min((W-24)/cols,availH/rows);
  ox=(W-cs*cols)/2;oy=top+(availH-cs*rows)/2;
}
function loadLevel(def: LevelDef){
  cur=def;rows=def.grid.length;cols=def.grid[0].length;
  grid=def.grid.map(r=>r.split(''));
  lit=new Float32Array(rows*cols);
  hazards=[];xOn=false;rings=[];particles=[];trail=[];pingGlow=0;
  pingsLeft=def.pings;pingsUsed=0;
  for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){const ch=grid[r][c];
    if(ch==='S'){player={x:c+0.5,y:r+0.5};grid[r][c]='.';}
    if(ch==='H'){hazards.push({x:c+0.5,y:r+0.5});grid[r][c]='.';}
  }
  layout();
  startT=performance.now()/1000;state='play';
  toast={text:'WORLD '+(def.w+1)+' — '+WORLDS[def.w].name,t:0};
  window.claude?.hot?.snapshot?.(()=>({lvl:def.weekly?'weekly':def.daily?'daily':LEVELS.indexOf(def)}));
}
function doPing(){
  if(pingsLeft<=0){sThud();shake=6;return;}
  pingsLeft--;pingsUsed++;sPing();
  rings.push({x:player.x,y:player.y,r:0,max:Math.hypot(cols,rows)+1});
  pingGlow=1.4;
  if(hasChar('X'))xOn=!xOn;
}
function die(cause){
  if(state!=='play')return;
  state='dead';deadT=performance.now()/1000;deathCause=cause;
  sCrash();shake=14;try{navigator.vibrate&&navigator.vibrate([60,40,80]);}catch(e){}
  for(let i=0;i<70;i++){const a=Math.random()*Math.PI*2,s=1+Math.random()*7;
    particles.push({x:player.x,y:player.y,vx:Math.cos(a)*s,vy:Math.sin(a)*s,life:0.6+Math.random()*0.8,
      col:cause==='void'?'0,255,140':cause==='creature'?'255,60,160':'160,230,255'});}
}
function winLevel(){
  if(state!=='play')return;
  state='win';endT=performance.now()/1000;winTime=endT-startT;sWin();
  try{navigator.vibrate&&navigator.vibrate(30);}catch(e){}
  winStars=pingsUsed<=1?3:pingsUsed<=2?2:1;
  if(!cur)return;
  lastEchoesAwarded=0;
  if(cur.weekly){const k=isoWeekKey();if(!store.weekly[k]||winStars>store.weekly[k])store.weekly[k]=winStars;save();
    submitScore({kind:'weekly',week:k,stars:winStars,pingsUsed,timeSeconds:winTime});}
  else if(cur.daily){const k=todayKey();if(!store.daily[k]||winStars>store.daily[k])store.daily[k]=winStars;save();
    submitScore({kind:'daily',day:k,stars:winStars,pingsUsed,timeSeconds:winTime});}
  else{const i=LEVELS.indexOf(cur);store.stars[String(i)]=Math.max(Number(store.stars[String(i)])||0,winStars);save();
    submitScore({kind:'campaign',level:i,stars:winStars,pingsUsed,timeSeconds:winTime});}
}

/* ---------- input ---------- */
const ptr={down:false,moved:false,x:0,y:0,sx:0,sy:0,t0:0};
let ui: {x:number,y:number,w:number,h:number,cb:()=>void}[]=[];
cv.addEventListener('pointerdown',e=>{if(overlayOpen()||!currentPlayer)return;audioInit(e);
  ptr.down=true;ptr.moved=false;ptr.x=ptr.sx=e.clientX;ptr.y=ptr.sy=e.clientY;ptr.t0=performance.now()/1000;
  try{cv.setPointerCapture(e.pointerId);}catch(err){}e.preventDefault();});
cv.addEventListener('pointermove',e=>{if(!ptr.down)return;ptr.x=e.clientX;ptr.y=e.clientY;
  if(Math.hypot(ptr.x-ptr.sx,ptr.y-ptr.sy)>14)ptr.moved=true;e.preventDefault();});
addEventListener('pointerup',()=>{if(!ptr.down)return;ptr.down=false;
  const quick=performance.now()/1000-ptr.t0<0.4;
  if(!ptr.moved&&quick)handleTap(ptr.x,ptr.y);});
addEventListener('pointercancel',()=>{ptr.down=false;});
addEventListener('keydown',e=>{
  if(overlayOpen()||!currentPlayer)return;
  audioInit(e);keys[e.key.toLowerCase()]=true;
  if(e.key===' '){e.preventDefault();handleTap(-999,-999);}});
addEventListener('keyup',e=>{keys[e.key.toLowerCase()]=false;});

function handleTap(x,y){
  if(overlayOpen()||!currentPlayer)return;
  for(let i=ui.length-1;i>=0;i--){const b=ui[i];
    if(x>=b.x&&x<=b.x+b.w&&y>=b.y&&y<=b.y+b.h){b.cb();return;}}
  if(state==='play')doPing();
  else if(state==='dead'&&cur&&performance.now()/1000-deadT>0.8)loadLevel(cur);
}

/* ---------- update ---------- */
let lastT=performance.now()/1000;
function frame(){
  const now=performance.now()/1000;const dt=Math.min(now-lastT,0.05);lastT=now;
  update(dt,now);render(now);requestAnimationFrame(frame);
}
function update(dt,now){
  shake=Math.max(0,shake-dt*40);
  if(toast){toast.t+=dt;if(toast.t>3)toast=null;}
  if(lit){const dec=Math.exp(-dt*2.1);for(let i=0;i<lit.length;i++){lit[i]*=dec;if(lit[i]<0.01)lit[i]=0;}}
  for(const ring of rings){ring.r+=16*dt;
    const x0=Math.max(0,Math.floor(ring.x-ring.r)),x1=Math.min(cols-1,Math.ceil(ring.x+ring.r));
    const y0=Math.max(0,Math.floor(ring.y-ring.r)),y1=Math.min(rows-1,Math.ceil(ring.y+ring.r));
    for(let r=y0;r<=y1;r++)for(let c=x0;c<=x1;c++){
      if(lit&&Math.hypot(c+0.5-ring.x,r+0.5-ring.y)<=ring.r)lit[r*cols+c]=1;}}
  rings=rings.filter(r=>r.r<r.max);
  particles=particles.filter(p=>{p.life-=dt;p.x+=p.vx*dt;p.y+=p.vy*dt;p.vx*=0.94;p.vy*=0.94;return p.life>0;});
  trail=trail.filter(t=>now-t.t<1.1);

  if(state==='play'){
    pingGlow=Math.max(0,pingGlow-dt);
    let kx=0,ky=0;
    if(keys['arrowup']||keys['w'])ky=-1;if(keys['arrowdown']||keys['s'])ky=1;
    if(keys['arrowleft']||keys['a'])kx=-1;if(keys['arrowright']||keys['d'])kx=1;
    if(cur?.mirror)kx=-kx;
    const sp=5.5*dt;
    if(kx||ky){const l=Math.hypot(kx,ky);tryMove(player.x+kx/l*sp,player.y+ky/l*sp);}
    else if(ptr.down&&ptr.moved){
      const t=screenToCell(ptr.x,ptr.y);
      const dx=t.x-player.x,dy=t.y-player.y,d=Math.hypot(dx,dy);
      if(d>0.03){const step=Math.min(sp,d);tryMove(player.x+dx/d*step,player.y+dy/d*step);}
    }
    if(state!=='play')return;
    // creatures only move while the echo glows, but touching one always kills
    for(const h of hazards){
      const dx=player.x-h.x,dy=player.y-h.y,d=Math.hypot(dx,dy)||1;
      if(pingGlow>0){
        const nx=h.x+dx/d*0.85*dt,ny=h.y+dy/d*0.85*dt;
        if(!solidAt(nx,h.y))h.x=nx;
        if(!solidAt(h.x,ny))h.y=ny;
      }
      if(Math.hypot(player.x-h.x,player.y-h.y)<0.5){die('creature');return;}
    }
    // hazard hum: stereo is your second sense
    if(AC&&humGain&&hazards.length){
      let best=1e9,bx=0;
      for(const h of hazards){const d=Math.hypot(h.x-player.x,h.y-player.y);if(d<best){best=d;bx=h.x;}}
      const g=Math.max(0,1-best/5)*0.22;
      let pan=Math.max(-1,Math.min(1,(bx-player.x)/4));if(cur?.mirror)pan=-pan;
      humGain.gain.setTargetAtTime(g,AC.currentTime,0.1);
      if(humPan)humPan.pan.setTargetAtTime(pan,AC.currentTime,0.1);
    }else if(AC&&humGain){humGain.gain.setTargetAtTime(0,AC.currentTime,0.1);}
  } else if(AC&&humGain){humGain.gain.setTargetAtTime(0,AC.currentTime,0.2);}
}
function tryMove(nx,ny){
  if(solidAt(nx,ny)){die('wall');return;}
  if(deadlyAt(nx,ny)){die('void');return;}
  player.x=nx;player.y=ny;
  const t=performance.now()/1000,last=trail[trail.length-1];
  if(!last||Math.hypot(nx-last.x,ny-last.y)>0.08)trail.push({x:nx,y:ny,t});
  if(chAt(nx,ny)==='E')winLevel();
}
function screenToCell(sx: number,sy: number){const x=cur&&cur.mirror?W-sx:sx;return{x:(x-ox)/cs,y:(sy-oy)/cs};}

/* ---------- render ---------- */
function render(now){
  ctx.fillStyle='#000';ctx.fillRect(0,0,W,H);
  ui=[];
  if(state==='menu')drawMenu();
  else if(state==='levels')drawLevels();
  else drawGame(now);
  syncFeedbackButton();
}
function glowText(txt: string,x: number,y: number,size: number,col: string,align?: CanvasTextAlign,spacing?: number){
  ctx.font='600 '+size+'px ui-monospace,Menlo,Consolas,monospace';ctx.textAlign=align||'center';ctx.textBaseline='middle';
  ctx.shadowColor=col;ctx.shadowBlur=size*0.8;ctx.fillStyle=col;
  if(spacing){let tot=0;for(const ch of txt)tot+=ctx.measureText(ch).width+spacing;tot-=spacing;
    let cx=x-(align==='center'||!align?tot/2:align==='right'?tot:0);ctx.textAlign='left';
    for(const ch of txt){ctx.fillText(ch,cx,y);cx+=ctx.measureText(ch).width+spacing;}}
  else ctx.fillText(txt,x,y);
  ctx.shadowBlur=0;
}
function roundRect(x,y,w,h,r){ctx.beginPath();
  if(ctx.roundRect){ctx.roundRect(x,y,w,h,r);return;}
  ctx.moveTo(x+r,y);ctx.arcTo(x+w,y,x+w,y+h,r);ctx.arcTo(x+w,y+h,x,y+h,r);ctx.arcTo(x,y+h,x,y,r);ctx.arcTo(x,y,x+w,y,r);ctx.closePath();}
function button(label: string,x: number,y: number,w: number,h: number,cb: ()=>void,col?: string){
  col=col||'rgba(200,240,255,0.8)';
  ctx.strokeStyle=col;ctx.lineWidth=1.5;ctx.shadowColor=col;ctx.shadowBlur=10;
  roundRect(x,y,w,h,10);ctx.stroke();ctx.shadowBlur=0;
  ctx.fillStyle='rgba(255,255,255,0.06)';roundRect(x,y,w,h,10);ctx.fill();
  glowText(label,x+w/2,y+h/2+1,Math.min(16,h*0.4),col,'center');
  ui.push({x,y,w,h,cb});
}
function drawMenu(){
  const cx=W/2,big=Math.min(W*0.16,72);
  glowText('ECHO',cx,H*0.22,big,'#8ff','center',10);
  glowText('LINES',cx,H*0.22+big*1.05,big,'#8ff','center',10);
  glowText('trace the dark',cx,H*0.22+big*1.9,14,'rgba(160,220,255,0.7)','center',4);
  const bw=Math.min(260,W-60),bh=Math.min(42,Math.max(32,H*0.05)),bx=cx-bw/2;
  const taglineY=H*0.22+big*1.9;
  const by=Math.max(taglineY+48,H*0.40);
  const gap=bh+6;
  if(currentPlayer)glowText(currentPlayer.name+' · '+(currentPlayer.echoes||0)+' echoes',cx,by-22,14,'rgba(180,255,220,0.9)','center',2);
  button('PLAY',bx,by,bw,bh,()=>{if(currentPlayer)state='levels';});
  const done=store.daily[todayKey()];
  button(done?'DAILY ECHO  ✓':'DAILY ECHO',bx,by+gap,bw,bh,()=>{if(currentPlayer)loadLevel(genDaily());},done?'#8f8':'#ffb');
  const weekDone=store.weekly[isoWeekKey()];
  button(weekDone?'WEEKLY ECHO  ✓':'WEEKLY ECHO',bx,by+gap*2,bw,bh,()=>{if(currentPlayer)loadLevel(genWeekly());},weekDone?'#8f8':'#fd8');
  button('SHOP',bx,by+gap*3,bw,bh,()=>{openShop();},'#fd8');
  button('LEADERBOARD',bx,by+gap*4,bw,bh,()=>{openLeaderboard();});
  button('SWITCH PLAYER',bx,by+gap*5,bw,bh,()=>{switchPlayer();},'rgba(255,255,255,0.55)');
  glowText('★ '+totalStars()+' / '+(LEVELS.length*3),cx,by+gap*6+6,14,'rgba(255,230,140,0.8)','center',2);
  const hintY=W<520?H-86:H-40;
  glowText('tap = ping · drag = trace · walls kill',cx,hintY,12,'rgba(255,255,255,0.45)','center',1);
  glowText('keyboard: space = ping · arrows/WASD = move',cx,hintY+20,11,'rgba(255,255,255,0.3)','center',0);
}
function drawLevels(){
  glowText('CAMPAIGN',W/2,40,22,'#8ff','center',6);
  button('‹ BACK',16,70,84,40,()=>{state='menu';});
  const colsN=5,gap=10,tw=Math.min((W-40-gap*(colsN-1))/colsN,70);
  const gw=colsN*tw+(colsN-1)*gap,sx=(W-gw)/2;
  for(let i=0;i<LEVELS.length;i++){
    const r=Math.floor(i/colsN),c=i%colsN;
    const x=sx+c*(tw+gap),y=130+r*(tw+40);
    const unlocked=i===0||(Number(store.stars[i-1])||0)>0;
    const st=Number(store.stars[i])||0,hue=WORLDS[LEVELS[i].w].hue;
    ctx.strokeStyle=unlocked?`hsla(${hue},90%,70%,0.6)`:'rgba(255,255,255,0.12)';ctx.lineWidth=1.5;
    ctx.shadowColor=`hsl(${hue},90%,70%)`;ctx.shadowBlur=unlocked?12:0;roundRect(x,y,tw,tw,12);ctx.stroke();ctx.shadowBlur=0;
    ctx.fillStyle='rgba(255,255,255,0.04)';roundRect(x,y,tw,tw,12);ctx.fill();
    glowText(unlocked?String(i+1):'—',x+tw/2,y+tw/2-6,22,unlocked?`hsl(${hue},90%,80%)`:'#444','center');
    if(unlocked){let s='';for(let k=0;k<3;k++)s+=k<st?'★':'☆';
      glowText(s,x+tw/2,y+tw-13,11,'#fe8','center');
      const idx=i;ui.push({x,y,w:tw,h:tw,cb:()=>loadLevel(LEVELS[idx])});}
  }
  glowText('1 ping = ★★★ · 2 pings = ★★ · more = ★',W/2,H-40,12,'rgba(255,255,255,0.4)','center',1);
}
function drawGame(now: number){
  if(!cur||!lit)return;
  const hue=WORLDS[cur.w].hue;
  ctx.save();
  if(shake>0)ctx.translate((Math.random()-0.5)*shake,(Math.random()-0.5)*shake);
  if(cur.mirror){ctx.translate(W,0);ctx.scale(-1,1);}
  // walls revealed by light
  for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){
    const a=lit[r*cols+c];if(a<=0.02)continue;
    const ch=cur.grid[r][c],x=ox+c*cs,y=oy+r*cs;
    if(ch==='#'||ch==='L'||(ch==='X'&&xOn)){
      ctx.fillStyle=`hsla(${hue},85%,60%,${a*0.16})`;ctx.fillRect(x-cs*0.1,y-cs*0.1,cs*1.2,cs*1.2);
      ctx.fillStyle=`hsla(${hue},85%,62%,${a*0.85})`;ctx.fillRect(x+cs*0.08,y+cs*0.08,cs*0.84,cs*0.84);
    } else if(ch==='D'){ // invisible death: a barely-there flicker if you pay attention
      ctx.fillStyle=`rgba(255,30,60,${a*0.12})`;ctx.fillRect(x+cs*0.3,y+cs*0.3,cs*0.4,cs*0.4);
    } else if(ch==='E'){
      const cx=x+cs/2,cy=y+cs/2,p=0.7+0.3*Math.sin(now*6),rr=cs*0.7*p;
      const g=ctx.createRadialGradient(cx,cy,0,cx,cy,rr);
      g.addColorStop(0,`rgba(120,255,170,${a*0.9})`);g.addColorStop(1,'rgba(120,255,170,0)');
      ctx.fillStyle=g;ctx.beginPath();ctx.arc(cx,cy,rr,0,7);ctx.fill();
    }
  }
  // creatures
  for(const h of hazards){
    const a=lit[Math.floor(h.y)*cols+Math.floor(h.x)]||0;if(a<=0.02)continue;
    const x=ox+h.x*cs,y=oy+h.y*cs,p=0.6+0.4*Math.sin(now*9+h.x),rr=cs*0.8*p;
    const g=ctx.createRadialGradient(x,y,0,x,y,rr);
    g.addColorStop(0,`rgba(255,60,170,${a})`);g.addColorStop(0.5,`rgba(255,60,170,${a*0.4})`);g.addColorStop(1,'rgba(255,60,170,0)');
    ctx.fillStyle=g;ctx.beginPath();ctx.arc(x,y,rr,0,7);ctx.fill();
    ctx.fillStyle=`rgba(255,200,230,${a})`;ctx.beginPath();ctx.arc(x,y,cs*0.12,0,7);ctx.fill();
  }
  // ping rings
  for(const ring of rings){const al=Math.max(0,1-ring.r/ring.max);
    ctx.strokeStyle=`hsla(${hue},90%,70%,${al*0.5})`;ctx.lineWidth=2;
    ctx.beginPath();ctx.arc(ox+ring.x*cs,oy+ring.y*cs,ring.r*cs,0,7);ctx.stroke();}
  // trail
  for(let i=1;i<trail.length;i++){const age=(now-trail[i].t)/1.1;
    ctx.strokeStyle=`hsla(${hue},90%,75%,${Math.max(0,1-age)*0.5})`;ctx.lineWidth=2;
    ctx.beginPath();ctx.moveTo(ox+trail[i-1].x*cs,oy+trail[i-1].y*cs);ctx.lineTo(ox+trail[i].x*cs,oy+trail[i].y*cs);ctx.stroke();}
  // particles
  for(const p of particles){ctx.fillStyle=`rgba(${p.col},${Math.min(1,p.life)})`;
    ctx.fillRect(ox+p.x*cs-1.5,oy+p.y*cs-1.5,3,3);}
  // player spark
  if(state!=='dead'){
    const x=ox+player.x*cs,y=oy+player.y*cs,p=0.8+0.2*Math.sin(now*6),rr=cs*0.6*p;
    const sparkHue=cosmeticHue(hue);
    const shape=currentPlayer?.cosmetics?.shape||'circle';
    const g=ctx.createRadialGradient(x,y,0,x,y,rr);
    g.addColorStop(0,'rgba(255,255,255,0.95)');g.addColorStop(0.25,`hsla(${sparkHue},95%,70%,0.7)`);g.addColorStop(1,`hsla(${sparkHue},95%,60%,0)`);
    ctx.fillStyle=g;traceSpark(x,y,rr,shape);ctx.fill();
    ctx.fillStyle='#fff';ctx.beginPath();ctx.arc(x,y,Math.max(2,cs*0.09),0,7);ctx.fill();
  }
  ctx.restore();

  // HUD (never mirrored)
  if(state==='play'||state==='dead'){
    const title=(cur.weekly?cur.name:cur.daily?'DAILY · '+cur.name:'LV '+(LEVELS.indexOf(cur)+1)+' · '+cur.name).toUpperCase();
    glowText(title,16,26,13,`hsla(${hue},80%,75%,0.95)`,'left',1);
    for(let i=0;i<cur.pings;i++){ctx.beginPath();ctx.arc(24+i*18,52,5,0,7);
      ctx.fillStyle=i<pingsLeft?`hsla(${hue},90%,70%,0.95)`:'rgba(255,255,255,0.15)';ctx.fill();}
    glowText('pings left',24+cur.pings*18+4,52,11,'rgba(255,255,255,0.45)','left');
    button('✕',W-54,14,40,40,()=>{state=(cur?.daily||cur?.weekly)?'menu':'levels';},'rgba(255,255,255,0.5)');
    if(!cur.daily&&!cur.weekly&&LEVELS.indexOf(cur)===0&&pingsUsed===0&&state==='play'){
      const a=Math.max(0,1-(now-startT)/6);
      if(a>0)glowText('tap to ping · drag to trace',W/2,H-30,13,`rgba(255,255,255,${a*0.7})`,'center',1);}
  }
  if(toast&&state==='play'){const a=toast.t<0.5?toast.t*2:toast.t>2.5?(3-toast.t)*2:1;
    glowText(toast.text,W/2,H*0.4,Math.min(18,W/24),`rgba(200,240,255,${a*0.85})`,'center',3);}
  if(state==='dead'){
    const t=now-deadT;if(t>0.5){
      const msg=deathCause==='void'?'THE VOID TOOK YOU':deathCause==='creature'?'CAUGHT IN THE DARK':'SHATTERED';
      glowText(msg,W/2,H*0.42,Math.min(26,W/16),'#f66','center',5);
      if(t>0.8)glowText('tap to try again',W/2,H*0.42+44,13,'rgba(255,255,255,0.6)','center',2);}
  }
  if(state==='win'){
    ctx.fillStyle='rgba(0,0,0,0.78)';ctx.fillRect(0,0,W,H);
    glowText(cur.weekly?'WEEKLY ECHO':cur.daily?'DAILY ECHO':'ECHO CLEARED',W/2,H*0.3,Math.min(24,W/16),'#8f8','center',6);
    let s='';for(let k=0;k<3;k++)s+=k<winStars?'★':'☆';
    glowText(s,W/2,H*0.3+52,34,'#fe8','center',8);
    glowText('pings used: '+pingsUsed+'   time: '+winTime.toFixed(1)+'s',W/2,H*0.3+96,13,'rgba(255,255,255,0.7)','center',1);
    if(lastEchoesAwarded>0)glowText('+'+lastEchoesAwarded+' echoes',W/2,H*0.3+120,14,'#fd8','center',2);
    const bw=Math.min(150,(W-60)/2),bx=W/2-bw-8,by=H*0.3+150;
    button('RETRY',bx,by,bw,50,()=>{if(cur)loadLevel(cur);});
    const ni=(cur.daily||cur.weekly)?-1:LEVELS.indexOf(cur)+1;
    if(ni>0&&ni<LEVELS.length)button('NEXT',W/2+8,by,bw,50,()=>loadLevel(LEVELS[ni]),'#8f8');
    else button('MENU',W/2+8,by,bw,50,()=>{state='menu';});
  }
}

addEventListener('resize',resize);resize();
function start(data?: {lvl?: string | number}){
  if(currentPlayer&&data&&data.lvl!==undefined){
    if(data.lvl==='daily')loadLevel(genDaily());
    else if(data.lvl==='weekly')loadLevel(genWeekly());
    else if(LEVELS[data.lvl])loadLevel(LEVELS[data.lvl]);
  }
  requestAnimationFrame(frame);
  nameInput.focus();
}
window.claude?.hot?.ready?window.claude.hot.ready(start):start(window.claude?.hot?.data??{});
