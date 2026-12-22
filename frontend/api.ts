export type Scenario = {scenario_id:string,name:string,description:string}
export type Agent = {agent_id:string,name:string,role:string,total_units:number,held_units:number,
  available_units:number,committed_units:number,advertised_unit_price_paise:number|null,resource_kind:string}
export type Entry = {event_id:string,sequence:number,type:string,sender_id:string|null,receiver_id:string|null,
  causation_id:string|null,negotiation_id:string|null,correlation_id:string,payload:Record<string,any>}
export type Route = {supplier_id:string,manufacturer_id:string,logistics_id:string,retailer_id:string,
  quantity:number,delivery_day:number}
export type Bundle = Route & {bundle_id:string,status:string,prior_bundle_id:string|null}
export type Deal = {seller_id:string,buyer_id:string,type:string,bundle_id:string,negotiation_id:string,
  unit_price_paise:number,quantity:number,delivery_day:number,status:string}
type Optional = number|null
export type Metrics = {demand_units:number,planned_fulfillment_units:number,fulfillment_rate:Optional,
  unfulfilled_units:number,total_system_cost_paise:number,retailer_fairness_index:Optional,
  cost_per_fulfilled_unit_paise:Optional,procurement_spending_paise:Optional,average_delivery_day:Optional,
  average_delay_days:Optional,average_satisfaction:Optional,satisfaction_coverage:Optional,
  negotiation_success_rate:Optional,average_rounds:Optional,fallback_count:number,fallback_rate:Optional,
  replanning_time_ms:Optional,agreement_preservation_rate:Optional,constraint_violations:number,
  retailer_fulfillment:{agent_id:string,demand_units:number,fulfilled_units:number}[]}
type Benchmark = {revision:number,solver_status:string,stage1_status:string,stage2_status:string|null,
  runtime_ms:number,allocations:Route[],metrics:Metrics|null,limitations:string[]}
type State = {simulation_id:string,scenario_id:string,revision:number,status:string,phase:string,latest_event_sequence:number}
export type Data = {state:State,agents:Agent[],events:Entry[],bundles:Bundle[],agreements:Deal[],
  metrics:Metrics & {snapshots:{name:string,revision:number,metrics:Metrics}[]},result:Benchmark|null}

async function request(path:string,token='',body?:object){
  const response=await fetch('/api/v1/'+path,{method:body?'POST':'GET',cache:'no-store',
    headers:{...(token?{Authorization:'Bearer '+token}:{}),...(body?{'Content-Type':'application/json'}:{})},
    body:body?JSON.stringify(body):undefined,signal:AbortSignal.timeout(25000)})
  const json=await response.json()
  if(!response.ok) throw Error(json.error?.message || 'Request failed ('+response.status+')')
  return json
}
export async function catalog():Promise<Scenario[]>{return (await request('scenarios')).scenarios}

export class Client {
  private url=''
  private token=''
  private data?:Data
  close(){
    if(this.token) void fetch('/api/v1/'+this.url,{method:'DELETE',keepalive:true,
      headers:{Authorization:'Bearer '+this.token}}).catch(()=>{})
    this.token=''
  }
  async demo(){
    const {session_token,...snapshot}=await request('simulations/demo','',{})
    this.close()
    this.token=session_token
    this.url='simulations/'+snapshot.state.simulation_id
    this.data=snapshot as Data
    return snapshot as Data
  }
  private accountToken=""
  async account(action:string,body?:object){
    const path=action==="save"?"runs/"+this.data!.state.simulation_id:action
    const result=await fetch("/api/v1/accounts/"+path,{
      method:body?"POST":"GET",body:JSON.stringify(body),
      headers:{"Content-Type":"application/json","X-Account":this.accountToken,
        ...(action==="save"?{Authorization:"Bearer "+this.token}:{})}
    })
    const data=await result.json()
    if(!result.ok)throw new Error(typeof data.detail==="string"?data.detail:"Check your credentials and try again.")
    if(data.token)this.accountToken=data.token
    if(action==="logout")this.accountToken=""
    return data
  }
  async open(id:string,strategy:string){
    const initial=await request('simulations','',{scenario_id:id,config:{strategy}})
    this.close()
    this.token=initial.session_token
    this.url='simulations/'+initial.simulation_id
    this.data=undefined
    return this.refresh()
  }
  async command(action:string,fields:object={}){
    if(!this.data) throw Error('Open a scenario first')
    await request(this.url+'/'+action,this.token,{...fields,command_id:crypto.randomUUID(),
      expected_revision:this.data.state.revision})
    if(action==='reset') this.data=undefined
    return this.refresh()
  }
  async refresh(){
    const after=this.data?.state.latest_event_sequence??0
    const page=await request(this.url+'/dashboard?limit=200&after='+after,this.token)
    const events=this.data?.events.slice()??[]
    let cursor=after
    let part=page
    while(true){
      if(part.has_more&&part.next_cursor<=cursor) throw Error('Event history incomplete')
      if(part.events.some((e:Entry)=>e.type==='SIMULATION_RESET')) events.length=0
      events.push(...part.events)
      cursor=part.next_cursor
      if(!part.has_more) break
      part=await request(this.url+'/events?limit=200&after='+cursor,this.token)
    }
    if(cursor!==page.state.latest_event_sequence) throw Error('Revision changed. Refresh the session.')
    this.data={state:page.state,agents:page.agents,bundles:page.bundles,agreements:page.agreements,
      metrics:page.metrics,result:page.result,events}
    return this.data
  }
}
