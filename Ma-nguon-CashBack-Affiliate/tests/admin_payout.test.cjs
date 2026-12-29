// Rendering, filters and polling of the admin page with a stand-in DOM.
// Clicks, forms and page addresses are covered by browser_payout.cjs in a real browser.
const vm=require('node:vm'), fs=require('node:fs'), assert=require('node:assert/strict');
const nodes=new Map();
function node(){
  return {style:{},dataset:{},classList:{toggle(){}},focus(){},addEventListener(){},setAttribute(){},showModal(){this.open=true},close(){this.open=false},
    replaceChildren(){this.innerHTML=''},scrollIntoView(){},querySelectorAll:()=>[],querySelector:()=>node(),append(){}};
}
const el=id=>{if(!nodes.has(id))nodes.set(id,node());return nodes.get(id)};
const why=[node(),node()].map((n,i)=>Object.assign(n,{value:String(i)}));
const page=el('page');
page.innerHTML='';
page.querySelectorAll=s=>s==='[data-act]'?[...(page.innerHTML+(el('memoNew').innerHTML??'')).matchAll(/data-act="(\w+)"/g)].map(m=>Object.assign(el('act-'+m[1]),{dataset:{act:m[1]}})):[];
page.querySelector=s=>el('act-'+/data-act=(\w+)/.exec(s)?.[1]);
el('work').querySelector=()=>el('workForm');
const store=new Map();
const env=vm.createContext({assert,why,URLSearchParams,AbortSignal,
  document:{createElement:node,getElementById:id=>id==='photoViewer'?null:el(id),querySelectorAll:s=>s==='[name=why]'?why:[],querySelector:s=>s==='nav'?el('nav'):null,addEventListener(){},body:node()},
  history:{state:null,replaceState(){},pushState(){}},location:{hash:'#/rut-tien'},scrollTo(){},scrollY:0,addEventListener(){},
  localStorage:{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)},
  sessionStorage:{getItem:k=>store.get(k)??null,setItem:(k,v)=>store.set(k,v),removeItem:k=>store.delete(k)},
  setInterval(fn,ms){assert.ok([10000,3000].includes(ms))},clearTimeout(){},setTimeout(){}});
