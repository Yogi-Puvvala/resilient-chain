import {useRef,useState,useEffect} from 'react'
import {Client} from './api'
import {money,label} from './format'

type Run={scenario:string,strategy:string,units:number,demand:number,cost:number,rounds:number|null,saved:number,revision:number}

export function Account({client,ready}:{client:Client,ready:boolean}){
  const modal=useRef<HTMLDialogElement>(null)
  const [user,setUser]=useState(''),[rows,setRows]=useState<Run[]>([])
  const [busy,setBusy]=useState(false),[notice,notify]=useState('')
  const [enabled,enable]=useState(false)
  useEffect(()=>{void client.account("availability").then(data=>enable(data.enabled)).catch(()=>enable(false))},[client])
  if(!enabled)return null
  async function act(action:string,form?:HTMLFormElement){
    setBusy(true); notify('')
    try{
      if(action==='logout'){
        await client.account('logout',{})
        setUser(''); setRows([]); return
      }
      if(form){
        const data=await client.account(action,Object.fromEntries(new FormData(form)))
        setUser(data.username)
      }
      if(action==='save')await client.account('save',{})
      setRows(await client.account('runs'))
      if(action==='save') notify('Saved to your history.')
    }catch(e){
      if(e instanceof Error && e.message==='Please sign in again.'){setUser('');setRows([])}
      notify(e instanceof Error?e.message:'Try again.')
    }finally{setBusy(false)}
  }
  return <><button onClick={()=>{notify('');modal.current?.showModal();if(user)void act('runs')}}>{user?'My runs':'Sign in'}</button>
    <dialog className="account" ref={modal}>
      <div className="sectionTitle"><h2>{user?'My runs · '+user:'Save your runs'}</h2>
        <button aria-label="Close account" onClick={()=>modal.current?.close()}>×</button></div>
      {!user?<form onSubmit={e=>{
        e.preventDefault()
        void act(((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement)?.value||'login',e.currentTarget)
      }}>
        <p>Compare completed plans across sessions. Guest access stays available.</p>
        <label>Username<input name="username" autoComplete="username" required pattern="[A-Za-z0-9_\\-]{3,32}" title="3–32 letters, digits, underscores or hyphens"/></label>
        <label>Password<input name="password" autoComplete="current-password" type="password" required minLength={12} maxLength={128} placeholder="12–128 characters"/></label>
        <div className="controls"><button className="primary" disabled={busy} value="login">Log in</button>
          <button disabled={busy} value="register">Create account</button></div>
      </form>:<>
        <p>Latest 50 saved summaries. Sign in again after refreshing or after one hour.</p>
        <div className="controls"><button disabled={busy||!ready} className="primary" onClick={()=>act('save')}>Save current run</button>
          <button disabled={busy} onClick={()=>act('logout')}>Sign out</button></div>
        {!ready&&<p>Complete the simulation to save a summary.</p>}
        {!rows.length&&<p>No saved runs yet.</p>}
        {rows.map((r,i)=><article key={i}><strong>{label(r.scenario)} · {label(r.strategy)}</strong>
          <small>{new Date(r.saved*1000).toLocaleString()} · Revision {r.revision}</small>
          {r.units}/{r.demand} units · {money(r.cost)} · {r.rounds??'—'} avg. rounds</article>)}
      </>}
      <p role="status">{busy?'Working…':notice}</p>
    </dialog></>
}
