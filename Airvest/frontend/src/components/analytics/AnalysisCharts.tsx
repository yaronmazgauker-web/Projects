import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts'
import type { AnalysisArtifact } from '../../types/api'
const labels:Record<string,string>={passenger_cagr_pct:'Historical passenger growth',forecast_passenger_cagr_5y_pct:'5-year passenger growth forecast',seat_load_factor_pct:'Seat load factor',demand_growth_pressure_pp:'Demand growth pressure',high_load_passenger_share_pct:'High-load passenger share'}
const fmt = (v: number | null | undefined) => v == null ? 'N/A' : v.toLocaleString('en-US', {maximumFractionDigits: 2})
export function AnalysisCharts({artifacts = []}: {artifacts?: AnalysisArtifact[]}) {
  const groups = new Map<string, AnalysisArtifact[]>()
  for(const a of artifacts){if(a.kind!=='breakdown'||!a.context||!a.rows?.[0]?.airport_code)continue;const key=`${a.context.analysis_run_id}:${a.category}`;groups.set(key,[...(groups.get(key)??[]),a])}
  const merged=[...groups.values()].filter(g=>g.length>1&&new Set(g.map(a=>a.rows?.[0]?.airport_code)).size===g.length)
  const skipped=new Set(merged.flat())
  return <div className="analysis-charts">{merged.map((g,i)=>{const keys=[...new Set(g.flatMap(a=>(a.contributions??[]).map(p=>p.label)))];const data=keys.map(k=>({label:labels[k]??k.replaceAll('_',' '),...Object.fromEntries(g.map((a,j)=>[`airport${j}`,a.contributions?.find(p=>p.label===k)?.value??null]))}));return <section className="analysis-chart" key={`group${i}`}><h3>{g[0].category} · score contribution comparison</h3><p className="chart-note">Weighted points · Run {g[0].context?.analysis_run_id} · peer-relative</p><div style={{height:Math.max(240,keys.length*65),width:'100%'}}><ResponsiveContainer><BarChart data={data} layout="vertical"><CartesianGrid strokeDasharray="3 3"/><XAxis type="number" domain={[0,'auto']}/><YAxis type="category" dataKey="label" width={185} tick={{fontSize:11}}/><Tooltip/>{g.map((a,j)=><Bar key={j} dataKey={`airport${j}`} name={a.rows?.[0]?.airport_code ?? `Airport ${j + 1}`} fill={['#167c80','#7893b4','#b48b52','#8763a3','#526578'][j%5]}/>)}</BarChart></ResponsiveContainer></div><p>{g.map(a=>`${a.rows?.[0]?.airport_code}: ${fmt(a.rows?.[0]?.score)}`).join(' · ')}</p></section>})}{artifacts.map((a, i) => {
    const forecast = a.kind === 'forecast'
    const breakdown = a.kind === 'breakdown'
    const data = forecast ? a.points ?? [] : breakdown ? (a.contributions ?? []).map(p => ({...p, label: labels[p.label] ?? p.label.replaceAll('_', ' ')})) : (a.rows ?? []).map(r => ({label: r.airport_code ?? 'Unknown', value: a.kind==='confidence'?r.confidence_score:r.score}))
    const valid = data.filter(p => p.value != null)
    return <section className="analysis-chart" key={i}>
      <h3>{forecast ? `${a.airport_code} · FAA passenger forecast` : `${breakdown ? (a.rows?.[0]?.airport_code ?? '')+' · ' : ''}${a.category.replaceAll('_', ' ')} · ${breakdown ? 'score contributions' : a.kind === 'confidence' ? 'confidence' : 'opportunity scores'}`}</h3>
      <p className="chart-note">{forecast ? 'FAA fiscal-year enplanements · baseline and forecast endpoints' : 'Peer-relative screening scores · not financial returns'}</p>
      {!skipped.has(a) && (valid.length ? <div style={{width:'100%',height:Math.max(180, valid.length * 36 + 45)}}><ResponsiveContainer><BarChart data={valid} layout="vertical" margin={{left: 8,right: 24}}><CartesianGrid strokeDasharray="3 3" horizontal={false}/><XAxis type="number" domain={forecast ? [0,'auto'] : breakdown ? [0,Math.max(5,Math.ceil(Math.max(...valid.map(p=>p.value??0))/5)*5)] : [0,100]} tickFormatter={v => forecast ? `${(Number(v)/1000000).toFixed(1)}M` : String(v)}/><YAxis type="category" dataKey="label" width={breakdown ? 185 : forecast ? 150 : 65} tick={{fontSize:11}}/><Tooltip/><Bar dataKey="value" name={forecast ? 'Passengers' : breakdown ? 'Contribution (points)' : a.kind==='confidence'?'Confidence':'Score'} fill="#167c80" radius={[0,4,4,0]}/></BarChart></ResponsiveContainer></div> : <p>No numeric values available.</p>)}
      {data.some(p=>p.value==null)&&<p className="chart-note">Missing values omitted: {data.filter(p=>p.value==null).map(p=>p.label).join(', ')}</p>}
      {a.rows?.length ? <div className="table-scroll"><table className="artifact-table"><thead><tr><th>Airport</th><th>Score / 100</th><th>Metric coverage</th><th>Confidence / 100</th></tr></thead><tbody>{a.rows.map((r,j)=><tr key={j}><td>{r.airport_code}</td><td>{fmt(r.score)}</td><td>{r.coverage_pct==null?'N/A':`${fmt(r.coverage_pct)}%`}</td><td>{fmt(r.confidence_score)} {r.confidence_level??''}</td></tr>)}</tbody></table></div>:null}
      {a.limitations.length>0&&<details><summary>Data limitations</summary><ul>{a.limitations.map((l,j)=><li key={j}>{l}</li>)}</ul></details>}
      <p className="chart-note">Tool: {a.tool}{a.context ? ` · Run ${a.context.analysis_run_id}` : ''}</p>
    </section>
  })}</div>
}