vm.runInContext(fs.readFileSync('cashback/admin_web/admin.js','utf8'),env);
vm.runInContext(`(async()=>{
  const base={id:17,user:'KH-01',state:'uncertain',amount:1000,bank:'<bank>',suffix:'6789',created:1704042000,updated:1704042000,mine:true,
    marked:true,reference:null,refund:null,case:null,events:[{actor:'KH-A',state:'pending',happened:1704042000}]};
  const report={state:'new',why:'account',note:'<b>x</b>',via:'app',opened:1704042000,due:1704128400,reply:'',memo:'"memo"',returned:null,version:3,
    events:[{kind:'sent',happened:1704042000,actor:'KH-A',detail:'<i>'}]};
  const audit={balanced:true,credited:0,available:0,bonus:0,held:0,reserved:0,paid:0,deficit:0,reconciled:true};
  const snap=change=>({orders:[],users:[],batches:[],audit,bps:8000,subscribed:0,orderQueue:0,settlementQueue:0,sync:1704042000,unmatched:0,now:1704142000,
    payouts:[],payoutVersion:1,caseVersion:4,supportVersion:'a',ranking:[],support:[],trial:null,...change});
  const only=change=>{f={...blank(),...change};fill();return $('list').innerHTML};
  const ids=html=>[...html.matchAll(/data-id="(\\d+)"/g)].map(m=>Number(m[1]));

  // Filters, search, local days and escaping.
  token='fake';page='payout';data=snap({payouts:[base,{...base,id:18,state:'paid'}]});
  assert.equal(day(base.created),'01/01/2024');
  let html=only({q:'l17',state:'uncertain',range:'own',from:'01/01/2024',to:'01/01/2024'});
  assert.deepEqual(ids(html),[17]);
  assert.match(html,/&lt;bank&gt;/);assert.doesNotMatch(html,/<bank>/);
  assert.match(html,/Đang kiểm tra giao dịch/);assert.match(html,/Quá 24 giờ/);
  assert.deepEqual(ids(only({tab:'end',q:'kh-01'})),[18]);
  assert.deepEqual(ids(only({tab:'all',range:'own',to:'31/12/2023'})),[]);

  // Each state offers only its own actions, and only to its handler.
  const actions=p=>{views.payout(p);return [...$('page').innerHTML.matchAll(/data-act="(\\w+)"/g)].map(m=>m[1])};
  const expected={pending:['process','decline'],processing:['check','decline'],transferring:['paid','uncertain','unsent'],uncertain:['paid','failed'],paid:['refund'],declined:[],cancelled:[]};
  for(const [state,list] of Object.entries(expected)){
    assert.deepEqual(actions({...base,state}),list,state);
    assert.match($('page').innerHTML,/KH-A/);
    assert.deepEqual(actions({...base,state,mine:false}),state==='pending'?list:[],state+' of another administrator');
  }

  // Reports about a payout the customer has not received.
  const paid={...base,id:21,state:'paid',reference:'REF1'};
  const opened=change=>{const list=actions({...paid,case:{...report,...change}});return [list,$('page').innerHTML]};
  let list;
  [list,html]=opened({});
  assert.deepEqual(list,['answer','refund']);
  assert.match(html,/Lịch sử biến động có lệnh này không/);assert.match(html,/HOANPHI L21/);assert.match(html,/id="match"/);assert.match(html,/id="memo"/);
  assert.match(html,/&lt;b&gt;x/);assert.match(html,/&lt;i&gt;/);assert.match(html,/&quot;memo/);assert.doesNotMatch(html,/<b>x<|<i>/);
  [list,html]=opened({state:'done',reply:'ok'});
  assert.deepEqual(list,['refund']);assert.doesNotMatch(html,/id="match"/);assert.match(html,/id="memo"/);
  [list,html]=opened({returned:'FT9'});
  assert.deepEqual(list,['refund']);assert.match(html,/FT9/);
  assert.deepEqual(actions({...paid,mine:false,case:report}),['answer']);
  const back={happened:1704042000,actor:'KH-A',reference:'REF1'}, returned={...paid,id:24,reference:'HOAN:L24',refund:back};
  assert.deepEqual(actions({...returned,case:{...report,state:'refund'}}),[]);
  html=$('page').innerHTML;
  assert.match(html,/Đã hoàn 1.000/);assert.match(html,/Mã đã nhập/);assert.doesNotMatch(html,/HOAN:L24/);assert.match(html,/id="memo"/);
  assert.deepEqual(actions(returned),[]);
  views.payout({...paid,case:report,marked:false});assert.match($('page').innerHTML,/không lưu dấu đối chiếu/);
  assert.match(caseReply(paid),/HOANPHI L21/);

  data=snap({payouts:[{...paid,case:report},{...paid,id:22,case:{...report,state:'done'}},{...paid,id:23},returned]});
  assert.equal(badge('payout'),1);
  assert.deepEqual(ids(only({tab:'report'})),[21]);
  assert.deepEqual(ids(only({tab:'report',state:'any'})).sort(),[21,22]);
  assert.deepEqual(ids(only({tab:'refunded'})),[24]);
  assert.deepEqual(ids(only({tab:'end',state:'paid'})).sort(),[21,22,23]);
  assert.equal(ids(only({tab:'all',q:'ref1'})).length,4);
  html=only({tab:'all'});
  assert.match(html,/Đã hoàn ví/);
  assert.match($('count').textContent,/đã chuyển khoản 3.000/);assert.match($('count').textContent,/đã hoàn ví 1.000/);
  assert.match(pages.home(),/1 yêu cầu mới đã quá 24 giờ/);

  // Pages accept what a fresh or broken database returns.
  for(const change of [{},{trial:{error:true}},{audit:{...audit,balanced:false,reconciled:false}},{ranking:null}]){
    data=snap(change);for(const p of Object.keys(slugs)){page=p;f=blank();assert.ok(pages[p]().length>50,p)}
  }
  data=snap({audit:{...audit,balanced:false,available:98765}});assert.doesNotMatch(pages.home(),/98.765/);assert.doesNotMatch(pages.chart(),/98.765/);

  // Polling leaves an open record alone and announces what is new.
  page='payout';detail=null;f=blank();
  const quiet=snap({payouts:[base]});data=quiet;
  let calls=0;const fresh=snap({payouts:[base,{...base,id:19,state:'pending'}],payoutVersion:2});
  api=async path=>{calls++;return path==='snapshot'?fresh:{pending:[19],version:2,cases:4,supportVersion:'a'}};
  detail='17';await poll();assert.equal(calls,0);
  detail=null;await poll();assert.equal(calls,2);assert.equal(data,fresh);assert.match($('toast').textContent,/1 lệnh rút mới/);
  data=snap({payouts:[paid]});
  api=async path=>path==='snapshot'?snap({payouts:[{...paid,case:report}],caseVersion:5}):{pending:[],version:1,cases:5,supportVersion:'a'};
  await poll();assert.match($('toast').textContent,/1 khách báo chưa nhận tiền/);
  // The 24 hour mark appears although no record changed.
  data=snap({payouts:[{...paid,case:{...report,due:1704042000}}],now:1704041000,caseVersion:5});f={...blank(),tab:'report'};fill();
  assert.doesNotMatch($('list').innerHTML,/Quá 24 giờ/);
  await poll();assert.match($('list').innerHTML,/Quá 24 giờ/);
  // Losing the connection blocks changes until a fresh snapshot arrives, and polling fetches it by itself.
  api=async()=>{throw Error('offline')};await poll();assert.equal(stale,'offline');assert.match($('warning').textContent,/Tải lại/);
  let sent=0;api=async()=>{sent++};await send('payout',{},()=>{});assert.equal(sent,0);
  const now=snap({payouts:[paid]});
  api=async path=>path==='snapshot'?now:{pending:[],version:1,cases:4,supportVersion:'a'};
  await poll();assert.equal(stale,false);assert.equal(data,now);
  // A change with an unknown result still needs the administrator to reload.
  outdated('timeout');api=async()=>{sent++};await poll();assert.equal(sent,0);assert.equal(stale,true);stale=false;

  // The refund form previews the balance and posts version 0 without a report.
  const click=id=>$('act-'+id).onclick(), submit={preventDefault(){}};
  data=snap({payouts:[paid],users:[{user:paid.user,available:0,deficit:400,reserved:0}]});page='payout';detail='21';
  views.payout(paid);click('refund');
  assert.match($('caseWork').innerHTML,/Số dư sau khi hoàn.*600/);
  let posted;api=async(path,body)=>{posted=[path,body];throw Object.assign(Error('stop'),{answered:true})};
  await $('caseForm').onsubmit(submit);assert.equal(posted,undefined);
  $('caseSure').checked=true;await $('caseForm').onsubmit(submit);
  assert.equal(JSON.stringify(posted),JSON.stringify(['payout-case',{number:21,version:0,action:'refund',checked:true}]));

  // A match result names the bank and never stays beside another account number.
  const open21={...paid,case:report};data=snap({payouts:[open21]});views.payout(open21);
  let answer;api=()=>new Promise(done=>{answer=done});
  $('account').value='001234';let wait=$('match').onsubmit(submit);answer({match:true});await wait;
  assert.match($('matched').innerHTML,/Dãy số khớp.*&lt;bank/);
  $('matched').innerHTML='';wait=$('match').onsubmit(submit);$('account').value='009999';answer({match:true});await wait;
  assert.equal($('matched').innerHTML,'');

  // A half-written note never covers one that somebody else saved meanwhile.
  $('memoText').value='của tôi';$('memoText').oninput();
  $('memoText').value='';views.payout(open21);assert.equal($('memoText').value,'của tôi');
  $('memoText').value='mới';$('memoNew').innerHTML='';views.payout({...open21,case:{...report,memo:'mới',version:4}});
  assert.equal($('memoText').value,'mới');assert.match($('memoNew').innerHTML,/của tôi/);
  $('memoText').value='gõ thử';$('memoText').oninput();click('memoUse');assert.equal($('memoText').value,'của tôi');

  // The transfer can only be recorded after the name was compared next to the QR.
  const moving={...base,state:'transferring'};
  data=snap({payouts:[moving]});detail='17';qr={id:17,out:{bank:'MB Bank',number:'1',holder:'A',amount:1,memo:'m',png:''}};
  views.payout(moving);assert.equal($('act-paid').disabled,true);
  $('same').checked=true;$('same').onchange();assert.equal($('act-paid').disabled,false);
  click('unsent');assert.match($('work').innerHTML,/Tên người nhận không khớp/);
  why[0].onchange();assert.match($('noteText').value,/không khớp với ngân hàng/);
  // An unknown result drops the QR, so nobody scans it for a payout that may be over.
  api=async()=>{throw new TypeError('network')};$('sure').checked=true;await $('workForm').onsubmit(submit);
  assert.equal(stale,true);assert.equal(qr,null);draw();assert.doesNotMatch($('page').innerHTML,/class="qr"/);
  stale=false;qr={id:17,out:{bank:'MB Bank',number:'1',holder:'A',amount:1,memo:'m',png:''}};
  // Leaving takes the QR off the page together with its warning.
  draw();assert.match($('page').innerHTML,/class="qr"/);
  guard(()=>{});$('leaveNow').onclick();assert.equal(qr,null);assert.doesNotMatch($('page').innerHTML,/class="qr"/);

  // Another tab acting while the locked payout is on its way back: no QR. Undisturbed, it shows.
  const out={bank:'MB Bank',number:'1',holder:'A',amount:1,memo:'m',png:''};
  for(const touched of [true,false]){
    data=snap({payouts:[{...base,state:'processing'}]});detail='17';qr=null;stale=busy=sending=false;token='x';draw();
    api=async path=>{if(path!=='snapshot')return out;if(touched)localStorage.setItem('admin-viec','thẻ khác');return snap({payouts:[moving]})};
    click('check');while(busy)await null;$('sure').checked=true;await $('workForm').onsubmit(submit);while(busy)await null;
    assert.equal(Boolean(qr),!touched);assert.equal(/class="qr"/.test($('page').innerHTML),!touched);assert.equal(stale,touched);
  }
  // Another browser, or Telegram, settles the payout while its QR is open here.
  const show=()=>{data=snap({payouts:[moving]});detail='17';stale=busy=sending=false;token='x';qr={id:17,out,version:1,at:Date.now()};draw()};
  const server=(version,payouts)=>{api=async path=>path==='snapshot'?snap({payouts,payoutVersion:version}):{version}};
  for(const other of [{...moving,state:'declined'},{...moving,state:'uncertain'},{...moving,mine:false}]){
    show();server(2,[other]);await watch();
    assert.equal(qr,null);assert.equal(stale,true);assert.doesNotMatch($('page').innerHTML,/class="qr"/);
  }
  // Someone else's payout moving on does not take this QR away.
  show();server(2,[moving]);await watch();assert.equal(qr.version,2);assert.equal(qr.hidden,undefined);assert.match($('page').innerHTML,/class="qr"/);
  // Without an answer the QR is covered, and comes back only after the server confirms the payout.
  show();qr.at-=9000;api=async()=>{throw new TypeError('network')};await watch();
  assert.equal(qr.hidden,true);draw();assert.match($('page').innerHTML,/class="pay" hidden/);
  server(1,[moving]);await watch();assert.equal(qr.hidden,false);draw();assert.doesNotMatch($('page').innerHTML,/class="pay" hidden/);
  // An answer that arrives while an action is being sent, or after the QR changed, is ignored.
  show();api=async()=>{busy=true;return {version:9}};await watch();assert.ok(qr);busy=false;
  qr=null;stale=false;

  // A ticket links only to an order of the customer who sent it.
  const ticket={reference:'YC1',user:'KH-01',code:'SN1',topic:'missing',state:'open',note:'',photo:null,reply:'',revision:1,successMessage:'ok',created:1704042000};
  const order={checkout:'9',order_sn:'SN1',disputed:false,status:'completed'};
  api=async()=>ticket;
  for(const [row,linked] of [[{user:'KH-01'},true],[{user:'KH-02'},false],[{user:'KH-01',disputed:true},false]]){
    data=snap({support:[ticket],orders:[{...order,...row}]});await views.support(ticket);
    assert.equal($('page').innerHTML.includes('data-open="box"'),linked);
  }
  $('replyText').value='một\\nhai';$('replyText').oninput();assert.equal($('replyText').value,'một hai');

  // Addresses open exactly the record they name.
  data=snap({payouts:[{...base,id:2},base]});
  for(const [hash,id] of [['#/rut-tien/L2','2'],['#/rut-tien/12',null],['#/rut-tien/T17',null],['#/rut-tien/L',null],['#/rut-tien/L17/L999',null],['#/rut-tien/%',null]]){
    location.hash=hash;read();assert.equal(detail,id,hash);
  }
  // Typed search text stays out of the address; codes made here may be in it.
  page='box';detail=null;f={...blank(),q:'00123456789'};remember();assert.doesNotMatch(address(),/0012/);
  location.hash=address();read();assert.equal(f.q,'00123456789');
  f.q='KH-7B3CFF4DD1';assert.match(address(),/KH-7B3CFF4DD1/);

  // A wrong date is reported instead of being ignored, and a page past the end falls back.
  page='payout';for(const range of [{from:'31/02/2026'},{from:'02/01/2024',to:'01/01/2024'}])
    assert.match(only({tab:'all',range:'own',...range}),/Ngày chưa đúng/);
  page='box';data=snap({orders:Array.from({length:3},(_,i)=>({...order,checkout:String(i),phase:'pending'}))});
  assert.equal(ids(only({offset:'15'})).length,3);assert.equal(f.offset,'');
  only({offset:'15'});assert.equal(filters.get('box').offset,'');

  // A poll that started before a change never lifts the lock that change left behind.
  page='cup';detail=null;f=blank();data=snap({});stale=false;
  let late;api=path=>path==='payout-status'?Promise.resolve({version:9,cases:4,supportVersion:'a'}):new Promise(done=>{late=done});
  const slow=poll();await Promise.resolve();await Promise.resolve();await Promise.resolve();
  api=async()=>{throw new TypeError('network')};await send('ranking',{},()=>{});assert.equal(stale,true);
  late(snap({}));await slow;assert.equal(stale,true);
  // The first snapshot is fetched again once the connection is back.
  stale='offline';data=null;const first=snap({});api=async()=>first;await poll();assert.equal(data,first);assert.equal(stale,false);

  // Daily totals: ranges, buckets, and values that have not arrived yet are never shown as zero.
  const T=20451,d=(day,change)=>({day,orders:0,cancelled:0,qty:0,qty_cancelled:0,gmv:0,gmv_cancelled:0,net:0,share:0,incomplete:0,clicks:0,fee:0,...change});
  const at=T*86400-25200+36000,rows=[d(T-3,{orders:3,cancelled:1,qty:4,qty_cancelled:1,gmv:1149335,gmv_cancelled:119120,net:61663,share:40000,clicks:1,fee:610}),d(T-2),d(T-1),d(T)];
  const chart=trend;trend=()=>{};page='stats';detail=null;stale=false;
  const see=(change,days=rows,more={})=>{data=snap({now:at,stats:{days,first:T-3,synced:at,undated:0,...more}});f={...blank(),...change};stats();return $('list').innerHTML};
  html=see({});
  for(const text of ['61.059 đ','62.273 đ','Phí MCN','610 đ','604 đ','21.059 đ','2 hợp lệ, 1 hủy (33,3%)','1.030.215 đ','Chưa có số liệu kỳ trước'])assert.ok(html.includes(text),text);
  // Real figures of 29/12/2026: no MCN fee, and AddLiveTag's own 0.98% service fee.
  const real=[d(T-17,{orders:3,cancelled:1,net:2080}),d(T-16,{orders:2,cancelled:1,net:774}),d(T-15,{orders:2,net:11725}),d(T-13,{orders:1,net:21600}),d(T-9,{orders:1,net:26096,share:43938})];
  html=see({},[...Array.from({length:18},(_,i)=>real.find(r=>r.day===T-i)||d(T-i,{clicks:{6:1,4:2}[i]||0}))],{first:T-17});
  for(const text of ['61.665 đ','62.275 đ','610 đ','17.727 đ','22,2%'])assert.ok(html.includes(text),text);assert.ok(!html.includes('Phí MCN<'));
  assert.equal(sum(buckets(T-29,T),'net'),61664);
  html=see({},rows.map((r,i)=>i?r:{...r,fee:null,clicks:null,incomplete:1}),{undated:2});
  assert.match(html,/Hoa hồng gốc<\\/span><b>—/);assert.match(html,/Phí MCN đang được cập nhật/);
  assert.match(html,/1 đơn thiếu số liệu/);assert.match(html,/2 đơn chưa có ngày đặt/);
  // A day the bot has not fetched yet leaves the total open; days before the first link do not.
  data.stats.days=rows.slice(0,3);
  assert.equal(total(T-3,T).fee,null);assert.equal(total(T-3,T-1).fee,610);assert.equal(total(T-30,T-1).fee,610);assert.equal(total(T-60,T-30).fee,0);
  // No growth figure against a period that began before the bot had a full window.
  assert.equal(comparable(T-4,T-2),false);assert.equal(comparable(T-3,T-2),true);assert.equal(comparable(T-9,T-4),true);
  assert.equal(change(5,3,false),'');assert.equal(change(5,0,true),'');assert.match(change(0,5000,true,money),/Kỳ trước: 5\\.000 đ/);assert.match(change(5,3,true),/Tăng 66,7%/);assert.match(change(3,5,true),/down">Giảm 40%/);
  f={...blank(),range:'last'};assert.deepEqual(span().map(x=>dmy(x)),['01/11/2025','30/11/2025']);
  f.range='month';assert.deepEqual(span().map(x=>dmy(x)),['01/12/2025','29/12/2025']);f.range='1';assert.equal(span()[0],T-1);
  f={...blank(),tab:'week'};let weeks=buckets(T-9,T);assert.deepEqual(weeks.map(c=>dmy(c.from,0)),['20/12','22/12','29/12']);assert.equal(weeks.at(-1).soft,true);
  f.tab='month';assert.deepEqual(buckets(T-40,T).map(c=>c.label),['11/2025','12/2025']);
  // Each wrong date names its own field and reason.
  for(const [own,id,text] of [[{from:'31/02/2026'},'from','ví dụ'],[{from:'01/12/2025',to:'x'},'to','ví dụ'],[{from:'01/01/2099'},'from','sau hôm nay'],[{from:'02/12/2025',to:'01/12/2025'},'to','trước ngày bắt đầu'],[{from:'01/01/2020'},'from','2 năm']]){
    assert.equal(see({range:'own',...own}),'');assert.equal(wrong()[0],id);assert.ok($('when').textContent.includes(text),text);assert.equal(span(),null)}
  see({range:'own',from:'01/12/2025',to:'01/01/2099'});assert.match($('when').textContent,/^01\\/12\\/2025 đến 29\\/12\\/2025\\. Số từ 28\\/12 là tạm tính/);
  // An empty range says so once and offers the way out, with last period's figures instead of an alarming drop.
  html=see({range:'7'},[d(T-9,{orders:2,net:1000,gmv:5000})],{first:T-20});assert.match(html,/Kỳ trước: 5\\.000 đ/);assert.doesNotMatch(html,/Giảm|data-group/);
  assert.match(see({},rows,{first:T-40}),/Không so với kỳ trước/);
  assert.match(see({},rows,{first:T-3}),/Chưa có số liệu kỳ trước/);assert.match(see({},rows,{first:T-90}),/Kỳ trước không có đơn/);
  // Clicks and conversion rate are not shown, and a day with only clicks is an empty day.
  html=see({tab:'month'},[d(T,{clicks:2}),d(T-1,{clicks:null})],{first:T-3});assert.doesNotMatch(html,/data-group/);
  assert.doesNotMatch(see({},rows)+$('rows').innerHTML,/bấm|chuyển đổi/);
  location.hash='#/hieu-qua?tab=toString&range=x';read();assert.equal(f.tab+f.range,'');
  data=snap({});assert.match(pages.stats(),/run-admin\\.cmd/);assert.match(pages.home(),/run-admin\\.cmd/);
  data=snap({stats:null});assert.match(pages.stats(),/run-live\\.cmd/);
  // One cancelled order among many still leaves a visible mark.
  trend=chart;$('trend').clientWidth=1000;
  $('trend').firstChild={};data=snap({now:at,stats:{days:[d(T,{orders:50,cancelled:1,net:5})],first:T,synced:at,undated:0}});f=blank();trend(buckets(T,T));
  assert.match($('trend').innerHTML,/class="void" d="M/);
  // New daily totals and a new day refresh this page without waiting for another queue to change.
  page='stats';data=snap({now:at,statsVersion:'1',stats:{days:rows,first:T-3,synced:at,undated:0}});stale=false;busy=false;const next2={...data,statsVersion:'2'};
  api=async path=>path==='payout-status'?{version:1,cases:4,supportVersion:'a',statsVersion:'2'}:next2;await poll();assert.equal(data,next2);
  assert.match($('list').innerHTML,/61\\.059 đ/);next2.now-=86400;stats();
  assert.match($('when').textContent,/đến 28\\/12\\/2025\\. Số/);const clock=Date.now;Date.now=()=>at*1000;await poll();Date.now=clock;assert.match($('when').textContent,/đến 29\\/12\\/2025\\. Số/);
  page='cup';data={...next2,statsVersion:'1'};const same=data;await poll();assert.equal(data,same);

  // Signing out forgets the session before the server answers.
  // A tab whose own session ended leaves a newer sign-in from another tab alone.
  token='x';store.set({t:'newer',until:1});qr=null;lock();assert.equal(store.get().t,'newer');
  token='x';store.set({t:'x',until:1});lock();assert.equal(store.get(),null);assert.equal(token,'');
})()`,env).then(()=>console.log('PASS: admin rendering, filters and polling')).catch(e=>{console.error(e);process.exitCode=1});
