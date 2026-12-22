import {createRoot} from 'react-dom/client'
import {useState,useEffect,useRef} from 'react'
import {Layers,LayoutDashboard,MessagesSquare,FileCheck2,Zap,ChartColumn,Play,Pause,StepForward,
  RotateCcw,Boxes,Factory,Truck,Store,Network,Activity,ArrowUpRight,PackageCheck,Coins,
  Scale,PackageMinus,SlidersHorizontal,ArrowRight,ChevronRight} from 'lucide-react'
import {Client,catalog,Data,Entry,Scenario} from './api'
import {combined,Lab,History,Agreements,Benchmark,Timeline} from './views'
import {fmt,money,pct,label,route,describe} from './format'
import './style.css'

const tabs=['Overview','Negotiations','Agreements','Disruption lab','Benchmark']
const icons=[LayoutDashboard,MessagesSquare,FileCheck2,Zap,ChartColumn]
const roles=['SUPPLIER','MANUFACTURER','LOGISTICS','RETAILER']
const names=['Suppliers','Manufacturers','Logistics','Retailers']
const symbols=[Boxes,Factory,Truck,Store]
const client=new Client()

function Graph({d}:{d:Data}){
  const [selected,select]=useState('')
  const agent=d.agents.find(a=>a.agent_id===selected)
  const nodes=d.agents.map(a=>{
    const col=roles.indexOf(a.role), group=d.agents.filter(b=>b.role===a.role)
    const row=group.indexOf(a)
    return {...a,col,x:12.5+25*col,y:50+(row-(group.length-1)/2)*34}
  })
  const edges=new Set<string>()
  const active=d.bundles.filter(b=>b.status==='COMMITTED')
  active.forEach(b=>route(b).slice(1).forEach((v,i)=>edges.add(route(b)[i]+'-'+v)))
  const open=new Map<string,Entry>()
  for(const e of d.events){
    if(!e.negotiation_id)continue
    if(['OFFER_CREATED','COUNTER_OFFER_CREATED'].includes(e.type))open.set(e.negotiation_id,e)
    if(['OFFER_ACCEPTED','OFFER_REJECTED','NEGOTIATION_EXPIRED'].includes(e.type))open.delete(e.negotiation_id)
  }
  const links=[...Array.from(edges).map(e=>e.split('-')),...Array.from(open.values()).map(e=>[e.sender_id,e.receiver_id])]
  return <section className="graph">
    <div className="sectionTitle"><h2><Network/>Supply network</h2><span className="count">{active.length} active bundles</span></div>
    <div className="canvas">
      <div className="columns">{names.map((n,i)=><strong key={n} className={'c'+i}>{n}</strong>)}</div>
      <div className="map">
        <svg className="links" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
          {links.map(([x,y],i)=>{
            const a=nodes.find(n=>n.agent_id===x), b=nodes.find(n=>n.agent_id===y)
            if(!a||!b)return null
            const mid=(a.x+b.x)/2
            return <path key={i} d={Math.abs(a.col-b.col)>1?
              'M'+a.x+' '+a.y+' Q'+mid+' -22 '+b.x+' '+b.y:
              'M'+a.x+' '+a.y+' C'+mid+' '+a.y+' '+mid+' '+b.y+' '+b.x+' '+b.y}
              vectorEffect="non-scaling-stroke" className={i>=edges.size?'pending':''}/>
          })}
        </svg>
        {!links.length&&[25,50,75].map(x=><ChevronRight key={x} className="guide" style={{left:x+'%'}}/>)}
        {nodes.map(a=>{
          const Icon=symbols[a.col]
          return <button key={a.agent_id} title={a.name} aria-pressed={selected===a.agent_id}
            className={'node c'+a.col} style={{left:a.x+'%',top:a.y+'%'}}
            onClick={()=>select(selected===a.agent_id?'':a.agent_id)}>
            <span><Icon/>{a.agent_id}</span>
            <b className="company">{a.name}</b>
            <small>{a.committed_units} / {a.total_units}</small>
            <i><b style={{width:(a.total_units?100*a.committed_units/a.total_units:0)+'%'}}/></i>
          </button>
        })}
      </div>
    </div>
    <div className="legend">{agent?<><b>{agent.agent_id} · {agent.name}</b>
      <span>{agent.available_units} available</span><span>{agent.held_units} held</span>
      <span>{agent.committed_units} committed</span><span>Advertised {money(agent.advertised_unit_price_paise)}</span></>:
      <><span>Committed / total units</span><span><i/>Active route</span><span><i className="dash"/>Open offer</span></>}</div>
  </section>
}

