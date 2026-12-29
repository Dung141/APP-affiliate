'use strict';
const $=id=>document.getElementById(id);
const esc=v=>String(v??'—').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={home:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',payout:'M2 5h20v14H2z M15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',support:'M4 4h16v13H9l-5 4z M8 9h8 M8 13h5',box:'M3 7l9-5 9 5v10l-9 5-9-5z M3 7l9 5 9-5 M12 12v10',
  users:'M15 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2 M12 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M16 3a4 4 0 0 1 0 8 M18 14q4 1 4 7',cup:'M7 3h10v7a5 5 0 0 1-10 0z M7 5H3v2a4 4 0 0 0 4 4 M17 5h4v2a4 4 0 0 1-4 4 M12 15v6 M8 21h8',stats:'M3 17l6-6 4 4 8-9 M15 6h6v6',chart:'M3 3v18h18 M8 16v-4 M13 16V6 M18 16V9',
  settings:'M3 7h5m6 0h7M3 17h10m6 0h2 M14 7a3 3 0 1 1-6 0 3 3 0 1 1 6 0 M19 17a3 3 0 1 1-6 0 3 3 0 1 1 6 0',exit:'M10 3H4v18h6 M10 12h12l-5-5 M22 12l-5 5',refresh:'M20 9A8 8 0 0 0 5 7 M20 4v5h-5 M4 15a8 8 0 0 0 15 2 M4 20v-5h5',arrow:'M9 6l6 6-6 6',alert:'M12 3L2 21h20z M12 9v5 M12 17h.01',check:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M8 12l3 3 5-6'};
const icon=(id,s=20)=>`<svg aria-hidden="true" width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[id]}"/></svg>`;
document.querySelectorAll('.brand').forEach(e=>e.innerHTML='<img width="36" height="36" alt="" src="'+document.querySelector('link[rel=icon]').href+'">CashBack Affiliate');
$('exit').innerHTML=icon('exit');$('reload').innerHTML=icon('refresh',17)+'Tải lại';

/* ---------- Một nghĩa, một tên ---------- */
const menu={home:'Tổng quan',stats:'Hiệu quả',payout:'Rút tiền',support:'Yêu cầu hỗ trợ',box:'Đơn hàng',users:'Khách hàng',cup:'Xếp hạng',chart:'Tài chính',settings:'Hệ thống'};
const names={...menu,wallet:'Ví TEST'};
const leads={stats:'Đơn, doanh số và hoa hồng Shopee theo từng khoảng thời gian.',home:'Việc đang chờ bạn và tiền trong ví khách.',payout:'Lệnh chờ lâu nhất nằm trên cùng. Tự cập nhật mỗi 10 giây.',support:'Yêu cầu khách gửi từ ứng dụng. Trả lời không làm thay đổi số dư ví.',box:'Đơn Shopee mua qua link của khách.',users:'Hồ sơ, tỷ lệ hoàn và quyền truy cập.',cup:'Hạng 1 thưởng 10%, hạng 2 thưởng 7%, hạng 3 thưởng 5% trên tiền hoàn của chính khách.',chart:'Đối chiếu tiền sàn trả với ví khách.',settings:'Chính sách hoàn tiền, tin nhắn và khu vực thử nghiệm.',wallet:'Chỉ mô phỏng với TEST-01, không dùng tiền thật.'};
const W={pending:['Chờ tiếp nhận','wait'],processing:['Đang xử lý','work'],transferring:['Đang chuyển khoản','work'],uncertain:['Đang kiểm tra giao dịch','bad'],paid:['Đã chuyển khoản',''],refunded:['Đã hoàn ví','ok'],declined:['Từ chối · đã hoàn ví',''],cancelled:['Khách đã hủy','']};
const R={new:['Đã gửi','wait'],done:['Đã trả lời',''],refund:['Đã hoàn ví','ok']};
const Q={open:['Mới gửi','wait'],review:['Đang kiểm tra','work'],success:['Thành công',''],failed:['Thất bại','bad'],closed:['Đã đóng',''],resolved:['Đã xử lý','']};
const O={review:['Cần kiểm tra','bad'],ready:['Chờ đối soát','work'],pending:['Chờ duyệt','wait'],credited:['Đã vào ví','ok'],cancelled:['Đã hủy','']};
const X={...W,paid:['Đã chi thử','']};
const shopee={pending:'Đang xử lý',paid:'Đã thanh toán',unpaid:'Chờ thanh toán',completed:'Hoàn thành',cancelled:'Đã hủy hoặc không hợp lệ'};
const topics={missing:'Chưa thấy đơn',status:'Sai trạng thái',amount:'Sai tiền hoàn'};
const reasons={unseen:'Đúng tài khoản, chưa thấy tiền',account:'Không phải tài khoản của tôi'};
const caseSteps={sent:'Khách báo chưa nhận tiền',again:'Khách báo vẫn chưa nhận',check:'Đang kiểm tra',bank:'Chờ ngân hàng',done:'Đã trả lời',returned:'Ngân hàng trả lại tiền'};
const REPORT='Báo chưa nhận tiền';

/* ---------- Tiện ích ---------- */
const money=n=>!Number.isFinite(n)?'—':n.toLocaleString('vi-VN')+' đ',percent=b=>b==null?'—':(b/100).toLocaleString('vi-VN')+'%';
const when=t=>t?new Date(t*1000).toLocaleString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}):'—';
const ago=t=>{if(!t)return '—';const s=Math.max(0,data.now-t);return s<3600?Math.max(1,Math.floor(s/60))+' phút trước':s<86400?Math.floor(s/3600)+' giờ trước':Math.floor(s/86400)+' ngày trước'};
const dayOf=t=>Math.floor((t+25200)/86400),sum=(a,k)=>a.reduce((t,r)=>t+(r[k]??0),0);
const batchName=b=>b?.startsWith('AUTO-')?'Tự động khi đồng bộ':b;
const balance=u=>data.audit.balanced?u.available:null;
const pill=(m,k)=>`<span class="pill ${m[k]?.[1]||''}">${esc(m[k]?.[0])}</span>`;
const line=(a,b,c='')=>`<div class="line ${c}"><span>${esc(a)}</span><b>${esc(b)}</b></div>`;
const jump=(a,kind,id,b=id)=>`<div class="line"><span>${esc(a)}</span><button data-open="${kind}" data-id="${esc(id)}">${esc(b)}</button></div>`;
const table=(cols,rows,empty='Không có mục phù hợp với bộ lọc.',wide='')=>rows.length?`<div class="scroll"><table class="${wide}"><thead><tr>${cols.map(c=>`<th class="${c[0]==='$'?'num':''}">${c.replace('$','')}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`:`<div class="empty">${empty}</div>`;
const row=(kind,id,cells)=>`<tr tabindex="0" data-open="${kind}" data-id="${esc(id)}" class="${kind===page&&seen[kind]===String(id)?'seen':''}">${cells}</tr>`;
const time=t=>`<span title="${when(t)}">${ago(t)}</span>`;
function toast(m){$('toast').textContent=m;$('toast').hidden=false;clearTimeout(toast.id);toast.id=setTimeout(()=>$('toast').hidden=true,3200)}

/* ---------- Phiên và máy chủ ---------- */
let token='',data=null,busy=false,sending=false,writes=0,stale=false,expiry,polling=false,qr=null,view=0;
const drafts=new Map(), filters=new Map();
// Phiên nằm trong localStorage để đóng thẻ rồi mở lại, hoặc mở thêm thẻ, không phải lấy mã mới.
const store={
  get(){try{return JSON.parse(localStorage.getItem('admin-phien'))}catch{return null}},
  set(v){try{if(v)localStorage.setItem('admin-phien',JSON.stringify(v));else localStorage.removeItem('admin-phien')}catch{}}
};
async function api(path,body={}){
  const sent=token;
  const res=await fetch('/'+path,{method:'POST',headers:{'Content-Type':'application/json','X-Session':sent},
    body:JSON.stringify(body),signal:AbortSignal.timeout(10000)});
  const out=await res.json();
  if(sent!==token)throw Error('Phiên đã thay đổi.');
  if(res.status===401)lock(out.error);
  if(!res.ok){
    const err=Error(out.error||'Không thực hiện được. Hãy kiểm tra run-admin.cmd.');
    err.answered=res.status<500;
    err.conflict=res.status===409 && /đã thay đổi|đã kết thúc|đã hoàn ví|đã được trả lời|đã chốt|tải lại/i.test(err.message);
    throw err;
  }
  return out;
}
function enter(t,until){
  token=t;clearTimeout(expiry);
  expiry=setTimeout(()=>lock('Phiên đã hết hạn. Nhắn /admin để lấy mã mới.'),until-Date.now());
  $('gate').hidden=true;$('app').hidden=false;
}
function lock(msg=''){
  // Thẻ cũ hết phiên không được xóa phiên mới vừa đăng nhập ở thẻ khác.
  if(store.get()?.t===token)store.set(null);
  view++;token='';data=qr=null;busy=sending=stale=false;seen={};ys={};qs={};
  drafts.clear();filters.clear();clearTimeout(expiry);
  try{sessionStorage.removeItem('admin-cuon')}catch{}
  $('photoViewer')?.close();$('leave').close();$('page').replaceChildren();
  for(const id of ['title','lead','sync','back','warning'])$(id).textContent='';
  document.querySelector('nav').replaceChildren();document.title='CashBack Affiliate · Quản trị';
  $('toast').hidden=true;$('app').hidden=true;$('gate').hidden=false;
  $('error').textContent=msg;$('code').value='';$('code').focus();
}
function warn(m=''){
  m=m||(!data?'':!data.audit.balanced?'Sổ ví chưa khớp nên tạm ẩn số dư. Kiểm tra /ledger trong Telegram.':!data.audit.reconciled?'Có chênh lệch sau điều chỉnh. Mở Tài chính để kiểm tra.':'');
  $('warning').textContent=m;$('warning').hidden=!m;
}
// 'offline': chỉ mất kết nối, tự cập nhật sẽ gỡ. true: thao tác chưa rõ kết quả, phải bấm Tải lại.
function outdated(message,why=true){
  stale=stale===true||why;
  warn(message+' Số liệu có thể đã cũ. Bấm Tải lại trước khi xử lý.');
}
async function load(){
  const sent=token;
  $('reload').disabled=true;
  try{
    data=await api('snapshot');stale=false;
    return true;
  }catch(e){
    if(token===sent)outdated(e.message,'offline');
    return false;
  }finally{if(token===sent)$('reload').disabled=false}
}
// Chỉ giữ bản nháp trong trang hiện tại, không ghi nội dung biểu mẫu vào bộ nhớ trình duyệt.
function draft(input,key,changed=()=>{}){
  if(drafts.has(key))input.value=drafts.get(key);
  input.oninput=()=>{drafts.set(key,input.value);changed()};
}
// Dấu của thao tác gần nhất trên mọi thẻ. Khác với dấu của mình nghĩa là thẻ khác vừa làm gì đó.
let job=null;
const lastJob=()=>{try{return localStorage.getItem('admin-viec')}catch{return null}};
async function send(path,body,done,hint=''){
  if(busy||!token)return;
  if(stale)return toast('Bấm Tải lại trước khi xử lý.');
  const sent=token, current=view,box=$('problem');
  try{localStorage.setItem('admin-viec',Date.now()+' '+Math.random())}catch{}
  job=lastJob();
  busy=sending=true;writes++;if(box)box.textContent='';
  const controls=[...$('page').querySelectorAll('button:enabled,input:enabled,textarea:enabled,select:enabled')];
  controls.forEach(b=>b.disabled=true);
  try{
    const out=await api(path,body);
    if(current===view&&sent===token)await done(out);
  }catch(e){
    if(current!==view||sent!==token)return;
    // Chưa rõ máy chủ đã làm hay chưa thì bỏ cả QR, để không ai quét lại một lệnh có thể đã xong.
    if(e.conflict||!e.answered){qr=null;outdated(e.message)}
    if(box){box.textContent=e.message+hint;box.scrollIntoView({block:'nearest'})}
    else toast(e.message);
  }finally{
    controls.forEach(b=>b.disabled=false);
    if(token===sent)busy=sending=false;
  }
}
async function updated(message){
  if(await load()){draw();toast(message)}
}

/* ---------- Địa chỉ từng màn hình ---------- */
const slugs={home:'tong-quan',stats:'hieu-qua',payout:'rut-tien',support:'ho-tro',box:'don-hang',users:'khach-hang',cup:'xep-hang',chart:'tai-chinh',settings:'he-thong',wallet:'vi-test'};
const keys=['tab','state','q','range','from','to','offset'];
const blank=()=>({tab:'',state:'',q:'',range:'',from:'',to:'',offset:''});
let page='home',detail=null,f=blank(),depth=0,skip=0,seen={},ys={},qs={};
const code=(p,id)=>p==='payout'?'L'+id:p==='wallet'?'T'+id:id;
// Chỉ mã khách và mã lệnh được vào địa chỉ. Chữ tìm kiếm khác có thể là thông tin riêng.
const shareable=q=>/^(KH-[0-9A-F]{10}|L\d{1,6})$/.test(q);
function address(){const p=new URLSearchParams();if(!detail)for(const k of keys)if(f[k]&&(k!=='q'||shareable(f.q)))p.set(k,f[k]);const s=String(p);return '#/'+slugs[page]+(detail?'/'+encodeURIComponent(code(page,detail)):'')+(s?'?'+s:'')}
function read(){
  const [path,search='']=location.hash.replace(/^#\/?/,'').split('?'),[slug,id,...rest]=path.split('/'),p=new URLSearchParams(search);
  page=Object.keys(slugs).find(k=>slugs[k]===slug)||'home';detail=null;
  try{detail=id?decodeURIComponent(id):null}catch{detail='?'}
  const letter={payout:'L',wallet:'T'}[page];
  if(rest.length)detail='?';
  if(detail&&letter)detail=detail[0]===letter&&/^\d+$/.test(detail.slice(1))?detail.slice(1):'?';
  if(detail&&!find(page,detail)){detail=null;toast('Không tìm thấy mục này. Đang hiện danh sách.')}
  f=blank();for(const k of keys)f[k]=p.get(k)||'';
  if(!detail)f.q=qs[depth]??f.q;
  if(page==='payout'&&!Object.hasOwn(inPay,f.tab))f.tab='';
  if(page==='stats'){if(!Object.hasOwn(groups,f.tab))f.tab='';if(!Object.hasOwn(spans,f.range))f.range=''}
  if(!/^\d{1,8}$/.test(f.offset))f.offset='';
  if(!detail)filters.set(page,{...f});
}
const find=(p,id)=>({payout:()=>data.payouts.find(r=>String(r.id)===id),support:()=>data.support.find(r=>r.reference===id),box:()=>data.orders.find(r=>r.checkout===id),users:()=>data.users.find(r=>r.user===id),wallet:()=>data.trial?.rows?.find(r=>String(r.id)===id)}[p]||(()=>null))();
const here=()=>detail?({payout:'Lệnh L'+detail,support:'Yêu cầu '+detail,box:'Đơn hàng',users:'Khách '+detail,wallet:'Lệnh T'+detail}[page]):names[page];
function remember(){
  qs[depth]=f.q;
  filters.set(page,{...f});
  history.replaceState(history.state,'',address());
}
function guard(leave){
  if(!qr)return leave();
  if(!$('leave').open)$('leave').showModal();
  $('stay').onclick=()=>$('leave').close();
  $('leaveNow').onclick=()=>{
    $('leave').close();qr=null;draw();leave();
  };
}
function visit(p,o={}){
  if(busy)return;
  guard(()=>{
    const back=o.menu?'':here();
    ys[depth]=scrollY;
    page=p;detail=o.id!=null?String(o.id):null;
    f={...blank(),...(o.menu?filters.get(p):o.f)};
    if(detail&&!find(page,detail)){detail=null;toast('Không tìm thấy mục này.')}
    if(!detail)filters.set(p,{...f});
    if(address()!==location.hash)history.pushState({depth:++depth,back},'',address());
    qs[depth]=f.q;
    show(0);
  });
}
async function show(y){
  const rendering=draw(),current=view;
  $('title').focus({preventScroll:true});
  await rendering;
  if(current===view)scrollTo(0,y);
}
addEventListener('popstate',e=>{
  if(!data)return;
  if(skip){skip--;return}
  const next=e.state?.depth??depth+1,step=next-depth;
  if(!e.state){delete qs[next];history.replaceState({depth:next,back:''},'',location.hash)}
  if((qr||busy)&&step){
    skip++;history.go(-step);
    if(qr&&!busy)guard(()=>history.go(step));
    return;
  }
  ys[depth]=scrollY;depth=next;read();show(ys[depth]||0);
});
history.scrollRestoration='manual';
addEventListener('beforeunload',e=>{if(qr||sending){e.preventDefault();e.returnValue=true}});
addEventListener('pagehide',()=>{
  if(!token)return;
  ys[depth]=scrollY;
  try{sessionStorage.setItem('admin-cuon',JSON.stringify(ys))}catch{}
  qr=null;
  $('page').replaceChildren();
});
addEventListener('pageshow',e=>{if(e.persisted)location.reload()});

/* ---------- Khung ---------- */
const isOpen=r=>['pending','processing','transferring','uncertain'].includes(r.state);
const reported=r=>r.case?.state==='new'&&!r.refund;
const overdue=r=>reported(r)&&r.case.due!=null&&data.now>r.case.due;
const payoutState=r=>r.refund?'refunded':r.state;
const waiting=()=>data.support.filter(t=>['open','review'].includes(t.state));
const trialOpen=()=>data.trial?.rows?.filter(r=>['pending','processing'].includes(r.state)).length||0;
const badge=p=>p==='payout'?data.payouts.filter(r=>isOpen(r)||reported(r)).length:p==='support'?waiting().length:p==='cup'?(data.ranking||[]).filter(m=>m.ready).length:0;
function chrome(){
  const back=history.state?.back||(detail?names[page]:page==='wallet'?names.settings:''),at=page==='wallet'?'settings':page;
  $('back').hidden=!back;$('back').innerHTML=icon('arrow',17)+esc(back);
  $('title').textContent=detail?'':names[page];$('lead').textContent=detail?'':leads[page];$('sync').textContent=data.sync?'Đồng bộ đơn '+when(data.sync):'Chưa đồng bộ đơn lần nào';
  document.querySelector('nav').innerHTML=Object.keys(menu).map(p=>`<button data-page="${p}" data-menu ${p===at?'aria-current="page"':''}>${icon(p)}${menu[p]}${badge(p)?`<em>${badge(p)}</em>`:''}</button>`).join('');
  const now=document.querySelector('nav [aria-current]');
  if(now)now.parentNode.scrollLeft=now.offsetLeft-12;
  if(!stale)warn();
}
function draw(){
  view++;$('photoViewer')?.close();
  const item=detail&&find(page,detail);
  if(detail&&!item){detail=null;remember();toast('Không tìm thấy mục này. Đang hiện danh sách.')}
  chrome();
  let rendering;
  if(detail){seen[page]=detail;rendering=views[page](item)}
  else{$('page').innerHTML=pages[page]();if($('list'))fill()}
  document.title=$('title').textContent+' · CashBack Affiliate';
  return rendering;
}
const tabbar=(tabs,count)=>`<div class="tabs" role="group" aria-label="Lọc danh sách">${tabs.map(([k,n])=>`<button data-filter="${k}" aria-pressed="${k===f.tab}">${n}<i>${count(k)}</i></button>`).join('')}</div>`;
const search=(label,more='')=>`<div class="bar"><input type="search" id="q" aria-label="${label}" placeholder="${label}" value="${esc(f.q)}">${more}<small id="count"></small></div><div id="list"></div>`;
const options=(m,v)=>Object.entries(m).map(([k,n])=>`<option value="${k}" ${k===v?'selected':''}>${Array.isArray(n)?n[0]:n}</option>`).join('');

/* ---------- Các trang ---------- */
const inPay={'':isOpen,report:r=>!!r.case,refunded:r=>!!r.refund,end:r=>!isOpen(r),all:()=>true};
const payStates=()=>f.tab==='report'?R:f.tab==='refunded'?{}:Object.fromEntries(Object.entries(W).filter(([k])=>f.tab==='all'||isOpen({state:k})===(f.tab==='')));
const pages={
  home(){
    const by=s=>data.payouts.filter(r=>r.state===s),ph=s=>data.orders.filter(o=>o.phase===s),a=data.audit,old=(l,k)=>l.length?'Lâu nhất '+ago(Math.min(...l.map(r=>r[k]))):'';
    const unsure=by('uncertain'),rep=data.payouts.filter(reported),fresh=by('pending'),mine=[...by('processing'),...by('transferring')],tk=waiting(),rv=ph('review'),rd=ph('ready'),pz=(data.ranking||[]).filter(m=>m.ready),late=rep.filter(overdue).length;
    const jobs=[['payout',{state:'uncertain'},'alert','bad','Lệnh rút đang kiểm tra giao dịch',old(unsure,'updated')+'. Xem sao kê, không chuyển lại',unsure.length],
      ['payout',{tab:'report'},'alert','bad',REPORT,late?late+' yêu cầu mới đã quá 24 giờ':'Trả lời khách trong 24 giờ',rep.length],
      ['payout',{state:'pending'},'payout','wait','Lệnh rút chờ tiếp nhận',money(sum(fresh,'amount'))+'. '+old(fresh,'created'),fresh.length],
      ['payout',{state:'active'},'payout','work','Lệnh rút đang làm dở',money(sum(mine,'amount')),mine.length],
      ['support',{},'support','wait','Yêu cầu hỗ trợ đang chờ',old(tk,'created'),tk.length],
      ['box',{tab:'review'},'box','bad','Đơn cần kiểm tra','Đang tranh chấp hoặc lệch với sổ ví',rv.length],
      ['chart',{},'box','wait','Đơn lệch hoặc thiếu mã theo dõi','Kiểm tra bằng /ledger trên Telegram',data.unmatched],
      ['box',{tab:'ready'},'check','work','Đơn chờ đối soát',money(sum(rd,'share'))+'. Đã duyệt, chưa vào ví',rd.length],
      ['cup',{},'cup','wait','Thưởng xếp hạng chờ duyệt',pz.map(m=>monthName(m.month)).join(', '),pz.length]];
    return `<div class="stack"><div class="two"><section class="card"><div class="head"><h2>Cần xử lý</h2><small>Việc gấp ở trên</small></div>
      ${jobs.filter(j=>j[6]).map(([p,o,i,c,t,d,n])=>`<button class="job ${c}" data-page="${p}" data-f='${esc(JSON.stringify(o))}'>${icon(i,22)}<span><strong>${t}</strong><small>${esc(d)}</small></span><b>${n}</b>${icon('arrow',17)}</button>`).join('')||'<div class="empty">Không còn việc nào đang chờ.</div>'}</section>
      <section class="card pad"><h2>Tiền trong ví khách</h2><div class="big">${money(a.balanced?a.available:null)}</div><small>Khả dụng, khách rút được ngay</small>
      <h3>Chưa rút được</h3>${line('Đang rút',money(a.reserved))}${line('Tạm giữ',money(a.held))}<h3>Sắp vào ví</h3>${line('Chờ đối soát',money(sum(rd,'share')))}${line('Chờ duyệt, tạm tính',money(sum(ph('pending'),'share')))}
      <div class="acts"><button class="go" data-page="chart">Xem đối chiếu ở Tài chính</button></div></section></div>
      ${glance()}`;
  },
  payout:()=>`<section class="card">${tabbar([['','Đang mở'],['report',REPORT],['refunded','Đã hoàn ví'],['end','Đã xong'],['all','Tất cả']],k=>data.payouts.filter(k==='report'?reported:inPay[k]).length)}
    ${search('Tìm mã lệnh, mã khách, mã giao dịch',`<select id="state" ${f.tab==='refunded'?'hidden':''} aria-label="Trạng thái"><option value="">${f.tab==='report'?'Đang mở':'Mọi trạng thái'}</option>${f.tab===''?options({active:'Đang làm dở'},f.state):''}${options(payStates(),f.state)}${f.tab==='report'?`<option value="any" ${f.state==='any'?'selected':''}>Tất cả</option>`:''}</select>
    <select id="range" aria-label="Ngày gửi">${options({'':'Mọi ngày gửi',1:'Gửi hôm nay',7:'Gửi trong 7 ngày',own:'Chọn ngày gửi…'},f.range)}</select><span class="range" id="own" ${f.range==='own'?'':'hidden'}><input id="from" inputmode="numeric" placeholder="dd/mm/yyyy" aria-label="Từ ngày" value="${esc(f.from)}">đến<input id="to" inputmode="numeric" placeholder="dd/mm/yyyy" aria-label="Đến ngày" value="${esc(f.to)}"></span>`)}</section>`,
  support:()=>`<section class="card">${tabbar([['','Đang chờ'],['end','Đã xong'],['all','Tất cả']],k=>data.support.filter(t=>inHelp(t,k)).length)}${search('Tìm mã yêu cầu, mã khách, mã đơn')}</section>`,
  box:()=>`<section class="card">${tabbar([['','Tất cả'],...Object.entries(O).map(([k,v])=>[k,v[0]])],k=>data.orders.filter(o=>!k||o.phase===k).length)}${search('Tìm mã đơn, mã thanh toán, sản phẩm, mã khách')}</section>`,
  users:()=>`<section class="card">${search('Tìm mã khách hoặc 4 số cuối Telegram')}</section>`,
  cup(){
    if(!Array.isArray(data.ranking))return '<div class="card empty">Máy chủ đang chạy bản cũ. Hãy mở lại run-admin.cmd rồi tải lại trang.</div>';
    return `<div class="stack">${data.ranking.map(m=>`<section class="card"><div class="head"><div><h2>${esc(monthName(m.month))}</h2><small>${monthState(m)}</small></div>${m.ready?`<button class="btn main" data-prize="${esc(m.month)}">Duyệt thưởng ${money(sum(m.rows,'prize'))}</button>`:`<b>${money(sum(m.rows,'prize'))}</b>`}</div><div class="confirm" id="c${esc(m.month)}" hidden></div>
      ${table(['Hạng','Khách','$Tiền hoàn','$Đơn','$Thưởng'],m.rows.slice(0,10).map(r=>row('users',r.user,`<td><b>#${esc(r.place)}</b></td><td>${esc(r.user)}</td><td class="num x">${money(r.amount)}</td><td class="num x">${esc(r.orders)}</td><td class="num">${r.bps?`<b>${money(r.prize)}</b><small>${percent(r.bps)}${r.prize<Math.floor((r.amount*r.bps+5000)/10000)?', đã giới hạn':''}</small>`:'—'}</td>`)),'Chưa có đơn nào vào ví trong tháng.')}
      ${m.held?`<p class="quiet">${esc(m.held)} đơn đang tạm giữ nên chưa được tính.</p>`:''}</section>`).join('')}<p class="mute">Thưởng không vượt quá phần bạn giữ lại từ khách đó. Tài khoản quản trị và tài khoản bị khóa không xếp hạng.</p></div>`;
  },
  chart(){
    const a=data.audit,rd=data.orders.filter(o=>o.phase==='ready'),bad=data.users.filter(u=>u.mismatch||u.deficit>0);
    return `<div class="stack"><div class="half"><section class="card pad"><h2>Sổ ví: ${a.balanced&&a.reconciled?'khớp':'cần kiểm tra'}</h2>
      ${line('Tiền hoàn đã vào ví',money(a.credited))}${line('Thưởng xếp hạng đã cộng',money(a.bonus))}${line('Tổng tiền vào',money(a.credited+a.bonus),'total')}
      <h3>Đang nằm ở</h3>${line('Khả dụng',money(a.balanced?a.available:null))}${line('Tạm giữ, chờ kiểm tra lại đơn',money(a.held))}${line('Đang rút',money(a.reserved))}${line('Đã chuyển khoản',money(a.paid))}${a.balanced?line('Tổng',money(a.available+a.held+a.reserved+a.paid),'total'):''}${a.deficit?line('Thiếu sau điều chỉnh',money(a.deficit)):''}</section>
      <section class="card pad"><h2>Chờ đối soát</h2>${line('Đơn đủ điều kiện',rd.length)}${line('Hoa hồng',money(sum(rd,'net')))}${line('Sẽ vào ví khách',money(sum(rd,'share')))}<button class="go" data-page="box" data-f='{"tab":"ready"}'>Xem các đơn này</button>
      <h3>Đơn lệch hoặc thiếu mã theo dõi</h3>${line('Số đơn cần xem',data.unmatched)}<p class="mute">Đơn vào ví khi lần đồng bộ sau đủ số liệu, hoặc khi bạn xác nhận kỳ bằng /settle. Xem nhật ký sổ ví bằng /ledger. Cả hai lệnh dùng trên Telegram.</p></section></div>
      ${bad.length||!a.balanced?`<section class="card"><div class="head"><h2>Tài khoản cần kiểm tra</h2></div>${table(['Khách','$Đã vào ví','$Thưởng','$Tạm giữ','$Đang rút','$Đã chuyển khoản','$Thiếu','Sổ ví'],bad.map(u=>row('users',u.user,`<td><b>${esc(u.user)}</b></td><td class="num x">${money(u.credited)}</td><td class="num x">${money(u.bonus)}</td><td class="num x">${money(u.adjustment)}</td><td class="num x">${money(u.reserved)}</td><td class="num x">${money(u.paid)}</td><td class="num">${money(u.deficit)}</td><td>${u.mismatch?'Lệch':'Khớp'}</td>`)),'Kiểm tra nhật ký bằng /ledger trên Telegram.','wide')}</section>`:'<p class="note ok">Không có tài khoản nào thiếu tiền hoặc lệch sổ.</p>'}
      <section class="card"><div class="head"><div><h2>Kỳ đối soát đã xác nhận</h2><small>${data.batches.length} kỳ, sàn đã trả ${money(sum(data.batches,'received'))}</small></div></div>${table(['Kỳ','Xác nhận','$Đơn','$Sàn trả','$Khấu trừ','$Đã vào ví'],data.batches.map(b=>`<tr><td><b>${esc(batchName(b.batch))}</b></td><td class="x">${when(b.confirmed)}</td><td class="num x">${esc(b.orders)}</td><td class="num">${money(b.received)}</td><td class="num x">${money(b.deductions)}</td><td class="num"><b>${money(b.credited)}</b></td></tr>`),'Chưa có kỳ nào được xác nhận.','wide')}</section></div>`;
  },
  settings(){
    const t=data.trial;
    return `<div class="half"><section class="card pad"><h2>Chính sách hoàn tiền</h2>${line('Tỷ lệ cho link mới',percent(data.bps))}${line('Phí dịch vụ','2%')}${line('Thuế tạm trừ, sau phí','10%')}<p class="mute">Đổi tỷ lệ bằng /rate trên Telegram. Link đã tạo giữ tỷ lệ ban đầu.</p></section>
      <section class="card pad"><h2>Tin nhắn Telegram</h2>${line('Khách đăng ký nhận tin',data.subscribed)}${line('Tin về đơn hàng chờ gửi',data.orderQueue)}${line('Tin tiền vào ví chờ gửi',data.settlementQueue)}<p class="mute">Tin được gửi khi run-live.cmd đang chạy. Khách tự bật hoặc tắt bằng /notify.</p></section>
      <section class="card pad"><h2>Ví TEST</h2>${t&&!t.error?line('Lệnh rút thử đang mở',trialOpen())+line('Tin chờ gửi',t.queue):`<p class="mute">${t?'Không đọc hoặc đối soát được ví. Kiểm tra /testwallet trên Telegram.':'Chưa khởi tạo ví. Dùng /testwallet trên Telegram để bắt đầu.'}</p>`}<button class="go" data-page="wallet">Mở Ví TEST</button></section>
      <section class="card pad"><h2>Phiên quản trị</h2>${line('Phạm vi','Chỉ trên máy này')}${line('Thời hạn','2 giờ mỗi lần đăng nhập')}<p class="mute">Mã khách được ẩn danh và thay đổi khi bạn mở lại run-admin.cmd.</p></section></div>`;
  },
  wallet(){
    const t=data.trial;if(!t||t.error)return `<div class="card empty">${t?'Không đọc hoặc đối soát được ví. Kiểm tra /testwallet trên Telegram.':'Chưa khởi tạo ví. Dùng /testwallet trên Telegram để bắt đầu.'}</div>`;
    return `<div class="stack"><section class="card sums"><div><small>Khả dụng</small><b>${money(t.balance)}</b></div><div><small>Đang rút</small><b>${money(t.held)}</b></div><div><small>Đã chi thử</small><b>${money(t.paid)}</b></div><div><small>Nguồn tiền thử</small><b>${money(t.funded)}</b></div></section>
      <section class="card">${table(['Lệnh','Nơi nhận mẫu','$Số tiền','Trạng thái','Cập nhật'],t.rows.map(r=>row('wallet',r.id,`<td><b>T${esc(r.id)}</b></td><td class="x">${esc(r.bank)}<small>${esc(r.number)}</small></td><td class="num"><b>${money(r.amount)}</b></td><td>${pill(X,r.state)}</td><td>${time(r.updated)}</td>`)),'Chưa có lệnh rút thử.')}</section></div>`;
  }
};
const inHelp=(t,k)=>k==='all'||(k==='')===['open','review'].includes(t.state);
const monthName=m=>m?'Tháng '+Number(m.slice(5))+'/'+m.slice(0,4):'—',day=t=>!t?'—':new Date(t*1000).toLocaleDateString('vi-VN',{timeZone:'Asia/Ho_Chi_Minh',day:'2-digit',month:'2-digit',year:'numeric'});
const monthState=m=>m.closed?'Đã cộng thưởng '+when(m.closed):m.current?'Đang diễn ra, duyệt từ '+day(m.pays_from):m.ready?'Chờ bạn duyệt':data.now<m.pays_from?'Chờ đối soát, duyệt từ '+day(m.pays_from):'Cần đồng bộ đơn thành công trước khi duyệt';
const parse=s=>{const m=/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(s.trim());if(!m)return null;const d=new Date(Date.UTC(+m[3],m[2]-1,+m[1]));return d.getUTCDate()===+m[1]&&d.getUTCMonth()===m[2]-1?d/864e5:null};
function fill(){
  if(page==='stats')return stats();
  const key=f.q.trim().toLowerCase().replace(/^#/,''),hit=(...a)=>a.some(v=>(!key||v!=null)&&String(v).toLowerCase().includes(key));let rows,html,note,at=0;
  const cut=()=>{at=Math.min(+f.offset||0,Math.max(0,Math.ceil(rows.length/15)-1)*15);const kept=at?String(at):'';if(kept!==f.offset){f.offset=kept;remember()}return rows.slice(at,at+15)};
  if(page==='payout'){
    const a=parse(f.from),b=parse(f.to),today=dayOf(data.now);
    if(f.range==='own'&&((f.from.trim()&&a==null)||(f.to.trim()&&b==null)||(a!=null&&b!=null&&a>b))){
      $('list').innerHTML='<div class="empty">Ngày chưa đúng. Nhập dạng ngày/tháng/năm, ví dụ 05/12/2026, từ ngày không sau đến ngày.</div>';
      $('count').textContent='';return;
    }
    const st=r=>f.tab==='report'?(f.state==='any'||(f.state?r.case.state===f.state:reported(r))):
      f.state==='active'?['processing','transferring'].includes(r.state):!f.state||payoutState(r)===f.state;
    rows=data.payouts.filter(r=>inPay[f.tab](r)&&st(r)&&hit(r.user,'L'+r.id,r.refund?r.refund.reference:r.reference)&&(!f.range||(f.range==='own'?(a==null||dayOf(r.created)>=a)&&(b==null||dayOf(r.created)<=b):dayOf(r.created)>today-f.range)))
      .sort((x,y)=>isOpen(y)-isOpen(x)||(isOpen(x)?x.updated-y.updated:f.tab==='report'?x.case.opened-y.case.opened:y.updated-x.updated));
    const part=(n,t)=>{const v=sum(rows.filter(t),'amount');return v?n+' '+money(v):''};
    note=[rows.length+' lệnh',part('đang rút',isOpen),part('đã chuyển khoản',r=>payoutState(r)==='paid'),part('đã hoàn ví',r=>r.refund||['declined','cancelled'].includes(r.state))].filter(Boolean).join(' · ');
    html=table(['Lệnh','Khách','Nơi nhận','$Số tiền','Trạng thái','Cập nhật'],rows.map(r=>row('payout',r.id,`<td><b>L${esc(r.id)}</b></td><td class="x">${esc(r.user)}</td><td class="x">${esc(r.bank)} ••••${esc(r.suffix)}</td><td class="num"><b>${money(r.amount)}</b></td>
      <td>${pill(W,payoutState(r))}${r.case?`<small class="${reported(r)?'late':''}">${REPORT}: ${esc(R[r.case.state]?.[0])}</small>`:''}</td><td>${time(r.updated)}${(isOpen(r)&&data.now-r.updated>=86400)||overdue(r)?'<small class="late">Quá 24 giờ</small>':''}</td>`)));
  }else if(page==='support'){
    rows=data.support.filter(t=>inHelp(t,f.tab)&&hit(t.reference,t.user,t.code)).sort((x,y)=>inHelp(y,'')-inHelp(x,'')||(inHelp(x,'')?x.created-y.created:y.created-x.created));note=rows.length+' yêu cầu';
    html=table(['Yêu cầu','Vấn đề','Khách','Mã đơn','Trạng thái','Gửi lúc'],rows.map(t=>row('support',t.reference,`<td><b>${esc(t.reference)}</b>${t.has_photo?'<small>Có ảnh</small>':''}</td><td>${esc(topics[t.topic])}</td><td class="x">${esc(t.user)}</td><td class="x">${esc(t.code)}</td><td>${pill(Q,t.state)}</td><td>${time(t.created)}</td>`)));
  }else if(page==='box'){
    rows=data.orders.filter(o=>(!f.tab||o.phase===f.tab)&&hit(o.name,o.user,o.checkout,o.order_sn,o.batch));note=rows.length+' đơn';
    html=table(['Sản phẩm','Khách','Trạng thái Shopee','$Hoa hồng','$Tiền hoàn','Trạng thái'],cut().map(o=>row('box',o.checkout,`<td><span class="name">${esc(o.name||o.order_sn||'Đơn Shopee')}</span><small>${esc(o.order_sn||'Chưa có mã đơn')} · ${when(o.recorded)}</small></td><td class="x">${esc(o.user)}</td><td class="x">${esc(shopee[o.status])}</td><td class="num x">${money(o.net)}</td><td class="num"><b class="${o.phase==='credited'?'in':''}">${o.disputed||o.status==='cancelled'?'—':money(o.share)}</b></td><td>${pill(O,o.phase)}</td>`)));
  }else{
    rows=data.users.filter(u=>hit(u.user,u.suffix));note=rows.length+' khách · '+sum(rows,'links')+' link đã tạo';
    html=table(['Khách','Tỷ lệ link mới','$Link','$Đơn','$Tạm giữ','$Đang rút','$Khả dụng'],cut().map(u=>row('users',u.user,`<td><b>${esc(u.user)}</b> ${u.locked?'<span class="pill bad">Đã khóa</span>':''}<small>${u.admin?'Quản trị viên':'Telegram'} •••${esc(u.suffix)}</small></td><td class="x">${percent(u.rate??data.bps)}<small>${u.rate==null?'Mặc định':'Tỷ lệ riêng'}</small></td><td class="num x">${esc(u.links)}</td><td class="num x">${esc(u.orders)}</td><td class="num x">${money(data.audit.balanced?u.adjustment:null)}</td><td class="num x">${money(u.reserved)}</td><td class="num"><b>${money(balance(u))}</b></td>`)));
  }
  if(['box','users'].includes(page)&&rows.length>15)html+=`<div class="pages"><button class="btn" data-move="-15" ${at?'':'disabled'}>Trước</button><small>${at+1}–${Math.min(at+15,rows.length)} trong ${rows.length}</small><button class="btn" data-move="15" ${at+15>=rows.length?'disabled':''}>Tiếp</button></div>`;
  $('list').innerHTML=html;$('count').textContent=note;
}

/* ---------- Hiệu quả ---------- */
const spans={1:'Hôm qua',7:'7 ngày','':'30 ngày',month:'Tháng này',last:'Tháng trước',own:'Chọn ngày'},groups={'':'Ngày',week:'Tuần',month:'Tháng'};
const dmy=(d,y=1)=>{const t=new Date(d*864e5).toISOString();return t.slice(8,10)+'/'+t.slice(5,7)+(y?'/'+t.slice(0,4):'')};
const monthOf=d=>new Date(d*864e5).toISOString().slice(0,7),firstDay=(d,back=0)=>{const t=new Date(d*864e5);return Date.UTC(t.getUTCFullYear(),t.getUTCMonth()-back,1)/864e5};
const whole=n=>Number.isFinite(n)?n.toLocaleString('vi-VN'):'—',rate=n=>Number.isFinite(n)?(Math.round(n*1000)/10).toLocaleString('vi-VN')+'%':'—';
const today=()=>dayOf(data.now);
function span(){
  const t=today(),r=f.range;
  if(r==='1')return [t-1,t-1];if(r==='7')return [t-6,t];if(r==='month')return [firstDay(t),t];if(r==='last')return [firstDay(t,1),firstDay(t)-1];
  if(r==='own')return wrong()?null:[parse(f.from),Math.min(parse(f.to)??t,t)];
  return [t-29,t];
}
// Ô ngày nào sai và sai gì, để báo ngay cạnh ô đó.
function wrong(){
  if(f.range!=='own')return null;
  const t=today(),a=parse(f.from),b=f.to.trim()?parse(f.to):t,how='chưa đúng. Nhập ngày/tháng/năm, ví dụ 05/12/2026.';
  return a==null?['from','Ngày bắt đầu '+how]:b==null?['to','Ngày kết thúc '+how]:a>t?['from','Ngày bắt đầu không được sau hôm nay.']:a>b?['to','Ngày kết thúc không được trước ngày bắt đầu.']:Math.min(b,t)-a>730?['from','Chỉ xem được tối đa 2 năm mỗi lần.']:null;
}
// API trả hoa hồng chưa trừ phí dịch vụ Shopee. AddLiveTag tự trừ 0,98% trên trang của họ, ở đây tính giống vậy.
const SERVICE=.0098;
// Phí MCN về sau đơn. Ngày nào chưa có thì tổng để trống, không coi là 0.
function total(a,b){
  const s=data.stats,rows=s.days.filter(r=>r.day>=a&&r.day<=b),t=Object.fromEntries(['orders','cancelled','qty','qty_cancelled','gmv','gmv_cancelled','net','share','incomplete'].map(k=>[k,sum(rows,k)]));
  const need=Math.max(0,Math.min(b,today())-Math.max(a,s.first)+1),all=k=>rows.filter(r=>r.day>=s.first&&r[k]!=null).length<need?null:sum(rows,k);
  const fee=all('fee'),service=Math.round(t.net*SERVICE);
  return {...t,fee,service,gross:fee==null?null:t.net+fee,net:t.net-service};
}
// Mỗi cột là một ngày, một tuần từ thứ hai hoặc một tháng. Ngày không có đơn vẫn có cột bằng 0.
function buckets(a,b){
  const out=[];let last;
  for(let d=a;d<=b;d++){
    const key=f.tab==='month'?monthOf(d):f.tab==='week'?Math.floor((d+3)/7):d;
    if(key!==last){out.push({from:d,to:d});last=key}
    out[out.length-1].to=d;
  }
  return out.map(c=>({...c,...total(c.from,c.to),label:f.tab==='month'?dmy(c.from).slice(3):dmy(c.from,0),name:c.from===c.to?dmy(c.from):dmy(c.from,0)+' đến '+dmy(c.to),soft:c.to>=today()-1}));
}
const notReady=()=>data.stats?'':`<div class="card empty">${data.stats===undefined?'Máy chủ đang chạy bản cũ. Hãy mở lại run-admin.cmd rồi tải lại trang.':'Chưa có số liệu theo ngày. Mở lại run-live.cmd, số liệu sẽ có sau lần đồng bộ đơn đầu tiên.'}</div>`;
pages.stats=()=>notReady()||`<div class="stack"><section class="card"><div class="bar spans" role="group" aria-label="Khoảng thời gian">${Object.entries(spans).map(([k,n])=>`<button class="chip" data-span="${k}" aria-pressed="${k===f.range}">${n}</button>`).join('')}
  <span class="range" id="own" ${f.range==='own'?'':'hidden'}><input id="from" inputmode="numeric" placeholder="dd/mm/yyyy" aria-label="Từ ngày" value="${esc(f.from)}">đến<input id="to" inputmode="numeric" placeholder="dd/mm/yyyy" aria-label="Đến ngày" value="${esc(f.to)}"></span><p id="when" role="status"></p></div></section><div id="list" class="stack"></div></div>`;
// Kỳ trước chỉ có một phần sau ngày tạo link đầu tiên thì không so sánh, vì chắc chắn thấp hơn thực tế.
const comparable=(a,b)=>a>=data.stats.first||b<data.stats.first;
function change(now,old,fair,show=whole){
  if(now==null||!old||!fair)return '';
  // Kỳ này chưa có gì thì "giảm 100%" chỉ gây hoảng, nhất là khi Shopee báo đơn trễ. Nêu số kỳ trước là đủ.
  if(!now)return `<small>Kỳ trước: ${show(old)}</small>`;
  const p=now/old-1;if(Math.abs(p)<.0005)return '<small>Bằng kỳ trước</small>';
  return `<small><b class="${p>0?'in':'down'}">${p>0?'Tăng':'Giảm'} ${rate(Math.abs(p))}</b> so với kỳ trước</small>`;
}
function stats(){
  const s=span(),bad=wrong();
  for(const id of ['from','to'])$(id)?.setAttribute('aria-invalid',String(bad?.[0]===id));
  $('when').className=bad?'down':'';
  const say=text=>{if($('when').textContent!==text)$('when').textContent=text};
  if(bad){say(bad[1]);$('list').innerHTML='';return}
  const box=$('list'),open=box.querySelector('.days')?.open,left=box.querySelector('.days .scroll')?.scrollLeft,active=document.activeElement,
    spot=active?.matches?.('#trend svg')?'#trend svg':active?.matches?.('.days summary')?'.days summary':active?.matches?.('#trend .btn')?'#trend .btn':'',column=trend.at,held=document.activeElement?.closest?.('#list [data-group]')?.dataset.group;
  const [a,b]=s,n=b-a+1,t=total(a,b),o=total(a-n,a-1),fair=comparable(a-n,a-1),vs=(k,show)=>change(t[k],o[k],fair,show),less=n=>n?'−'+money(n):money(n),late=b>=today()-1,
    cell=(name,v,sub,delta)=>`<div><span>${name}</span><b>${v}</b><small>${sub}</small>${delta}</div>`;
  const c=buckets(a,b),orders=t.orders>0;
  say((n===1?dmy(a):dmy(a)+' đến '+dmy(b))+(late?`. Số từ ${dmy(Math.max(a,today()-1),0)} là tạm tính, Shopee chưa trả đủ đơn.`:''));
  $('list').innerHTML=`<section class="card"><div class="kpi"><div class="lead"><span>Hoa hồng sau cùng</span><b>${money(t.net)}</b>${vs('net',money)}
      <div class="parts">${line('Hoa hồng gốc',money(t.gross))}${t.fee===0?'':line('Phí MCN',less(t.fee))}${line('Phí dịch vụ Shopee 0,98%',less(t.service))}${line('Hoàn cho khách',less(t.share))}${line('Phần còn lại',money(t.net-t.share),'total')}</div></div>
    <div class="cells">${cell('Đơn',whole(t.orders),t.cancelled?`${whole(t.orders-t.cancelled)} hợp lệ, ${whole(t.cancelled)} hủy (${rate(t.cancelled/t.orders)})`:'Không có đơn hủy',vs('orders'))}
      ${cell('Doanh số',money(t.gmv),t.gmv_cancelled?'Không tính đơn hủy: '+money(t.gmv-t.gmv_cancelled):'Tổng giá trị đơn',vs('gmv',money))}
      ${cell('Sản phẩm đã bán',whole(t.qty),t.qty_cancelled?'Không tính đơn hủy: '+whole(t.qty-t.qty_cancelled):'Tổng số món trong các đơn',vs('qty'))}</div></div>
      <p class="quiet">${!fair?`Không so với kỳ trước vì bot chỉ có số từ ${dmy(data.stats.first)}.`:o.orders?`Kỳ trước là ${n===1?dmy(a-1):dmy(a-n)+' đến '+dmy(a-1)}.`:a-1<data.stats.first?`Chưa có số liệu kỳ trước vì bot chỉ có số từ ${dmy(data.stats.first)}.`:'Kỳ trước không có đơn để so sánh.'} Tính theo ngày khách đặt hàng, giờ Việt Nam, gồm cả đơn chưa ghép được với khách.${t.fee==null?' Phí MCN đang được cập nhật.':''}${t.incomplete?` ${whole(t.incomplete)} đơn thiếu số liệu nên tổng có thể còn thấp.`:''}${data.stats.undated?` ${whole(data.stats.undated)} đơn chưa có ngày đặt nên không nằm trong kỳ nào.`:''}</p></section>
    <section class="card"><div class="head"><div><h2>Xu hướng</h2>${late&&orders?'<small>Phần nền sẫm là số tạm tính</small>':''}</div>${orders?`<div class="seg" role="group" aria-label="Gộp theo">${Object.entries(groups).map(([k,m])=>`<button data-group="${k}" aria-pressed="${k===f.tab}">${m}</button>`).join('')}</div>`:''}</div><div class="plot"><div id="trend"></div></div>
      ${orders?`<details class="days"><summary>Xem số liệu từng ${groups[f.tab].toLowerCase()}</summary><div id="rows"></div></details>`:''}</section>`;
  if(open&&orders)$('list').querySelector('.days').open=true;
  if(held!=null)$('list').querySelector(`[data-group="${held}"]`)?.focus({preventScroll:true});
  trend(c);if(!orders){if(spot)box.querySelector(spot)?.focus({preventScroll:true});return}
  const num=(v,show,strong)=>`<td class="num${v===0?' none':''}">${v&&strong?`<b>${show(v)}</b>`:show(v)}</td>`;
  $('rows').innerHTML=table(['Thời gian','$Đơn','$Hoa hồng','$Doanh số'],c.filter(r=>r.orders).reverse().map(r=>`<tr><td>${r.name}</td>${num(r.orders,v=>whole(v)+(r.cancelled?` <small>(${whole(r.cancelled)} hủy)</small>`:''))}${num(r.net,money,1)}${num(r.gmv,money)}</tr>`),'Chưa có đơn trong khoảng này.','wide');
  // Tự cập nhật không làm mất chỗ đang xem.
  const wide=box.querySelector('.days .scroll');if(left&&wide)wide.scrollLeft=left;
  if(spot){box.querySelector(spot)?.focus({preventScroll:true});if(spot==='#trend svg'&&box.querySelector(spot))trend.point(column)}
}
// Hai biểu đồ chung trục ngày, mỗi biểu đồ một thang đo, để cột đơn không bị đọc nhầm theo thang tiền.
function trend(c){
  const box=$('trend');if(!c.some(r=>r.orders)){box.innerHTML=`<div class="empty"><p>Chưa có đơn trong khoảng này. Shopee thường báo đơn sau 1 đến 2 ngày.</p>${f.range?'<button class="btn" data-span="">Xem 30 ngày qua</button>':''}</div>`;return}
  const w=Math.max(290,box.clientWidth),L=46,R=14,A=[34,214],B=[262,352],h=378,slot=(w-L-R)/c.length,X=i=>L+slot*(i+.5),bw=Math.min(24,Math.max(2,slot*.62));
  const scale=(max,[top,base],least)=>{max=Math.max(least,max);const m=10**Math.floor(Math.log10(max/3)),u=Math.max(least===3?1:0,[1,2,2.5,5,10].map(k=>k*m).find(k=>max/k<=4)),lim=Math.ceil(max/u)*u;return {u,lim,y:v=>base-v/lim*(base-top)}};
  const S=scale(Math.max(...c.map(r=>r.net)),A,1000),N=scale(Math.max(...c.map(r=>r.orders)),B,3),short=v=>v>=1e6?(v/1e6).toLocaleString('vi-VN',{maximumFractionDigits:1})+'tr':v>=1000?(v/1000).toLocaleString('vi-VN',{maximumFractionDigits:1})+'k':v;
  const grid=(s,[top,base])=>{let g='';for(let v=0;v<=s.lim*1.001;v+=s.u)g+=`<line class="grid" x1="${L}" x2="${w-R}" y1="${s.y(v)}" y2="${s.y(v)}"/><text x="${L-8}" y="${s.y(v)+4}" text-anchor="end">${short(v)}</text>`;return g};
  const soft=c.findIndex(r=>r.soft),dots=c.map((r,i)=>[X(i),S.y(r.net)]),top=c.reduce((m,r,i)=>r.net>c[m].net?i:m,0),step=Math.ceil(c.length/Math.max(1,Math.min(c.length,Math.floor((w-L)/(f.tab==='month'?70:52)))));
  let g=`<svg width="${w}" height="${h}" tabindex="0" role="img" aria-label="Xu hướng hoa hồng và số đơn. Dùng phím mũi tên trái, phải để xem từng cột.">`;
  if(soft>=0)g+=`<rect class="soft" x="${X(soft)-slot/2}" y="${A[0]-6}" width="${w-R-X(soft)+slot/2}" height="${B[1]-A[0]+6}"/>`;
  g+=`<text class="cap" x="0" y="14">Hoa hồng sau cùng (đ)</text><text class="cap" x="0" y="${B[0]-20}">Số đơn</text>
    <g class="keys" transform="translate(${w-R},${B[0]-20})"><rect class="bar" x="-134" y="-9" width="10" height="10" rx="2"/><text x="-119">Hợp lệ</text><rect class="void" x="-62" y="-9" width="10" height="10" rx="2"/><text x="-47">Đã hủy</text></g>`;
  g+=grid(S,A)+grid(N,B)+`<line class="cross" id="cross" y1="${A[0]-6}" y2="${B[1]}" hidden/>`;
  const path=dots.map((p,i)=>(i?'L':'M')+p[0].toFixed(1)+' '+p[1].toFixed(1)).join('');
  g+=`<path class="wash" d="${path}L${X(c.length-1)} ${A[1]}L${X(0)} ${A[1]}Z"/><path class="run" d="${path}"/>`;
  c.forEach((r,i)=>{
    if(r.net||c.length===1)g+=`<circle class="dot" cx="${dots[i][0]}" cy="${dots[i][1]}" r="${slot<9?2.5:4}"/>`;
    const ok=r.orders-r.cancelled,y=N.y(ok),cap=(y0,y1,k)=>{const q=Math.min(3,bw/2,y1-y0),x=X(i)-bw/2;return y1-y0<=0?'':`<path class="${k}" d="M${x} ${y1}V${y0+q}Q${x} ${y0} ${x+q} ${y0}H${x+bw-q}Q${x+bw} ${y0} ${x+bw} ${y0+q}V${y1}Z"/>`};
    g+=cap(y,B[1],'bar')+cap(N.y(r.orders),y-(ok?Math.min(2,(y-N.y(r.orders))/2):0),'void');
    if(i%step===0)g+=`<text x="${X(i)}" y="${h-6}" text-anchor="middle">${r.label}</text>`;
  });
  const px=X(top),near=px>w-90?'end':px<L+50?'start':'middle';
  g+=`<text class="peak" x="${px}" y="${dots[top][1]-11}" text-anchor="${near}">${money(c[top].net)}</text></svg><div id="tip" role="status" hidden></div>`;
  box.innerHTML=g;
  const svg=box.firstChild,tip=$('tip'),cross=$('cross');let at=-1;
  const point=i=>{
    trend.at=at=Math.max(0,Math.min(c.length-1,i));const r=c[at];
    cross.removeAttribute('hidden');cross.setAttribute('x1',X(at));cross.setAttribute('x2',X(at));
    tip.innerHTML=`<strong>${r.name}</strong>${line('Hoa hồng',money(r.net))}${line('Đơn',whole(r.orders)+(r.cancelled?` (${r.cancelled} hủy)`:''))}${line('Doanh số',money(r.gmv))}${r.soft?'<small>Số tạm tính</small>':''}`;
    tip.hidden=false;const tw=tip.offsetWidth,x=X(at);tip.style.left=Math.max(0,x+14+tw>w?x-tw-14:x+14)+'px';
  },hide=()=>{tip.hidden=true;cross.setAttribute('hidden','')};
  trend.point=point;
  svg.onpointermove=svg.onpointerdown=e=>point(Math.floor((e.clientX-svg.getBoundingClientRect().left-L)/slot));
  svg.onpointerleave=hide;svg.onblur=hide;svg.onfocus=()=>{if(svg.matches(':focus-visible'))point(c.length-1)};
  svg.onkeydown=e=>{const d={ArrowLeft:-1,ArrowRight:1}[e.key];if(d){e.preventDefault();point(at+d)}};
}
function glance(){
  if(!data.stats)return notReady()+'</div>';
  const t=today(),x=total(t-29,t),o=total(t-59,t-30),vs=(k,show)=>change(x[k],o[k],comparable(t-59,t-30),show);
  return `<section class="card"><div class="head"><div><h2>Hiệu quả 30 ngày qua</h2><small>Theo ngày khách đặt hàng, giờ Việt Nam</small></div><button class="go" data-page="stats">Xem xu hướng</button></div><div class="cells glance">
    <div><span>Hoa hồng sau cùng</span><b>${money(x.net)}</b>${vs('net',money)}</div><div><span>Đơn</span><b>${whole(x.orders)}</b>${vs('orders')}</div><div><span>Doanh số</span><b>${money(x.gmv)}</b>${vs('gmv',money)}</div></div></section></div>`;
}
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-span],[data-group]');if(!el||!data||busy||page!=='stats'||!data.stats)return;const s='span' in el.dataset;
  f={...f,...(s?{range:el.dataset.span}:{tab:el.dataset.group})};
  if(s&&f.range==='own'&&!f.from){const t=today();f.from=dmy(t-13);f.to=dmy(t)}
  remember();
  if(s){$('page').querySelectorAll('[data-span]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.span===f.range));$('own').hidden=f.range!=='own';$('from').value=f.from;$('to').value=f.to}
  // Nút vừa bấm có thể đã được vẽ lại hoặc mất đi, nên đưa tiêu điểm về nút đang chọn.
  stats();$('page').querySelector(s?`.spans [data-span="${f.range}"]`:`[data-group="${f.tab}"]`)?.focus();
});
addEventListener('resize',()=>{clearTimeout(stats.t);stats.t=setTimeout(()=>{const s=data?.stats&&page==='stats'&&$('trend')&&span();if(s)trend(buckets(...s))},120)});

