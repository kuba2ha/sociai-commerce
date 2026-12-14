/* SOCIAI minimal search: original input, local conversation and simulated basket. */
(function(){
"use strict";
const E=(tag,text,cls)=>{const n=document.createElement(tag);if(text!=null)n.textContent=String(text);if(cls)n.className=cls;return n};
const fmt=new Intl.NumberFormat("cs-CZ",{style:"currency",currency:"CZK",maximumFractionDigits:0});

function productImage(r,external=true){
 const p=E("div",null,"photo"),cat=r.category||"",title=String(r.name||"");
 // Original category drawings are a local fallback, never a photo of a real SKU.
 const shapes={
 base:'M91 22 L109 22 126 36 154 52 139 85 120 74 126 158 74 158 80 74 61 85 46 52 74 36 Z',
 jacket:'M83 22 L117 22 137 37 155 139 134 144 121 77 124 162 76 162 79 77 66 144 45 139 63 37 Z',
 pants:'M70 21 L130 21 137 77 143 163 112 163 100 85 88 163 57 163 63 77 Z',
 gloves:'M68 162 L62 120 41 82 Q34 65 45 62 L67 84 63 33 Q63 22 74 24 L86 66 86 15 Q97 7 104 19 L108 64 116 22 Q128 16 132 28 L131 72 144 43 Q156 42 157 55 L146 105 136 162 Z',
 boots:'M69 25 L122 25 120 98 Q134 121 160 131 L168 148 157 163 43 163 36 151 42 132 65 112 Z',
 neck:'M55 49 Q100 29 145 49 L145 143 Q100 165 55 143 Z',
 intercom:'M54 63 Q54 45 73 42 L137 42 Q150 45 150 62 L150 132 Q150 145 132 146 L71 146 Q54 146 54 130 Z',
 helmet:'M42 138 Q26 82 62 43 Q101 4 149 31 Q178 51 174 97 L160 132 133 136 110 164 48 164 Z',
 suit:'M83 20 L117 20 141 35 154 88 132 92 119 61 122 90 140 172 110 172 100 117 90 172 60 172 78 90 81 61 68 92 46 88 59 35 Z'
 };
 const key=["modular","integral","open"].includes(cat)?"helmet":cat==="base"&&/kombin[eé]/i.test(title)?"suit":cat==="base"&&/spodky|kalhot/i.test(title)?"pants":cat;
 const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");svg.setAttribute("viewBox","0 0 200 188");svg.setAttribute("aria-label","Ilustrace kategorie");svg.style.cssText="width:92%;height:92%;max-height:100%";
 const path=document.createElementNS(ns,"path");path.setAttribute("d",shapes[key]||shapes.jacket);path.setAttribute("fill",/b[ií]l[aáé]/i.test(title)?"#dce1e6":/šed/i.test(title)?"#737983":"#292e36");path.setAttribute("stroke","#111827");path.setAttribute("stroke-width","1.5");svg.append(path);
 const detail=document.createElementNS(ns,"path");detail.setAttribute("d",key==="helmet"?"M74 51 Q133 26 166 62 L161 98 114 111 78 87 Z":key==="pants"?"M70 28 L130 28 M100 33 L100 84":key==="suit"?"M83 28 L117 28 M100 34 L100 93 M67 39 L79 81 M133 39 L121 81":key==="gloves"?"M73 109 Q105 91 135 109 M73 143 L135 143":key==="boots"?"M71 41 L116 41 M67 89 L121 89 M44 150 L163 150":key==="intercom"?"M83 66 L122 66 M83 84 L122 84 M83 102 L122 102":key==="neck"?"M59 68 Q100 84 141 68 M59 126 Q100 144 141 126":"M86 34 Q100 45 114 34 M75 48 L89 91 M125 48 L111 91 M83 146 L117 146");detail.setAttribute("stroke","#939ca8");detail.setAttribute("stroke-width","4");detail.setAttribute("stroke-linecap","round");detail.setAttribute("fill",key==="helmet"?"#637482":"none");svg.append(detail);
 p.append(svg,E("span","Ilustrace","ill"));
 if(!external||!r.image_url)return p;
 try{const u=new URL(r.image_url),allowed=["www.classicride.fr","cdn.idealo.com","www.icasque.com","img.moto-obleceni.cz","www.infinitymotorcycles.com","cdn.motovsem.cz","imageflow.rad.eu","www.motovsem.cz","thebikercompany.co.uk","www.polo-motorrad.com","cf-cdn.motocard.com","www.oxfordaccessories.co.uk","shoplineimg.com"];if(u.protocol!=="https:"||!allowed.includes(u.hostname)||u.username||u.password)return p;
 const img=E("img");img.alt=r.image_kind==="product"?title:"Ilustrační foto kategorie";img.loading="lazy";img.decoding="async";img.referrerPolicy="no-referrer";img.style.cssText="position:absolute;inset:0;opacity:0";p.append(img);
 img.onload=()=>{img.style.cssText="";p.replaceChildren(img);if(r.image_kind!=="product")p.append(E("span","Ilustrační foto","ill"));};img.onerror=()=>img.remove();img.src=u.href;
 }catch{}return p;
}

function mount(cfg){
 const input=typeof cfg.input==="string"?document.querySelector(cfg.input):cfg.input;if(!input||!input.form)throw Error("Search input missing");
 const endpoint=new URL("/api/discovery/assist",location.href);const form=input.form;
 const host=E("div");document.body.append(host);const sh=host.attachShadow({mode:"open"});
 const css=E("style",':host{all:initial}*{box-sizing:border-box}[hidden]{display:none!important}.panel{position:fixed;z-index:2147482000;background:#fff;color:#242424;border:1px solid #d5d5d5;border-top:3px solid #c92127;border-radius:4px;box-shadow:0 6px 24px #0002;font:13px Arial,sans-serif;overflow:auto;max-height:var(--height,65vh)}button,select{font:inherit}button{cursor:pointer}button:focus-visible,select:focus-visible,a:focus-visible{outline:2px solid #c92127;outline-offset:2px}.bar{position:sticky;top:0;z-index:2;display:flex;align-items:center;gap:6px;padding:8px 10px;background:white;border-bottom:1px solid #eee}.bike{flex:1;text-align:left;background:#f4f4f4;border:1px solid #ddd;padding:7px;border-radius:3px;color:#333}.quiet{background:white;border:1px solid #ddd;border-radius:3px;padding:6px;color:#444}.content{padding:10px}.message{line-height:1.45;color:#444;margin:0 0 8px;white-space:pre-wrap}.question{font-size:15px;font-weight:bold;margin:0 0 8px}.options{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 10px}.option{background:#fff;border:1px solid #bbb;padding:7px 10px;border-radius:3px}.option:hover{border-color:#c92127;color:#c92127}.row{display:grid;grid-template-columns:66px minmax(0,1fr) auto;gap:9px;align-items:center;padding:9px 0;border-top:1px solid #eee}.photo{position:relative;width:66px;height:66px;display:grid;place-items:center;background:#f6f6f6;overflow:hidden;font-size:10px;color:#777;text-align:center}.photo img{width:100%;height:100%;object-fit:contain;background:white}.ill{position:absolute;bottom:0;background:#fffe;font-size:8px;left:0;right:0}.info{min-width:0;display:grid;gap:3px}.name{font-weight:bold;line-height:1.25;font-size:13px}.muted{color:#777;font-size:11px;line-height:1.35}.reason{color:#525252;font-size:11px;line-height:1.35}.buy{display:grid;gap:5px;justify-items:end;max-width:132px}.price{color:#c92127;font-weight:bold;font-size:15px;white-space:nowrap}.red{background:#c92127;color:white;border:0;border-radius:3px;padding:7px 9px;font-weight:bold;white-space:nowrap}.red:disabled{opacity:.5;cursor:default}.size{max-width:110px;padding:4px;border:1px solid #ccc;border-radius:3px}.source{font-size:11px;color:#555}.foot{padding:6px 10px;font-size:10px;color:#777;background:#f6f6f6}.more{width:100%;padding:7px;border:1px solid #ddd;background:white;margin-top:8px}.cartline{display:flex;gap:8px;align-items:center;padding:8px 0;border-top:1px solid #eee}.cartline strong{flex:1}.loading{opacity:.65}.status{font-size:11px;color:#777;margin-bottom:5px}@media(max-width:500px){.row{grid-template-columns:54px minmax(0,1fr)}.photo{width:54px;height:54px}.buy{grid-column:2;display:flex;align-items:center;flex-wrap:wrap;justify-content:flex-start;max-width:none}.bar{gap:4px}.price{font-size:13px}}');
 css.textContent+="\n.panel{box-shadow:0 12px 35px #18181b24;border-radius:6px;border-top-width:2px}.content{padding:12px}.status{font-size:12px;font-weight:650;color:#333}.message{font-size:12px;color:#666;margin-bottom:8px}.products{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}.products .row{display:flex;flex-direction:column;align-items:stretch;gap:7px;min-width:0;border:1px solid #e6e6e6;border-radius:4px;padding:8px;background:#fff}.products .row:hover{border-color:#b7b7b7}.products .photo{width:100%;height:138px;background:#fafafa;border-radius:3px}.products .photo img{padding:4px}.products .info{gap:4px;flex:1}.products .name{font-size:14px;line-height:1.35}.products .buy{max-width:none;display:flex;justify-content:space-between;align-items:center;margin-top:auto}.products .price{font-size:18px}.products .source{color:#b71e26;font-weight:600}.products .reason{font-size:11px;color:#666}.products .ill{font-size:10px}.products .muted{font-size:10px}.question{font-size:15px}.more{border-radius:4px;font-weight:600}.foot{font-size:10px}.products .row .info span{overflow-wrap:anywhere}@media(max-width:480px){.products{gap:7px}.products .row{padding:6px}.products .photo{height:104px}.products .name{font-size:12px}.products .price{font-size:15px}.products .buy{flex-wrap:wrap}}\n";
 const panel=E("section",null,"panel");panel.hidden=true;panel.setAttribute("aria-label","Výsledky vyhledávání");sh.append(css,panel);
 const bar=E("div",null,"bar"),bike=E("button","Vaše motorka","bike"),clearBike=E("button","Změnit","quiet"),cartBtn=E("button","Košík (0)","quiet"),close=E("button","×","quiet");bike.hidden=true;clearBike.hidden=true;cartBtn.hidden=true;bar.hidden=true;close.setAttribute("aria-label","Zavřít výsledky");bar.append(bike,clearBike,cartBtn,close);
 const content=E("div",null,"content"),status=E("div",null,"status"),message=E("p",null,"message"),question=E("div",null,"question"),options=E("div",null,"options"),list=E("div"),more=E("button","Další produkty","more");status.setAttribute("role","status");more.hidden=true;content.append(status,message,question,options,list,more);panel.append(bar,content,E("div","SOCIAI · interní demo · ceny, sklad a kompatibilita nejsou živé údaje","foot"));
 let ctx={},vehicleLabel="",cart=new Map(),data=null,shown=4,timer,ctrl,serial=0,opened=false,cartView=false,lastQuery="",external=cfg.showImages!==false;
 function photo(r){return productImage(r,external);}
 function pos(){if(!opened)return;const r=form.getBoundingClientRect(),vw=document.documentElement.clientWidth,vh=window.innerHeight,w=Math.min(660,vw-16,Math.max(350,r.width));const below=vh-r.bottom-12,above=r.top-12,up=below<180&&above>below,h=Math.max(110,Math.min(vh*.6,up?above:below));panel.style.width=w+"px";panel.style.left=Math.max(8,Math.min(r.left,vw-w-8))+"px";panel.style.setProperty("--height",h+"px");panel.style.top=up?"auto":Math.max(8,Math.min(r.bottom+4,vh-h-8))+"px";panel.style.bottom=up?Math.max(8,vh-r.top+4)+"px":"auto";}
 function show(){opened=true;panel.hidden=false;pos();}
 function cancel(){clearTimeout(timer);serial++;if(ctrl)ctrl.abort();content.classList.remove("loading");}
 function hide(){cancel();opened=false;panel.hidden=true;}
 function count(){return [...cart.values()].reduce((s,r)=>s+r.quantity,0)}
 function updateBar(relevant=false){bike.hidden=!relevant;clearBike.hidden=!relevant||!vehicleLabel;cartBtn.hidden=count()===0&&!cartView;bar.hidden=bike.hidden&&cartBtn.hidden;} function updateCart(){cartBtn.textContent="Košík ("+count()+")";updateBar(!bike.hidden);}
 function add(r,size){if(!r.cart_allowed||r.price==null||r.fitment_kind||r.stock===0)return;const key=r.sku+"|"+size,prior=cart.get(key),quantity=(prior?.quantity||0)+1;const max=r.stock==null?99:Math.max(0,r.stock);if(quantity>max){status.textContent="Další kus v demo skladu není.";return;}cart.set(key,{sku:r.sku,name:r.name,size,price:r.price,quantity});updateCart();status.textContent="Přidáno do demo košíku · "+r.name;}
 function renderCart(){list.className="";cancel();show();cartView=true;updateBar(false);status.textContent="Lokální demo košík";message.textContent="Simulace – žádná skutečná objednávka ani rezervace zboží.";question.textContent="";options.replaceChildren();list.replaceChildren();more.hidden=true;for(const [key,r] of cart){const line=E("div",null,"cartline"),remove=E("button","Odebrat","quiet");line.append(E("strong",r.name+(r.size?" · "+r.size:"")+" × "+r.quantity),E("span",fmt.format(r.price*r.quantity)),remove);remove.onclick=()=>{cart.delete(key);updateCart();renderCart();};list.append(line);}list.append(E("p","Celkem (demo): "+fmt.format([...cart.values()].reduce((n,r)=>n+r.price*r.quantity,0))));const back=E("button","Zpět k hledání","option");back.onclick=()=>{cartView=false;if(data)render(data);else empty();};options.append(back);pos();}
 function empty(){list.className="";cartView=false;updateBar(false);status.textContent="";message.textContent="Napište, co hledáte.";question.textContent="";options.replaceChildren();list.replaceChildren();more.hidden=true;for(const s of ["Helma do 2","Teplé oblečení"]){const b=E("button",s,"option");b.onclick=()=>ask(s,true);options.append(b);}}
 function render(d){list.className="products";cartView=false;updateBar(!!d.demo_fitment||["model","year"].includes(d.context?.pending));status.textContent=d.total?d.total+" výsledků"+(d.total>shown?" · zobrazeno "+Math.min(shown,d.total):""):"";if(d.corrected_query)status.textContent+=" · Hledáme také: "+d.corrected_query;if(d.engine==="unified_pending")status.textContent="AI · připravujeme upřesnění";else if(d.engine==="unified_clarify"&&d.ai_status==="suggestions")status.textContent="AI · návrhy nového hledání";else if(d.ai_status==="suggestions")status.textContent="AI · upřesnění hledání";else if(d.ai_status==="used")status.textContent+=" · AI porozumění";else if(d.ai_status==="fallback"||d.ai_status==="busy")status.textContent+=" · Rychlé hledání (AI nedostupná)";else if(d.engine==="guarded_preview")status.textContent+=" · Hybrid preview";else if(d.engine==="guarded_local_fallback"||d.engine==="rules_fallback")status.textContent+=" · Lokální záloha";else if(d.engine==="guarded_evidence")status.textContent+=" · Kontrola katalogu";message.textContent=d.message||"";question.textContent=d.question||"";options.replaceChildren();list.replaceChildren();for(const s of d.options||[]){const b=E("button",s,"option");b.onclick=()=>ask(s,true);options.append(b);}
 for(const r of (d.results||[]).slice(0,shown)){const row=E("article",null,"row"),info=E("div",null,"info"),buy=E("div",null,"buy");info.append(E("span",r.name,"name"),E("span",r.source_kind==="synthetic_demo"?"Syntetický demo produkt":r.supplier?r.supplier+" · dodavatelský vzorek":r.source_kind==="owner_upload"?"Import · bez aktuální ceny":"Veřejný cenový snímek","muted"),E("span",r.reason||"","reason"));
 if(r.url){try{const u=new URL(r.url);if(u.protocol==="https:"&&["www.motovsem.cz","motopoint.cz","www.motopoint.cz","aci.cz","www.aci.cz"].includes(u.hostname)){const a=E("a",u.hostname==="www.motovsem.cz"?"Vybrat na MotoVšem":"Detail u dodavatele","source");a.href=u.href;a.target="_blank";a.rel="noopener noreferrer";info.append(a);}}catch{}}
 buy.append(E("span",r.price==null?"Cena neznámá":fmt.format(r.price),"price"));if(cfg.demoCart===true&&r.cart_allowed&&r.price!=null&&!r.fitment_kind&&!r.supplier){const sizes=(r.sizes||"").split(/[,;\/]+/).map(x=>x.trim()).filter(Boolean),s=E("select",null,"size"),b=E("button","Do košíku","red");let needs=["modular","integral","open","jacket","base","gloves","pants","boots","neck"].includes(r.category);if(sizes.length){const o=E("option","Velikost");o.value="";s.append(o);for(const sz of sizes){const opt=E("option",sz);opt.value=sz;s.append(opt);}if(r.suggested_size&&sizes.includes(r.suggested_size))s.value=r.suggested_size;buy.append(s);b.disabled=!s.value;s.onchange=()=>b.disabled=!s.value;}else if(needs){b.disabled=true;buy.append(E("span","Velikost neověřena","muted"));}b.onclick=()=>add(r,s.value||"");buy.append(b);}row.append(photo(r),info,buy);list.append(row);}
 more.hidden=(d.results||[]).length<=shown;more.textContent="Další produkty";pos();}
 function followContext(q){
  if(!data?.question||q===lastQuery)return ctx;
  const p=data.context?.pending;
  const normalized=q.trim().toLowerCase();
  if(p==="year"&&/^(?:rok\s+)?(?:19\d{2}|20\d{2}|2100)$/.test(normalized))return data.context;
  if(p==="model"&&(/(?:mt[\s-]*0?7|cb[\s-]*500[\s-]*f)/i.test(q)))return data.context;
  if(p==="measurement"&&/(?:\d{2,3}(?:[.,]\d+)?\s*cm)/i.test(q))return data.context;
  return ctx;
 }
 async function enrich(q,context,id){
  if(!opened||id!==serial||input.value.trim()!==q)return;
  ctrl=new AbortController();const active=ctrl,timeout=setTimeout(()=>active.abort(),26000);
  const oldStatus=status.textContent;status.textContent=oldStatus+" · AI upřesňuje…";
  try{
   const res=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:q,context,use_ai:true}),signal:active.signal});
   if(!res.ok)throw Error("HTTP");
   const next=await res.json();
   if(!opened||id!==serial||input.value.trim()!==q)return;
   data=next;render(next);
  }catch(e){if(opened&&id===serial&&input.value.trim()===q)status.textContent=oldStatus+" · AI nedostupná";}
  finally{clearTimeout(timeout);}
 }
 async function run(commit){cancel();const q=input.value.trim();if(q.length<2){empty();return;}show();cartView=false;const id=serial,context=followContext(q);ctrl=new AbortController();const active=ctrl;const timeout=setTimeout(()=>active.abort(),8000);status.textContent="Hledáme…";content.classList.add("loading");
 try{const res=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:q,context}),signal:active.signal});if(!res.ok)throw Error("HTTP");const d=await res.json();if(!opened||id!==serial)return;data=d;shown=4;lastQuery=q;
 if(commit||((d.context||{}).model&&(d.context||{}).year&&!d.question)){ctx=d.context||{};vehicleLabel=d.vehicle_label||"";}
 bike.textContent=d.vehicle_label||vehicleLabel||"Vaše motorka";render(d);
 if(d.ai_available&&q.length>=3&&!d.demo_fitment&&!d.sizing&&!d.context?.pending){
   timer=setTimeout(()=>enrich(q,context,id),commit?0:900);
 }
 }catch(e){if(id===serial&&opened){status.textContent="Vyhledávání nedostupné";message.textContent="Zkuste dotaz znovu.";question.textContent="";options.replaceChildren();list.replaceChildren();more.hidden=true;}}finally{clearTimeout(timeout);if(id===serial)content.classList.remove("loading");}}
 function ask(s,answer=false){if(answer&&data?.question&&input.value.trim()===lastQuery){ctx=data.context||ctx;vehicleLabel=data.vehicle_label||vehicleLabel;}input.value=s;show();run(true);}
 function onInput(){show();cancel();timer=setTimeout(()=>run(false),180);}
 function onSubmit(e){e.preventDefault();run(true);}
 function focus(){show();if(!input.value.trim())empty();else if(!data||lastQuery!==input.value.trim())run(false);else if(!cartView)render(data);}
 bike.onclick=()=>{if(vehicleLabel){ask("Příslušenství",false);}else ask("Vybrat motorku",false);};clearBike.onclick=()=>{ctx={};data=null;vehicleLabel="";bike.textContent="Vaše motorka";clearBike.hidden=true;ask("Vybrat motorku",false);};cartBtn.onclick=renderCart;close.onclick=hide;more.onclick=()=>{shown+=4;if(data)render(data);};
 function outside(e){if(opened&&!e.composedPath().includes(host)&&!e.composedPath().includes(form))hide();}
 function key(e){if(opened&&e.key==="Escape"){e.preventDefault();hide();}}
 input.addEventListener("focus",focus);input.addEventListener("click",focus);input.addEventListener("input",onInput);form.addEventListener("submit",onSubmit);document.addEventListener("pointerdown",outside);document.addEventListener("keydown",key);window.addEventListener("resize",pos);window.addEventListener("scroll",pos,{passive:true});
 return {search(){show();run(true)},destroy(){hide();input.removeEventListener("focus",focus);input.removeEventListener("click",focus);input.removeEventListener("input",onInput);form.removeEventListener("submit",onSubmit);document.removeEventListener("pointerdown",outside);document.removeEventListener("keydown",key);window.removeEventListener("resize",pos);window.removeEventListener("scroll",pos);host.remove();}};
}
window.SociaiDiscovery={mount,productImage};
})();