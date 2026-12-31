"""Incident-scoped collaboration API and WebSocket snapshot stream."""
import asyncio, base64, io, os, math, uuid, json, logging, re
from contextlib import asynccontextmanager
from collections import defaultdict, deque
from fastapi import FastAPI, HTTPException, Header, WebSocket, WebSocketDisconnect, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw
from . import store as db
from .simulator import DevelopmentSimulator

log=logging.getLogger("incidenthub")
LOCK=asyncio.Lock()
listeners=defaultdict(set)
connections=defaultdict(int)
rate=defaultdict(deque)
origins=os.getenv("ALLOWED_ORIGINS","http://localhost:5173,http://127.0.0.1:5173").split(",")
sim=DevelopmentSimulator()
def uid(): return uuid.uuid4().hex
def fail(code, detail): raise HTTPException(code,detail)
def bearer(authorization: str=Header(default="")):
    return authorization.removeprefix("Bearer ") if authorization.startswith("Bearer ") else ""
def notify(incident):
    for signal in list(listeners[incident]): signal.set()
def limited(key, count, window=60):
    ts=db.now(); a=rate[key]
    while a and a[0]<ts-window: a.popleft()
    if len(a)>=count: fail(429,"Try again shortly")
    a.append(ts)
def auth(c, incident, raw, write=False, owner=False):
    s,seq=db.load(c,incident,lock=write)
    row=db.session(c,raw,incident)
    if not s or not row: fail(403,"Invalid incident access")
    if row["participant"].startswith("reviewer:"):
        if s["status"]!="closed" or write or owner: fail(403,"Read-only reviewer access")
        return s,seq,{"id":row["participant"],"name":"Reviewer","internal":True,"owner":False,"reviewer":True}
    p=s["participants"].get(row["participant"])
    if not p: fail(403,"Invalid participant")
    if p.get("left_at") and not p.get("internal"): fail(403,"Participant has left")
    if s["status"]=="closed" and (write or not p.get("internal")): fail(403,"Incident closed")
    if owner and not p.get("owner"): fail(403,"Owner permission required")
    return s,seq,p
def clean(text, size=1000):
    if not isinstance(text,str) or not text.strip() or len(text)>size: fail(422,"Invalid text")
    return text.strip()
def point(value):
    try: lat,lng=map(float,value)
    except (ValueError,TypeError): fail(422,"Invalid coordinates")
    if not (-90<=lat<=90 and -180<=lng<=180): fail(422,"Invalid coordinates")
    return [lat,lng]
def visible(event,p):
    return event.get("audience") is None or p["id"] in event["audience"]
def filtered(s,p,history):
    # Never leak private messages or their event payloads to non-recipients.
    out={**s,"messages":{k:v for k,v in s["messages"].items() if v["target"]=="all" or p["id"] in v["recipients"] or p["id"]==v["author"]}}
    out["timeline"]=[{"seq":e["seq"],"at":e["at"],"kind":e["kind"],"actor":e["actor"],"details":e["details"]} for e in history if visible(e,p) and e["kind"]!="simulator.sample"][-100:]
    return out
def snapshot(c,incident,raw):
    s,seq,p=auth(c,incident,raw)
    # Limit current timeline query separately from full historical review.
    history=db.recent_events(c,incident,seq,limit=100)
    return {"state":filtered(s,p,history),"seq":seq,"me":p["id"],"server_time":db.now()}

async def simulator_loop():
    while True:
        await asyncio.sleep(3)
        try:
            # An idle service must not keep the free external database awake.
            ids=[incident for incident,signals in listeners.items() if signals]
            if not ids: continue
            async with LOCK:
                with db.connection() as c:
                    changed=[]
                    for incident in ids:
                        s,seq=db.load(c,incident,lock=True)
                        # Only ingest active, observed/connected incidents. No background keepalive.
                        if s["status"]!="active" or not listeners[incident] or not s.get("simulation"): continue
                        ds=sim.sample(s,db.now())
                        db.append(c,incident,s,seq,"simulator.sample","simulator",{"drones":ds})
                        changed.append(incident)
                for incident in changed: notify(incident)
        except asyncio.CancelledError: raise
        except Exception: log.exception("Simulator tick failed")

