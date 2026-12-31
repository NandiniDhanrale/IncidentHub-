import type {Session,Snapshot} from './types'
const apiBase=(import.meta.env.VITE_API_BASE_URL||'/api/v1').replace(/\/$/,'')
const wsBase=(import.meta.env.VITE_WS_BASE_URL||location.origin.replace(/^http/,'ws')).replace(/\/$/,'')
export const wsURL=(id:string)=>wsBase+'/ws/incidents/'+id
export const endpoint=(s:Session,tail:string)=>apiBase+'/incidents/'+s.incident+'/'+tail
export async function api<T>(path:string, method='GET', body?:unknown,token?:string):Promise<T>{
  const headers:Record<string,string>={}
  if(token)headers.Authorization='Bearer '+token
  if(body!==undefined&&!(body instanceof FormData))headers['Content-Type']='application/json'
  const r=await fetch(apiBase+path,{method,headers,body:body===undefined?undefined:body instanceof FormData?body:JSON.stringify(body)})
  if(!r.ok){let error;try{error=await r.json()}catch{};throw new Error(typeof error?.detail==='string'?error.detail:'Request failed ('+r.status+')')}
  return r.json() as Promise<T>
}
export const getSnapshot=(s:Session)=>api<Snapshot>('/incidents/'+s.incident+'/snapshot','GET',undefined,s.token)
export const authenticatedFetch=(s:Session,path:string)=>fetch(endpoint(s,path),{headers:{Authorization:'Bearer '+s.token},cache:'no-store'})