/* ---------- Trang chi tiết ---------- */
function openDetail(title,main,side=''){$('title').textContent=title;$('page').innerHTML=`<div class="two"><div>${main}</div>${side?`<section class="card pad">${side}</section>`:''}</div>`}
const problem='<div id="problem" class="problem" role="alert"></div>';
const act=(id,label,cls='')=>`<button type="button" class="btn ${cls}" data-act="${id}">${esc(label)}</button>`;
const bind=map=>$('page').querySelectorAll('[data-act]').forEach(b=>b.onclick=()=>{if(!busy)map[b.dataset.act]?.(b)});
const views={
  payout(p){
    const u=data.users.find(x=>x.user===p.user),out=qr?.id===p.id&&p.mine&&p.state==='transferring'?qr.out:null,at={pending:0,processing:1,transferring:2,uncertain:3,paid:4}[p.state],can=isOpen(p)&&(p.mine||p.state==='pending');
    const buttons={pending:act('process','Nhận xử lý','main')+act('decline','Từ chối'),processing:act('check','Kiểm tra người nhận','main')+act('decline','Từ chối'),
      transferring:act('paid','Ghi nhận đã chuyển khoản','main')+act('uncertain','Chưa rõ kết quả')+act('unsent','Chưa chuyển tiền'),uncertain:act('paid','Ghi nhận đã chuyển khoản','main')+act('failed','Chuyển khoản thất bại')}[p.state]||'';
    openDetail('Lệnh rút L'+p.id,`${p.state==='paid'?reportHtml(p):''}<section class="card pad"><div class="sum"><span class="big">${money(p.amount)}</span>${pill(W,payoutState(p))}</div>
      ${at==null||p.refund?'':`<ol class="steps">${['Tiếp nhận','Kiểm tra người nhận','Chuyển khoản','Ghi nhận'].map((s,i)=>`<li class="${i<at?'done':i===at?'now':''}">${s}</li>`).join('')}</ol>`}
      ${!out&&['transferring','uncertain'].includes(p.state)?'<p class="note wait">Tiền vẫn đang giữ. Kiểm tra sao kê, không chuyển lại. Chỉ hoàn ví khi chắc chắn chưa bị trừ tiền.</p>':''}
      <div id="work">${out?`<div class="pay"${qr.hidden?' hidden':''}><p class="note wait">QR chỉ hiện lần này. Đối chiếu người nhận, số tiền và nội dung trước khi chuyển.</p><img class="qr" width="240" alt="VietQR chuyển khoản" src="data:image/png;base64,${esc(out.png)}">${who(out)}</div><label class="c"><input type="checkbox" id="same"><span>Trên app ngân hàng, tên người nhận, số tài khoản và số tiền đều khớp thông tin ở trên.</span></label><p class="mute">Tên không khớp thì dừng lại và chọn Chưa chuyển tiền.</p>`:''}
      ${can?`<div class="acts">${buttons}</div>`:isOpen(p)?'<p class="note">Quản trị viên khác đang xử lý lệnh này.</p>':''}</div>${p.state==='paid'?'':problem}
      ${out?'':`<h3>Nơi nhận</h3>${line('Ngân hàng',p.bank)}${line('Số tài khoản','••••'+p.suffix)}`}${p.refund?line('Mã đã nhập',p.refund.reference):p.reference?line('Mã giao dịch',p.reference):''}${p.reason?line('Lý do từ chối',p.reason):''}
      ${line('Gửi lúc',when(p.created))}${p.state==='paid'?line('Nội dung chuyển khoản','HOANPHI L'+p.id):''}</section>`,
      `<h2>Khách</h2>${jump('Mã khách','users',p.user)}${u?line('Khả dụng',money(balance(u)))+line('Đang rút',money(u.reserved))+(u.deficit?line('Thiếu sau điều chỉnh',money(u.deficit)):''):''}
      <h3>Lịch sử lệnh</h3>${p.events.map(e=>line(W[e.state]?.[0]+' · '+e.actor,when(e.happened))).join('')}${p.refund?line('Đã hoàn ví · '+p.refund.actor,when(p.refund.happened)):''}`);
    if(p.state==='paid')setupReport(p);
    if(!can)return;
    if(out){const b=$('page').querySelector('[data-act=paid]');b.disabled=true;$('same').onchange=()=>{b.disabled=!$('same').checked}}
    const go=(action,note='',checked=false)=>send('payout',{number:p.id,revision:p.state,shown:p.shown,action,note,checked},async out=>{
      if(action==='qr'){p.shown=true;return check(out)}
      qr=null;drafts.delete(p.id+action);drafts.delete(p.id+action+'-why');
      if(!await load())return;
      if(action==='start'){
        const fresh=find('payout',String(p.id));
        if(fresh?.state!=='transferring'||!fresh.mine){draw();return toast('Trạng thái đã thay đổi. Hãy kiểm tra sao kê.')}
        if(lastJob()!==job){draw();return outdated('Một thẻ khác vừa thao tác nên không hiện mã QR.')}
        qr={id:p.id,out,version:data.payoutVersion,at:Date.now()};
      }
      draw();scrollTo(0,0);
      toast({process:'Đã nhận lệnh L',start:'Đã khóa lệnh và hiện QR cho L',paid:'Đã ghi nhận chuyển khoản L',uncertain:'Đang giữ tiền, chờ kiểm tra L'}[action]?.concat(p.id)||'Đã hoàn tiền về ví, lệnh L'+p.id);
    },' Tải lại và đối chiếu sao kê trước khi tiếp tục.');
    const step=(title,html,button,cls,submit)=>{
      $('problem').textContent='';$('work').innerHTML=`<form><h3>${title}</h3>${html}<div class="acts"><button type="button" class="btn" id="undo">Quay lại</button><button class="btn ${cls}">${button}</button></div></form>`;
      $('undo').onclick=()=>{if(!busy)draw()};$('work').querySelector('form').onsubmit=e=>{e.preventDefault();return submit()};$('work').scrollIntoView({block:'nearest'});
    };
    const check=out=>{step('Kiểm tra người nhận',who(out)+'<label class="c"><input type="checkbox" required id="sure"><span>Đã kiểm tra thông tin, số dư và chưa chuyển lần nào.</span></label><p class="mute">Bước sau sẽ khóa lệnh và hiện QR một lần.</p>','Bắt đầu chuyển, hiện QR','main',()=>go('start','',$('sure').checked))};
    const back=(action,title,sure,presets=[])=>finish(action,title,'Lý do hoàn ví, khách sẽ đọc được',5,160,sure,'Hoàn tiền về ví','risk',presets);
    const finish=(action,title,label,min,max,sure,button,cls,presets=[])=>{
      step(title,`${presets.length?`<fieldset><legend>Vì sao hoàn ví?</legend>${presets.map(([n],i)=>`<label><input type="radio" name="why" value="${i}" required>${n}</label>`).join('')}</fieldset>`:''}<label class="f">${label}<input id="noteText" required minlength="${min}" maxlength="${max}" autocomplete="off"></label><label class="c"><input type="checkbox" required id="sure"><span>${sure}</span></label>`,button,cls,()=>go(action,$('noteText').value,$('sure').checked));
      const n=$('noteText'),k=p.id+action;
      draft(n,k,()=>$('sure').checked=false);
      document.querySelectorAll('[name=why]').forEach(r=>{
        r.checked=drafts.get(k+'-why')===r.value;
        r.onchange=()=>{drafts.set(k+'-why',r.value);n.value=presets[r.value][1];n.oninput()};
      });
      if(!presets.length)n.focus();
    };
    bind({process:()=>go('process'),check:()=>go('qr'),decline:()=>back('decline','Từ chối lệnh rút','Chưa chuyển tiền và không có giao dịch đang chờ.'),
      paid:()=>{if(!out||$('same').checked)finish('paid','Ghi nhận đã chuyển khoản','Mã giao dịch ngân hàng',4,64,'Đã kiểm tra sao kê, giao dịch thành công đúng người và đúng số tiền.','Ghi nhận đã chuyển khoản','main')},
      uncertain:()=>step('Chưa rõ kết quả','<p class="note wait">Tiền tiếp tục được giữ và lệnh chuyển sang Đang kiểm tra giao dịch. Không chuyển lại khi chưa rõ kết quả.</p>','Giữ tiền để kiểm tra','main',()=>go('uncertain')),
      failed:()=>back('failed','Chuyển khoản thất bại','Đã xem lịch sử ngân hàng: không bị trừ tiền và không còn giao dịch chờ.',[['Ngân hàng báo giao dịch thất bại','Ngân hàng báo chuyển khoản không thành công.'],['Chưa phát sinh giao dịch nào','Chưa thực hiện chuyển khoản, tiền đã trả về ví.']]),
      unsent:()=>back('unsent','Chưa chuyển tiền','Chưa bấm chuyển trong app ngân hàng. Đã xem lịch sử: không bị trừ tiền và không có giao dịch chờ.',[['Tên người nhận không khớp','Tên chủ tài khoản không khớp với ngân hàng. Kiểm tra lại tài khoản nhận tiền.'],['Dừng vì lý do khác','Chưa thực hiện chuyển khoản, tiền đã trả về ví.']])});
  },
  async support(t){
    const current=view,id=t.reference;openDetail('Yêu cầu '+id,'<section class="card pad mute">Đang tải nội dung…</section>');
    try{t=await api('support',{reference:id})}catch(e){if(view===current)$('page').innerHTML=`<p class="note bad">${esc(e.message)}</p>`;return}
    if(view!==current)return;
    const live=['open','review'].includes(t.state);
    // Chỉ dẫn sang đơn của chính khách này, giống điều kiện tra đơn trên máy chủ.
    const own=data.orders.filter(o=>o.user===t.user&&!o.disputed&&[o.order_sn?.toUpperCase(),o.checkout].includes(t.code));
    openDetail('Yêu cầu '+id,`<section class="card pad"><div class="sum"><h2>${esc(topics[t.topic])}</h2>${pill(Q,t.state)}</div><div class="quote"><small>Khách viết</small><p>${esc(t.note||'Không có ghi chú')}</p></div>
      ${t.photo?`<h3>Ảnh khách gửi</h3><button class="photo" aria-haspopup="dialog" type="button" data-act="photo" aria-label="Xem ảnh toàn màn hình"><img alt="Ảnh đơn hàng do khách gửi" src="data:image/jpeg;base64,${esc(t.photo)}"></button>`:''}${t.reply?`<h3>Trả lời gần nhất</h3><p>${esc(t.reply)}</p>`:''}
      ${live?`<form id="reply"><label class="f">Kết quả<select id="result"><option value="review">Đang kiểm tra</option><option value="success">Thành công</option><option value="failed">Thất bại</option><option value="closed">Đóng yêu cầu</option></select></label>
      <label class="f" id="replyBox"><span id="replyLabel">Trả lời khách</span><textarea id="replyText" required maxlength="500"></textarea></label><div id="auto" class="quote" hidden><small>Khách sẽ nhận được</small><p>${esc(t.successMessage)}</p></div>${problem}<div class="acts"><button class="btn main">Gửi trả lời</button></div></form>`:''}</section>`,
      `<h2>Thông tin</h2>${jump('Khách','users',t.user)}${own.length===1?jump('Mã đơn','box',own[0].checkout,t.code):line('Mã đơn',t.code)}${line('Ngày đặt',t.ordered_on||'Chưa cung cấp')}${line('Gửi lúc',when(t.created))}`);
    bind({photo:b=>showTicketPhoto(b.querySelector('img'))});
    if(!live)return;
    const text=$('replyText'),res=$('result'),k=v=>id+v;let cur=drafts.get(id+'-result')||res.value;
    res.value=cur;text.oninput=()=>{
      // Máy chủ chỉ nhận một dòng.
      if(/[\r\n]/.test(text.value))text.value=text.value.replace(/\s*[\r\n]+\s*/g,' ');
      drafts.set(k(cur),text.value);
    };
    res.onchange=()=>{cur=res.value;drafts.set(id+'-result',cur);const ok=cur==='success',no=cur==='failed';$('replyBox').hidden=text.disabled=ok;$('auto').hidden=!ok;text.maxLength=no?450:500;$('replyLabel').textContent=no?'Lý do thất bại, khách sẽ đọc được':'Trả lời khách';text.value=drafts.get(k(cur))||'';$('problem').textContent=''};
    res.onchange();
    $('reply').onsubmit=e=>{e.preventDefault();send('support',{reference:id,revision:t.revision,state:cur,reply:text.value.trim()},async()=>{drafts.delete(k(cur));drafts.delete(id+'-result');await updated('Đã gửi trả lời cho '+id)})};
  },
  box(o){
    const off=o.disputed||o.status==='cancelled';
    openDetail('Đơn '+(o.order_sn||'#'+o.checkout),`<section class="card pad"><div class="sum"><div><span class="big ${o.phase==='credited'?'in':''}">${off?'—':money(o.share)}</span><br><small>${o.phase==='credited'?'Tiền hoàn đã vào ví':'Tiền hoàn dự kiến'}</small></div>${pill(O,o.phase)}</div><h2>${esc(o.name||'Đơn Shopee')}</h2>
      ${o.phase==='ready'?'<p class="note">Kiểm tra tiền sàn đã chuyển trước khi xác nhận kỳ bằng /settle trên Telegram.</p>':o.phase==='review'?'<p class="note bad">Kiểm tra dữ liệu và sổ ví bằng /ledger trên Telegram trước khi xử lý.</p>':''}
      <h3>Cách tính</h3>${line('Hoa hồng ước tính',money(o.net))}${line('Phần của khách, '+percent(o.bps),money(o.before_fee))}${line('Phí dịch vụ',o.service==null?'—':'−'+money(o.service))}${line('Thuế tạm trừ',o.withholding==null?'—':'−'+money(o.withholding))}${line('Tiền hoàn',off?'—':money(o.share),'total')}</section>`,
      `<h2>Thông tin đơn</h2>${jump('Khách','users',o.user)}${line('Mã đơn Shopee',o.order_sn)}${line('Mã thanh toán',o.checkout)}${line('Trạng thái Shopee',shopee[o.status])}${line('Hoa hồng Shopee',o.commission_status||'Chưa có kết quả')}${line('Giá trị đơn',money(o.gmv))}${line('Đặt hàng',when(o.purchased))}${line('Ghi nhận',when(o.recorded))}${line('Hoàn thành',when(o.completed))}${o.batch?line('Kỳ đối soát',batchName(o.batch)):''}`);
  },
  async users(u){
    const current=view,id=u.user;openDetail('Khách '+id,'<section class="card pad mute">Đang tải hồ sơ…</section>');let r;
    try{
      // Số dư và biến động ví phải cùng thời điểm, nên lấy cùng lúc.
      const old=data,[got,fresh]=await Promise.all([api('profile',{user:id}),api('snapshot')]);
      r=got;
      if(view===current&&data===old){
        // Giữ lệnh rút và hỗ trợ cũ để lần tự cập nhật sau còn báo việc mới.
        const {payouts,support,payoutVersion,caseVersion,supportVersion}=data;
        Object.assign(data,fresh,{payouts,support,payoutVersion,caseVersion,supportVersion});
        u=find('users',id)||u;
      }
    }catch(e){if(view===current)$('page').innerHTML=`<p class="note bad">${esc(e.message)}</p>`;return}
    if(view!==current)return;
    const pays=data.payouts.filter(p=>p.user===id),word={rate:'Tỷ lệ riêng',locked:'Quyền truy cập',note:'Ghi chú nội bộ'},say=(a,v)=>a==='rate'?(v==null?'Mặc định':percent(v)):a==='locked'?(v?'Đã khóa':'Hoạt động'):v||'Trống';
    const part=(t,a,fn)=>`<details><summary>${t} · ${a.length}</summary><div>${a.map(fn).join('')||'<p class="mute">Chưa có dữ liệu.</p>'}</div></details>`;
    openDetail('Khách '+id,`<section class="card pad"><div class="sum"><div><span class="big">${money(balance(u))}</span><br><small>Khả dụng</small></div><span class="pill ${r.locked?'bad':r.admin?'':'ok'}">${r.admin?'Quản trị viên':say('locked',r.locked)}</span></div>
      ${line('Đang rút',money(u.reserved))}${line('Tạm giữ',money(data.audit.balanced?u.adjustment:null))}${line('Đã chuyển khoản',money(u.paid))}${u.bonus?line('Thưởng xếp hạng đã cộng',money(u.bonus)):''}
      <h3>Tài khoản</h3>${line('Telegram',r.telegram)}${line('Liên kết ứng dụng',r.linked?when(r.linked):'Chưa liên kết')}${line('Tỷ lệ link mới',percent(r.rate??r.default)+(r.rate==null?', mặc định':', riêng'))}${line('Ghi chú nội bộ',r.note||'Chưa có')}
      <div id="work"><div class="acts">${act('rate','Đặt tỷ lệ')}${act('note','Sửa ghi chú')}${r.admin?'':act('locked',r.locked?'Mở khóa':'Khóa tài khoản',r.locked?'main':'risk')}</div></div>${problem}</section>`,
      `<h2>Liên quan</h2><div class="acts"><button class="btn" data-page="box" data-f='${esc(JSON.stringify({q:id}))}'>Xem ${data.orders.filter(o=>o.user===id).length} đơn hàng</button></div><p></p>
      ${part('Lệnh rút',pays,p=>jump('L'+p.id+' · '+W[payoutState(p)]?.[0],'payout',p.id,money(p.amount)))}${part('Yêu cầu hỗ trợ',r.tickets,t=>jump(topics[t.topic]+' · '+Q[t.state][0],'support',t.reference))}
      ${part('Biến động ví',r.ledger,x=>`<article><b>${esc({credit:'Vào ví',hold:'Tạm giữ',restore:'Gỡ tạm giữ'}[x.kind])} ${money(x.amount)}</b><small>${when(x.happened)} · đơn ${esc(x.checkout)} · ${esc(batchName(x.batch))}</small></article>`)}
      ${part('Link đã tạo',r.links,x=>`<article><b>${esc(x.name||'Sản phẩm Shopee')}</b><small>${when(x.created)} · ${percent(x.bps)}</small>${esc(x.short)}</article>`)}
      ${part('Nhật ký thay đổi',r.log,x=>`<article><b>${esc(word[x.action])}: ${esc(say(x.action,x.previous))} → ${esc(say(x.action,x.updated))}</b><small>${when(x.happened)} · Admin ${esc(x.actor)}</small>${esc(x.reason)}</article>`)}`);
    const edit=(a,val,why)=>{
      const key='account:'+id+':'+a, saved=drafts.get(key);
      // Hồ sơ vừa được người khác sửa thì chỉ giữ lại lý do, không điền đè giá trị mới.
      if(saved?.revision===r.revision)val??=saved.val;why??=saved?.why??'';
      const title=a==='locked'?(r.locked?'Mở khóa tài khoản':'Khóa tài khoản'):a==='rate'?'Đặt tỷ lệ':'Sửa ghi chú',say2=m=>{$('problem').textContent=m;$('problem').scrollIntoView({block:'nearest'})};$('problem').textContent='';
      $('work').innerHTML=`<form><h3>${title}</h3>${a==='rate'?`<label class="f">Phần trăm hoàn cho link mới<input id="value" inputmode="decimal" placeholder="Để trống để dùng mặc định ${percent(r.default)}" value="${esc(val??(r.rate==null?'':r.rate/100))}"></label><p class="mute">Nhập từ 0 đến 100. Link cũ giữ nguyên tỷ lệ.</p>`:a==='note'?`<label class="f">Chỉ quản trị viên xem được<input id="value" maxlength="400" value="${esc(val??r.note??'')}"></label>`:`<p class="note ${r.locked?'':'bad'}">${r.locked?'Khách dùng lại được ứng dụng và bot.':'Khách không vào được ứng dụng và bot. Số dư và lịch sử được giữ nguyên.'}</p>`}
        <label class="f">Lý do thay đổi<input id="reason" maxlength="160" required autocomplete="off" value="${esc(why)}"></label><div class="acts"><button type="button" class="btn" id="undo">Quay lại</button><button class="btn main">Xem lại</button></div></form>`;
      $('work').oninput=()=>drafts.set(key,{val:$('value')?.value,why:$('reason').value,revision:r.revision});
      $('undo').onclick=()=>draw();$('work').scrollIntoView({block:'nearest'});
      $('work').querySelector('form').onsubmit=e=>{
        e.preventDefault();const typed=$('value')?.value.trim();let v=a==='locked'?!r.locked:typed;const reason=$('reason').value.trim();
        if(a==='rate'){if(v&&!/^\d{1,3}([.,]\d{1,2})?$/.test(v))return say2('Nhập tỷ lệ từ 0 đến 100, tối đa 2 chữ số thập phân.');v=v?Math.round(Number(v.replace(',','.'))*100):null;if(v>10000)return say2('Tỷ lệ tối đa 100%.')}
        if(!reason)return say2('Nhập lý do thay đổi.');if(say(a,v)===say(a,r[a])&&a!=='note')return say2('Chưa có thay đổi.');
        $('problem').textContent='';$('work').innerHTML=`<h3>${title}</h3>${line('Hiện tại',say(a,r[a]))}${line('Sau khi lưu',say(a,v))}${line('Lý do',reason)}<div class="acts"><button type="button" class="btn" id="undo">Sửa lại</button><button type="button" class="btn ${a==='locked'&&!r.locked?'risk':'main'}" id="save">Lưu thay đổi</button></div>`;
        $('undo').onclick=()=>edit(a,typed,reason);$('save').onclick=()=>send('account',{user:id,revision:r.revision,action:a,value:v,reason},async()=>{drafts.delete(key);await updated('Đã lưu thay đổi cho '+id)});
      };
    };
    bind({rate:()=>edit('rate'),note:()=>edit('note'),locked:()=>edit('locked')});
  },
  wallet(r){
    openDetail('Lệnh rút thử T'+r.id,`<section class="card pad"><div class="sum"><span class="big">${money(r.amount)}</span>${pill(X,r.state)}</div><p class="note wait">Chỉ là mô phỏng, không chuyển tiền thật. Mỗi lần xử lý sẽ gửi tin cho tài khoản thử nghiệm.</p>
      <div id="work">${r.can_handle?`<div class="acts">${r.state==='pending'?act('process','Nhận xử lý','main'):act('paid','Ghi nhận đã chi thử','main')+act('qr','Xem QR mẫu')}${act('decline','Từ chối')}</div>`:r.state==='processing'?'<p class="note">Quản trị viên khác đang xử lý lệnh này.</p>':''}</div>${problem}
      <h3>Nơi nhận mẫu</h3>${line('Ngân hàng',r.bank)}${line('Số tài khoản',r.number)}${line('Tên',r.holder)}${r.reason?line('Lý do từ chối',r.reason):''}${r.reference?line('Mã biên nhận',r.reference):''}</section>`,
      `<h2>Ví thử</h2>${line('Trước khi giữ',money(r.before_vnd))}${line('Sau khi giữ',money(r.after_vnd))}<h3>Lịch sử lệnh</h3>${r.events.map(e=>line({hold:'Khách gửi, giữ tiền',process:'Đang xử lý',decline:'Từ chối · đã hoàn ví',paid:'Đã chi thử',cancel:'Khách đã hủy'}[e.kind],when(e.happened))).join('')}`);
    const key=a=>'trial:'+r.id+':'+a;
    const revision=data.trial.revision,go=(action,note)=>send('trial',{number:r.id,revision,action,note},async()=>{drafts.delete(key(action));await updated('Đã cập nhật lệnh thử T'+r.id)},' Nếu ví đã thay đổi, hãy bấm Tải lại.');
    const ask=(action,label,value,max,button,cls)=>{$('work').innerHTML=`<form>${max?`<label class="f">${label}<input id="noteText" required maxlength="${max}" value="${esc(value)}"></label>`:`<p>${esc(label)}</p>`}<div class="acts"><button type="button" class="btn" id="undo">Quay lại</button><button class="btn ${cls}">${button}</button></div></form>`;$('undo').onclick=()=>draw();if(max){draft($('noteText'),key(action));$('noteText').focus()}$('work').firstChild.onsubmit=e=>{e.preventDefault();go(action,$('noteText')?.value)}};
    bind({process:()=>ask('process','Nhận xử lý lệnh thử T'+r.id+', '+money(r.amount)+'?','',0,'Nhận xử lý','main'),paid:()=>ask('paid','Mã biên nhận, không trùng','TEST-T'+r.id,29,'Ghi nhận đã chi thử','main'),decline:()=>ask('decline','Lý do từ chối, từ 5 đến 120 ký tự, không kèm số','',120,'Hoàn tiền về ví thử','risk'),
      qr:()=>send('qr',{number:r.id,revision},out=>{draw();$('work').insertAdjacentHTML('beforeend',`<img class="qr" alt="QR văn bản mô phỏng" src="data:image/png;base64,${esc(out.png)}">`)})});
  }
};
const who=o=>line('Ngân hàng',o.bank)+line('Số tài khoản',o.number)+line('Tên khách khai',o.holder)+line('Số tiền',money(o.amount))+line('Nội dung',o.memo);
function showTicketPhoto(source){
  const viewer=document.createElement('dialog');
  viewer.id='photoViewer';
  viewer.setAttribute('aria-label','Ảnh khách gửi');
  viewer.innerHTML=`<div class="photoTools">
    <button type="button" aria-pressed="false">Phóng to</button>
    <button type="button" autofocus aria-label="Đóng ảnh">✕</button>
  </div><div class="photoStage"></div>`;
  const [zoom,close]=viewer.querySelectorAll('button');
  const stage=viewer.querySelector('.photoStage');
  const image=source.cloneNode();
  stage.append(image);
  const dismiss=()=>viewer.close();
  const toggle=()=>{
    const enlarged=stage.classList.toggle('enlarged');
    zoom.setAttribute('aria-pressed',String(enlarged));
    zoom.textContent=enlarged?'Vừa màn hình':'Phóng to';
    stage.scrollTo((stage.scrollWidth-stage.clientWidth)/2,(stage.scrollHeight-stage.clientHeight)/2);
  };
  zoom.onclick=toggle;
  image.onclick=toggle;
  close.onclick=dismiss;
  viewer.onclick=e=>{if(e.target===stage||e.target===viewer)dismiss();};
  viewer.onclose=()=>{
    viewer.remove();
  };
  document.body.append(viewer);
  viewer.showModal();
}