@asynccontextmanager
async def lifespan(app):
    db.init()
    # Process restarts invalidate presence, not historical positions.
    with db.connection() as c:
        for r in db.q(c,"SELECT id FROM incidents").fetchall():
            s,seq=db.load(c,r["id"])
            if s["status"]!="active": continue
            patch={k:{**p,"connected":False} for k,p in s["participants"].items() if p.get("connected")}
            if patch: db.append(c,r["id"],s,seq,"presence.reset","system",{"participants":patch})
    task=asyncio.create_task(simulator_loop())
    yield
    task.cancel()
    try: await task
    except asyncio.CancelledError: pass

app=FastAPI(title="IncidentHub",lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=["GET","POST"],allow_headers=["Authorization","Content-Type"],allow_credentials=False)
@app.get("/health")
def health(): return {"status":"ok"}
@app.get("/ready")
def ready():
    with db.connection() as c: db.q(c,"SELECT 1")
    return {"status":"ready"}

class Create(BaseModel):
    title: str=Field(min_length=1,max_length=100)
    name: str=Field(min_length=1,max_length=80)
    description: str=Field(default="",max_length=1000)
    center:list[float]=Field(min_length=2,max_length=2)
    kind:str=Field(default="Incident",max_length=60)
class Join(BaseModel):
    invitation:str=Field(max_length=128)
    name:str=Field(min_length=1,max_length=80)
    team:str=Field(min_length=1,max_length=80)
class Command(BaseModel):
    kind:str=Field(max_length=50)
    command_id:str=Field(min_length=8,max_length=100)
    data:dict=Field(default_factory=dict)

@app.post("/api/v1/incidents")
async def create(body:Create):
    # Creation is intentionally frictionless for this demo; production requires owner authentication.
    limited("create",30)
    incident,pid=uid(),uid(); ts=db.now(); invite=db.token()
    p={"id":pid,"name":clean(body.name,80),"team":"Drone operations","owner":True,"internal":True,"joined_at":ts,"connected":False}
    s={"id":incident,"title":clean(body.title,100),"kind":body.kind,"description":body.description,"center":point(body.center),
       "status":"active","started_at":ts,"participants":{pid:p},"drones":{},"annotations":{},"messages":{},"observations":{},"requests":{},"simulation":False}
    async with LOCK:
        with db.connection() as c:
            db.q(c,"INSERT INTO incidents VALUES (?,?,0)",(incident,db.json_value({})))
            db.append(c,incident,{},0,"incident.created",pid,s)
            raw=db.issue_session(c,incident,pid)
            db.q(c,"INSERT INTO invites(hash,incident) VALUES (?,?)",(db.digest(invite),incident))
    return {"incident":incident,"token":raw,"invitation":invite,"me":pid}

@app.post("/api/v1/join")
async def join(body:Join):
    limited("join",100)
    async with LOCK:
        with db.connection() as c:
            r=db.q(c,"SELECT * FROM invites WHERE hash=? AND revoked=0",(db.digest(body.invitation),)).fetchone()
            if not r: fail(403,"Invitation invalid or revoked")
            incident=r["incident"]; s,seq=db.load(c,incident,True)
            if s["status"]!="active": fail(403,"Incident closed")
            pid=uid(); p={"id":pid,"name":clean(body.name,80),"team":clean(body.team,80),"owner":False,"internal":False,"joined_at":db.now(),"connected":False}
            db.append(c,incident,s,seq,"participant.joined",pid,{"participants":{pid:p}})
            raw=db.issue_session(c,incident,pid)
        notify(incident)
    return {"incident":incident,"token":raw,"me":pid}

@app.get("/api/v1/incidents/{incident}/snapshot")
def get_snapshot(incident:str,raw:str=Depends(bearer)):
    with db.connection() as c: return snapshot(c,incident,raw)

@app.post("/api/v1/incidents/{incident}/invite")
async def invite(incident:str,raw:str=Depends(bearer)):
    async with LOCK:
        with db.connection() as c:
            s,seq,p=auth(c,incident,raw,True,True)
            t=db.token(); db.q(c,"INSERT INTO invites(hash,incident) VALUES (?,?)",(db.digest(t),incident))
            db.append(c,incident,s,seq,"invitation.created",p["id"],{})
        notify(incident)
    return {"invitation":t}

