import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { workApi } from '../api/client'
import './Workspace.css'

const tabs = ['Activity', 'Evidence', 'Notebook', 'Custody', 'Review', 'Report']
const kinds = 'history download login cookie cache search query_hint recovered session bookmark preference extension network flow http dns storage autofill yara'.split(' ')
const when = value => value ? new Date(value).toISOString().replace('T',' ').slice(0,19) : 'Undated'
const fields = e => Object.fromEntries(new FormData(e.currentTarget))
const count = n => n.toLocaleString()

function Charts({data, change}) {
  const [domain, setDomain] = useState('')
  const node = data.links.find(x => x.domain === domain) || data.links[0]
  const max = Math.max(0, ...Object.values(data.hours))
  return <div className="wi-panels">
    <section><h3>Artifact mix</h3>
      {Object.entries(data.kinds).sort((a,b)=>b[1]-a[1]).map(([name,n]) =>
        <button className="wi-bar" key={name} onClick={()=>change({kind:name})}>
          {name}<span style={{width: Math.max(1,100*n/data.total)+'%'}} />{count(n)}
        </button>)}
    </section>
    <section><h3>Activity by hour · UTC</h3>
      <div className="wi-hours">{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'].map((d,i)=>
        <div key={d}><small>{d}</small>{Array.from({length:24},(_,j)=>{
          const n = data.hours[i+'-'+j] || 0
          return <span key={j} title={d+' '+j+':00 UTC · '+n+' events'}
            style={{background:'color-mix(in srgb,var(--accent) '+(100*Math.sqrt(n/(max||1)))+'%,var(--panel-2))'}}/>
        })}</div>)}</div>
      <div className="wi-scale"><span>00</span><span>06</span><span>12</span><span>18</span><span>23</span></div>
      <small>Peak cell · {count(max)} events. Undated rows excluded.</small>
    </section>
    <section><h3>Domain relationships</h3>
      {node ? <>
        <select aria-label="Select domain" value={node.domain} onChange={e=>setDomain(e.target.value)}>
          {data.links.map(x=><option key={x.domain} value={x.domain}>{x.domain} ({x.count} sources)</option>)}
        </select>
        <button className="wi-root" onClick={()=>change({domain:node.domain})}>{node.domain}</button>
        <div className="wi-tree">{Object.entries(node.sources).map(([src,n])=>
          <button key={src} onClick={()=>change({domain:node.domain,item:src.split('#').pop()})}
            disabled={!src.includes('#')}>{src} · {n}</button>)}</div>
        <small>Top 30 domains, up to 12 sources each. Shared domains are leads only.</small>
      </> : <p>No domain links in these results.</p>}
    </section>
  </div>
}

