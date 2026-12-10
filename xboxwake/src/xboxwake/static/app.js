"use strict";
const paths = {
 controller:'<path d="M6 8h12c2 0 3 2 3.5 4l1 5c.5 2-1.5 3-3 1l-2-2h-11l-2 2c-1.5 2-3.5 1-3-1l1-5C3 10 4 8 6 8Z"/><path d="M7 10v4m-2-2h4"/><circle cx="17" cy="11" r=".7"/><circle cx="19" cy="13" r=".7"/>',
 computer:'<rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8m-4-4v4"/>',
 signal:'<path d="M3 8a15 15 0 0 1 18 0M6 12a10 10 0 0 1 12 0m-9 4a5 5 0 0 1 6 0"/><circle cx="12" cy="20" r=".8"/>',
 plus:'<path d="M12 5v14M5 12h14"/>', close:'<path d="m6 6 12 12M6 18 18 6"/>',
 settings:'<path d="m9 3-.8 3-3 .8L3 10l2 2-2 2 2.2 3.2 3 .8L9 21h6l.8-3 3-.8L21 14l-2-2 2-2-2.2-3.2-3-.8L15 3Z"/><circle cx="12" cy="12" r="3"/>',
 activity:'<path d="M3 12h4l3-7 4 14 3-7h4"/>',
 edit:'<path d="m14 5 5 5M4 20l5-1L21 7a2 2 0 0 0-5-5L4 14Z"/>',
 trash:'<path d="M3 6h18M9 6V3h6v3m-10 0 1 15h12l1-15M10 10v7m4-7v7"/>',
 power:'<path d="M12 2v10m-5-7a8 8 0 1 0 10 0"/>',
 check:'<path d="m5 12 4 4L19 6"/>',
 moon:'<path d="M20 14A8 8 0 0 1 10 4 8 8 0 1 0 20 14Z"/>',
 shield:'<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Z"/><path d="m8 12 3 3 5-6"/>'
};
const icon = name => `<svg viewBox="0 0 24 24" aria-hidden="true">${paths[name] || paths.controller}</svg>`;
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $ = selector => document.querySelector(selector);
const modal = $('#modal');
let state = null, active = null, wizardKey = '', controllerKey = '', computerKey = '', timer = null, toastTimer = null, saving = false, mutation = 0;
const pcName = id => state?.options.computers?.find(pc => pc.id === id)?.name || 'Computador';
const normalMac = value => String(value).trim().replaceAll('-', ':').toLowerCase();
function icons(root = document) { root.querySelectorAll('[data-icon]').forEach(node => { node.innerHTML = icon(node.dataset.icon); }); }
function ago(epoch) {
 if (!epoch) return 'À espera do primeiro pedido';
 const seconds = Math.max(0, Math.floor(Date.now()/1000 - epoch));
 if (seconds < 10) return 'Pedido recebido agora';
 if (seconds < 60) return `Último pedido há ${seconds} s`;
 const mins = Math.floor(seconds/60); return mins < 60 ? `Último pedido há ${mins} min` : 'Último pedido ' + new Date(epoch*1000).toLocaleTimeString('pt-PT', {hour:'2-digit', minute:'2-digit'});
}
function showToast(message) {
 clearTimeout(toastTimer); $('#toast').textContent = message; $('#toast').hidden = false;
 toastTimer = setTimeout(() => { $('#toast').hidden = true; }, 4000);
}
function error(message) { $('#modal-error').textContent = message; $('#modal-error').hidden = false; }
async function post(route, body = {}) {
 if (saving) throw new Error('A guardar. Aguarda um momento.');
 saving = true; mutation++;
 const buttons = [...modal.querySelectorAll('button[type=submit]')]; buttons.forEach(b => b.disabled = true);
 try {
  const response = await fetch('api/' + route, {method:'POST', headers:{'Content-Type':'application/json','X-XboxWake-CSRF':state.csrf}, body:JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Não foi possível concluir. Tenta novamente.');
  state = data; render(); return data;
 } finally { saving = false; buttons.forEach(b => b.disabled = false); }
}
async function poll() {
 clearTimeout(timer);
 if (document.hidden) return;
 try {
  const revision = mutation;
  const response = await fetch('api/state', {cache:'no-store'});
  const data = await response.json(); if (!response.ok) throw new Error(data.error);
  if (revision === mutation) {state = data; $('#connection-error').hidden = true; render();}
 } catch (_) { $('#connection-error').hidden = false; $('#receiver-status').classList.add('offline'); $('#receiver-status').innerHTML = '<span class="status-dot"></span><span>Ligação interrompida</span>'; }
 timer = setTimeout(poll, active?.type === 'discover' ? 1000 : 2500);
}
function render() {
 if (!state) return;
 const options = state.options, controllers = options.controllers || [], computers = options.computers || [];
 $('#preview').hidden = !state.preview; $('#controller-count').textContent = controllers.length; $('#computer-count').textContent = computers.length;
 $('#controller-count-label').textContent = controllers.length === 1 ? 'comando' : 'comandos'; $('#computer-count-label').textContent = computers.length === 1 ? 'computador' : 'computadores';
 $('#channel').textContent = options.channel; $('#version').textContent = 'XboxWake ' + state.version;
 const ready = state.receiver.ready;
 const text = !state.enabled ? 'Em pausa' : ready ? 'Recetor a escutar' : state.receiver.error ? 'Verificar recetor' : controllers.length ? 'A ligar ao recetor…' : 'Pronto para descobrir';
 $('#receiver-status').classList.toggle('offline', !ready); $('#receiver-status').innerHTML = `<span class="status-dot"></span><span>${esc(text)}</span>`;
 const key = JSON.stringify([controllers, computers.map(pc=>[pc.id,pc.name]), state.last_seen]);
 if (key !== controllerKey) {
  controllerKey = key;
  $('#controllers').innerHTML = controllers.length ? controllers.map(c=>`
   <div class="controller-row ${c.enabled?'':'paused-row'}"><div class="device-art">${icon('controller')}</div><div class="device-info"><div class="device-name">${esc(c.name)}</div><div class="device-meta"><span class="pc-chip">${icon('computer')}${esc(pcName(c.computer))}</span><span class="device-extra" data-seen="${state.last_seen[c.mac.toLowerCase()]||0}">${esc(ago(state.last_seen[c.mac.toLowerCase()]))}</span></div></div><div class="row-actions"><button class="switch" role="switch" aria-checked="${c.enabled}" aria-label="Ativar ${esc(c.name)}" data-action="controller-toggle" data-address="${esc(c.mac)}"></button><button class="icon-button" data-action="controller-edit" data-address="${esc(c.mac)}" aria-label="Editar ${esc(c.name)}" title="Editar">${icon('edit')}</button><button class="icon-button" data-action="controller-delete" data-address="${esc(c.mac)}" aria-label="Remover ${esc(c.name)}" title="Remover">${icon('trash')}</button></div></div>`).join('') : `
   <div class="empty"><div class="empty-symbol">${icon('controller')}</div><h3>O próximo comando fica pronto em minutos.</h3><p>Vamos encontrá-lo quando o ligares. Não precisas de escrever o endereço do comando.</p><button class="button primary" data-action="discover">${icon('signal')}Descobrir o meu comando</button></div>`;
 }
 document.querySelectorAll('[data-seen]').forEach(node => {node.textContent = ago(Number(node.dataset.seen));});
 const pcKey = JSON.stringify(computers);
 if (pcKey !== computerKey) {
  computerKey = pcKey;
  $('#computers').innerHTML = computers.length ? computers.map(pc=>`
   <div class="computer-row"><div class="device-art computer">${icon('computer')}</div><div class="device-info"><div class="device-name">${esc(pc.name)}</div><div class="device-meta">Pronto para receber Wake-on-LAN</div></div><div class="row-actions"><button class="icon-button" data-action="computer-edit" data-id="${esc(pc.id)}" aria-label="Editar ${esc(pc.name)}" title="Editar">${icon('edit')}</button><button class="icon-button" data-action="computer-delete" data-id="${esc(pc.id)}" aria-label="Remover ${esc(pc.name)}" title="Remover">${icon('trash')}</button></div></div>`).join('') : `<div class="empty"><div class="empty-symbol">${icon('computer')}</div><h3>Começa pelo teu computador.</h3><p>Adiciona o PC que queres acordar. Depois, associamos o comando.</p><button class="button subtle" data-action="computer-add">${icon('plus')}Adicionar computador</button></div>`;
 }
 if (active?.type === 'discover') renderWizard();
}
function openModal(type, kicker, html, data = {}) {
 if (modal.open) modal.close();
 active = {type, ...data}; $('#modal-kicker').textContent = kicker; $('#modal-content').innerHTML = html; $('#modal-error').hidden = true;
 icons(modal); modal.showModal();
}
function pcOptions(selected) { return state.options.computers.map(pc=>`<option value="${esc(pc.id)}" ${pc.id===selected?'selected':''}>${esc(pc.name)}</option>`).join(''); }
function actions(label = 'Guardar alterações') { return `<div class="form-actions"><button type="button" class="button subtle" data-action="close">Cancelar</button><button class="button primary" type="submit">${label}</button></div>`; }
function openDiscovery() {
 if (!state?.options.computers.length) { openComputer(null, true); return; }
 if (!state.enabled) { showToast('Ativa o XboxWake em Definições antes de procurar.'); return; }
 wizardKey = '';
 openModal('discover', 'ADICIONAR COMANDO', '');
 renderWizard(true);
}
function steps(number) { return `<div class="steps" aria-label="Passo ${number} de 3">${[1,2,3].map(n=>`<span class="step ${n<=number?'done':''}"></span>`).join('')}</div>`; }
function scanArt(scanning = true) { return `<div class="scan-art ${scanning?'scanning':''}"><div class="device-art">${icon('controller')}</div></div>`; }
function renderWizard(force = false) {
 const d = state.discovery, phase = d.phase;
 const key = JSON.stringify([phase, d.candidates.map(c=>[c.id,c.registered_name]), d.selected, d.error, state.receiver.error]);
 if (key !== wizardKey || force) {
  wizardKey = key;
  let html = '';
  if (phase === 'idle' || phase === 'expired' || phase === 'empty') {
   html = steps(1)+`<h2 id="modal-title">Vamos encontrar o teu comando.</h2><p>Sem cabos, sem endereços e sem alterar o emparelhamento.</p>${phase==='empty'?'<div class="notice info">Não apareceu um sinal novo. Confirma os passos e tenta novamente.</div>':''}${phase==='expired'?'<div class="notice info">A procura terminou. Podes começar novamente quando estiveres pronto.</div>':''}<form id="discovery-form"><div class="field"><label for="discover-pc">Qual computador deve acordar?</label><select id="discover-pc" name="computer">${pcOptions(d.computer)}</select></div><div class="instructions"><div class="instruction">${icon('moon')}<span>Mantém o PC associado <strong>em suspensão ou desligado</strong>.</span></div><div class="instruction">${icon('power')}<span>Começa com o <strong>comando desligado</strong>. Vamos dizer quando o ligar.</span></div><div class="instruction">${icon('shield')}<span>Usa Xbox Wireless e <strong>não carregues em emparelhar</strong>.</span></div></div><button class="button primary full" type="submit">${icon('signal')}Iniciar descoberta</button></form><details><summary>O comando não aparece?</summary><p>O recetor escuta o canal configurado. Confirma o modo Xbox Wireless e que o comando está emparelhado com o PC associado. Outro canal pode ser ajustado em Definições.</p></details>`;
  } else if (phase === 'baseline') {
   html = steps(1)+`<h2 id="modal-title">Só um momento.</h2><p>Mantém o comando desligado enquanto preparamos a descoberta.</p>${scanArt()}<div class="scan-note">Pronto para ligar em <strong id="scan-seconds"></strong></div><progress id="scan-progress" max="3"></progress>`;
  } else if (phase === 'listening' || phase === 'found') {
   html = steps(1)+`<h2 id="modal-title">Liga agora o comando.</h2><p>Carrega uma vez no botão Xbox e deixa-o procurar ligação.</p>${scanArt(phase==='listening')}<div class="scan-note">${phase==='listening'?'A escutar · <strong id="scan-seconds"></strong> restantes':'Procura terminada. Seleciona o sinal que apareceu ao ligar o comando.'}</div>${phase==='listening'?'<progress id="scan-progress" max="42"></progress>':''}<div class="candidate-list">${d.candidates.map((c,i)=>`<div class="candidate ${c.registered_name?'known':''}"><div class="device-art">${icon('controller')}</div><div class="device-info"><div class="device-name">${c.registered_name?esc(c.registered_name):'Novo sinal '+(i+1)}</div><small>${c.registered_name?'Este comando já está adicionado':'Vamos confirmar que é o teu comando.'}</small></div>${!c.registered_name?`<button class="button small primary" data-action="choose" data-candidate="${c.id}">Confirmar</button>`:''}</div>`).join('')}</div>${!d.candidates.length?'<p class="scan-note">Os sinais novos vão aparecer aqui.</p>':''}<div class="form-actions"><button class="button subtle" data-action="retry">Começar novamente</button></div>`;
  } else if (phase === 'await_off') {
   html = steps(2)+`<h2 id="modal-title">Confirma que é o teu comando.</h2><p>Desliga agora o comando que acabaste de ligar. Depois, vamos pedir para o ligares novamente.</p>${scanArt(false)}<p class="scan-note">Este passo ajuda a distinguir o comando de outros sinais próximos.</p>${d.error?`<div class="notice info">${esc(d.error)}</div>`:''}<button class="button primary full" data-action="confirm-off">Já desliguei o comando</button>`;
  } else if (phase === 'quiet') {
   html = steps(2)+`<h2 id="modal-title">A confirmar que está desligado…</h2><p>Mantém o comando desligado por mais alguns segundos.</p>${scanArt()}<p class="scan-note">A seguir, vamos pedir para o ligares uma última vez.</p>`;
  } else if (phase === 'await_on') {
   html = steps(2)+`<h2 id="modal-title">Liga-o mais uma vez.</h2><p>Carrega no botão Xbox. Vamos confirmar o mesmo comando.</p>${scanArt()}<div class="scan-note">A aguardar · <strong id="scan-seconds"></strong></div><progress id="scan-progress" max="30"></progress>`;
  } else if (phase === 'verified') {
   html = steps(3)+`<div class="success-mark">${icon('check')}</div><h2 id="modal-title">Ligação confirmada.</h2><p>Encontrámos o mesmo sinal depois de desligares e voltares a ligar. Agora, dá-lhe um nome.</p><form id="save-controller-form"><div class="field"><label for="controller-name">Nome do comando</label><input id="controller-name" name="name" placeholder="Ex.: Comando da sala" maxlength="80" required autocomplete="off"></div><p class="chosen-name">${icon('computer')} Vai acordar ${esc(pcName(d.computer))}</p><details><summary>Detalhes do comando</summary><span class="code">${esc(d.selected)}</span></details><div class="form-actions"><button class="button primary full" type="submit">${icon('check')}Adicionar comando</button></div></form>`;
  }
  if (state.receiver.error && ['baseline','listening','quiet','await_on'].includes(phase)) html += `<div class="notice error">${esc(state.receiver.error)}</div>`;
  $('#modal-content').innerHTML = html; icons(modal);
  if (phase === 'verified') setTimeout(()=>$('#controller-name')?.focus(), 20);
 }
 if ($('#scan-seconds')) $('#scan-seconds').textContent = state.discovery.remaining + ' s';
 if ($('#scan-progress')) $('#scan-progress').value = state.discovery.remaining;
}
function openComputer(pc = null, thenDiscover = false) {
 openModal('computer', pc?'EDITAR COMPUTADOR':'ADICIONAR COMPUTADOR', `<h2 id="modal-title">${pc?'O teu computador.':'Qual PC queres acordar?'}</h2><p>Usa o endereço físico da placa Ethernet com Wake-on-LAN ativo.</p><form id="computer-form"><div class="field"><label for="pc-name">Nome</label><input id="pc-name" name="name" value="${esc(pc?.name||'')}" placeholder="Ex.: PC da sala" maxlength="80" required></div><div class="field"><label for="pc-mac">MAC Ethernet</label><input id="pc-mac" name="mac" value="${esc(pc?.mac||'')}" placeholder="AA:BB:CC:DD:EE:FF" required autocomplete="off" spellcheck="false"><div class="field-help">Podes colar com dois pontos ou hífenes.</div></div><details><summary>Definições avançadas</summary><div class="field-row"><div class="field"><label for="broadcast">Broadcast</label><input id="broadcast" name="broadcast" value="${esc(pc?.broadcast||'255.255.255.255')}" required></div><div class="field"><label for="port">Porta UDP</label><input id="port" name="port" type="number" min="1" max="65535" value="${pc?.port||9}" required></div></div></details>${actions(pc?'Guardar alterações':'Adicionar computador')}</form>`, {pc, thenDiscover});
}
function openController(c) {
 openModal('controller', 'EDITAR COMANDO', `<h2 id="modal-title">O teu comando.</h2><form id="controller-form"><div class="field"><label for="edit-name">Nome</label><input id="edit-name" name="name" value="${esc(c.name)}" maxlength="80" required></div><div class="field"><label for="edit-pc">Computador associado</label><select id="edit-pc" name="computer">${pcOptions(c.computer)}</select></div><details><summary>Detalhes do comando</summary><span class="code">${esc(c.mac)}</span></details>${actions()}</form>`, {controller:c});
}
function openSettings() {
 const o=state.options;
 openModal('settings','DEFINIÇÕES',`<h2 id="modal-title">Ao teu ritmo.</h2><p>A configuração é aplicada sem reiniciar o Home Assistant.</p><form id="settings-form"><div class="field"><label class="checkbox-label"><input name="enabled" type="checkbox" ${state.enabled?'checked':''}>Ativar XboxWake</label></div><details open><summary>Recetor e escuta</summary><div class="field"><label for="receiver">Recetor USB</label><input id="receiver" name="receiver_mac" value="${esc(o.receiver_mac)}" required><div class="field-help">Usa auto para um único recetor dedicado, ou indica o seu MAC.</div></div><div class="field-row"><div class="field"><label for="channel-setting">Canal</label><input id="channel-setting" name="channel" type="number" min="1" max="196" value="${o.channel}" required></div><div class="field"><label for="interval">Intervalo WOL</label><input id="interval" name="minimum_wol_interval_seconds" type="number" min="1" max="5" value="${o.minimum_wol_interval_seconds}" required></div></div><div class="field-help">O intervalo limita apenas pedidos muito próximos. O valor recomendado é 1 segundo.</div></details><div class="field"><label for="log-level">Detalhe do log</label><select id="log-level" name="log_level">${[['info','Info · todas as ativações'],['warning','Avisos e erros'],['error','Apenas erros']].map(([value,label])=>`<option value="${value}" ${o.log_level===value?'selected':''}>${label}</option>`).join('')}</select></div>${actions()}</form>`);
}
function openDelete(kind, item) {
 openModal('delete','REMOVER',`<h2 id="modal-title">Remover ${esc(item.name)}?</h2><p>${kind==='controller'?'Este comando deixa de acordar o PC. Podes voltar a descobri-lo quando quiseres.':'O computador será removido da configuração. Os comandos têm de ser associados a outro PC primeiro.'}</p><form id="delete-form"><div class="form-actions"><button type="button" class="button subtle" data-action="close">Cancelar</button><button type="submit" class="button danger">Remover</button></div></form>`,{kind,item});
}
function openActivity() {
 openModal('activity','ATIVIDADE',`<h2 id="modal-title">O que aconteceu.</h2><p>Atividade recente desta sessão. O registo completo com data e hora está no separador Log do add-on.</p><div class="activity-list">${state.events.length?state.events.map(event=>`<div class="activity-item"><time>${esc(new Date(event.time*1000).toLocaleString('pt-PT'))}</time><p>${esc(event.message)}</p>${event.result?`<span class="result">${esc(({wake_sent:'WOL enviado',send_failed:'Falha no envio',cancelled:'Cancelado'})[event.result]||event.result)}</span>`:''}</div>`).join(''):'<div class="empty"><p>Ainda não há atividade nesta sessão.</p></div>'}</div>`);
}
document.addEventListener('click', async event => {
 const button=event.target.closest('button[data-action]'); if(!button || !state) return;
 const action=button.dataset.action; $('#modal-error').hidden=true;
 try {
  if(action==='close') modal.close();
  else if(action==='discover') openDiscovery();
  else if(action==='computer-add') openComputer();
  else if(action==='settings') openSettings();
  else if(action==='activity') openActivity();
  else if(action==='computer-edit' || action==='computer-delete') {
   const pc=state.options.computers.find(pc=>pc.id===button.dataset.id); if(!pc)return;
   action==='computer-edit'?openComputer(pc):openDelete('computer',pc);
  } else if(action.startsWith('controller-')) {
   const c=state.options.controllers.find(c=>c.mac===button.dataset.address); if(!c)return;
   if(action==='controller-toggle') {await post('controllers/update',{address:c.mac,enabled:!c.enabled});showToast(c.enabled?'Comando em pausa':'Comando ativo');}
   else if(action==='controller-edit') openController(c);
   else if(action==='controller-delete') openDelete('controller',c);
  } else if(action==='retry') {await post('discovery/cancel');wizardKey='';renderWizard(true);}
  else if(action==='choose') await post('discovery/select',{session:state.discovery.id,candidate:button.dataset.candidate});
  else if(action==='confirm-off') await post('discovery/off',{session:state.discovery.id});
 } catch(e) {modal.open?error(e.message):showToast(e.message);}
});
document.addEventListener('submit',async event=>{
 event.preventDefault(); const form=event.target; if(!state || !form.reportValidity())return;
 const data=new FormData(form); $('#modal-error').hidden=true;
 try {
  if(form.id==='discovery-form') {await post('discovery/start',{computer:data.get('computer')});renderWizard(true);}
  else if(form.id==='save-controller-form') {await post('controllers/add',{session:state.discovery.id,name:String(data.get('name')).trim()});active=null;modal.close();showToast('Comando adicionado. Está pronto para jogar.');}
  else if(form.id==='computer-form') {const next=active.thenDiscover;await post('computers/save',{id:active.pc?.id||null,name:String(data.get('name')).trim(),mac:normalMac(data.get('mac')),broadcast:String(data.get('broadcast')).trim(),port:Number(data.get('port'))});active=null;modal.close();showToast('Computador guardado');if(next)openDiscovery();}
  else if(form.id==='controller-form') {await post('controllers/update',{address:active.controller.mac,name:String(data.get('name')).trim(),computer:data.get('computer')});active=null;modal.close();showToast('Comando atualizado');}
  else if(form.id==='settings-form') {await post('settings',{enabled:data.has('enabled'),receiver_mac:normalMac(data.get('receiver_mac')),channel:Number(data.get('channel')),minimum_wol_interval_seconds:Number(data.get('minimum_wol_interval_seconds')),log_level:data.get('log_level')});active=null;modal.close();showToast('Definições aplicadas');}
  else if(form.id==='delete-form') {await post(active.kind==='controller'?'controllers/delete':'computers/delete',active.kind==='controller'?{address:active.item.mac}:{id:active.item.id});active=null;modal.close();showToast('Removido da configuração');}
 } catch(e) {error(e.message);}
});
modal.addEventListener('close',()=>{
 if (modal.open) return;
 const previous=active;active=null;wizardKey='';
 if(previous?.type==='discover' && state?.discovery.phase!=='idle') post('discovery/cancel').catch(()=>{});
});
document.addEventListener('visibilitychange',()=>{clearTimeout(timer);if(!document.hidden)poll();});
icons();poll();
