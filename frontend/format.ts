import type {Entry,Route} from './api'
export const fmt=(x:number|null,d=2,s='')=>x==null?'N/A':x.toLocaleString('en-IN',{maximumFractionDigits:d})+s
export const pct=(x:number|null)=>fmt(x,2,'%')
export const money=(x:number|null)=>x==null?'N/A':'₹'+fmt(x/100)
export const label=(x:string)=>x.charAt(0).toUpperCase()+x.slice(1).toLowerCase().replaceAll('_',' ')
export const route=(b:Route)=>[b.supplier_id,b.manufacturer_id,b.logistics_id,b.retailer_id]
export function describe(e:Entry){
  const p=e.payload
  return [e.sender_id&&e.sender_id+' → '+e.receiver_id,p.agent_id,p.type&&label(p.type),
    p.agreement_type&&label(p.agreement_type),p.quantity!=null&&p.quantity+' units',
    p.unit_price_paise!=null&&money(p.unit_price_paise),p.delivery_day!=null&&'Day '+p.delivery_day,
    p.planned_fulfillment_units!=null&&p.planned_fulfillment_units+' planned',
    p.reason_code&&label(p.reason_code),p.action&&label(p.action),p.resource_id?.split('.')[0],
    p.scenario_id&&label(p.scenario_id)].filter(Boolean).join(' · ')||'Bundle '+e.correlation_id.slice(0,8)
}
