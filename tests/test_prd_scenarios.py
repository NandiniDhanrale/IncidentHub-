"""Behavioral checks for the 34 PRD moments, grouped by workflow.
These assert API/store behaviors, not human comprehension or every UI action.
"""
import io
from PIL import Image
from backend.simulator import DevelopmentSimulator, freshness
from test_incident import client, create, join, headers, path, command, snapshot

def ok(c,s,kind,data=None):
    r=command(c,s,kind,data)
    assert r.status_code==200,(kind,r.text)
    return r.json()["seq"]
def state(c,s): return snapshot(c,s)["state"]
def geo(c,s,title,geometry,category="Reference",**kw):
    ok(c,s,"annotation",{"title":title,"geometry":geometry,"category":category,**kw})
    return next(a for a in state(c,s)["annotations"].values() if a["title"]==title)
def pin(x=73.9,y=18.56): return {"type":"Point","coordinates":[x,y]}
def poly(x=73.9): return {"type":"Polygon","coordinates":[[[x,18.56],[x+.01,18.56],[x+.01,18.57],[x,18.56]]]}
def msg(c,s,text,target="all",**kw):
    ok(c,s,"message",{"text":text,"target":target,**kw})
    return next(m for m in state(c,s)["messages"].values() if m["text"]==text)
def obs(c,s,text,**kw):
    ok(c,s,"observation",{"text":text,**kw})
    return next(o for o in state(c,s)["observations"].values() if o["text"]==text)

def test_61_locations(client):
    owner=create(client,"Search exercise"); crews=[join(client,owner,f"Crew {i}") for i in range(4)]
    for i,p in enumerate(crews):
        ok(client,p,"location",{"coordinates":[18.56+i*.001,73.9],"heading":45,"simulated":True})
    snapshot1=state(client,owner)
    # 6.1.1, 6.1.2: exact positions, headings and all four crews.
    assert snapshot1["participants"][crews[0]["me"]]["location"]["heading"]==45
    assert len([p for p in snapshot1["participants"].values() if p.get("location")])==4
    # 6.1.3: stationary location still has a successful new update (movement time unchanged).
    old=snapshot1["participants"][crews[0]["me"]]["location"]
    ok(client,crews[0],"location",{"coordinates":[18.56,73.9],"simulated":True})
    new=state(client,owner)["participants"][crews[0]["me"]]["location"]
    assert new["movement_at"]==old["movement_at"] and new["at"]>=old["at"]
    # 6.1.4: camera heading and physical source coordinates.
    ok(client,owner,"simulator.start")
    assert all("heading" in d["position"] for d in state(client,crews[0])["drones"].values())

def test_62_geographic_references(client):
    owner=create(client); crew=join(client,owner)
    tank=geo(client,owner,"Asset reference",pin())
    m=msg(client,owner,"Refer to marked asset",annotation_id=tank["id"])
    assert state(client,crew)["messages"][m["id"]]["context"]["annotation"]["geometry"]==pin()
    line=geo(client,owner,"Restricted line",{"type":"LineString","coordinates":[[73.9,18.56],[73.91,18.56]]},"Restricted area")
    assert state(client,crew)["annotations"][line["id"]]["geometry"]["type"]=="LineString"
    boundary=geo(client,owner,"Initial boundary",poly(),"Incident boundary")
    updated=geo(client,owner,"Updated boundary",poly(73.91),"Incident boundary",id=boundary["id"],version=1)
    assert state(client,crew)["annotations"][boundary["id"]]["version"]==2
    assert updated["geometry"]!=boundary["geometry"]
    stage=geo(client,crew,"Medical staging",pin(73.92),"Medical staging")
    assert stage["id"] in state(client,owner)["annotations"]
    a=geo(client,owner,"Team A search sector",poly(73.93),"Search sector")
    b=geo(client,owner,"Team B search sector",poly(73.95),"Search sector")
    assert len({a["id"],b["id"]})==2 and a["geometry"]!=b["geometry"]

