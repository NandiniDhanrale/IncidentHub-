import {useEffect,useState} from 'react'
import {MapContainer,TileLayer,Marker,Popup,GeoJSON,Polyline,Polygon, useMap,useMapEvents,CircleMarker} from 'react-leaflet'
import L from 'leaflet'
import type {State,Annotation,Geometry,Send} from './types'
import {freshness,age} from './types'
import 'leaflet/dist/leaflet.css'
const icon=(label:string,color:string,drone=false)=>L.divIcon({className:'map-symbol',html:drone?'<span style="background:'+color+'">✦</span>':'<span style="background:'+color+'">'+label.replace(/[^a-zA-Z0-9]/g,'').slice(0,2)+'</span>',iconSize:[30,30],iconAnchor:[15,15]})
function MapEvents({onClick,focus}:{onClick:(p:[number,number])=>void;focus?:number[]}){
 const map=useMap();useMapEvents({click:e=>onClick([e.latlng.lat,e.latlng.lng])})
 useEffect(()=>{if(focus)map.flyTo([focus[0],focus[1]],Math.max(map.getZoom(),16))},[focus,map])
 useEffect(()=>{const ro=new ResizeObserver(()=>map.invalidateSize());ro.observe(map.getContainer());return()=>ro.disconnect()},[map])
 return null
}
const color=(s:string)=>s==='Live'?'#35c9a4':s==='Delayed'?'#f6b64c':s==='Stale'?'#f47772':'#8294a4'
const categoryColor=(c:string)=>c==='Restricted area'||c==='Incident boundary'?'#f47772':c==='Medical staging'?'#35c9a4':'#52b9ec'
function centerOf(a:Annotation):number[]{const c=a.geometry.coordinates;const v=a.geometry.type==='Point'?c:a.geometry.type==='LineString'?(c as number[][])[0]:(c as number[][][])[0][0];return [Number(v[1]),Number(v[0])]}
export function IncidentMap({state,now,online,send,focus,onTarget,target,selectionMode,setSelectionMode,closed}:{state:State;now:number;online:boolean;send:Send;focus?:number[];onTarget:(p:number[])=>void;target?:number[];selectionMode:boolean;setSelectionMode:(v:boolean)=>void;closed:boolean}){
 const [basemap,setBasemap]=useState(true),[tileError,setTileError]=useState(false)
 const [draw,setDraw]=useState<'Point'|'LineString'|'Polygon'|null>(null),[vertices,setVertices]=useState<[number,number][]>([]),[title,setTitle]=useState(''),[category,setCategory]=useState('Restricted area'),[editing,setEditing]=useState<Annotation|null>(null)
 const requiredVertices=draw==='Polygon'?3:draw==='LineString'?2:1
 const validDraw=!!draw&&!!title.trim()&&vertices.length>=requiredVertices
 function click(p:[number,number]){if(closed)return;if(selectionMode){onTarget(p);setSelectionMode(false);return}if(draw)setVertices(v=>draw==='Point'?[p]:[...v,p]);else onTarget(p)}
 async function save(){if(!draw||!title.trim()||vertices.length<(draw==='Polygon'?3:draw==='LineString'?2:1))return;const coords=vertices.map(v=>[v[1],v[0]]);const geometry:Geometry={type:draw,coordinates:draw==='Point'?coords[0]:draw==='LineString'?coords:[[...coords,coords[0]]]};if(await send('annotation',{title,category,geometry,...(editing?{id:editing.id,version:editing.version}:{})})){setDraw(null);setVertices([]);setTitle('');setEditing(null)}}
 return <section className="map-panel panel">
 <div className="panel-head"><div><h2>Shared operational map</h2><small>{closed?'Recorded map state':'Participant positions, drones and incident geography'}</small></div><div className="map-actions"><button aria-pressed={basemap&&!tileError} onClick={()=>{if(basemap&&!tileError)setBasemap(false);else{setTileError(false);setBasemap(true)}}}>{basemap&&!tileError?'Hide basemap':'Show basemap'}</button>{!closed&&<button className={selectionMode?'active':''} onClick={()=>{setDraw(null);setSelectionMode(!selectionMode)}}>⌖ Select location</button>}</div></div>
 {!closed&&<div className="map-tools">{(['Point','LineString','Polygon'] as const).map((v,i)=><button key={v} className={draw===v?'active':''} onClick={()=>{setDraw(v);setVertices([]);setEditing(null);setSelectionMode(false)}}>{['✚ Point','╱ Line','⬡ Area'][i]}</button>)}<span className="muted">{draw?vertices.length+' / '+requiredVertices+' vertices · tap map':selectionMode?'Tap map for report or request':'Select a location to link to a report'}</span></div>}
 {draw&&<div className="draw-form"><input aria-label="Annotation title" placeholder="Name of place or zone" value={title} onChange={e=>setTitle(e.target.value)}/><select aria-label="Annotation category" value={category} onChange={e=>setCategory(e.target.value)}>{['Restricted area','Incident boundary','Medical staging','Search sector','Hazard','Reference'].map(x=><option key={x}>{x}</option>)}</select><button onClick={save} disabled={!online||!validDraw} className="primary">Save {editing?'revision':'annotation'}</button><button onClick={()=>{setDraw(null);setVertices([]);setEditing(null)}}>Cancel</button></div>}
 <MapContainer center={state.center} zoom={15} className="map" scrollWheelZoom>
 {basemap&&!tileError&&<TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap contributors</a>' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" referrerPolicy="origin" eventHandlers={{tileerror:()=>setTileError(true)}}/>}
 <MapEvents onClick={click} focus={focus}/>
 <CircleMarker center={state.center} radius={12} pathOptions={{color:'#ff8d75',fillOpacity:.3}}><Popup>{state.title} · incident origin</Popup></CircleMarker>
 {Object.values(state.annotations).map(a=><GeoJSON key={a.id+'-'+a.version} data={a.geometry as GeoJSON.Geometry} style={{color:categoryColor(a.category),weight:3,fillOpacity:.24}} pointToLayer={(_,latlng)=>L.circleMarker(latlng,{radius:9,color:categoryColor(a.category),fillOpacity:.7})}><Popup><strong>{a.title}</strong><br/>{a.category} · revision {a.version}<br/>{!closed&&<button onClick={()=>{setEditing(a);setTitle(a.title);setCategory(a.category);setDraw(a.geometry.type);setVertices([]);onTarget(centerOf(a))}}>Redraw / update</button>}</Popup></GeoJSON>)}
 {Object.values(state.participants).filter(p=>p.location&&!p.left_at).map(p=>{const l=p.location!;const f=freshness(l.at,online&&p.connected,true,now);return <Marker key={p.id} position={[l.lat,l.lng]} icon={icon(p.name,color(f))}><Popup><strong>{p.name}</strong><br/>{p.team}<br/>{f} · {age(l.at,now)}<br/>{l.simulated?'Demo location':'Browser location'}<br/>Heading {l.heading??'—'}°<br/>Last movement {age(l.movement_at,now)}</Popup></Marker>})}
 {Object.values(state.drones).filter(d=>d.position).map(d=>{const p=d.position!;const f=freshness(p.at,online&&d.connected,true,now);const angle=(p.heading??0)*Math.PI/180;const offset=(a:number)=>[p.lat+.003*Math.cos(a),p.lng+.003*Math.sin(a)] as [number,number];return <div key={d.id}><Polygon positions={[[p.lat,p.lng],offset(angle-.35),offset(angle+.35)]} pathOptions={{color:color(f),fillOpacity:.18,dashArray:'5 5'}}/><Marker position={[p.lat,p.lng]} icon={icon('',color(f),true)}><Popup>{d.name}<br/>{f} · {age(p.at,now)}<br/>Camera heading {p.heading}°</Popup></Marker></div>})}
 {target&&<CircleMarker center={[target[0],target[1]]} radius={7} pathOptions={{color:'#fff',fillColor:'#19a8ef',fillOpacity:1}}><Popup>Selected reference</Popup></CircleMarker>}
 {vertices.length>0&&<><Polyline positions={vertices} pathOptions={{color:'#ffb44f',dashArray:'4 5'}}/>{vertices.map((v,i)=><CircleMarker key={i} center={v} radius={4}/>)}</>}
 </MapContainer>
 <div className="map-legend">{(!basemap||tileError)&&<span className="map-grid-notice" role="status">{tileError?"Basemap unavailable — coordinate grid":"Coordinate grid — basemap hidden"} · positions and annotations remain available</span>}<span><i className="dot live"/> Current source</span><span><i className="dot stale"/> Stale / hazard</span><span><i className="dot delayed"/> Delayed</span><span>✦ Drone / camera direction</span><span>{target?'Selected '+target.map(n=>n.toFixed(5)).join(', '):'No point selected'}</span></div>
 </section>
}