@app.post("/api/v1/incidents/{incident}/command")
async def command(incident:str, body:Command, raw:str=Depends(bearer)):
    async with LOCK:
        with db.connection() as c:
            s,seq,p=auth(c,incident,raw,True)
            pid=p["id"]; d=body.data; kind=body.kind; ts=db.now()
            if len(db.enc(d))>100000: fail(413,"Command too large")
            # Durable idempotency through event details and actor-scoped command ID.
            old=db.q(c,"SELECT seq FROM commands WHERE incident=? AND actor=? AND command_id=?",(incident,pid,body.command_id)).fetchone()
            if old: return {"seq":old["seq"],"duplicate":True}
            patch={}; audience=None; detail={}
            if kind=="location":
                lat,lng=point(d.get("coordinates",[])); prev=p.get("location")
                distance=math.hypot((lat-prev["lat"])*111000,(lng-prev["lng"])*111000*math.cos(math.radians(lat))) if prev else 999
                loc={"lat":lat,"lng":lng,"at":ts,"movement_at":ts if distance>5 else prev.get("movement_at",ts),"simulated":bool(d.get("simulated")),"heading":d.get("heading"),"accuracy":d.get("accuracy")}
                patch={"participants":{pid:{**p,"location":loc}}}
            elif kind=="location.unavailable":
                patch={"participants":{pid:{**p,"location":None}}}
            elif kind=="annotation":
                key=d.get("id") or uid()
                if not isinstance(key,str): fail(422,"Invalid annotation identifier")
                old=s["annotations"].get(key)
                if d.get("id") and not old: fail(404,"Annotation not found")
                if old and d.get("version")!=old["version"]: fail(409,"Annotation changed; reload")
                geo=d.get("geometry",{}); typ=geo.get("type"); coords=geo.get("coordinates")
                if typ=="Point":
                    if not isinstance(coords,list) or len(coords)!=2: fail(422,"Invalid geometry")
                    point(list(reversed(coords)))
                elif typ in ("LineString","Polygon"):
                    rings=[coords] if typ=="LineString" else coords
                    if not isinstance(rings,list) or not rings: fail(422,"Invalid geometry")
                    if len(rings)>10: fail(422,"Too many rings")
                    for ring in rings:
                        if not isinstance(ring,list) or not (2<=len(ring)<=500): fail(422,"Invalid geometry")
                        for v in ring:
                            if not isinstance(v,list) or len(v)!=2: fail(422,"Invalid vertex")
                            point(list(reversed(v)))
                        if typ=="Polygon" and (len(ring)<4 or ring[0]!=ring[-1]): fail(422,"Polygon must be closed")
                else: fail(422,"Unsupported geometry")
                a={"id":key,"version":(old["version"] if old else 0)+1,"geometry":geo,"title":clean(d.get("title"),100),"category":clean(d.get("category","Reference"),60),"author":pid,"at":ts}
                patch={"annotations":{key:a}}; detail={"title":a["title"],"version":a["version"]}
            elif kind in ("message","observation"):
                text=clean(d.get("text"),2000); key=uid()
                # Copy the referenced geometry/version, not just a mutable ID.
                ann=s["annotations"].get(d.get("annotation_id"))
                context={"annotation":ann,"coordinates":point(d["coordinates"]) if d.get("coordinates") else None,"drone":d.get("drone_id")}
                media=d.get("media")
                if media and not db.q(c,"SELECT id FROM media WHERE incident=? AND id=? AND uploader=?",(incident,media,pid)).fetchone(): fail(422,"Invalid attachment")
                item={"id":key,"author":pid,"text":text,"at":ts,"context":context,"media":media}
                if kind=="message":
                    target=d.get("target","all")
                    if not isinstance(target,str): fail(422,"Invalid recipient")
                    if target=="all": recipients=[x for x,p2 in s["participants"].items() if not p2.get("left_at")]
                    elif target.startswith("team:"): recipients=[x for x,p2 in s["participants"].items() if p2["team"]==target[5:] and not p2.get("left_at")]
                    elif target in s["participants"]: recipients=[target]
                    else: fail(422,"Invalid recipient")
                    recipients=sorted(set(recipients)-{pid}); audience=recipients+[pid] if target!="all" else None
                    item.update(recipients=recipients,target=target,urgent=bool(d.get("urgent")),delivered={},ack={})
                    patch={"messages":{key:item}}
                else: patch={"observations":{key:item}}
                detail={"text":text[:200],"id":key}
            elif kind in ("message.delivered","message.ack"):
                key=d.get("id"); m=s["messages"].get(key)
                if not m or pid not in m["recipients"]: fail(403,"Message unavailable")
                field="delivered" if kind.endswith("delivered") else "ack"
                if pid in m[field]: return {"seq":seq,"duplicate":True}
                m={**m,field:{**m[field],pid:ts}}
                if field=="ack": m["delivered"]={**m["delivered"],pid:m["delivered"].get(pid,ts)}
                patch={"messages":{key:m}}; audience=m["recipients"]+[m["author"]] if m["target"]!="all" else None; detail={"id":key}
            elif kind=="request":
                key=uid(); target=d.get("participant")
                if target and target not in s["participants"]: fail(422,"Invalid participant")
                req={"id":key,"author":pid,"text":clean(d.get("text"),500),"coordinates":point(d["coordinates"]) if d.get("coordinates") else None,"participant":target,"status":"Requested","at":ts,"drone":None}
                if not target and req["coordinates"] is None: fail(422,"Specify target")
                patch={"requests":{key:req}}; detail={"text":req["text"]}
            elif kind=="request.update":
                if not p.get("owner"): fail(403,"Operator only")
                key=d.get("id"); r=s["requests"].get(key)
                if not r: fail(404,"Request not found")
                allowed={"Requested":["Acknowledged","Rejected"],"Acknowledged":["In progress","Rejected"],"In progress":["Completed","Rejected"]}
                if d.get("status") not in allowed.get(r["status"],[]): fail(422,"Invalid transition")
                drone=d.get("drone") or r["drone"]
                if drone and drone not in s["drones"]: fail(422,"Unknown drone")
                patch={"requests":{key:{**r,"status":d["status"],"drone":drone,"updated_at":ts}}}; detail={"id":key,"status":d["status"]}
            elif kind=="simulator.start":
                if not p.get("owner"): fail(403,"Owner only")
                patch={"simulation":True,"drones":sim.sample(s,ts)}
            elif kind=="simulator.mode":
                if not p.get("owner"): fail(403,"Owner only")
                key=d.get("id"); drone=s["drones"].get(key); mode=d.get("mode")
                if not drone or mode not in ("normal","delay","stale","freeze","disconnect","battery"): fail(422,"Unknown simulation mode")
                patch={"drones":{key:{**drone,"mode":mode,"connected":mode!="disconnect"}}}; detail={"drone":key,"mode":mode}
            elif kind=="handover":
                detail={"text":clean(d.get("text"),500)}
                successor=d.get("successor")
                if successor:
                    if not p.get("owner"): fail(403,"Owner only")
                    q2=s["participants"].get(successor)
                    if not q2 or q2.get("left_at") or q2["team"]!="Drone operations" or successor==pid: fail(422,"Choose a participating operations team member")
                    patch={"participants":{pid:{**p,"owner":False},successor:{**q2,"owner":True,"internal":True}}}
                    detail["successor"]=successor
            elif kind=="leave":
                if p.get("owner"): fail(422,"Owner must close the incident")
                patch={"participants":{pid:{**p,"left_at":ts,"connected":False}}}
                db.q(c,"DELETE FROM sessions WHERE incident=? AND participant=?",(incident,pid))
            elif kind=="invitation.revoke":
                if not p.get("owner"): fail(403,"Owner only")
                db.q(c,"UPDATE invites SET revoked=1 WHERE incident=?",(incident,))
            elif kind=="close":
                if not p.get("owner"): fail(403,"Owner only")
                patch={"status":"closed","closed_at":ts,"simulation":False,"participants":{k:{**v,"connected":False} for k,v in s["participants"].items()}}
                db.q(c,"UPDATE invites SET revoked=1 WHERE incident=?",(incident,))
            else: fail(422,"Unknown command")
            seq=db.append(c,incident,s,seq,kind,pid,patch,audience,detail)
            db.q(c,"INSERT INTO commands VALUES (?,?,?,?)",(incident,pid,body.command_id,seq))
        notify(incident)
    return {"seq":seq}