const caseReply=r=>`Mình đã xem lịch sử biến động: lệnh này đã chuyển thành công tới ${r.bank} ••••${r.suffix}. Bạn tìm trong lịch sử giao dịch theo mã ${r.reference} hoặc nội dung HOANPHI L${r.id} nhé.`;

// Các bước check, bank và returned chỉ còn trong lịch sử của phiên bản trước.
function reportHtml(p){
  const c=p.case, active=reported(p), back=p.refund;
  const summary=c?`<div class="sum"><h2>${REPORT}</h2><span>
    ${overdue(p)?'<span class="pill bad">Quá 24 giờ</span>':''}${pill(R,c.state)}</span></div>
    <div class="quote"><b>${esc(reasons[c.why])}</b><small>${when(c.opened)} · qua ${c.via==='app'?'ứng dụng':'Telegram'}</small>
      ${c.note?`<p>${esc(c.note)}</p>`:''}</div>
    ${c.returned?line('Ngân hàng trả lại tiền · mã đã ghi',c.returned):''}
    ${c.reply?`<div class="quote"><small>Đã trả lời khách</small><p>${esc(c.reply)}</p></div>`:''}`:'';
  const action=back?`<p class="note ok"><b>Đã hoàn ${money(p.amount)} vào ví khách.</b>
    ${esc(back.actor)} · ${when(back.happened)}. Không chuyển khoản lại lệnh này. Lệnh không hoàn hoặc báo lại được nữa.</p>`:
    active?`<h3>Lịch sử biến động có lệnh này không?</h3>
      <p>Tìm nội dung <b>HOANPHI L${esc(p.id)}</b>, số tiền <b>${money(p.amount)}</b> trong ứng dụng ngân hàng. Chưa chắc thì xem lại sau.</p>
      ${c.returned?'<p class="note wait">Bản trước đã ghi ngân hàng trả lại tiền. Kiểm tra lại rồi hoàn vào ví khách.</p>':''}
      <div class="acts">${c.returned?'':act('answer','Có, đã chuyển · Trả lời khách','main')}
      ${p.mine?act('refund','Không có, chưa chuyển · Hoàn vào ví khách'):''}</div>
      ${p.mine?'':'<small>Chỉ người đã ghi nhận chuyển lệnh này mới hoàn ví được.</small>'}`:
    p.mine?`<div class="acts">${act('refund','Ghi nhầm? Hoàn vào ví khách')}</div><small>Chỉ dùng khi thực tế chưa chuyển khoản.</small>`:'';
  const match=active?`<details open><summary>Đối chiếu với sao kê</summary>
    <div>${line('Ghi nhận đã chuyển',when(p.updated))}
    ${p.marked?`<form id="match"><label class="f" for="account">Số tài khoản trên biên lai ngân hàng</label>
      <div class="inline"><input id="account" inputmode="numeric" autocomplete="off" maxlength="30" required placeholder="Dán đủ số tài khoản"><button class="btn">So khớp</button></div>
      </form><div id="matched" role="status"></div>`:'<p class="mute">Lệnh này không lưu dấu đối chiếu nên không so khớp được. Kiểm tra bằng mã giao dịch, số tiền và 4 số cuối.</p>'}</div></details>`:'';
  const history=c?`<details><summary>Ghi chú nội bộ và lịch sử</summary><div>
    <form id="memo"><label class="f" for="memoText">Ghi chú, khách không thấy</label>
      <div class="inline"><input id="memoText" maxlength="300" autocomplete="off" value="${esc(c.memo??'')}"><button class="btn">Lưu</button></div><div id="memoNew"></div></form>
    <h3>Lịch sử yêu cầu</h3>${c.events.map(e=>line(caseSteps[e.kind]+' · '+e.actor,when(e.happened))+(e.detail?`<small>${esc(e.detail)}</small>`:'')).join('')}</div></details>`:'';
  if(!summary&&!action)return '';
  return `<section class="card pad report">${summary}<div id="caseWork">${action}</div>${problem}${match}${history}</section>`;
}

