import type {Session,Snapshot} from './types'
const apiBase=(import.meta.env.VITE_API_BASE_URL||'/api/v1').replace(/\/$/,'')
const wsBase=(import.meta.env.VITE_WS_BASE_URL||location.origin.replace(/^http/,'ws')).replace(/\/$/,'')
export const wsURL=(id:string)=>wsBase+'/ws/incidents/'+id
export const endpoint=(s:Session,tail:string)=>apiBase+'/incidents/'+s.incident+'/'+tail
// A free backend can sleep. Wait for both its process and database before sending mutations.
export async function waitForBackend(onProgress:(message:string)=>void, maxWaitMs=120_000):Promise<void>{
  const readyURL=apiBase.replace(/\/api\/v1$/, '')+'/ready'
  const started=Date.now()
  let attempt=0
  while(Date.now()-started<maxWaitMs){
    onProgress(attempt===0?'Checking connection…':'Starting the free backend… please wait (up to 2 minutes).')
    const remaining=maxWaitMs-(Date.now()-started)
    try{
      const response=await fetch(readyURL,{cache:'no-store',signal:AbortSignal.timeout(Math.min(12_000,remaining))})
      if(response.ok&&(await response.json()).status==='ready')return
    }catch{/* Retry only the read-only readiness probe, never a creation POST. */}
    attempt++
    const delay=Math.min(2500,maxWaitMs-(Date.now()-started))
    if(delay>0)await new Promise(resolve=>setTimeout(resolve,delay))
  }
  throw new Error('The backend is not ready yet. Your details are preserved and no incident request was sent. Please try again shortly.')
}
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