@app.post("/api/v1/incidents/{incident}/media")
async def upload(incident:str,file:UploadFile=File(...),raw:str=Depends(bearer)):
    allowed={"image/jpeg","image/png","image/webp","video/mp4","video/webm","audio/webm","audio/ogg","audio/mp4"}
    if file.content_type not in allowed: fail(415,"Unsupported media")
    content=await file.read(5*1024*1024+1)
    if not content or len(content)>5*1024*1024: fail(413,"Media limit: 5 MiB")
    signatures={"image/jpeg":lambda b:b.startswith(b"\xff\xd8\xff"),"image/png":lambda b:b.startswith(b"\x89PNG"),"image/webp":lambda b:b.startswith(b"RIFF") and b[8:12]==b"WEBP","video/mp4":lambda b:b[4:8]==b"ftyp","audio/mp4":lambda b:b[4:8]==b"ftyp","video/webm":lambda b:b.startswith(b"\x1a\x45\xdf\xa3"),"audio/webm":lambda b:b.startswith(b"\x1a\x45\xdf\xa3"),"audio/ogg":lambda b:b.startswith(b"OggS")}
    if not signatures[file.content_type](content): fail(415,"Invalid media signature")
    async with LOCK:
        with db.connection() as c:
            s,seq,p=auth(c,incident,raw,True)
            limited("upload:"+incident,30)
            key=uid()
            db.q(c,"INSERT INTO media VALUES (?,?,?,?,?)",(key,incident,file.content_type,base64.b64encode(content).decode(),p["id"]))
            db.append(c,incident,s,seq,"media.uploaded",p["id"],{},[p["id"]],{"id":key})
    return {"id":key}

