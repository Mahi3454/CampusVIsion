import {useEffect,useState} from 'react'
import {BrowserRouter,Routes,Route,NavLink,Link,useParams,useSearchParams,useNavigate} from 'react-router-dom'
import {LineChart,Line,XAxis,YAxis,Tooltip,ReferenceLine,ResponsiveContainer,BarChart,Bar,PieChart,Pie,Cell,Legend,CartesianGrid} from 'recharts'
import {LayoutDashboard,Building2,Video,History,BarChart3,MapPin,Camera,DoorOpen,UsersRound,ArrowUpRight,Code2,GraduationCap,ShieldCheck,LogOut,Lock} from 'lucide-react'
const AUTH_KEY='campusvision_auth'
const getAuth=()=>{try{return JSON.parse(localStorage.getItem(AUTH_KEY)||'null')}catch{return null}}
const setAuthStorage=v=>v?localStorage.setItem(AUTH_KEY,JSON.stringify(v)):localStorage.removeItem(AUTH_KEY)
let onUnauth=()=>{}
const api=(p,o={})=>{const a=getAuth(),headers={'Content-Type':'application/json',...(a?.token?{Authorization:'Bearer '+a.token}:{}),...(o.headers||{})}
  return fetch('/api'+p,{...o,headers}).then(async r=>{if(r.status===401){onUnauth();throw new Error('Session expired. Please sign in.')}if(!r.ok)throw new Error((await r.json().catch(()=>({}))).detail||r.statusText);return r.json()})}
function useApi(p,ms){const[d,setD]=useState(null);useEffect(()=>{let on=1;const f=()=>api(p).then(x=>on&&setD(x)).catch(()=>{});f();const t=ms&&setInterval(f,ms);return()=>{on=0;clearInterval(t)}},[p,ms]);return d}
const Badge=({s})=><span className={'b '+s.replace(/ /g,'-')}>{s}</span>
const ROLE_LABELS={admin:'Admin',director:'Director',dean:'Dean (Academic Programmes)',hod:'HoD',prof:'Professor'}
const BASE_NAV=[['/','Overview',LayoutDashboard],['/departments','Departments',Building2],['/rooms','Classroom Monitoring',Video],['/records','Headcount & Records',History],['/analytics','Analytics & Reports',BarChart3],['/developers','Developers',Code2]]

function RoomCard({r}){return <div className="card"><b>{r.room_code}</b> <Badge s={r.status}/><div className="big">{r.latest??'—'} <span className="muted">/ {r.capacity}</span></div>
<div className="muted">Occupancy {r.occupancy!=null?r.occupancy+'%':'—'}{r.over_capacity&&' ⚠ over capacity'}</div><div className="muted">Camera: {r.camera}</div>
<div className="muted">Last: {r.last_detection?.slice(11,19)||'—'}</div><p><Link to={'/rooms/'+r.id}>View Details →</Link> · <Link to={'/rooms/'+r.id+'?date='+new Date(Date.now()-864e5+19800000).toISOString().slice(0,10)}>Previous data</Link></p></div>}