function Overview({d,go}:{d:Data,go:(i:number)=>void}){
  const m=d.metrics
  const cards=[
    ['Planned fulfillment',fmt(m.planned_fulfillment_units),'/ '+m.demand_units+' units',PackageCheck,pct(m.fulfillment_rate)+' of demand'],
    ['System cost',money(m.total_system_cost_paise),'',Coins,money(m.cost_per_fulfilled_unit_paise)+' per planned unit'],
    ['Shortage',fmt(m.unfulfilled_units),'units',PackageMinus,m.unfulfilled_units?'Unfilled demand':'No unmet demand'],
    ['Retailer fairness',fmt(m.retailer_fairness_index,4),'',Scale,'Jain index · 0 to 1']
  ] as const
  return <>
    <div className="cards">{cards.map(([name,value,suffix,Icon,note],i)=>
      <section key={name}><div><span>{name}</span><Icon className={'badge c'+i}/></div>
        <strong>{value}</strong> <span>{suffix}</span><small>{note}</small></section>)}</div>
    <div className="overview">
      <Graph d={d}/>
      <section className="feed"><div className="sectionTitle"><h2><Activity/>Live activity</h2><span className="count">{d.events.length} events</span></div>
        {!d.events.length?<div className="empty"><MessagesSquare/><h3>Waiting for activity</h3>
          <span>Start the simulation to follow offers, commitments and recovery.</span></div>:
          <div className="stream">{d.events.slice(-5).reverse().map(e=><div key={e.event_id}>
            <i className={e.type.includes('REJECT')||e.type.includes('RISK')?'warn':''}/>
            <div><b>{label(e.type)}</b><small>{describe(e)}</small></div><small>#{e.sequence}</small></div>)}</div>}
        <button className="link" onClick={()=>go(1)}>View event history <ArrowUpRight/></button>
      </section>
    </div>
    <section><div className="sectionTitle"><h2><SlidersHorizontal/>Planning diagnostics</h2>
      <button className="link" onClick={()=>go(4)}>Compare plans <ArrowRight/></button></div>
      <div className="diagnostics">{[
        ['Negotiation success',pct(m.negotiation_success_rate)],['Fallback rate',pct(m.fallback_rate)+(m.fallback_count?' · '+m.fallback_count+' triggers':'')],
        ['Average rounds',fmt(m.average_rounds)],['Recovery time',fmt(m.replanning_time_ms,1,' ms')],
        ['Preserved agreements',pct(m.agreement_preservation_rate)],['Constraint violations',m.constraint_violations]
      ].map(([k,v])=><div key={k}>{k}<strong>{v}</strong></div>)}</div></section>
    <Timeline m={m}/>
  </>
}

function Brief({d,busy,crisis,compare}:{d:Data,busy:string,crisis:()=>void,compare:()=>void}){
  const m=d.metrics
  const shock=m.snapshots.slice().reverse().find(x=>x.name==='AFTER_SHOCK')
  const base=d.result?.revision===d.state.revision?d.result.metrics:null
  const restored=shock?m.planned_fulfillment_units-shock.metrics.planned_fulfillment_units:0
  const demo=d.state.scenario_id==='normal'&&d.state.phase==='INITIAL'
  if(d.state.status!=='COMPLETED'&&!shock)return null
  return <section className="brief">
    <div><strong>{shock?fmt(restored)+' units restored · '+pct(m.agreement_preservation_rate)+' of agreements preserved':
      d.agents.length+' businesses · '+d.agreements.filter(a=>a.status==='COMMITTED').length+' committed agreements'}</strong>
      <small>{demo?'Test a simultaneous loss of supply and freight capacity. Set S1 stock to 30 and L1 capacity to 60.':
        shock?'Planned units after disruption: '+shock.metrics.planned_fulfillment_units+' → '+m.planned_fulfillment_units+' now. '+m.unfulfilled_units+' still unfilled.':
        'Explore the negotiation history or change live conditions in Disruption lab.'}</small></div>
    {base&&<button className="summary" onClick={compare}>CBC · {base.planned_fulfillment_units} units · {money(base.total_system_cost_paise)} <ArrowUpRight/></button>}
    {demo&&<button className="primary" disabled={!!busy} onClick={crisis}><Zap/>Run crisis demo</button>}
    {!demo&&!base&&d.state.status==='COMPLETED'&&<button onClick={compare}>{busy==='benchmark'?'Solving…':'Compare plans'}</button>}
  </section>
}

import {Account} from "./Account"

function App(){
  const [strategy,choose]=useState("linear")
  const [scenarios,setScenarios]=useState<Scenario[]>([])
  const [d,set]=useState<Data>(), [tab,go]=useState(0), [busy,mark]=useState('')
  const [error,fail]=useState(''), [speed,pace]=useState(10)
  const lock=useRef(false), autoCompare=useRef(false)
  const status=d?.state.status, running=status==='RUNNING'||status==='REPLANNING'
  async function run(action:string,fields:Record<string,any>={}){
    if(lock.current)return
    lock.current=true; mark(action); fail('')
    try{
      if(action==='init'){
        const [rows,preview]=await Promise.all([catalog(),client.demo()])
        setScenarios(rows); set(preview)
      }else if(action==='open'){
        autoCompare.current=false; set(await client.open(fields.id,fields.strategy??strategy)); choose(fields.strategy??strategy); go(0)
      }else if(action==='refresh') set(await client.refresh())
      else if(action==='replay'){
        autoCompare.current=false
        set(await client.command('reset'))
        set(await client.command('start'))
      }else if(action==='demo'){
        autoCompare.current=false
        set(await client.demo()); go(0)
      }else{
        if(action==='reset') autoCompare.current=false
        const next=await client.command(action,fields)
        set(next)
        if(action==='step'&&next.state.status==='COMPLETED'&&autoCompare.current){
          autoCompare.current=false
          mark('benchmark')
          set(await client.command('benchmark',{snapshot:'current'}))
        }
      }
    }catch(e){fail(e instanceof Error?e.message:'Request failed')}
    finally{lock.current=false;mark('')}
  }
  useEffect(()=>{
    const leave=(event:PageTransitionEvent)=>{if(!event.persisted)client.close()}
    window.addEventListener('pagehide',leave)
    void run('init')
    return ()=>window.removeEventListener('pagehide',leave)
  },[])
  useEffect(()=>{
    if(!running||busy||error)return
    const timer=setTimeout(()=>run('step',{max_events:speed}),speed===50?100:430)
    return ()=>clearTimeout(timer)
  },[d,busy,error,speed])
  const action=status==='COMPLETED'?'replay':running?'pause':status==='PAUSED'?'resume':'start'
  const Icon=running?Pause:Play
  return <>
    <header><div className="wrap top">
      <div className="brand"><span><Layers/></span>Resilient<span>Chain</span></div>
      <nav>{tabs.map((t,i)=>{const I=icons[i];return <button key={t} aria-current={i===tab?'page':undefined} onClick={()=>go(i)}><I/>{t}</button>})}</nav>
      <Account client={client} ready={status==="COMPLETED"&&!busy}/><div className="online"><i/>{error?'Check session':d?'API online':'Connecting'}</div>
    </div></header>
    <main className="wrap">
      {error&&<section role="alert">{error} <button onClick={()=>run(d?'refresh':'init')}>Retry</button>
        {d&&<button onClick={()=>run('open',{id:d.state.scenario_id})}>New session</button>}</section>}
      {!d&&!error&&<p role="status">Negotiating the initial plan and solving the CBC benchmark…</p>}
      {d&&<>
        <div className="title"><div><h1>{tab===0?'Network overview':tabs[tab]}</h1>
          <div className="sub"><span className={'state '+status} role="status">{label(status!)}</span>
            {label(d.state.phase)} phase <span>·</span> Revision {d.state.revision}</div></div>
          <div className="controls">
            <select aria-label="Scenario" value={d.state.scenario_id} disabled={!!busy} onChange={e=>run('open',{id:e.target.value})}>
              {scenarios.map(s=><option key={s.scenario_id} value={s.scenario_id}>{s.name}</option>)}</select>
            <button className="primary" disabled={!!busy||!!error} onClick={async()=>{await run(action)}}><Icon/>{label(action)}</button>
            <button disabled={!!busy||status!=='PAUSED'} title="Pause to advance one event" onClick={()=>run('step',{max_events:1})}><StepForward/>Step</button>
            <button aria-label="Reset" title="Reset" disabled={!!busy} onClick={()=>run('reset')}><RotateCcw/></button>
            <select aria-label="Negotiation strategy" title="Changing concession timing starts a new session" disabled={!!busy||running} value={strategy}
              onChange={e=>run("open",{id:d.state.scenario_id,strategy:e.target.value})}>
              <option value="linear">Linear concessions</option><option value="early">Concede early</option><option value="late">Concede late</option>
            </select>
            <select aria-label="Playback speed" value={speed} onChange={e=>pace(+e.target.value)}>
              <option value={1}>Slow</option><option value={10}>1×</option><option value={50}>Fast</option>
            </select>
          </div>
        </div>
        <div key={d.state.simulation_id} className="stack">
          {tab===0&&<Brief d={d} busy={busy} compare={()=>go(4)} crisis={()=>{
            autoCompare.current=true
            void run('disruptions',{disruptions:combined.map(a=>({...a,new_value:Number(a.new_value)}))})
          }}/>}
          {tab===0&&<Overview d={d} go={go}/>}
          {tab===1&&<History d={d}/>}
          {tab===2&&<Agreements d={d}/>}
          {tab===3&&<Lab d={d} run={run} busy={busy}/>}
          {tab===4&&<Benchmark d={d} run={run} busy={busy}/>}
        </div>
        <footer>Independent session · Fictional businesses <span>Commitments represent planned units only.</span></footer>
      </>}
    </main>
  </>
}
createRoot(document.getElementById('root')!).render(<App/>)