@app.get("/api/v1/incidents/{incident}/media/{key}")
def media(incident:str,key:str,raw:str=Depends(bearer)):
    with db.connection() as c:
        s,_,p=auth(c,incident,raw)
        # Media is publicly visible within an incident only when posted as an observation.
        allowed=(p.get("internal") and s["status"]=="closed") or any(o.get("media")==key for o in s["observations"].values()) or any(m.get("media")==key and (m["target"]=="all" or p["id"] in m["recipients"] or p["id"]==m["author"]) for m in s["messages"].values())
        if not allowed: fail(403,"Attachment unavailable")
        r=db.q(c,"SELECT * FROM media WHERE incident=? AND id=?",(incident,key)).fetchone()
        if not r: fail(404,"Attachment missing")
        return Response(base64.b64decode(r["body"]),media_type=r["mime"],headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})

@app.post("/api/v1/incidents/{incident}/review-access")
async def grant_review(incident:str,raw:str=Depends(bearer)):
    # Review credentials are access metadata, never a mutation of the closed record.
    async with LOCK:
        with db.connection() as c:
            s,_,p=auth(c,incident,raw)
            if not p.get("internal") or p.get("reviewer") or s["status"]!="closed": fail(403,"Operator-only closed review grant")
            reviewer="reviewer:"+uid()
            raw_review=db.issue_session(c,incident,reviewer)
    return {"incident":incident,"me":reviewer,"token":raw_review}

@app.get("/api/v1/incidents/{incident}/review")
def review(incident:str,at:int|None=None,raw:str=Depends(bearer)):
    with db.connection() as c:
        s,seq,p=auth(c,incident,raw)
        if not p.get("internal") or s["status"]!="closed": fail(403,"Closed review is operator only")
        history=db.events(c,incident)
        reconstructed={}
        for e in history:
            if at is None or e["seq"]<=at: db.apply(reconstructed,e["patch"])
        return {"state":reconstructed,"events":[{k:v for k,v in e.items() if k!="patch"} for e in history],"seq":min(seq,at) if at is not None else seq}