function Activity({data, info, filters, search, annotate}) {
  const change = values => search({...filters,...values,page:'1'})
  return <>
    <form className="wi-row" key={JSON.stringify(filters)} onSubmit={e=>{e.preventDefault();search(fields(e))}}>
      <label>Keyword or expression<input name="q" defaultValue={filters.q} maxLength={200} placeholder="Search events"/></label>
      <label><input type="checkbox" name="regex" value="1" defaultChecked={filters.regex==='1'}/> Regex</label>
      <label>Domain<input name="domain" defaultValue={filters.domain} placeholder="example.org"/></label>
      {['from','to'].map(k=><label key={k}>{k==='from'?'From UTC':'To UTC'}<input name={k} type="date" defaultValue={filters[k]}/></label>)}
      <label>Type<select name="kind" defaultValue={filters.kind}><option value="">All types</option>
        {kinds.map(k=><option key={k}>{k}</option>)}</select></label>
      <label>Evidence<select name="item" defaultValue={filters.item}><option value="">All files</option>
        {info.files.map(f=><option key={f.id} value={f.id}>#{f.id} {f.name}</option>)}</select></label>
      <label>Risk<select name="risk" defaultValue={filters.risk}><option value="">Any level</option>
        <option>high</option><option>review</option><option>normal</option></select></label>
      <button className="btn btn-primary">Search</button><button type="button" className="btn" onClick={()=>search({})}>Reset</button>
    </form>
    {data && <>
      <div className="wi-row">
        <h2>{count(data.total)} events</h2>
        {['high','review','normal'].map(level=><button className={'btn '+level} key={level} onClick={()=>change({risk:level})}>{level} · {data.risks[level]||0}</button>)}
        <small>Rule matches require review. Normal means no rule matched.</small>
      </div>
      {data.truncated && <p role="alert">Partial results. Scan reached 100,000 records or 12 seconds. Select a smaller source.</p>}
      {!!data.total && <Charts data={data} change={change}/>}
      <div className="table-wrap"><table className="table"><thead><tr>
        <th>Time · UTC</th><th>Source</th><th>Artifact and context</th><th>Assessment</th><th>Save</th>
      </tr></thead><tbody>{data.events.map(r=><tr key={r.reference}>
        <td>{when(r.time)}</td><td>{r.kind}<small>{r.source}</small></td>
        <td><details><summary>{r.value || r.detail || r.reference}</summary>
          <p>{r.detail}</p><small>{r.reference}</small><pre>{JSON.stringify(r.metadata,null,2)}</pre></details></td>
        <td className={r.risk}>{r.risk}<small>{r.reasons.join(' · ')}</small></td>
        <td>{info.edit && <button className="btn btn-sm" onClick={()=>annotate(r)}>Annotate</button>}</td>
      </tr>)}</tbody></table></div>
      {data.total>100 && <div className="wi-row">
        <button className="btn" disabled={!(Number(filters.page)>1)} onClick={()=>search({...filters,page:String(Number(filters.page)-1)})}>Previous</button>
        Page {filters.page||1} of {Math.ceil(data.total/100)}
        <button className="btn" disabled={Number(filters.page||1)*100>=data.total} onClick={()=>search({...filters,page:String(Number(filters.page||1)+1)})}>Next</button>
      </div>}
    </>}
  </>
}

function Evidence({info, save, verification}) {
  return <>
    <p>Label each acquisition with its source device and browser profile to distinguish sources in the domain graph.</p>
    {info.files.map(f=><section key={f.id}>
      <h3>#{f.id} · {f.name} {f.restricted && ' · Admin only'}</h3>
      <p>{f.type} · {f.status} · {f.note}</p>
      {f.warning && <p className="review">{f.warning}</p>}
      <pre>SHA-256   {f.hash||'No original'}{Object.entries(f.companions).map(([k,v])=>'\n'+k+'   '+v)}</pre>
      {f.duplicate && <p className="review">Identical primary file to #{f.duplicate}</p>}
      {info.edit && <>
        <form className="wi-row" onSubmit={e=>{e.preventDefault();save({action:'label',item:f.id,...fields(e)})}}>
          <label>Device<input name="device" maxLength={100} defaultValue={f.device}/></label>
          <label>Browser / profile<input name="profile" maxLength={150} defaultValue={f.profile}/></label>
          <button className="btn">Save labels</button>
          <button type="button" className="btn" onClick={()=>save({action:'verify',item:f.id})}>Verify hashes</button>
          {info.admin && <button className="btn" type="button" onClick={()=>save({action:'restrict',item:f.id,restricted:!f.restricted})}>
            {f.restricted?'Share with case members':'Restrict to admins'}</button>}
        </form>
        {verification[f.id] && <pre>{JSON.stringify(verification[f.id],null,2)}</pre>}
        <details><summary>Record a completed handoff</summary>
          <form className="wi-row" onSubmit={e=>{e.preventDefault();save({action:'transfer',item:f.id,...fields(e)})}}>
            <label>Recipient<input required name="recipient"/></label>
            <label>Purpose and reference<input required name="purpose"/></label>
            <button className="btn">Verify and record</button>
          </form><small>This logs a transfer. No files are sent.</small>
        </details>
      </>}
    </section>)}
    {!info.files.length && <p>No evidence to show.</p>}
  </>
}

function Notebook({info, save, target}) {
  return <>
    {info.edit && <form onSubmit={e=>{e.preventDefault();const d=fields(e);save({...d,action:'note',item:d.item?Number(d.item):null})}}>
      <div className="wi-row">
        <label>Entry<select name="kind" defaultValue={target?'annotation':'note'}>
          {['note','annotation','bookmark','finding'].map(k=><option key={k}>{k}</option>)}
        </select></label>
        <label>Evidence<select name="item" defaultValue={target?.item||''}><option value="">Whole case</option>
          {info.files.map(f=><option key={f.id} value={f.id}>#{f.id} {f.name}</option>)}</select></label>
        <label>Reference<input name="reference" defaultValue={target?.reference} maxLength={200}/></label>
        <label>Tags<input name="tags" maxLength={300} placeholder="Comma separated"/></label>
      </div>
      <textarea name="text" aria-label="Entry text" placeholder="Record a finding or observation" required maxLength={4000} defaultValue={target?.value?.slice(0,1000)}/>
      <button className="btn btn-primary">Save entry</button>
    </form>}
    {info.notes.map(n=><section key={n.pk}><h3>{n.kind} · {n.author__username}</h3>
      <small>{when(n.created)} UTC · {n.evidence_id?'#'+n.evidence_id:'Case'} · {n.reference} · {n.tags}</small><p>{n.text}</p>
    </section>)}
  </>
}
function Review({info,save}) {
  const actions = {draft:['submit'],pending:['approve','return'],approved:['archive'],archived:[]}
  return <>
    <section>
      <h3>Review · {info.review}</h3>
      {info.canReopen && <button className="btn" onClick={()=>save({action:'reopen'})}>Reopen archived case</button>}
      <p>A different administrator must approve a submitted case. Evidence changes or new notes reopen review.</p>
      {info.edit && !info.limited && <form className="wi-row" onSubmit={e=>{
        e.preventDefault();save({action:e.nativeEvent.submitter.value,...fields(e)})
      }}>
        <label>Decision note<input name="comment" maxLength={500}/></label>
        {actions[info.review].filter(a=>a==='submit'||info.admin).map(a=><button key={a} value={a} className="btn">{a}</button>)}
      </form>}
    </section>
    {info.admin && info.edit && <section><h3>Case access</h3>
      <form onSubmit={e=>{
        e.preventDefault()
        const form = new FormData(e.currentTarget)
        save({action:'team',investigator:Number(form.get('lead')),teamOnly:form.has('private'),collaborators:form.getAll('member').map(Number)})
      }}>
        <div className="wi-row">
          <label>Lead investigator<select name="lead" defaultValue={info.investigator}>
            {info.people.filter(p=>p.profile__role!=='viewer').map(p=><option value={p.id} key={p.id}>{p.username}</option>)}
          </select></label>
          <label><input type="checkbox" name="private" defaultChecked={info.teamOnly}/> Limit viewers to selected members</label>
        </div>
        <h4>Collaborators</h4>
        <div className="wi-row">{info.people.map(p=><label key={p.id}>
          <input type="checkbox" value={p.id} name="member" defaultChecked={info.collaborators.includes(p.id)}/> {p.username} · {p.profile__role}
        </label>)}</div>
        <p>Administrators retain organization access. Selected examiners can edit. Viewers have read access.</p>
        <button className="btn btn-primary">Save access</button>
      </form>
    </section>}
  </>
}

function Report({generate, filters}) {
  return <form onSubmit={e=>{
    e.preventDefault()
    const data=new FormData(e.currentTarget)
    generate({...fields(e),sections:data.getAll('sections'),filters})
  }}>
    <h3>Investigation report</h3>
    <label>Title<input name="title" maxLength={120} defaultValue="Investigation report"/></label>
    <textarea name="summary" maxLength={4000} aria-label="Executive summary" placeholder="Executive summary and limitations"/>
    <div className="wi-row">{[['inventory','Evidence and hashes'],['notes','Notes and findings'],['timeline','Filtered activity'],['custody','Signed custody log'],['certificate','Section 63 worksheet']].map(([k,label])=>
      <label key={k}><input type="checkbox" name="sections" value={k} defaultChecked={k!=='certificate'}/> {label}</label>)}</div>
    <p>Activity uses the current filters and includes up to 500 rows. The unsigned worksheet helps prepare the official form and requires independent review.</p>
    <button className="btn btn-primary">Download PDF</button>
  </form>
}

export default function Workspace() {
  const {id}=useParams()
  return <Investigation key={id} id={id}/>
}

function Investigation({id}) {
  const [tab,setTab]=useState('Activity')
  const [info,setInfo]=useState(null)
  const [data,setData]=useState(null)
  const [filters,setFilters]=useState({})
  const [ledger,setLedger]=useState(null)
  const [target,setTarget]=useState(null)
  const [verification,setVerification]=useState({})
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const [epoch,reload]=useState(0)
  useEffect(()=>{
    let live=true
    setBusy(true)
    workApi.read(id).then(async summary=>{
      if(!live)return
      setInfo(summary)
      if(tab==='Activity'){
        const events=await workApi.read(id,{...filters,view:'events'})
        if(live)setData(events)
      }else if(tab==='Custody'&&!summary.limited){
        const history=await workApi.read(id,{view:'ledger'})
        if(live)setLedger(history)
      }
    }).catch(e=>{if(live)setError(e.message)}).finally(()=>{if(live)setBusy(false)})
    return ()=>{live=false}
  },[id,filters,tab,epoch])

  async function save(body){
    setError('');setNotice('');setBusy(true)
    try{
      if(body.action==='report'){
        await workApi.report(id,body)
        setNotice('Report downloaded.')
      }else{
        const result=await workApi.change(id,body)
        if(result.status)setVerification(v=>({...v,[body.item]:result}))
        setNotice(result.status||'Saved to case.')
        setTarget(null)
        reload(x=>x+1)
      }
    }catch(e){setError(e.message)}
    finally{setBusy(false)}
  }
  function open(next){
    setError('');setNotice('');setTab(next);setLedger(null);setData(null)
    if(next!=='Notebook')setTarget(null)
  }
  return <div className="page wi">
    <Link to={'/cases/'+id}>← Case {info?.number}</Link>
    <h1>{info?.name||'Investigation workspace'}</h1>
    <div className="wi-row wi-tabs">{tabs.map(t=><button className="btn" key={t} aria-pressed={tab===t}
      disabled={busy||t===tab||(info?.limited&&['Report','Custody'].includes(t))} onClick={()=>open(t)}>{t}</button>)}</div>
    {info?.limited && <p>Some evidence is restricted. Combined reports and custody history require full clearance.</p>}
    {error && <p role="alert">{error}</p>}
    {busy ? <p role="status">Working…</p> : notice && <p role="status">{notice}</p>}
    {info && <fieldset disabled={busy}>
      {tab==='Activity' && <Activity data={data} info={info} filters={filters}
        search={f=>{setData(null);setFilters(f);setError('')}}
        annotate={r=>{setTarget(r);open('Notebook')}}/>}
      {tab==='Evidence' && <Evidence info={info} save={save} verification={verification}/>}
      {tab==='Notebook' && <Notebook key={epoch} info={info} save={save} target={target}/>}
      {tab==='Review' && <Review key={epoch} info={info} save={save}/>}
      {tab==='Report' && <Report filters={filters} generate={v=>save({...v,action:'report'})}/>}
      {tab==='Custody' && ledger && <>
        <h2 className={ledger.valid?'':'high'}>{ledger.valid?'Signature chain verified':'Verification failed · only verified prefix shown'}</h2>
        <p>Signed events from installation onward. Preserve a copy of the head independently.</p>
        <pre>{ledger.head}</pre>
        {ledger.events.map(e=><section key={e.signature}>
          <h3>{e.action} · {e.actor}</h3><small>{when(e.at)} UTC · {e.path}</small>
          <p>{e.detail}</p><code>{e.signature}</code>
        </section>)}
      </>}
    </fieldset>}
  </div>
}