function setupReport(p){
  const c=p.case, key=action=>'case:'+p.id+':'+action;
  let mine='';
  function post(action,body){
    return send('payout-case',{number:p.id,version:c?.version??0,action,...body},async()=>{
      drafts.delete(key(action));
      await updated({done:'Đã gửi trả lời cho khách',refund:'Đã hoàn '+money(p.amount)+' vào ví khách',memo:'Đã lưu ghi chú L'+p.id}[action]);
    });
  }
  if(c){
    const memo=$('memoText'),saved=drafts.get(key('memo')),now=c.memo??'';
    memo.oninput=()=>drafts.set(key('memo'),{text:memo.value,base:now});
    if(saved&&saved.base===now)memo.value=saved.text;
    else if(saved){
      mine=saved.text;
      $('memoNew').innerHTML=`<p class="note wait">Ghi chú đã được sửa ở nơi khác. Bạn đang viết dở: “${esc(saved.text)}”</p>${act('memoUse','Dùng nội dung của tôi')}`;
    }
    $('memo').onsubmit=e=>{e.preventDefault();return post('memo',{text:$('memoText').value})};
  }
  if($('match')){
    const input=$('account'),out=$('matched');
    input.oninput=()=>{out.textContent=''};
    $('match').onsubmit=e=>{
      e.preventDefault();
      const account=input.value;
      out.textContent='';
      return send('payout-case',{number:p.id,action:'match',account},({match})=>{
        if(input.value!==account)return;
        out.innerHTML=match===true?`<p class="note ok"><b>Dãy số khớp với tài khoản khách khai.</b> Kiểm tra thêm ngân hàng trên biên lai đúng là ${esc(p.bank)} và giao dịch đã thành công.</p>`:
          match===false?'<p class="note bad">Không khớp. Kiểm tra đã dán đủ và đúng số chưa. Nếu vẫn không khớp thì chưa trả lời khách là đã chuyển đúng tài khoản.</p>':
          '<p class="note wait">Không đủ dữ liệu để so khớp. Kiểm tra bằng mã giao dịch và sao kê.</p>';
      });
    };
  }
  function form(action,title,content,check,button){
    $('problem').textContent='';
    $('caseWork').innerHTML=`<form id="caseForm"><h3>${title} · L${esc(p.id)}</h3>${content}
      <label class="c"><input type="checkbox" id="caseSure" required><span>${check}</span></label>
      <div class="acts"><button type="button" class="btn" id="undo">Quay lại</button>
      <button class="btn ${action==='refund'?'risk':'main'}">${button}</button></div></form>`;
    $('undo').onclick=()=>draw();
    $('caseForm').onsubmit=e=>{
      e.preventDefault();
      if(!$('caseSure').checked)return;
      const body={checked:true};
      if(action==='done')body.text=$('caseText').value;
      return post(action,body);
    };
    $('caseForm').scrollIntoView({block:'nearest'});
  }
  bind({
    memoUse(){
      const memo=$('memoText');
      memo.value=mine;memo.oninput();$('memoNew').replaceChildren();memo.focus();
    },
    answer(){
      form('done','Trả lời khách',`<label class="f">Nội dung gửi khách<textarea id="caseText" required minlength="5" maxlength="500" rows="5"></textarea></label>
        <small>Số dư ví không thay đổi. Khách báo lại được nếu vẫn chưa nhận được tiền.</small>`,
        'Tôi đã thấy giao dịch, đúng số tiền và đúng số tài khoản khách khai.','Gửi trả lời');
      const text=$('caseText');
      text.value=caseReply(p);
      draft(text,key('done'),()=>$('caseSure').checked=false);
      text.focus();
    },
    refund(){
      const u=data.users.find(x=>x.user===p.user);
      const after=!u||balance(u)==null?null:balance(u)-(u.deficit??0)+p.amount;
      form('refund','Hoàn vào ví khách',line('Số tiền',money(p.amount))+
        line('Số dư sau khi hoàn',money(after==null?null:Math.max(0,after)))+
        (after<0?`<p class="note wait">Khoản này bù vào phần thiếu sau điều chỉnh, vẫn còn thiếu ${money(-after)}.</p>`:'')+
        '<small>Chỉ hoàn được một lần và không đảo lại được. Khách nhận thông báo ngay.</small>',
        c?.returned?'Ngân hàng đã trả đủ số tiền này về tài khoản của tôi và tôi sẽ không chuyển lại lệnh này.':
          'Tôi chưa bị trừ tiền, không có giao dịch đang chờ và sẽ không chuyển lại lệnh này.',
        'Hoàn '+money(p.amount)+' vào ví');
      $('caseSure').focus();
    }
  });
}

