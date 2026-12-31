export type Position={lat:number;lng:number;at:number;heading?:number;accuracy?:number;movement_at?:number;simulated?:boolean}
export type Participant={id:string;name:string;team:string;owner:boolean;internal:boolean;joined_at:number;connected:boolean;left_at?:number;last_seen?:number;location?:Position|null}
export type Drone={id:string;name:string;mode:string;connected:boolean;position?:Position;telemetry?:Record<string,{value:unknown;unit?:string}>;telemetry_at?:number;state?:string;warning?:string;frame?:number;frame_at?:number}
export type Geometry={type:'Point'|'LineString'|'Polygon';coordinates:number[]|number[][]|number[][][]}
export type Annotation={id:string;title:string;category:string;geometry:Geometry;version:number;author:string;at:number}
export type Context={annotation?:Annotation;coordinates?:number[];drone?:string}
export type Observation={id:string;author:string;text:string;at:number;context:Context;media?:string}
export type Message=Observation & {recipients:string[];target:string;urgent:boolean;delivered:Record<string,number>;ack:Record<string,number>}
export type Request={id:string;author:string;text:string;coordinates?:number[];participant?:string;status:string;at:number;drone?:string}
export type EventItem={seq:number;at:number;kind:string;actor:string;details:Record<string,unknown>}
export type State={id:string;title:string;description:string;kind:string;center:[number,number];status:'active'|'closed';started_at:number;closed_at?:number;participants:Record<string,Participant>;drones:Record<string,Drone>;annotations:Record<string,Annotation>;messages:Record<string,Message>;observations:Record<string,Observation>;requests:Record<string,Request>;simulation:boolean;timeline:EventItem[]}
export type Snapshot={state:State;seq:number;me:string;server_time:number}
export type Session={incident:string;token:string;me:string;invitation?:string}
export type Send=(kind:string,data?:Record<string,unknown>)=>Promise<boolean>
export type Freshness='Live'|'Delayed'|'Stale'|'Disconnected'|'Unavailable'
export const freshness=(at:number|undefined,connected:boolean,available:boolean,now:number):Freshness=>!available||at===undefined?'Unavailable':!connected?'Disconnected':now-at>15?'Stale':now-at>5?'Delayed':'Live'
export const fmt=(time:number|undefined)=>time?new Date(time*1000).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—'
export const age=(at:number|undefined,now:number)=>at===undefined?'No update':Math.max(0,Math.floor(now-at))+'s ago'
