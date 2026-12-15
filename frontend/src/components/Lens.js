import React, { useState } from 'react';
import { Area, AreaChart, Bar, BarChart, CartesianGrid, PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Dialog, DialogTitle, DialogContent, Button } from '@mui/material';

const palette = ['#ae91ff','#40dcf4','#f99ecb','#69e3b8'];
const display = n => n == null ? 'Unavailable' : String(n);
function Evidence({ row, series }) {
  return <div className="lens-evidence">
    <strong>{row.label}</strong>
    {Object.entries(series).map(([key,title])=><span key={key}>{title} · {display(row[key])}</span>)}
    {row.note && <span>{row.note}</span>}
  </div>;
}

export default function Lens({ title, data, series, kind='bar' }) {
  const [hidden, hide] = useState([]);
  const [selected, select] = useState(null);
  const radial = kind === 'radar';
  const Chart = radial ? RadarChart : kind === 'area' ? AreaChart : BarChart;
  const Mark = radial ? Radar : kind === 'area' ? Area : Bar;
  const keys = Object.keys(series);
  const animate = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  const open = e => { if (e?.activeTooltipIndex != null) select(data[e.activeTooltipIndex]); };
  return <section className="lens" aria-label={title}>
    <h3>{title}</h3>
    {!data.some(row=>keys.some(k=>Number.isFinite(row[k]))) ? <p>Data unavailable</p> : <>
      <div className="lens-legend">{keys.map((k,i)=><button key={k} type="button" style={{color:palette[i%4]}}
        disabled={keys.length===1 || (!hidden.includes(k) && hidden.length===keys.length-1)}
        aria-pressed={!hidden.includes(k)} onClick={()=>hide(hidden.includes(k)?hidden.filter(x=>x!==k):[...hidden,k])}>{series[k]}</button>)}</div>
      {typeof ResizeObserver !== 'undefined' && <ResponsiveContainer width="100%" height={radial?310:250}>
        <Chart data={data} onClick={open} margin={{left:0,right:12,top:12,bottom:8}} {...(radial?{outerRadius:'61%'}:{})}>
          {radial ? <><PolarGrid stroke="#45506e"/><PolarAngleAxis dataKey="label" tick={{fill:'#ccd7f8',fontSize:10}}/><PolarRadiusAxis domain={[0,100]} tick={false} axisLine={false}/></> :
          <><CartesianGrid vertical={false} stroke="#313951"/><XAxis dataKey="label" tick={{fill:'#bbcaea',fontSize:10}} tickFormatter={s=>String(s).slice(0,13)}/><YAxis width={52} tick={{fill:'#bbcaea',fontSize:11}}/></>}
          <Tooltip cursor={{fill:'#868afa16'}} content={({payload})=>payload?.[0]?.payload ? <Evidence row={payload[0].payload} series={series}/> : null}/>
          {keys.map((key,i)=><Mark key={key} dataKey={key} hide={hidden.includes(key)} stroke={palette[i%4]} fill={palette[i%4]}
            fillOpacity={kind === 'bar' ? 0.83 : 0.19} strokeWidth={2} isAnimationActive={animate} animationDuration={650}
            {...(kind==='bar'?{radius:[5,5,0,0],maxBarSize:46}:{dot:true})}/>)}
        </Chart>
      </ResponsiveContainer>}
      <details><summary>Inspect values · {data.length}</summary>
        {data.map((row,i)=><button type="button" key={i} onClick={()=>select(row)}>{row.label} · {keys.map(k=>display(row[k])).join(' / ')}</button>)}
      </details>
    </>}
    <Dialog open={!!selected} onClose={()=>select(null)} maxWidth="sm" fullWidth>
      <DialogTitle>{title}</DialogTitle><DialogContent>{selected && <><Evidence row={selected} series={series}/>
      {selected.records?.map((record,i)=><p style={{whiteSpace:"pre-line"}} key={i}>{record}</p>)}</>}<Button onClick={()=>select(null)}>Close</Button></DialogContent>
    </Dialog>
  </section>;
}