/* ---------- Sự kiện ---------- */
document.addEventListener('click',e=>{
  const el=e.target.closest('[data-page],[data-open],[data-filter],[data-move],[data-prize],#back,#exit,#reload');if(!el||!token||busy)return;
  if(el.id==='exit')return guard(()=>{
    // Quên phiên trên trình duyệt trước, rồi mới báo máy chủ, để F5 giữa chừng không mở lại phiên.
    const old=token;lock();
    history.replaceState({depth,back:''},'',location.pathname);
    fetch('/logout',{method:'POST',keepalive:true,headers:{'Content-Type':'application/json','X-Session':old},body:'{}'}).catch(()=>{});
  });
  if(el.id==='reload')return guard(()=>start(false));
  if(!data)return;const d=el.dataset;
  if(d.page)visit(d.page,{f:d.f?JSON.parse(d.f):{},menu:'menu' in d});
  else if(d.open)visit(d.open,{id:d.id});
  else if('filter' in d){f={...f,tab:d.filter,state:'',offset:''};remember();$('page').innerHTML=pages[page]();fill();$('page').querySelector('[aria-pressed=true]')?.focus()}
  else if(d.move){f.offset=String(Math.max(0,(+f.offset||0)+ +d.move)||'');remember();fill();scrollTo(0,0)}
  else if(d.prize)prize(d.prize);
  else if(el.id==='back'){if(history.state?.back)guard(()=>history.back());else visit(page==='wallet'&&!detail?'settings':page,{menu:true})}
});
function prize(month){
  const m=data.ranking.find(x=>x.month===month),b=$('c'+month);if(!m?.ready)return;
  $('page').querySelectorAll('.confirm').forEach(el=>{el.hidden=true;el.replaceChildren()});
  b.hidden=false;
  b.innerHTML=`<form>${m.rows.filter(r=>r.prize>0).map(r=>line('#'+r.place+' · '+r.user,money(r.prize))).join('')}${line('Tổng cộng vào ví khách',money(sum(m.rows,'prize')),'total')}<p class="note wait">Tiền vào ví ngay và khách rút được. Duyệt xong, bảng tháng này được giữ nguyên và không hoàn tác được.${m.held?' '+esc(m.held)+' đơn đang tạm giữ sẽ không được tính, kể cả khi khôi phục sau này.':''}</p><label class="c"><input type="checkbox" id="sure" required><span>Tôi đã kiểm tra danh sách và số tiền.</span></label><div id="problem" class="problem" role="alert"></div><div class="acts"><button type="button" class="btn" id="undo">Quay lại</button><button class="btn main">Cộng ${money(sum(m.rows,'prize'))} vào ví khách</button></div></form>`;
  $('undo').onclick=()=>{b.hidden=true;b.replaceChildren()};b.firstChild.onsubmit=e=>{e.preventDefault();if(!$('sure').checked)return;return send('ranking',{month,revision:m.revision,checked:$('sure').checked},()=>updated('Đã cộng thưởng '+monthName(month)))};
}
document.addEventListener('keydown',e=>{if(['Enter',' '].includes(e.key)&&e.target.matches('tr[data-open]')){e.preventDefault();e.target.click()}if(e.key==='/'&&$('q')&&!e.target.matches('input,textarea,select')){e.preventDefault();$('q').focus()}});
$('page').addEventListener('input',e=>{const {id,value}=e.target;if(!detail&&keys.includes(id)){f[id]=value;f.offset='';if(id==='range')$('own').hidden=value!=='own';fill();remember()}});
const daily=()=>['home','stats'].includes(page);
async function poll(){
  if(!token||busy||polling||stale===true||document.hidden)return;
  if(!data)return stale?start():undefined;
  if(detail||document.querySelector('#page form'))return;
  polling=true;
  const old=data,current=view,mark=writes,moved=()=>view!==current||data!==old||writes!==mark||busy||detail;
  try{const n=await api('payout-status');if(moved())return;
    if(stale||n.version!==old.payoutVersion||(n.supportVersion||'')!==(old.supportVersion||'')||(n.cases||0)!==(old.caseVersion||0)||(daily()&&(n.statsVersion||'')!==(old.statsVersion||''))){
      const next=await api('snapshot');if(moved()||document.querySelector('#page form'))return;
      const had=new Set(old.payouts.map(r=>r.id)),got=new Set(old.support.map(t=>t.reference)),told=new Set(old.payouts.filter(r=>r.case?.state==='new').map(r=>r.id));data=next;stale=false;
      if(page==='stats'&&!data.stats)draw();else if($('list')&&document.activeElement?.matches('#page input,#page select')){chrome();fill();const tabs=$('page').querySelector('.tabs');if(tabs){const temp=document.createElement('div');temp.innerHTML=pages[page]();tabs.replaceWith(temp.querySelector('.tabs'))}}else if(page==='stats'&&$('list')&&data.stats){chrome();fill()}else draw();
      const msg=[[next.payouts.filter(r=>r.case?.state==='new'&&!told.has(r.id)).length,' khách báo chưa nhận tiền'],[next.support.filter(t=>!got.has(t.reference)).length,' yêu cầu hỗ trợ mới'],[next.payouts.filter(r=>r.state==='pending'&&!had.has(r.id)).length,' lệnh rút mới']].filter(x=>x[0]).map(x=>x.join('')).join(' · ');if(msg)toast(msg)}
    else{const before=data.payouts.filter(overdue).length,date=dayOf(data.now);data.now=Math.max(data.now,Math.floor(Date.now()/1000));if(page==='payout'&&!document.activeElement?.closest('#list'))fill();if(page==='home'&&before!==data.payouts.filter(overdue).length||daily()&&date!==dayOf(data.now)){if(page==='stats'&&$('list'))fill();else draw()}}
  }catch{if(token&&!moved())outdated('Không thể tự cập nhật.','offline')}finally{polling=false}
}
setInterval(poll,10000);
// Trình duyệt khác hoặc Telegram cũng xử lý được lệnh đang hiện QR, nên phải hỏi lại máy chủ liên tục.
// Quá 8 giây chưa xác nhận được (mất kết nối, máy vừa ngủ dậy) thì tạm che QR cho đến khi hỏi được.
let watching=false;
function cover(hide){
  if(!qr||Boolean(qr.hidden)===hide)return;
  qr.hidden=hide;
  const box=document.querySelector('#work .pay');if(box)box.hidden=hide;
  if(!stale)warn(hide?'Chưa kiểm tra được lệnh này nên tạm ẩn mã QR. Đừng chuyển tiền.':'');
}
async function watch(){
  if(!qr||!token)return;
  if(Date.now()-qr.at>8000)cover(true);
  if(busy||watching)return;
  watching=true;
  const mine=qr,asked=Date.now();
  try{
    const {version}=await api('payout-status');
    if(qr!==mine||busy)return;
    if(version!==mine.version){
      const p=(await api('snapshot')).payouts.find(r=>r.id===mine.id);
      if(qr!==mine||busy)return;
      if(p?.state!=='transferring'||!p.mine){
        qr=null;draw();
        return outdated('Lệnh này vừa được xử lý ở nơi khác nên mã QR đã được gỡ. Đừng chuyển tiền.');
      }
      mine.version=version;
    }
    mine.at=asked;cover(false);
  }catch{}finally{watching=false}
}
setInterval(watch,3000);
addEventListener('focus',watch);
document.addEventListener('visibilitychange',watch);
async function start(restore=true){
  if(busy)return;
  busy=true;
  const sent=token,y=scrollY;
  depth=history.state?.depth||0;
  try{
    if(!await load())return;
    read();
    history.replaceState(history.state||{depth,back:''},'',address());
    show(restore?ys[depth]||0:y);
  }finally{if(sent===token)busy=false}
}
$('login').onsubmit=async e=>{e.preventDefault();const b=e.target.querySelector('button');b.disabled=true;$('error').textContent='';
  try{const {token:t,seconds}=await api('login',{code:$('code').value.trim()}),until=Date.now()+seconds*1000;enter(t,until);store.set({t,until});$('code').value='';await start()}catch(err){$('error').textContent=err.message}finally{b.disabled=false}};
const session=store.get();
if(session?.t&&session.until>Date.now()){
  try{ys=JSON.parse(sessionStorage.getItem('admin-cuon'))||{}}catch{}
  enter(session.t,session.until);
  start();
}else lock();
// Đăng xuất hoặc đăng nhập lại ở thẻ khác thì thẻ này khóa ngay, không chờ lần hỏi máy chủ kế tiếp.
addEventListener('storage',e=>{
  // Thẻ khác vừa xử lý việc gì đó thì bỏ QR ở đây, để không ai quét một lệnh có thể đã hoàn ví.
  if(token&&e.key==='admin-viec'&&qr){qr=null;if(!busy)draw();return outdated('Một thẻ khác vừa thao tác nên mã QR ở đây đã được gỡ.')}
  if(token&&(e.key==='admin-phien'||e.key===null)&&store.get()?.t!==token)lock('Phiên này đã kết thúc ở thẻ khác. Tải lại trang để tiếp tục.');
});