@app.get("/api/v1/incidents/{incident}/frame/{drone_id}")
def frame(incident:str,drone_id:str,raw:str=Depends(bearer)):
    with db.connection() as c:
        s,_,p=auth(c,incident,raw); d=s["drones"].get(drone_id)
        if not d or not d.get("frame"): fail(404,"No frame")
    # Synthetic top-down camera raster. Same sequence = identical frame.
    tick=d["frame"]; thermal=drone_id.endswith("2")
    im=Image.new("RGB",(640,360),"#16241d" if not thermal else "#241e38")
    draw=ImageDraw.Draw(im)
    shift=int(15*math.sin(tick/7))
    for x in range(-80,720,80):
        for y in range(-80,440,80): draw.rectangle((x+shift,y,x+shift+55,y+48),fill="#53665a" if not thermal else "#5d3460",outline="#829587")
    draw.rectangle((0,150,640,200),fill="#343b3c")
    draw.rectangle((270+shift,55,460+shift,145),fill="#b74726" if thermal else "#6d6958",outline="#f4bd76",width=3)
    for i in range(8):
        x=320+shift+int(i*11+12*math.sin(tick/3+i)); y=100-i*6
        draw.ellipse((x-15,y-12,x+18,y+13),fill="#ffb849" if thermal else "#797d76")
    draw.line((310,180,330,180),fill="white",width=2); draw.line((320,170,320,190),fill="white",width=2)
    draw.rectangle((0,0,640,28),fill="#10191e"); draw.text((12,8),f"SYNTHETIC CAMERA / {d['name']} / FRAME {tick:05}",fill="white")
    buf=io.BytesIO(); im.save(buf,format="JPEG",quality=70)
    return Response(buf.getvalue(),media_type="image/jpeg",headers={"Cache-Control":"no-store","X-Frame-Sequence":str(tick),"Access-Control-Expose-Headers":"X-Frame-Sequence"})

async def presence(incident, raw, connected):
    async with LOCK:
        with db.connection() as c:
            try: s,seq,p=auth(c,incident,raw,True)
            except HTTPException: return
            if p["connected"]==connected: return
            db.append(c,incident,s,seq,"participant.connected" if connected else "participant.disconnected",p["id"],{"participants":{p["id"]:{**p,"connected":connected,"last_seen":db.now()}}})
        notify(incident)

@app.websocket("/ws/incidents/{incident}")
async def websocket(ws:WebSocket,incident:str):
    if ws.headers.get("origin") not in origins:
        await ws.close(code=1008); return
    await ws.accept()
    raw=""; signal=asyncio.Event(); session_key=None
    try:
        hello=await asyncio.wait_for(ws.receive_json(),5)
        raw=hello.get("token","")
        with db.connection() as c:
            try: s,_,p=auth(c,incident,raw)
            except HTTPException:
                await ws.send_json({"type":"revoked"}); await ws.close(code=1008); return
        session_key=(incident,p["id"])
        if s["status"]=="closed":
            await ws.send_json({"type":"snapshot",**get_ws_snapshot(incident,raw)}); return
        connections[session_key]+=1
        listeners[incident].add(signal)
        await presence(incident,raw,True)
        signal.set()
        while True:
            # Heartbeat snapshots and coalesced updates; no unbounded outgoing queues.
            try: await asyncio.wait_for(signal.wait(),8)
            except asyncio.TimeoutError: pass
            signal.clear()
            try: data=get_ws_snapshot(incident,raw)
            except HTTPException:
                await ws.send_json({"type":"revoked"}); await ws.close(code=1008); return
            await asyncio.wait_for(ws.send_json({"type":"snapshot",**data}),5)
            if data["state"]["status"]=="closed": return
            # Client heartbeat/ack catches silent links even when server sends succeed.
            try:
                msg=await asyncio.wait_for(ws.receive_json(),12)
                if msg.get("type")!="heartbeat": break
            except asyncio.TimeoutError: break
    except (WebSocketDisconnect,HTTPException,asyncio.TimeoutError,ValueError,RuntimeError): pass
    finally:
        listeners[incident].discard(signal)
        if session_key:
            connections[session_key]=max(0,connections[session_key]-1)
            if not connections[session_key]: await presence(incident,raw,False)

def get_ws_snapshot(incident,raw):
    with db.connection() as c: return snapshot(c,incident,raw)