function Overview(){const L=useApi('/headcount/live',3000),D=useApi('/departments',3000),M=useApi('/headcount/summary',3000)
if(!L||!D||!M)return <p>Loading…</p>
const R=L.rooms
let dailyOccupancy='—'
const dailyCounts=M.rooms.map(r=>{const values=Object.values(M.cells).map(c=>c[r.id]).filter(v=>v!=null);return values.length?{count:values.reduce((a,v)=>a+v,0)/values.length,capacity:r.capacity}:null}).filter(Boolean)
if(dailyCounts.length){const used=dailyCounts.reduce((a,r)=>a+r.count,0),capacity=dailyCounts.reduce((a,r)=>a+r.capacity,0);dailyOccupancy=(used/capacity*100).toFixed(1)+'%'}
const online=R.filter(r=>r.camera==='online').length
const C=[['Departments',D.length],['Total classrooms',R.length],['Working cameras',online+' / '+R.length],['Overall occupancy today',dailyOccupancy]]
return <><h1>Overview</h1><p className="muted">Current slot: {L.outside_hours?'Outside Monitoring Hours':L.slot.label} · Occupancy for {M.date}</p>
<div className="grid overview-kpis">{C.map(([k,v])=><div className="card" key={k}><div className="muted">{k}</div><div className="big">{v}</div></div>)}</div>
<div className="section-heading"><div><h3>Department overview</h3><p className="muted">Classroom availability, camera health and occupancy for the selected day.</p></div><span className="date-chip">{M.date}</span></div>
<div className="department-cards">{D.map(d=>{
  const departmentRooms=d.classrooms||[]
  const roomData=departmentRooms.map(room=>{
    const values=Object.values(M.cells).map(c=>c[room.id]).filter(v=>v!=null)
    return values.length?{average:values.reduce((a,v)=>a+v,0)/values.length,capacity:room.capacity}:null
  }).filter(Boolean)
  const capacity=roomData.reduce((a,r)=>a+r.capacity,0)
  const occupancy=capacity?roomData.reduce((a,r)=>a+r.average,0)/capacity*100:null
  const roomCount=d.rooms??departmentRooms.length
  const cameraCount=departmentRooms.filter(room=>room.camera==='online').length
  const occupancyLabel=occupancy==null?'—':occupancy.toFixed(1)+'%'
  return <Link className="card department-card" key={d.id} to={'/departments/'+d.id}>
    <div className="department-card-heading">
      <div className="department-mark"><Building2 size={18}/></div>
      <div className="department-name"><h4>{d.name}</h4><span>{d.code}</span></div>
      <ArrowUpRight className="department-link-icon" size={18} aria-hidden="true"/>
    </div>
    <div className="department-metrics">
      <div className="department-metric"><DoorOpen size={16}/><span>Classrooms</span><strong>{roomCount}</strong></div>
      <div className="department-metric"><Camera size={16}/><span>Cameras online</span><strong>{cameraCount}<small> / {roomCount}</small></strong></div>
      <div className="department-metric"><UsersRound size={16}/><span>Daily occupancy</span><strong>{occupancyLabel}</strong></div>
    </div>
    <div className="occupancy-track" role="progressbar" aria-label={`${d.name} daily occupancy`} aria-valuemin="0" aria-valuemax="100" aria-valuenow={occupancy==null?0:Math.min(occupancy,100)}>
      <span style={{width:occupancy==null?'0%':Math.min(occupancy,100)+'%'}}/>
    </div>
    <div className="department-card-footer"><span className={cameraCount?'camera-indicator':'camera-indicator inactive'}/>{roomCount?`${cameraCount} of ${roomCount} cameras operational`:'No classrooms configured'}<span className="department-view">View department</span></div>
  </Link>
})}</div>
{D.filter(d=>d.classrooms?.length).map(d=><div key={d.id}>
  <h3>{d.name} — Classroom occupancy (latest, %)</h3>
  <div className="card" style={{height:260}}><ResponsiveContainer><BarChart data={d.classrooms}><XAxis dataKey="room_code"/><YAxis domain={[0,100]} unit="%"/><Tooltip formatter={v=>[v==null?'—':`${v}%`,'Occupancy']}/><Bar dataKey="occupancy" fill="#2563eb" radius={[6,6,0,0]}/></BarChart></ResponsiveContainer></div>
  <h3>{d.name} classrooms</h3>
  <div className="grid">{d.classrooms.map(r=><RoomCard key={r.id} r={r}/>)}</div>
</div>)}
{D.length===1&&!(D[0].classrooms?.length)&&<div className="mt-6"><h3>{D[0].name} — Classroom occupancy (latest, %)</h3><div className="card muted">No classrooms configured for {D[0].name} yet.</div></div>}</>}

function Departments(){const D=useApi('/departments');return <><h1>Departments</h1><div className="grid">{D?.map(d=><Link key={d.id} to={'/departments/'+d.id} style={{textDecoration:'none',color:'inherit'}}><div className="card"><b>{d.name}</b> <span className="muted">{d.code}</span><div className="muted">Classrooms {d.rooms} · Capacity {d.capacity}</div><div className="muted">Detected {d.detected??'—'} · Cameras online {d.online}</div><Badge s={d.status}/></div></Link>)}</div></>}
function Dept(){const{id}=useParams(),d=useApi('/departments/'+id,3000);if(!d)return null
return <><h1>{d.name} ({d.code})</h1>{d.rooms?<div className="grid">{d.classrooms.map(r=><RoomCard key={r.id} r={r}/>)}</div>:<div className="card">Classroom-level monitoring is not configured for this department yet (placeholder).</div>}</>}
function Rooms(){const R=useApi('/classrooms',3000);return <><h1>Classroom Monitoring</h1><div className="grid">{R?.map(r=><RoomCard key={r.id} r={r}/>)}</div></>}

