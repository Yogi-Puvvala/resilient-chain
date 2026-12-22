import {createRoot} from 'react-dom/client'
import {useEffect, useState} from 'react'

type Scenario = {scenario_id:string, name:string, description:string}

async function get(path:string) {
  const response = await fetch('/api/v1/' + path)
  if (!response.ok) throw Error()
  return response.json()
}

function Catalog() {
  const [rows, setRows] = useState<Scenario[]>([])
  const [status, setStatus] = useState('Connecting…')
  useEffect(() => {
    Promise.all([get('health'), get('scenarios')]).then(([health, data]) => {
      if (health.status !== 'ok' || !Array.isArray(data.scenarios)) throw Error()
      setRows(data.scenarios)
      setStatus('API online')
    }).catch(() => setStatus('Unable to load scenarios. Check the API and refresh.'))
  }, [])
  return <>
    <small role="status">{status}</small>
    <h1>ResilientChain</h1>
    <h2>Scenario catalog</h2>
    {rows.map(row => <article key={row.scenario_id}>
      <strong>{row.name}</strong><p>{row.description}</p>
    </article>)}
  </>
}
createRoot(document.getElementById('root')!).render(<Catalog/>)