def test_63_observations(client):
    owner=create(client); fire=join(client,owner,"Ground","Fire"); med=join(client,owner,"Medical","Medical")
    hazard=obs(client,fire,"Hazard observed",coordinates=[18.56,73.9])
    assert state(client,owner)["observations"][hazard["id"]]["context"]["coordinates"]==[18.56,73.9]
    person=geo(client,owner,"Sighting",pin())
    m=msg(client,owner,"Sighting at marked location",target="team:Medical",annotation_id=person["id"])
    assert m["id"] in state(client,med)["messages"]
    known=obs(client,fire,"Site knowledge: marked storage area",annotation_id=person["id"])
    assert known["id"] in state(client,med)["observations"]
    buf=io.BytesIO(); Image.new("RGB",(24,24),"orange").save(buf,format="PNG")
    upload=client.post(path(fire,"media"),headers=headers(fire),files={"file":("synthetic_exercise.png",buf.getvalue(),"image/png")})
    assert upload.status_code==200
    photo=obs(client,fire,"Ground view",media=upload.json()["id"])
    assert client.get(path(owner,"media/"+photo["media"]),headers=headers(owner)).content==buf.getvalue()
    flood=create(client,"Flood exercise")
    water=obs(client,flood,"Water level at marked reference",coordinates=[18.59,73.95])
    assert water["id"] in state(client,flood)["observations"]

def test_64_communication(client):
    owner=create(client); a=join(client,owner,"A","Fire"); b=join(client,owner,"B","Medical"); c=join(client,owner,"C","Fire")
    urgent=msg(client,owner,"Exercise alert",urgent=True)
    assert urgent["urgent"] and set(urgent["recipients"])=={a["me"],b["me"],c["me"]}
    for participant in (a,b,c): ok(client,participant,"message.ack",{"id":urgent["id"]})
    assert len(state(client,owner)["messages"][urgent["id"]]["ack"])==3
    private=msg(client,owner,"Direct observation",target=a["me"])
    assert private["id"] in state(client,a)["messages"] and private["id"] not in state(client,b)["messages"]
    group=msg(client,owner,"Fire team update",target="team:Fire")
    assert set(group["recipients"])=={a["me"],c["me"]}
    # 6.4.4: large visible urgent acknowledgement tested separately in browser.
    assert len(urgent["text"])<80
    # 6.4.5: offline receiver has no delivery evidence until explicitly connected/received.
    deferred=msg(client,owner,"Deferred update",target=b["me"])
    assert b["me"] not in deferred["delivered"]
    ok(client,b,"message.delivered",{"id":deferred["id"]}); ok(client,b,"message.ack",{"id":deferred["id"]})
    returned=state(client,owner)["messages"][deferred["id"]]
    assert returned["delivered"][b["me"]]<=returned["ack"][b["me"]]

def test_65_drone_requests(client):
    owner=create(client); crew=join(client,owner); med=join(client,owner,"Medical","Medical")
    ok(client,owner,"simulator.start")
    ok(client,crew,"request",{"text":"Inspect reference","coordinates":[18.56,73.9]})
    ok(client,crew,"request",{"text":"Watch crew","participant":crew["me"]})
    ok(client,med,"request",{"text":"Reinspect sighting","coordinates":[18.57,73.9]})
    pending=list(state(client,owner)["requests"].values())
    assert len(pending)==3 and all(r["status"]=="Requested" and r["drone"] is None for r in pending)
    assert any(r["participant"]==crew["me"] for r in pending)
    for request in pending:
        for status in ("Acknowledged","In progress","Completed"):
            ok(client,owner,"request.update",{"id":request["id"],"status":status,"drone":"drone-2"})
    assert all(r["status"]=="Completed" for r in state(client,med)["requests"].values())

