/* SOCIAI Search SDK v0.3 preview: same-origin storefront adapter. */
(function(){
"use strict";
function el(tag, text){const n=document.createElement(tag);if(text!=null)n.textContent=String(text);return n;}
function mount(config){
 const input=typeof config.input==="string"?document.querySelector(config.input):config.input;
 if(!input||!input.form)throw Error("SOCIAI: search input must belong to a form");
 const endpoint=new URL(config.endpoint||"/api/search",location.href);
 if(endpoint.origin!==location.origin)throw Error("SOCIAI preview requires a same-origin API or proxy");
 const form=input.form, host=el("div");host.style.cssText="position:relative;z-index:1000;width:100%";form.insertAdjacentElement("afterend",host);
 const shadow=host.attachShadow({mode:"open"}), css=el("style",":host{display:block} .panel{font:14px system-ui;color:#222;background:#fff;border:1px solid #ddd;border-radius:12px;box-shadow:0 12px 35px #0002;padding:14px;margin-top:8px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}.item{border:1px solid #e8e8ec;border-radius:8px;padding:12px;display:grid;gap:7px}.price{font-size:18px;font-weight:700}.muted{color:#666;font-size:12px}a{color:#6144b8}button{background:white;border:1px solid #ccc;padding:6px 10px;border-radius:6px;cursor:pointer}.bar{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px} [hidden]{display:none!important}");
 const panel=el("section");panel.className="panel";panel.hidden=true;panel.setAttribute("aria-label","SOCIAI Search výsledky"); const bar=el("div");bar.className="bar";const status=el("div");status.setAttribute("role","status");const close=el("button","Zavřít");close.type="button";bar.append(status,close);
 const grid=el("div");grid.className="grid";const footer=el("div","Powered by SOCIAI");footer.className="muted";footer.style.marginTop="12px";if(config.notice)footer.textContent+=" · "+config.notice;
 panel.append(bar,grid,footer);shadow.append(css,panel);
 let timer,controller,serial=0,destroyed=false;
 function cancel(){clearTimeout(timer);if(controller)controller.abort();serial++;}
 function hide(){cancel();panel.hidden=true;}
 close.addEventListener("click",hide);
 function nativeButton(){const b=el("button","Použít původní vyhledávání");b.type="button";b.onclick=()=>{hide();HTMLFormElement.prototype.submit.call(form);};return b;}
 function render(d){grid.replaceChildren();if(!Array.isArray(d.results))throw Error("Invalid search response");status.textContent=String(d.total??d.results.length)+" odpovídajících produktů"+(d.mode?" · "+d.mode:"");const fmt=new Intl.NumberFormat(config.locale||"cs-CZ",{style:"currency",currency:config.currency||"CZK"});
 for(const r of d.results.slice(0,20)){const card=el("article");card.className="item";const title=el("strong",r.name);if(config.showImages&&r.image_url){try{const u=new URL(r.image_url);if(u.protocol==="https:"&&u.hostname==="www.motovsem.cz"){const img=el("img");img.alt=r.name;img.loading="lazy";img.referrerPolicy="no-referrer";img.style.cssText="width:100%;height:130px;object-fit:contain";img.onerror=()=>img.remove();img.src=u.href;card.append(img);}}catch{}}card.append(title);if(typeof r.price==="number"&&Number.isFinite(r.price)){const price=el("span",fmt.format(r.price));price.className="price";card.append(price);}
 const stock=el("span",r.stock==null?"Dostupnost neuvedena":r.stock>0?"Skladem celkem "+r.stock+" ks":"Není skladem");stock.className="muted";card.append(stock);if(r.homologation)card.append(el("small",r.homologation));
 try{if(r.url){const url=new URL(r.url,location.href);if(["https:","http:"].includes(url.protocol)){const a=el("a","Detail produktu");a.href=url.href;card.append(a);}}}catch{}
 grid.append(card);}
 if(!d.results.length){grid.append(el("p",d.message||"Žádná ověřená shoda. Změňte dotaz nebo zkuste původní vyhledávání."),nativeButton());}else if(d.filters&&d.filters.max_price!=null){const note=el("p","Rozpočet: "+fmt.format(d.filters.max_price));note.className="muted";grid.prepend(note);}
 }
 async function run(useModel){cancel();const id=serial;const q=input.value.trim();if(q.length<2){panel.hidden=true;return;}if(q.length>1000){panel.hidden=false;status.textContent="Dotaz je příliš dlouhý.";grid.replaceChildren();return;}
 panel.hidden=false;status.textContent="Vyhledávám…";grid.replaceChildren();controller=new AbortController();const activeController=controller;const timeout=setTimeout(()=>activeController.abort(),useModel?70000:8000);
 try{const r=await fetch(endpoint,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({query:q,model:useModel?(config.model||""):""}),signal:controller.signal,credentials:"same-origin"});if(!r.ok)throw Error("HTTP "+r.status);const d=await r.json();if(id===serial&&!destroyed)render(d);}
 catch(e){if(id===serial&&!destroyed){status.textContent="Inteligentní vyhledávání není dostupné.";grid.replaceChildren(nativeButton());}}
 finally{clearTimeout(timeout);}
 }
 function onInput(){cancel();if(input.value.trim().length<2){panel.hidden=true;return;}timer=setTimeout(()=>run(false),Math.max(200,config.debounce||350));}
 function onSubmit(e){if(input.value.trim().length<2)return;e.preventDefault();run(true);}
 function onKey(e){if(e.key==="Escape")hide();}
 input.addEventListener("input",onInput);input.addEventListener("keydown",onKey);form.addEventListener("submit",onSubmit);
 return {search:()=>run(true),destroy(){destroyed=true;hide();input.removeEventListener("input",onInput);input.removeEventListener("keydown",onKey);form.removeEventListener("submit",onSubmit);host.remove();}};
}
window.SociaiSearch={mount};
})();