function CameraPreview({id,lastDetection}){const[error,setError]=useState(false),tok=getAuth()?.token||'',src=`/api/classrooms/${id}/frame?updated=${encodeURIComponent(lastDetection||'none')}&token=${encodeURIComponent(tok)}`
useEffect(()=>setError(false),[src])
return <div className="camera-preview"><img src={src} alt={`Annotated live camera frame for classroom ${id}`} onLoad={()=>setError(false)} onError={()=>setError(true)} className={error?'camera-frame-hidden':''}/>
{error&&<span>No frame yet. Start monitoring and wait for a successful RTSP capture.</span>}</div>}

function MaxFramePreview({id,date,slotId,maxCount,lastUpdated}){const[error,setError]=useState(false),tok=getAuth()?.token||''
const src=slotId?`/api/classrooms/${id}/max-frame?date=${encodeURIComponent(date)}&slot_id=${encodeURIComponent(slotId)}&u=${encodeURIComponent(lastUpdated||maxCount||'0')}&token=${encodeURIComponent(tok)}`:''
useEffect(()=>setError(!slotId),[src,slotId])
return <div className="camera-preview">{src&&<img src={src} alt={`Max-count frame for classroom ${id}`} onLoad={()=>setError(false)} onError={()=>setError(true)} className={error?'camera-frame-hidden':''}/>}
{(!src||error)&&<span>{slotId?'No max-count frame saved for this slot yet.':'Select a time slot to view its saved max-count frame.'}</span>}</div>}