def test_66_source_freshness(client):
    sim=DevelopmentSimulator(); st={"center":[18.56,73.9],"drones":{}}
    st["drones"]=sim.sample(st,100)
    assert freshness(100,True,True,t=100)=="Live"
    assert freshness(100,True,True,t=110)=="Delayed"
    assert freshness(100,True,True,t=120)=="Stale"
    assert freshness(100,False,True,t=120)=="Disconnected"
    assert freshness(None,True,False,t=120)=="Unavailable"
    # 6.6.2 freeze, independent clocks.
    st["drones"]["drone-1"]["mode"]="freeze"; st["drones"]=sim.sample(st,130)
    d=st["drones"]["drone-1"]
    assert freshness(d["frame_at"],True,True,t=130)=="Stale" and freshness(d["telemetry_at"],True,True,t=130)=="Live"
    st["drones"]["drone-1"]["mode"]="battery"; st["drones"]=sim.sample(st,133)
    assert st["drones"]["drone-1"]["warning"] and st["drones"]["drone-1"]["state"]=="Returning to dock"
    owner=create(client); crew=join(client,owner)
    ok(client,crew,"location",{"coordinates":[18.56,73.9],"simulated":True})
    loc=state(client,owner)["participants"][crew["me"]]["location"]
    assert freshness(loc["at"],True,True,t=loc["at"]+30)=="Stale"
    ok(client,crew,"location.unavailable")
    assert state(client,owner)["participants"][crew["me"]]["location"] is None

def test_67_lifecycle(client):
    owner=create(client); fire=join(client,owner,"Fire commander")
    geo(client,owner,"Restricted area",poly(),"Restricted area")
    obs(client,fire,"Current situation")
    utility=join(client,owner,"Utility","Hazmat / utility")
    late=join(client,owner,"Hazmat","Hazmat / utility")
    assert state(client,utility)["status"]=="active"
    assert state(client,late)["annotations"] and state(client,late)["observations"]
    successor=join(client,owner,"Day shift","Drone operations")
    ok(client,owner,"handover",{"text":"Priorities and hazards handed over","successor":successor["me"]})
    assert state(client,successor)["participants"][successor["me"]]["owner"]
    ok(client,utility,"leave")
    assert state(client,successor)["participants"][utility["me"]]["left_at"]
    ok(client,successor,"close")
    assert client.get(path(late,"snapshot"),headers=headers(late)).status_code==403
    assert client.post("/api/v1/join",json={"invitation":owner["invitation"],"name":"New","team":"Fire"}).status_code==403

def test_68_record_reconstruction(client):
    owner=create(client); med=join(client,owner,"Medical","Medical")
    spot=geo(client,owner,"Sighting",pin())
    sight=obs(client,owner,"Sighting confirmed",annotation_id=spot["id"])
    notification=msg(client,owner,"Sighting notification",target=med["me"],annotation_id=spot["id"])
    ok(client,med,"message.ack",{"id":notification["id"]})
    milestone=obs(client,med,"Help arrived",annotation_id=spot["id"])
    assert sight["at"]<=notification["at"]<=milestone["at"]
    order_seq=ok(client,owner,"message",{"text":"Exercise order","target":"all"})
    change_seq=ok(client,owner,"observation",{"text":"Exercise condition changed","coordinates":[18.56,73.9]})
    assert change_seq>order_seq
    ok(client,owner,"close")
    grant=client.post(path(owner,"review-access"),headers=headers(owner)).json()
    final=client.get(path(grant,"review"),headers=headers(grant)).json()
    historical=client.get(path(grant,"review")+"?at="+str(order_seq),headers=headers(grant)).json()
    assert historical["state"]["status"]=="active" and final["state"]["status"]=="closed"
    assert len(historical["state"]["observations"])<len(final["state"]["observations"])
    assert final["state"]["messages"][notification["id"]]["ack"][med["me"]]>=notification["at"]
    assert [e["seq"] for e in final["events"]]==list(range(1,final["seq"]+1))
