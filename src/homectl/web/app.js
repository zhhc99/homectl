const $ = selector => document.querySelector(selector)
const icons = {
  info: 'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6M12 7.3v.4',
  expand: 'M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5',
  shrink: 'M3 8h5V3m8 0v5h5M8 21v-5H3m13 5v-5h5',
  settings: 'M9 5l1-2h4l1 2 2 1 2-.2 2 3-1.5 2v2l1.5 2-2 3-2-.2-2 1-1 2h-4l-1-2-2-1-2 .2-2-3 1.5-2v-2L3 9l2-3 2 .2Z M15.4 12a3.4 3.4 0 1 1-6.8 0 3.4 3.4 0 1 1 6.8 0',
  temp: 'M9 14V5a3 3 0 0 1 6 0v9a5 5 0 1 1-6 0M12 10v8m6-12h2m-2 4h1',
  drop: 'M12 2C10 6 5 10 5 15a7 7 0 1 0 14 0c0-5-5-9-7-13ZM8.5 15a3 3 0 0 0 3 3',
  ble: 'M6 6l12 11-6 5V2l6 5L6 18',
  battery: 'M4 6h13q2 0 2 2v8q0 2-2 2H4q-2 0-2-2V8q0-2 2-2m18 4v4M6 10v4m4-4v4m4-4v4',
  water: 'M3 5l2 15h14l2-15M4 11q4-3 8 0t8 0M8 16h8',
  filter: 'M5 6c0-4 14-4 14 0s-14 4-14 0v12c0 4 14 4 14 0V6M9 12v5m6-5v5',
  power: 'M12 2v10m-5-7a9 9 0 1 0 10 0',
  refresh: 'M21 10a9 9 0 1 0-1 7M21 4v6h-6',
  wind: 'M3 8h10a3 3 0 1 0-3-3M2 12h17a2.5 2.5 0 1 0-2.5-2.5M5 16h9a3 3 0 1 1-3 3',
  moon: 'M20 15a9 9 0 0 1-11-12A9.5 9.5 0 1 0 20 15ZM17 3v6m-3-3h6',
  sun: 'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 1v2m0 18v2M1 12h2m18 0h2M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2',
  plus: 'M5 12h14M12 5v14', minus: 'M5 12h14', close: 'M6 6l12 12M18 6 6 18',
  history: 'M3 10a9 9 0 1 1 2 8M3 4v6h6M12 7v5l3 2'
}
const modeIcons = ['drop','wind','moon','sun']
const modes = ['恒湿','强力','睡眠','风干','清洗']
const icon = name => `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[name]}"/></svg>`
const dialog = $('dialog'), slider = $('input[type=range]')
let state, busy = false, serial = 0, dragging = false, messageTimer, planKey = ''
let polling = false, lastSeen, connection = '连接中'
let theme = localStorage.theme || '自动'
const dark = matchMedia('(prefers-color-scheme:dark)')
const small = matchMedia('(max-width:760px)')
function appearance() {
  document.documentElement.dataset.theme = (theme === '自动' ? dark.matches : theme === '深色') ? 'dark' : 'light'
  document.querySelector('meta[name=theme-color]').content = getComputedStyle(document.documentElement).getPropertyValue('--paper')
}
dark.onchange = appearance
appearance()
function fit() {
  $('.scene').setAttribute('preserveAspectRatio',small.matches ? 'none' : 'xMaxYMid slice')
  if (small.matches) $('.scene').setAttribute('viewBox','0 0 1130 330')
  else $('.scene').setAttribute('viewBox','0 0 1200 330')
  const scene = $('.scene')
  const ratio = small.matches ? (scene.clientHeight*1130)/(scene.clientWidth*330) : 1
  scene.querySelectorAll('circle').forEach(c=>c.setAttribute('transform',`translate(884 110) scale(${ratio} 1) translate(-884 -110)`))
  clock()
}
function clock() {
  const d = new Date()
  const day = d.toLocaleDateString('zh-CN',{month:'long', day:'numeric'}) + '  ' + d.toLocaleDateString('zh-CN',{weekday:'short'})
  $('#clock').textContent = (small.matches ? '' : day+'    ') + d.toTimeString().slice(0,5)
}
fit()
window.onresize = fit
setInterval(clock,10000)
for (let i=0;i<25;i++) {
  const x = 950+i*11
  const y = 230 - Math.pow(i/24,1.48)*145
  const s = .18+i*.025 + Math.sin(i*9)*.08
  $('#trees').insertAdjacentHTML('beforeend',`<use href="#stand" transform="translate(${x} ${y-55*s}) scale(${s})"/>`)
}
$('#modes').innerHTML = modeIcons.map((name,i)=>`<button data-icon="${name}" disabled>${modes[i]}</button>`).join('')
document.querySelectorAll('[data-icon]').forEach(el => el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)))
$('#full').onclick = () => document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()
document.onfullscreenchange = () => $('#full').innerHTML = icon(document.fullscreenElement ? 'shrink' : 'expand')
$('#full').hidden = !document.fullscreenEnabled
function toast(msg) {
  const box = $('#toast')
  const parent = dialog.open ? dialog : document.body
  parent.append(box)
  box.textContent = msg
  box.hidden = false
  clearTimeout(messageTimer)
  messageTimer = setTimeout(()=>box.hidden=true,3000)
}
function label(id, value) {
  const el = $(id)
  el.innerHTML = icon(el.dataset.icon)
  el.append(value)
}
function target(value) {
  $('#value').textContent = value == null ? '--%' : value+'%'
  slider.value = value ?? 55
  slider.style.setProperty('--v',(slider.value-40)/30*100+'%')
}
function toggle(name, checked) {
  return `<button class="switch" role="switch" aria-label="${name}" aria-checked="${checked}"></button>`
}
function render() {
  const {sensor:s,unit:u,plans,next,now} = state
  const fresh = k => s[k] != null && now-s[k+'_at'] < 600
  $('#temp').textContent = fresh('temperature') ? s.temperature.toFixed(1) : '--'
  $('#humidity').textContent = fresh('humidity') ? Math.round(s.humidity) : '--'
  const age = Math.floor((now-s.last)/60)
  const when = age < 1 ? '刚刚' : age + ' 分钟前'
  label('#sensor','温湿度计  ' + (s.status === '在线' ? when : s.status === '上次读数' ? '上次读数 ' + when : s.status))
  $('#battery').hidden = s.battery == null
  if (s.battery != null) label('#battery',s.battery+'%')
  const on = u.online && u.power
  $('#unitState').textContent = !u.online ? u.status : u.fault ? (u.fault&8 ? '缺水' : '故障 '+u.fault) : on ? modes[u.mode] : '已关机'
  $('#unitState').classList.toggle('on', !!on && !u.fault)
  $('#retry').hidden = u.online
  $('#power').setAttribute('aria-pressed',!!on)
  $('#power').disabled = busy || !u.online
  Array.from($('#modes').children).forEach((button,i)=>{
    button.classList.toggle('selected',on && u.mode===i)
    button.setAttribute('aria-pressed',!!on && u.mode===i)
    button.disabled = busy || !u.online
  })
  const drying = on && u.mode===3
  $('#targetLabel').textContent = drying ? '风干剩余' : '目标湿度'
  $('#control').hidden = drying
  if (drying) $('#value').textContent = (u.dry ?? '--') + ' 分钟'
  else if (!dragging) target(u.online ? u.target : null)
  slider.disabled = busy || !u.online || u.target == null
  $('#minus').disabled = slider.disabled || u.target <= 40
  $('#plus').disabled = slider.disabled || u.target >= 70
  for (const [id,k,text] of [['water','water','水量'],['filter','filter','滤芯'],['inside','humidity','机内']])
    label('#'+id,text+' '+(u.online && u[k]!=null ? u[k]+'%' : '--'))
  const key = JSON.stringify(plans.map(p=>[p.at,p.mode]))
  if (key!==planKey) {
    planKey = key
    $('#plans').innerHTML = plans.map(p=>`<div class="plan">
      <button class="edit"><b>${p.at}</b><span>${modes[p.mode]}</span><small hidden>下次</small></button>
      ${toggle(p.at+' '+modes[p.mode],p.enabled)}</div>`).join('') || '<button id="empty" data-icon="plus">'+icon('plus')+'添加计划</button>'
    if (!plans.length) $('#empty').onclick = ()=>edit(0)
  }
  plans.forEach((p,i)=>{
    const row = $('#plans').children[i]
    row.querySelector('small').hidden = p.at!==next?.at
    row.firstElementChild.classList.toggle('muted',!p.enabled)
    row.firstElementChild.onclick = ()=>edit(i)
    row.lastElementChild.setAttribute('aria-checked',p.enabled)
    row.lastElementChild.onclick = ()=>save(i,{...p,enabled:!p.enabled})
  })
}
async function request(fields) {
  if (busy || (!fields && polling)) return false
  const id = ++serial
  polling = !fields
  busy = !!fields
  if (busy && state) {
    if (['power','mode','target','retry'].some(k=>k in fields)) {
      document.body.classList.add('sending')
      render()
    }
  }
  try {
    const r = await fetch('/api', {method:fields?'POST':'GET',body:JSON.stringify(fields),
      headers:fields?{'Content-Type':'application/json'}:{},signal:AbortSignal.timeout(20000)})
    if (r.status===403) throw Error('无访问权限')
    const data = await r.json()
    if (id !== serial) return false
    if (!r.ok) throw Error(data.error)
    if (!data.unit || !data.sensor) throw Error('无法连接')
    state = data
    lastSeen = new Date()
    return true
  } catch(e) {
    if (id !== serial) return false
    if (fields) toast(e instanceof TypeError || e.name==='TimeoutError' ? '连接失败' : e.message)
    else {
      state = null
      connection = e.message==='无访问权限' ? e.message : '连接中断'
      if (!$('#service')) dialog.close()
      $('#unitState').textContent = '连接中断'
      $('#power').setAttribute('aria-pressed',false)
      $('#modes .selected')?.classList.remove('selected')
      $('#temp').textContent = $('#humidity').textContent = '--'
      label('#sensor','无法连接')
      document.querySelectorAll('.card button, .card input').forEach(el=>el.disabled=true)
      planKey = ''
    }
    return false
  } finally {
    if (id === serial) {
      busy = polling = false
      document.body.classList.remove('sending')
      if (state) {
        $('#add').disabled = $('#history').disabled = $('#retry').disabled = false
        render()
      }
      if (dialog.open && $('#service')) updateSettings()
    }
  }
}
$('#power').onclick = ()=>request({power:!state.unit.power})
$('#retry').onclick = async()=>{if(await request({retry:true})) toast('正在连接')}
Array.from($('#modes').children).forEach((el,mode)=>el.onclick = ()=>request({mode}))
slider.oninput = ()=>{dragging=true; target(Number(slider.value))}
slider.onchange = async()=>{await request({target:Number(slider.value)}); dragging=false; if(state)render()}
slider.onpointercancel = slider.onblur = ()=>{dragging=false}
slider.onpointerup = ()=>{if(state && Number(slider.value)===state.unit.target) dragging=false}
$('#minus').onclick = ()=>request({target:state.unit.target-1})
$('#plus').onclick = ()=>request({target:state.unit.target+1})
function show(title, html) {
  $('#title').textContent=title
  $('#content').innerHTML=html
  if (!dialog.open) dialog.showModal()
}
$('#close').onclick = ()=>dialog.close()
dialog.onclick = e=>{if(e.target===dialog) {
  const r = dialog.getBoundingClientRect()
  if(e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom) dialog.close()
}}
function duration(seconds) {
  const minutes = Math.floor(seconds/60), hours = Math.floor(minutes/60), days = Math.floor(hours/24)
  if (days) return days+' 天'+(hours%24?' '+hours%24+' 小时':'')
  if (hours) return hours+' 小时'+(minutes%60?' '+minutes%60+' 分钟':'')
  return minutes ? minutes+' 分钟' : seconds+' 秒'
}
function updateSettings() {
  const badge = $('#health')
  badge.textContent = state ? '运行中' : connection
  badge.classList.toggle('on',!!state)
  const service = state?.service
  $('#serviceDetail').textContent = service ? 'v'+service.version+' · 已运行 '+duration(service.uptime)
    : !state && lastSeen ? '上次连接 '+lastSeen.toLocaleTimeString('zh-CN') : ''
  $('#controls').hidden = !state
  if (!state) return
  $('#hotspot').textContent = state.unit.hotspot ? '开启' : '关闭'
  $('#unlock').hidden = !state.power || !['127.0.0.1','localhost'].includes(location.hostname)
  for (const [key,on] of [['awake',state.power],['unlock',state.unlock],['kiosk',state.kiosk]]) {
    $('#'+key+' .switch').setAttribute('aria-checked',!!on)
  }
}
function settings() {
  const config = [
    ['awake','电源管理','屏幕照常熄灭, 电脑不会因闲置而睡眠.'],
    ['unlock','临时免锁屏'],
    ['kiosk','登录时全屏','下次登录 Windows 时, 面板会全屏打开. 关掉面板也不影响定时计划.']
  ]
  show('设置',`<div class="choices">${['浅色','自动','深色'].map(t=>`<button class="${t===theme?'selected':''}">${t}</button>`).join('')}</div>
    <div id="controls">` +
    config.map(([key,name,help])=>`<div id="${key}" class="setting">
      <div class="row"><span>${name}</span>
        ${help?`<button class="info" aria-label="${name}说明" aria-expanded="false" aria-controls="hint-${key}">${icon('info')}</button>`:''}
        <div class="spacer"></div>${toggle(name,false)}
      </div>
      ${help?`<p id="hint-${key}" hidden>${help}</p>`:''}
    </div>`).join('') +
    `<div class="setting row">移动热点<span id="hotspot"></span></div></div>
     <div id="service" class="setting row"><div>服务状态<small id="serviceDetail"></small></div>
       <span class="badge" role="status" id="health"></span></div>`)
  updateSettings()
  document.querySelectorAll('.info').forEach(button=>button.onclick=()=>{
    const hint = document.getElementById(button.getAttribute('aria-controls'))
    hint.hidden = !hint.hidden
    button.setAttribute('aria-expanded',!hint.hidden)
  })
  document.querySelectorAll('.choices button').forEach(el=>el.onclick=()=>{
    theme = localStorage.theme = el.textContent
    appearance()
    document.querySelectorAll('.choices button').forEach(b=>b.classList.toggle('selected',b===el))
  })
  document.querySelectorAll('.setting .switch').forEach(el=>el.onclick=async()=>{
    const key=el.closest('.setting').id, on=el.getAttribute('aria-checked')==='true'
    if(key==='unlock' && !on && !confirm('闲置期间, 任何人都能使用已解锁的桌面. 开启免锁屏?')) return
    await request({[key]:!on})
  })
}
$('#settings').onclick = settings
async function save(i,p) {
  const plans = [...state.plans]
  if (p) plans[i] = p
  else plans.splice(i,1)
  if(await request({plans})) dialog.close()
}
function edit(i) {
  const p = state.plans[i] || {at:new Date(state.now*1000).toTimeString().slice(0,5),mode:0,enabled:true}
  show(state.plans[i]?'编辑计划':'添加计划',`
    <label class="setting row">时间<input type="time" value="${p.at}" required></label>
    <label class="setting row">模式<select><button><selectedcontent></selectedcontent></button>
      ${modeIcons.map((name,i)=>`<option value="${i}" ${i===p.mode?'selected':''}>${icon(name)}${modes[i]}</option>`).join('')}
    </select></label>
    <div class="row actions">${state.plans[i]?'<button class="delete">删除</button>':''}<button class="primary">保存</button></div>`)
  $('.primary').onclick=()=>save(i,{...p,at:$('input[type=time]').value,mode:Number($('select').value)})
  if ($('.delete')) $('.delete').onclick=()=>save(i,null)
}
$('#add').onclick = ()=>state && edit(state.plans.length)
$('#history').onclick = ()=>state && show('执行记录',state.history.map(h=>
  `<div class="setting row"><span>${h.at.slice(5).replace('T',' ')} · ${modes[h.mode]}</span><span>${h.result}</span></div>`).join('') || '<p class="muted">暂无记录</p>')
request()
setInterval(()=>{if(!document.hidden && !dragging) request()},5000)
document.onvisibilitychange=()=>{if(!document.hidden)request()}