function Room({user}){const{id}=useParams(),[q,setQ]=useSearchParams(),[iv,setIv]=useState(300),[err,setErr]=useState('')
const date=q.get('date')||'',slot=q.get('slot')||'',T=useApi('/time-slots'),D=useApi(`/headcount/classroom/${id}?`+new URLSearchParams({...(date&&{date}),...(slot&&{slot_id:slot})}),3000)
const MS=useApi('/monitoring/status',3000),monitorRoom=MS?.rooms?.find(room=>String(room.id)===id)
const set=(k,v)=>{const n=new URLSearchParams(q);v?n.set(k,v):n.delete(k);setQ(n)}
const ctl=(a,b)=>api('/monitoring/'+a,{method:'POST',body:JSON.stringify(b||{})}).then(()=>setErr('')).catch(e=>setErr(e.message))
const H=useApi(D?`/headcount/history?classroom_id=${id}&date_from=${D.date}&date_to=${D.date}&size=50&sort=slot&order=asc`:'/time-slots',5000)
if(!D)return <p className="muted">Loading… (make sure the backend is running on port 8000)</p>;const r=D.room,s=D.summary
const shift=n=>{const d=new Date(D.date+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+n);set('date',d.toISOString().slice(0,10))}
return <><div className="muted"><Link to="/rooms">← Classroom Monitoring</Link> / <Link to="/departments/1">Computer & IT</Link> / {r.room_code}</div>
<h1>Computer & IT → {r.room_code}</h1>
<div className="card room-live-card"><div><div className="muted">Live count {r.status==='Monitoring'?'● live':''}</div><div className="big">{r.latest??'—'}<span className="muted"> / {r.capacity}</span></div></div><div className="room-live-meta"><span>Occupancy {r.occupancy??'—'}%{r.over_capacity&&' ⚠ over capacity'}</span><span>Last detection {r.last_detection?.slice(11,19)||'—'}</span></div></div>
<div className="bar"><button onClick={()=>shift(-1)}>◀ Previous day</button><button onClick={()=>shift(1)}>Next day ▶</button><button onClick={()=>setQ(new URLSearchParams())}>Today / Current slot</button></div>
<div className="bar"><input type="date" value={date||D.date} onChange={e=>set('date',e.target.value)}/><select value={slot} onChange={e=>set('slot',e.target.value)}><option value="">Current slot</option>{T?.map(t=><option key={t.id} value={t.id}>{t.label}</option>)}</select><Badge s={r.status}/><span className="muted">{D.mode} · {D.slot?.label||'Outside Monitoring Hours'}</span></div>
<div className="grid room-stats">{[['Latest',s?.latest],['Average',s?.average],['Maximum',s?.max],['Minimum',s?.min],['Occupancy %',s?.occupancy],['Capacity',r.capacity],['Samples',s?.samples],['Last processed',s?.last_updated?.slice(11,19)]].map(([k,v])=><div className="card" key={k}><div className="muted">{k}</div><div className="big">{v??'—'}</div></div>)}</div>
<div className="grid md:grid-cols-2">
  <div><div className="muted text-xs font-semibold mb-1">Live Camera Frame</div><CameraPreview id={id} lastDetection={r.last_detection}/></div>
  <div><div className="muted text-xs font-semibold mb-1">Max-Count Frame {s?.max!=null?`(Peak: ${s.max})`:''}</div><MaxFramePreview id={id} date={D.date} slotId={D.slot?.id} maxCount={s?.max} lastUpdated={s?.last_updated}/></div>
</div>
{user?.role==='admin'?<div className="bar"><button className="p" onClick={()=>ctl('start',{interval_seconds:iv})}>Start Monitoring</button><button onClick={()=>ctl('pause')}>Pause Monitoring</button>
<label className="muted">Capture interval <select value={iv} onChange={e=>setIv(+e.target.value)}>{[[60,'1 min'],[300,'5 min'],[600,'10 min'],[900,'15 min']].map(([v,l])=><option key={v} value={v}>{l}</option>)}</select></label>
<span className="monitoring-help">Controls apply to all configured classrooms.</span><span style={{color:'#b91c1c'}}>{err}</span></div>:<p className="muted">Monitoring controls are restricted to Admin.</p>}
{monitorRoom&&<p className="muted">{monitorRoom.configured?`Model state: ${monitorRoom.state}`:'No RTSP URL configured for this classroom.'}</p>}
{monitorRoom?.last_error&&<div className="warn">{monitorRoom.last_error}</div>}
<div className="card" style={{height:300}}>{D.samples.length?<ResponsiveContainer><LineChart data={D.samples}><XAxis dataKey="t"/><YAxis domain={[0,'dataMax+10']}/><Tooltip/><ReferenceLine y={r.capacity} stroke="#dc2626" strokeDasharray="4 4" label="Capacity"/><Line dataKey="count" stroke="#2563eb" dot={false}/></LineChart></ResponsiveContainer>:<p className="muted">{D.outside_hours?'Outside monitoring hours — live counts appear above; choose a time slot to view its records.':'No model records for this slot yet.'}</p>}</div>
<h3>Records for {D.date} (click a row to view that slot)</h3><div className="card" style={{overflowX:'auto'}}><table><thead><tr>{['Time Slot','Avg','Max','Min','Latest','Avg occ %','Samples'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>
{T?.map(t=>{const x=H?.rows?.find(w=>w.slot===t.label);return <tr key={t.id} style={{cursor:x?'pointer':'default',background:String(t.id)===slot?'#eff6ff':''}} onClick={()=>x&&set('slot',t.id)}><td>{t.label}</td><td>{x?.average??'-'}</td><td>{x?.max??'-'}</td><td>{x?.min??'-'}</td><td>{x?.latest??'-'}</td><td>{x?.occupancy??'-'}</td><td>{x?.samples??'-'}</td></tr>})}</tbody></table></div></>}

function Records(){const[f,setF]=useState({date_from:'',date_to:'',department_id:'',classroom_id:'',slot_id:'',q:'',page:1})
const qs=new URLSearchParams(Object.entries(f).filter(([,v])=>v)).toString(),H=useApi('/headcount/history?'+qs),D=useApi('/departments'),T=useApi('/time-slots')
const u=(k,v)=>setF(current=>({...current,[k]:v,...(k==='department_id'?{classroom_id:''}:{}),page:k==='page'?v:1}))
const rooms=(D||[]).flatMap(d=>(d.classrooms||[]).map(r=>({...r,department_id:String(d.id)}))).filter(r=>!f.department_id||r.department_id===f.department_id)
return <><h1>Headcount & Records</h1><p className="muted">Classroom counts summarized by date and time slot.</p>
<div className="bar"><input aria-label="Start date" type="date" value={f.date_from} onChange={e=>u('date_from',e.target.value)}/>
<input aria-label="End date" type="date" value={f.date_to} onChange={e=>u('date_to',e.target.value)}/>
<select aria-label="Department" value={f.department_id} onChange={e=>u('department_id',e.target.value)}><option value="">All departments</option>{D?.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select>
<select aria-label="Classroom" value={f.classroom_id} onChange={e=>u('classroom_id',e.target.value)}><option value="">All classrooms</option>{rooms.map(r=><option key={r.id} value={r.id}>{r.room_code}</option>)}</select>
<select aria-label="Time slot" value={f.slot_id} onChange={e=>u('slot_id',e.target.value)}><option value="">All time slots</option>{T?.map(t=><option key={t.id} value={t.id}>{t.label}</option>)}</select>
<input aria-label="Search classroom" placeholder="Search classroom" value={f.q} onChange={e=>u('q',e.target.value)}/>
<a href={'/api/headcount/history?format=csv&'+qs+'&token='+encodeURIComponent(getAuth()?.token||'')}><button>Export CSV</button></a></div>
<div className="card" style={{overflowX:'auto'}}><table><thead><tr>{['Date','Department','Classroom','Time Slot','Average','Maximum','Minimum','Latest','Capacity','Avg occupancy %','Samples','Updated'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>{H?.rows.map((r,i)=><tr key={i}>{Object.values(r).map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody></table>{H?.rows.length===0&&<p className="muted">No records match these filters.</p>}</div>
<div className="bar"><button disabled={f.page<2} onClick={()=>u('page',f.page-1)}>Previous</button><span>Page {f.page} · {H?.total??0} records</span><button disabled={!H||f.page*H.size>=H.total} onClick={()=>u('page',f.page+1)}>Next</button></div></>}

function Analytics(){const[dateFrom,setDateFrom]=useState(''),[dateTo,setDateTo]=useState(''),qs=new URLSearchParams({...(dateFrom&&{date_from:dateFrom}),...(dateTo&&{date_to:dateTo})}).toString(),D=useApi('/departments'),M=useApi('/headcount/summary'+(qs?'?'+qs:''),5000);if(!D||!M)return <p>Loading analytics…</p>
const COLORS=['#851c30','#2563eb','#0f766e','#d97706','#7c3aed','#0891b2','#be123c','#4d7c0f','#64748b']
const rangeLabel=M.date_from&&M.date_to&&M.date_from!==M.date_to?`${M.date_from} to ${M.date_to}`:M.date
const roomAverage=id=>{const values=M.slots.map(slot=>M.cells[slot.id]?.[id]).filter(value=>value!=null);return values.length?values.reduce((sum,value)=>sum+value,0)/values.length:null}
const rooms=M.rooms.map(room=>{const avg=roomAverage(room.id);return {...room,average:avg,occupancy:avg!=null?Number((avg/room.capacity*100).toFixed(1)):null}})
const classroomBarData=rooms.filter(room=>room.occupancy!=null)
const departmentPie=D.map(department=>{
  const ids=new Set((department.classrooms||[]).map(room=>room.id))
  const value=rooms.filter(room=>ids.has(room.id)).reduce((sum,room)=>sum+(room.average||0),0)
  return {name:department.name,value}
}).filter(item=>item.value>0)
const classroomPie=rooms.filter(room=>room.average>0).map(room=>({name:room.room_code,value:room.average}))
const lineData=M.slots.map(slot=>{
  const point={slot:slot.label}
  D.forEach(department=>{
    const ids=new Set((department.classrooms||[]).map(room=>room.id))
    const values=rooms.filter(room=>ids.has(room.id)).map(room=>M.cells[slot.id]?.[room.id]).filter(value=>value!=null)
    point['dept_'+department.id]=values.length?values.reduce((sum,value)=>sum+value,0):null
  })
  return point
})
const renderPie=(data,title,description)=><div className="card analytics-chart-card"><div className="analytics-chart-heading"><h3>{title}</h3><p className="muted">{description}</p></div>
  {data.length?<div className="pie-chart-wrap"><ResponsiveContainer><PieChart><Pie data={data} dataKey="value" nameKey="name" cx="50%" cy="48%" innerRadius="48%" outerRadius="76%" paddingAngle={2}>{data.map((item,index)=><Cell key={item.name} fill={COLORS[index%COLORS.length]}/>)}</Pie><Tooltip formatter={(value,name)=>[`${Number(value).toFixed(1)} avg people`,name]}/><Legend verticalAlign="bottom" height={44}/></PieChart></ResponsiveContainer></div>:<div className="chart-empty">No occupancy data is available for {rangeLabel}.</div>}
</div>
return <><div className="analytics-page-heading"><div><h1>Analytics & Reports</h1><p className="muted">Compare classroom and department occupancy across a selected duration ({rangeLabel}).</p></div><div className="flex flex-wrap items-end gap-3"><label className="analytics-date">From<input type="date" value={dateFrom||M.date_from||M.date} onChange={event=>setDateFrom(event.target.value)}/></label><label className="analytics-date">To<input type="date" value={dateTo||M.date_to||M.date} onChange={event=>setDateTo(event.target.value)}/></label>{(dateFrom||dateTo)&&<button onClick={()=>{setDateFrom('');setDateTo('')}}>Today</button>}</div></div>
<div className="analytics-pies">{renderPie(departmentPie,'Occupancy by department','Share of average detected people across recorded time slots.')}{renderPie(classroomPie,'Occupancy by classroom','Compare each classroom’s average detected headcount.')}</div>
<div className="card analytics-chart-card department-trend"><div className="analytics-chart-heading"><h3>Classroom-wise occupancy (%)</h3><p className="muted">Average occupancy percentage per classroom · {rangeLabel}</p></div>
  {classroomBarData.length?<div className="line-chart-wrap"><ResponsiveContainer><BarChart data={classroomBarData} margin={{top:12,right:18,bottom:8,left:0}}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0"/><XAxis dataKey="room_code"/><YAxis domain={[0,100]} unit="%" width={48}/><Tooltip formatter={(value,name,item)=>[`${Number(value).toFixed(1)}% (${item.payload.average.toFixed(1)} / ${item.payload.capacity} avg people)`,'Occupancy']}/><Bar dataKey="occupancy" fill="#2563eb" radius={[6,6,0,0]}/></BarChart></ResponsiveContainer></div>:<div className="chart-empty">No classroom occupancy data is available for {rangeLabel}.</div>}
</div>
<div className="card analytics-chart-card department-trend"><div className="analytics-chart-heading"><h3>Department occupancy comparison</h3><p className="muted">Total detected people by time slot · {rangeLabel}</p></div>
  {lineData.length?<div className="line-chart-wrap"><ResponsiveContainer><LineChart data={lineData} margin={{top:12,right:18,bottom:8,left:0}}><CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0"/><XAxis dataKey="slot" tickFormatter={label=>label.split(' – ')[0]} tick={{fontSize:11}}/><YAxis allowDecimals={false} width={36}/><Tooltip formatter={(value,name)=>[value==null?'No data':`${Number(value).toFixed(0)} people`,name]}/><Legend wrapperStyle={{fontSize:11}} height={88}/><ReferenceLine y={0} stroke="#cbd5e1"/>{D.map((department,index)=><Line key={department.id} type="monotone" dataKey={'dept_'+department.id} name={department.name} stroke={COLORS[index%COLORS.length]} strokeWidth={2.5} dot={{r:3}} connectNulls={false} isAnimationActive={false}/>)}</LineChart></ResponsiveContainer></div>:<div className="chart-empty">No time-slot data is available for {rangeLabel}.</div>}
  <p className="chart-note">Departments without configured classrooms or recorded occupancy appear in the legend but have no plotted values.</p>
</div></>}
const DEVELOPERS=[
  {name:'Arpita Singh',roll:'231071005',initials:'AS'},
  {name:'Esha Bidkar',roll:'231071009',initials:'EB'},
  {name:'Sarakshi Mamodia',roll:'231071056',initials:'SM'},
  {name:'Mahima Sonawane',roll:'231071071',initials:'MS'},
]
function Developers(){return <><h1>Developers</h1><p className="muted">Final Year B.Tech Computer Engineering · Veermata Jijabai Technological Institute (VJTI Mumbai)</p>
<div className="card mb-6"><div className="flex items-start gap-4"><div className="department-mark shrink-0"><GraduationCap size={20}/></div><div><h3 className="!mt-0 !mb-1">CampusVision — Final Year Project</h3><p className="muted !mb-0">Real-time classroom headcount monitoring and occupancy analytics built using YOLOv8 face detection, FastAPI, PostgreSQL, and React.</p></div></div></div>
<div className="grid sm:grid-cols-2 lg:grid-cols-4">{DEVELOPERS.map(dev=><div className="card flex flex-col gap-3" key={dev.roll}>
  <div className="flex items-center gap-3">
    <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-campus-800 text-sm font-bold text-white">{dev.initials}</div>
    <div className="min-w-0"><div className="font-bold text-slate-900">{dev.name}</div><div className="text-xs font-medium text-campus-700">Roll No. {dev.roll}</div></div>
  </div>
  <div className="border-t border-slate-100 pt-3 text-xs text-slate-600 space-y-1">
    <div>Final Year B.Tech</div>
    <div className="font-medium text-slate-700">Computer Engineering</div>
    <div className="text-slate-500">VJTI Mumbai</div>
  </div>
</div>)}</div></>}
function AccessControl(){const[users,setUsers]=useState(null),[depts,setDepts]=useState([]),[err,setErr]=useState(''),[msg,setMsg]=useState('')
const[form,setForm]=useState({name:'',email:'',phone:'',role:'prof',department_id:'',password:''})
const load=()=>Promise.all([api('/users'),api('/departments')]).then(([u,d])=>{setUsers(u);setDepts(d)}).catch(e=>setErr(e.message))
useEffect(()=>{load()},[])
const create=e=>{e.preventDefault();setErr('');setMsg('')
  api('/users',{method:'POST',body:JSON.stringify({...form,department_id:form.department_id?Number(form.department_id):null})})
    .then(()=>{setForm({name:'',email:'',phone:'',role:'prof',department_id:'',password:''});setMsg('Account created.');load()})
    .catch(x=>setErr(x.message))}
const toggle=(u)=>api('/users/'+u.id,{method:'PATCH',body:JSON.stringify({is_active:!u.is_active})}).then(load).catch(x=>setErr(x.message))
const changeRole=(u,role)=>api('/users/'+u.id,{method:'PATCH',body:JSON.stringify({role})}).then(load).catch(x=>setErr(x.message))
const remove=(u)=>api('/users/'+u.id,{method:'DELETE'}).then(load).catch(x=>setErr(x.message))
return <><h1>Access Control & Users</h1><p className="muted">Admin manages accounts and roles. Director & Dean view all departments; HoDs & Professors view only their own department.</p>
<div className="card mb-6"><h3 className="!mt-0">Add User / Professor</h3>
  <form onSubmit={create} className="grid sm:grid-cols-2 lg:grid-cols-3">
    <input required placeholder="Full name" value={form.name} onChange={e=>setForm({...form,name:e.target.value})}/>
    <input required type="email" placeholder="Official email (@vjti.ac.in)" value={form.email} onChange={e=>setForm({...form,email:e.target.value})}/>
    <input placeholder="Office phone (optional)" value={form.phone} onChange={e=>setForm({...form,phone:e.target.value})}/>
    <select value={form.role} onChange={e=>setForm({...form,role:e.target.value})}>
      <option value="prof">Professor (Own Dept)</option>
      <option value="hod">HoD (Own Dept)</option>
      <option value="dean">Dean Academic Programmes (All Depts)</option>
      <option value="director">Director (All Depts)</option>
      <option value="admin">Admin (Full Access)</option>
    </select>
    <select value={form.department_id} onChange={e=>setForm({...form,department_id:e.target.value})} disabled={!['hod','prof'].includes(form.role)} required={['hod','prof'].includes(form.role)}>
      <option value="">{['hod','prof'].includes(form.role)?'Select department…':'All departments (N/A)'}</option>
      {depts.map(d=><option key={d.id} value={d.id}>{d.name} ({d.code})</option>)}
    </select>
    <input required type="password" minLength={4} placeholder="Password (min 4 chars)" value={form.password} onChange={e=>setForm({...form,password:e.target.value})}/>
    <div className="sm:col-span-2 lg:col-span-3 flex items-center gap-3"><button className="p" type="submit">Create Account</button>{msg&&<span className="text-sm text-emerald-700">{msg}</span>}{err&&<span className="text-sm text-red-700">{err}</span>}</div>
  </form>
</div>
<div className="card" style={{overflowX:'auto'}}><table><thead><tr>{['Name','Email','Phone','Role','Department','Status','Actions'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody>
  {users?.map(u=><tr key={u.id}><td><b>{u.name}</b></td><td>{u.email}</td><td>{u.phone||'—'}</td>
    <td><select value={u.role} onChange={e=>changeRole(u,e.target.value)}>{Object.entries(ROLE_LABELS).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></td>
    <td>{u.department_name?`${u.department_name} (${u.department_code})`:'All Departments'}</td>
    <td><Badge s={u.is_active?'Monitoring':'Camera Offline'}/></td>
    <td className="flex gap-2"><button onClick={()=>toggle(u)}>{u.is_active?'Disable':'Enable'}</button><button onClick={()=>remove(u)}>Delete</button></td>
  </tr>)}
</tbody></table>{!users&&<p className="muted">Loading users…</p>}</div></>}

function Login({onLogin}){const[email,setEmail]=useState(''),[password,setPassword]=useState(''),[err,setErr]=useState(''),[busy,setBusy]=useState(false)
const submit=e=>{e.preventDefault();setErr('');setBusy(true)
  api('/auth/login',{method:'POST',body:JSON.stringify({email,password})})
    .then(res=>{setAuthStorage(res);onLogin(res)})
    .catch(x=>setErr(x.message))
    .finally(()=>setBusy(false))}
return <div className="mx-auto max-w-md py-10">
  <div className="card space-y-4">
    <div className="flex items-center gap-3"><div className="department-mark"><Lock size={20}/></div><div><h1 className="!text-xl !mb-0">Sign in to CampusVision</h1><p className="muted !mb-0 text-xs">VJTI Mumbai Role-Based Access Portal</p></div></div>
    <form onSubmit={submit} className="space-y-3">
      <div><label className="block text-xs font-semibold text-slate-600 mb-1">Official Email</label><input className="w-full" required type="email" placeholder="e.g. hod_degree@ce.vjti.ac.in" value={email} onChange={e=>setEmail(e.target.value)}/></div>
      <div><label className="block text-xs font-semibold text-slate-600 mb-1">Password</label><input className="w-full" required type="password" placeholder="Enter password" value={password} onChange={e=>setPassword(e.target.value)}/></div>
      {err&&<div className="warn">{err}</div>}
      <button className="p w-full" type="submit" disabled={busy}>{busy?'Signing in…':'Sign In'}</button>
    </form>
  </div>
</div>}

function CampusApp(){const[auth,setAuth]=useState(getAuth),navigate=useNavigate()
useEffect(()=>{onUnauth=()=>{setAuthStorage(null);setAuth(null);navigate('/')}},[navigate])
const logout=()=>{setAuthStorage(null);setAuth(null);navigate('/')}
const handleLogin=res=>{setAuth(res);navigate('/')}
const user=auth?.user
const nav=user?.role==='admin'?[...BASE_NAV,['/users','Access Control',ShieldCheck]]:BASE_NAV
return <div className="min-h-screen">
  <header className="institution-header">
    <div className="institution-inner">
      <div className="institution-brand">
        <img className="brand-seal" src="/vjti-logo.png" alt="VJTI Mumbai logo"/>
        <div className="min-w-0">
          <div className="brand-title">Veermata Jijabai Technological Institute</div>
          <div className="brand-subtitle">An Autonomous Institute of Government of Maharashtra</div>
        </div>
        <div className="brand-divider" aria-hidden="true"/>
        <div className="brand-product">
          <div className="brand-title">CampusVision</div>
          <div className="brand-subtitle">Academic operations portal</div>
        </div>
      </div>
      <div className="flex items-center gap-3">
        <div className="header-meta"><MapPin size={16} className="text-campus-700"/><span><strong>VJTI Mumbai</strong>Campus monitoring</span></div>
        {user&&<div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs">
          <div className="text-right"><div className="font-semibold text-slate-800">{user.name}</div><div className="text-slate-500">{ROLE_LABELS[user.role]||user.role}{user.department_code?` · ${user.department_code}`:''}</div></div>
          <button onClick={logout} title="Sign out" className="!px-2 !py-1 flex items-center gap-1"><LogOut size={14}/>Sign out</button>
        </div>}
      </div>
    </div>
  </header>
  {user&&<nav className="primary-nav" aria-label="Main navigation">
    <div className="nav-inner">{nav.map(([to,l,I])=><NavLink key={to} to={to} end={to==='/'} className="nav-item"><I size={16}/>{l}</NavLink>)}</div>
  </nav>}
  <main className="workspace">
    {user?<>
      <div className="workspace-heading"><div className="eyebrow !mb-0">CampusVision <span className="px-1 text-slate-400">/</span> VJTI Mumbai</div><span className="muted">Headcounts come from the connected YOLO face-detection model.</span></div>
      <Routes><Route path="/" element={<Overview/>}/><Route path="/departments" element={<Departments/>}/><Route path="/departments/:id" element={<Dept/>}/><Route path="/rooms" element={<Rooms/>}/><Route path="/rooms/:id" element={<Room user={user}/>}/><Route path="/records" element={<Records/>}/><Route path="/analytics" element={<Analytics/>}/><Route path="/developers" element={<Developers/>}/><Route path="/users" element={user.role==='admin'?<AccessControl/>:<Overview/>}/></Routes>
    </>:<Routes><Route path="/developers" element={<Developers/>}/><Route path="*" element={<Login onLogin={handleLogin}/>}/></Routes>}
  </main>
  <footer className="site-footer">© {new Date().getFullYear()} Veermata Jijabai Technological Institute · CampusVision · <Link to="/developers">Developers</Link></footer>
</div>}

export default()=> <BrowserRouter><CampusApp/></BrowserRouter>