import {useState} from 'react'
import {Activity,ChartColumn,FileCheck2,Plus,Trash2,Zap,History as Clock,ArrowRight} from 'lucide-react'
import type {Data,Metrics} from './api'
import {fmt,pct,label,describe,route,money} from './format'

type Props={d:Data,run:(action:string,fields:object)=>Promise<void>,busy:string}
function Table({heads,rows}:{heads:string[],rows:(string|number)[][]}){
  return <div className="scroll"><table><thead><tr>{heads.map((h,i)=><th key={i}>{h}</th>)}</tr></thead>
    <tbody>{rows.map((row,i)=><tr key={i}>{row.map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody></table></div>
}
export function Timeline({m}:{m:Data['metrics']}){
  if(!m.snapshots.length)return null
  return <section><div className="sectionTitle"><h2><Clock/>Plan history</h2></div>
    <Table heads={['Snapshot','Revision','Planned','Shortage','Fulfillment','System cost','Fairness']}
      rows={m.snapshots.map(({name,revision,metrics:a})=>[label(name),revision,a.planned_fulfillment_units,
        a.unfulfilled_units,pct(a.fulfillment_rate),money(a.total_system_cost_paise),fmt(a.retailer_fairness_index,4)])}/></section>
}

export function History({d}:{d:Data}){
  const [filter,change]=useState(''),[query,search]=useState(''),[limit,more]=useState(60)
  const entries=d.events.filter(e=>(!filter||e.type===filter)&&
    (/^e\d+$/.test(query)?e.event_id===query:(describe(e)+' '+e.correlation_id+' '+e.negotiation_id+' '+e.event_id+' '+label(e.type)).toLowerCase().includes(query.toLowerCase())))
  return <section>
    <div className="sectionTitle"><h2><Activity/>Event history · {entries.length}</h2>
      <div className="controls"><input type="search" placeholder="Agent, bundle or reason" aria-label="Search events" value={query} onChange={e=>search(e.target.value)}/>
      <select aria-label="Event type" value={filter} onChange={e=>change(e.target.value)}><option value="">All events</option>
        {Array.from(new Set(d.events.map(e=>e.type))).sort().map(t=><option value={t} key={t}>{label(t)}</option>)}</select></div></div>
    {!entries.length&&<p>No matching events. Start planning or adjust the filters.</p>}
    {entries.slice(-limit).reverse().map(e=><details key={e.event_id}><summary>
      <small>#{e.sequence}</small> <b>{label(e.type)}</b> {describe(e)}</summary>
      <div className="body">
        <div className="controls">
        {e.negotiation_id&&<button onClick={()=>{change('');search(e.negotiation_id!)}}>Show negotiation</button>}
        <button onClick={()=>{change('');search(e.correlation_id)}}>Show related events</button>
        {e.causation_id&&<button onClick={()=>{change('');search(e.causation_id!)}}>Cause · {e.causation_id}</button>}</div>
        <pre>{JSON.stringify(e,null,2)}</pre></div>
    </details>)}
    {entries.length>limit&&<button className="link" onClick={()=>more(limit+100)}>Load earlier events</button>}
  </section>
}

export function Agreements({d}:{d:Data}){
  return <section><div className="sectionTitle"><h2><FileCheck2/>Linked agreements</h2>
    <span className="count">{d.agreements.length} records</span></div>
    {!d.bundles.length&&<p>Once all three terms are accepted and validated, committed bundles appear here.</p>}
    {d.bundles.map(b=><details key={b.bundle_id}><summary>
      <span className={'state '+b.status}>{label(b.status)}</span> <b>{route(b).join(' → ')}</b>
      {b.quantity} units · Day {b.delivery_day} · {b.bundle_id.slice(0,8)}</summary>
      <p>Bundle {b.bundle_id}{b.prior_bundle_id&&' · Replaces '+b.prior_bundle_id}</p>
      <Table heads={['Type','Seller','Buyer','Units','Unit price','Day','Status','Negotiation']}
        rows={d.agreements.filter(a=>a.bundle_id===b.bundle_id).map(a=>[label(a.type),a.seller_id,a.buyer_id,
          a.quantity,money(a.unit_price_paise),a.delivery_day,label(a.status),a.negotiation_id.slice(0,8)])}/>
    </details>)}</section>
}

const fields:Record<string,string[]>={
  SUPPLIER:['STOCK_CHANGE','COST_CHANGE','DELIVERY_DELAY'],
  MANUFACTURER:['CAPACITY_CHANGE','COST_CHANGE','DELIVERY_DELAY'],
  LOGISTICS:['CAPACITY_CHANGE','COST_CHANGE','DELIVERY_DELAY'],
  RETAILER:['DEMAND_CHANGE']
}
type Change={agent_id:string,type:string,new_value:string}
const stock={agent_id:'S1',type:'STOCK_CHANGE',new_value:'40'}
export const combined=[{...stock,new_value:'30'},{agent_id:'L1',type:'CAPACITY_CHANGE',new_value:'60'}]
const surge=[{agent_id:'R1',type:'DEMAND_CHANGE',new_value:'140'},{agent_id:'R2',type:'DEMAND_CHANGE',new_value:'120'}]
export function Lab({d,busy,run}:Props){
  const [items,edit]=useState<Change[]>(d.state.scenario_id==='combined_shock'?combined:d.state.scenario_id==='demand_surge'?surge:[stock])
  const update=(i:number,patch:Partial<Change>)=>edit(items.map((a,j)=>i===j?{...a,...patch}:a))
  const duplicate=new Set(items.map(i=>i.agent_id+i.type)).size!==items.length
  const invalid=items.some(i=>!/^\d+$/.test(i.new_value)||!Number.isSafeInteger(+i.new_value))
  const ready=d.state.status==='READY'
  return <><section><div className="sectionTitle"><h2><Zap/>Change operating conditions</h2></div>
    <p>Set new totals. The engine validates the entire batch before revising affected bundles.</p>
    <div className="body"><div className="controls">
      <button onClick={()=>edit([stock])}>Supplier shortage</button>
      <button onClick={()=>edit(combined)}>Combined shock</button>
      <button onClick={()=>edit(surge)}>Demand surge</button>
    </div>
    {items.map((item,i)=>{
      const agent=d.agents.find(a=>a.agent_id===item.agent_id)!
      const unit=item.type==='DELIVERY_DELAY'?'days':item.type==='COST_CHANGE'?'paise':'units'
      return <div className="change" key={i}>
        <label>Agent<select value={item.agent_id} onChange={e=>{
          const a=d.agents.find(a=>a.agent_id===e.target.value)!
          update(i,{agent_id:a.agent_id,type:fields[a.role][0],new_value:''})
        }}>{d.agents.map(a=><option key={a.agent_id} value={a.agent_id}>{a.agent_id} · {a.name}</option>)}</select></label>
        <label>Change<select value={item.type} onChange={e=>update(i,{type:e.target.value,new_value:''})}>
          {fields[agent.role].map(t=><option key={t} value={t}>{label(t)}</option>)}</select></label>
        <label>New {unit}{unit==='units'?' · current '+agent.total_units:''}
          <input type="number" min="0" step="1" value={item.new_value} onChange={e=>update(i,{new_value:e.target.value})}/></label>
        <button aria-label={'Remove change '+(i+1)} disabled={items.length===1} onClick={()=>edit(items.filter((_,j)=>i!==j))}><Trash2/></button>
      </div>
    })}
    <div className="controls"><button disabled={items.length>=23} onClick={()=>edit([...items,{...stock,new_value:''}])}><Plus/>Add change</button>
      <button className="primary" disabled={!!busy||duplicate||invalid||ready}
        onClick={()=>run('disruptions',{disruptions:items.map(a=>({...a,new_value:Number(a.new_value)}))})}>
        <Zap/>Apply batch</button></div>
    {duplicate?'Each agent resource can only change once per batch.':invalid?'Enter nonnegative whole numbers.':ready?'Start the simulation first.':''}
    </div></section>
    <Timeline m={d.metrics}/>
    <section><div className="sectionTitle"><h2>Recovery activity</h2></div>
      {d.events.filter(e=>['DISRUPTION_APPLIED','AGREEMENT_AT_RISK','RECOVERY_STARTED','RECOVERY_COMPLETED','FALLBACK_TRIGGERED'].includes(e.type))
        .slice(-12).reverse().map(e=><p key={e.event_id}>#{e.sequence} · <b>{label(e.type)}</b> · {describe(e)}</p>)}
      {d.state.phase==='INITIAL'&&<p>Apply a batch to inspect the recovery sequence.</p>}</section>
  </>
}

export function Benchmark({d,busy,run}:Props){
  const a=d.metrics, r=d.result
  const stale=r&&r.revision!==d.state.revision
  const b=stale?null:r?.metrics
  const running=['RUNNING','REPLANNING'].includes(d.state.status)
  const stats=(m:Metrics)=>[pct(m.fulfillment_rate),m.unfulfilled_units,money(m.cost_per_fulfilled_unit_paise),
    money(m.procurement_spending_paise),fmt(m.average_delivery_day),fmt(m.average_delay_days),m.constraint_violations,fmt(m.average_satisfaction,3),fmt(m.satisfaction_coverage,3)]
  return <>
    <section><div className="sectionTitle"><h2><ChartColumn/>Centralized benchmark</h2>
      <button className="primary" disabled={!!busy||running} onClick={()=>run('benchmark',{snapshot:'current'})}>
        {busy==='benchmark'?'Solving…':'Run benchmark'}<ArrowRight/></button></div>
      <p>CBC maximizes feasible units, then minimizes resource cost at fixed transfer prices. Both plans use the same resource totals.</p>
      {running&&<p>Pause or finish planning to compare a stable revision.</p>}
      {stale&&<p role="alert">Stale benchmark · Revision {r.revision}. Run again for revision {d.state.revision}.</p>}
      {r&&!stale&&<><p><b>{r.solver_status}</b> · Fulfillment {r.stage1_status} · Cost {r.stage2_status??'N/A'} · {fmt(r.runtime_ms,1,' ms')} · Revision {r.revision}</p>
        {r.limitations.map(x=><p key={x}>{x}</p>)}</>}
    </section>
    {b&&r&&<>
      <section><div className="sectionTitle"><h2>Plan comparison</h2><span>Revision {r.revision}</span></div>
        <div className="charts">{(['planned_fulfillment_units','total_system_cost_paise','retailer_fairness_index'] as const).map((k,i)=>
          <div key={k}><h3>{['Planned units','System cost','Retailer fairness'][i]}</h3>
            {[a,b].map((m,j)=><div key={j}><small>{j?'CBC':'Negotiated'} <b>{i===1?money(m[k]):fmt(m[k],4)}</b></small>
              <i><b style={{width:100*(m[k]??0)/(i===2?1:Math.max(a[k]??0,b[k]??0,1))+'%'}}/></i></div>)}</div>)}</div>
        <Table heads={['Metric','Negotiated','CBC']} rows={['Fulfillment','Shortage','Cost per unit','Material spending','Mean delivery day','Mean delay (days)','Constraint violations','Agent satisfaction','Satisfaction coverage']
          .map((key,i)=>[key,stats(a)[i],stats(b)[i]]).concat(a.retailer_fulfillment.map(x=>[
            x.agent_id+' planned / demand',x.fulfilled_units+' / '+x.demand_units,
            b.retailer_fulfillment.find(y=>y.agent_id===x.agent_id)?.fulfilled_units+' / '+x.demand_units]))}/>
      </section>
      <section><div className="sectionTitle"><h2>CBC allocations</h2></div>
        {r.allocations.length?<Table heads={['Route','Units','Day']} rows={r.allocations.map(x=>[route(x).join(' → '),x.quantity,x.delivery_day])}/>:<p>No allocated units.</p>}</section>
    </>}
  </>
}
