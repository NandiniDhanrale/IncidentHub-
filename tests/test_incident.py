import os
import pytest
from fastapi.testclient import TestClient
from backend.main import app
from backend.simulator import freshness
import uuid
from PIL import Image
import io

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv("SQLITE_PATH",str(tmp_path/"test.db"))
    with TestClient(app) as c: yield c

def create(c,title="Test incident"):
    r=c.post("/api/v1/incidents",json={"title":title,"name":"Owner","center":[18.56,73.9]})
    assert r.status_code==200,r.text
    return r.json()
def join(c,s,name="Crew A",team="Fire"):
    r=c.post("/api/v1/join",json={"invitation":s["invitation"],"name":name,"team":team})
    assert r.status_code==200,r.text
    return r.json()
def headers(s): return {"Authorization":"Bearer "+s["token"]}
def path(s,tail): return f"/api/v1/incidents/{s['incident']}/{tail}"
def command(c,s,kind,data=None,key=None):
    return c.post(path(s,"command"),json={"kind":kind,"data":data or {},"command_id":key or uuid.uuid4().hex},headers=headers(s))
def snapshot(c,s):
    r=c.get(path(s,"snapshot"),headers=headers(s))
    assert r.status_code==200,r.text
    return r.json()

@pytest.mark.parametrize("at,conn,avail,expected",[(None,True,False,"Unavailable"),(100,False,True,"Disconnected"),(96,True,True,"Live"),(90,True,True,"Delayed"),(80,True,True,"Stale")])
def test_freshness(at,conn,avail,expected): assert freshness(at,conn,avail,t=100)==expected

def test_incident_isolation_and_close(client):
    owner=create(client); a=join(client,owner); b=create(client,"Other")
    assert client.get(path(b,"snapshot"),headers=headers(a)).status_code==403
    assert command(client,a,"close").status_code==403
    assert command(client,owner,"close").status_code==200
    assert client.get(path(a,"snapshot"),headers=headers(a)).status_code==403
    assert client.post("/api/v1/join",json={"invitation":owner["invitation"],"name":"Late","team":"Medical"}).status_code==403
    assert command(client,owner,"location",{"coordinates":[18.5,73.9]}).status_code==403
    assert client.get(path(owner,"review"),headers=headers(owner)).status_code==200

def test_geography_context_history(client):
    owner=create(client); crew=join(client,owner)
    assert command(client,crew,"location",{"coordinates":[18.561,73.901],"simulated":True}).status_code==200
    loc=snapshot(client,owner)["state"]["participants"][crew["me"]]["location"]
    assert command(client,crew,"location",{"coordinates":[18.561,73.901],"simulated":True}).status_code==200
    assert snapshot(client,owner)["state"]["participants"][crew["me"]]["location"]["movement_at"]==loc["movement_at"]
    geom={"type":"Polygon","coordinates":[[[73.9,18.5],[73.91,18.5],[73.91,18.51],[73.9,18.5]]]}
    r=command(client,owner,"annotation",{"title":"Boundary","category":"Incident boundary","geometry":geom})
    assert r.status_code==200,r.text
    before=r.json()["seq"]
    a=next(iter(snapshot(client,crew)["state"]["annotations"].values()))
    assert command(client,crew,"observation",{"text":"Hazard noted","annotation_id":a["id"]}).status_code==200
    geom2={"type":"Point","coordinates":[73.92,18.52]}
    assert command(client,owner,"annotation",{"id":a["id"],"version":1,"title":"New boundary","geometry":geom2}).status_code==200
    assert command(client,owner,"annotation",{"id":a["id"],"version":1,"title":"Conflict","geometry":geom2}).status_code==409
    assert command(client,owner,"close").status_code==200
    r=client.get(path(owner,"review")+"?at="+str(before),headers=headers(owner)).json()
    assert r["state"]["annotations"][a["id"]]["version"]==1
    r=client.get(path(owner,"review"),headers=headers(owner)).json()
    assert next(iter(r["state"]["observations"].values()))["context"]["annotation"]["version"]==1
    assert r["state"]["annotations"][a["id"]]["version"]==2

def test_private_delivery_group_and_idempotency(client):
    owner=create(client); a=join(client,owner,"A","Fire"); b=join(client,owner,"B","Medical"); c=join(client,owner,"C","Fire")
    key=uuid.uuid4().hex
    assert command(client,a,"message",{"text":"private", "target":b["me"]},key).status_code==200
    assert command(client,a,"message",{"text":"private", "target":b["me"]},key).json()["duplicate"]
    assert not snapshot(client,c)["state"]["messages"]
    assert not snapshot(client,owner)["state"]["messages"]
    m=next(iter(snapshot(client,b)["state"]["messages"].values()))
    assert command(client,c,"message.ack",{"id":m["id"]}).status_code==403
    assert command(client,b,"message.delivered",{"id":m["id"]}).status_code==200
    assert command(client,b,"message.ack",{"id":m["id"]}).status_code==200
    assert b["me"] in snapshot(client,a)["state"]["messages"][m["id"]]["ack"]
    assert command(client,a,"message",{"text":"team", "target":"team:Fire"}).status_code==200
    assert len(snapshot(client,c)["state"]["messages"])==1
    assert command(client,a,"message",{"text":"everyone", "target":"all","urgent":True}).status_code==200
    late=join(client,owner,"Late","Police")
    assert len(snapshot(client,late)["state"]["messages"])==1

def test_simulator_requests_and_media(client):
    owner=create(client); a=join(client,owner)
    assert command(client,a,"simulator.start").status_code==403
    assert command(client,owner,"simulator.start").status_code==200
    d=snapshot(client,a)["state"]["drones"]
    assert len(d)==2 and set(d["drone-1"]["telemetry"])!=set(d["drone-2"]["telemetry"])
    r=client.get(path(a,"frame/drone-1"),headers=headers(a))
    assert r.status_code==200 and r.content.startswith(b"\xff\xd8")
    assert command(client,owner,"simulator.mode",{"id":"drone-1","mode":"disconnect"}).status_code==200
    assert not snapshot(client,a)["state"]["drones"]["drone-1"]["connected"]
    assert command(client,a,"request",{"text":"Observe crew","participant":a["me"]}).status_code==200
    r=next(iter(snapshot(client,owner)["state"]["requests"].values()))
    for status in ["Acknowledged","In progress","Completed"]:
        assert command(client,owner,"request.update",{"id":r["id"],"status":status,"drone":"drone-2"}).status_code==200
    assert command(client,a,"request.update",{"id":r["id"],"status":"Completed"}).status_code==403
    im=Image.new("RGB",(5,5)); buf=io.BytesIO(); im.save(buf,format="PNG")
    m=client.post(path(a,"media"),files={"file":("sample.png",buf.getvalue(),"image/png")},headers=headers(a))
    assert m.status_code==200,m.text
    mid=m.json()["id"]
    assert client.get(path(owner,"media/"+mid),headers=headers(owner)).status_code==403
    assert command(client,a,"observation",{"text":"Image","media":mid}).status_code==200
    assert client.get(path(owner,"media/"+mid),headers=headers(owner)).content==buf.getvalue()

def test_websocket_and_revocation(client):
    owner=create(client); a=join(client,owner)
    origin={"origin":"http://localhost:5173"}
    with client.websocket_connect("/ws/incidents/"+a["incident"],headers=origin) as ws:
        ws.send_json({"token":a["token"]}); d=ws.receive_json()
        assert d["type"]=="snapshot" and d["state"]["participants"][a["me"]]["connected"]
        ws.send_json({"type":"heartbeat"})
        assert command(client,owner,"annotation",{"title":"Staging","category":"Medical staging","geometry":{"type":"Point","coordinates":[73.91,18.56]}}).status_code==200
        d=ws.receive_json()
        assert len(d["state"]["annotations"])==1
        ws.send_json({"type":"heartbeat"})
        assert command(client,owner,"close").status_code==200
        assert ws.receive_json()["type"]=="revoked"

def test_invitation_revocation(client):
    owner=create(client)
    assert command(client,owner,"invitation.revoke").status_code==200
    assert client.post("/api/v1/join",json={"invitation":owner["invitation"],"name":"Late","team":"Medical"}).status_code==403
    r=client.post(path(owner,"invite"),headers=headers(owner))
    assert r.status_code==200
    assert join(client,{**owner,"invitation":r.json()["invitation"]})

def test_handover_and_closed_ownership(client):
    owner=create(client); crew=join(client,owner,"New operator","Drone operations")
    outsider=join(client,owner,"External crew","Fire")
    assert command(client,outsider,"handover",{"text":"Bad transfer","successor":crew["me"]}).status_code==403
    assert command(client,owner,"handover",{"text":"Shift handover","successor":crew["me"]}).status_code==200
    assert command(client,owner,"close").status_code==403
    assert command(client,crew,"close").status_code==200
    assert client.get(path(owner,"review"),headers=headers(owner)).status_code==200
    assert client.get(path(outsider,"review"),headers=headers(outsider)).status_code==403

def test_ws_cross_incident_and_reconnect_revocation(client):
    owner=create(client); crew=join(client,owner); other=create(client,"Different incident")
    origin={"origin":"http://localhost:5173"}
    with client.websocket_connect("/ws/incidents/"+other["incident"],headers=origin) as ws:
        ws.send_json({"token":crew["token"]})
        assert ws.receive_json()["type"]=="revoked"
    assert command(client,owner,"close").status_code==200
    with client.websocket_connect("/ws/incidents/"+owner["incident"],headers=origin) as ws:
        ws.send_json({"token":crew["token"]})
        assert ws.receive_json()["type"]=="revoked"

def test_simulator_independent_source_clocks():
    from backend.simulator import DevelopmentSimulator
    sim=DevelopmentSimulator(); state={"center":[18.5,73.9],"drones":{}}
    state["drones"]=sim.sample(state,100)
    d=state["drones"]["drone-1"]
    d["mode"]="freeze"
    state["drones"]=sim.sample(state,130)
    d=state["drones"]["drone-1"]
    assert d["frame_at"]==100 and d["telemetry_at"]==130
    assert freshness(d["frame_at"],True,True,t=130)=="Stale"
    assert freshness(d["telemetry_at"],True,True,t=130)=="Live"
    d["mode"]="disconnect"
    state["drones"]=sim.sample(state,150)
    assert freshness(d["telemetry_at"],False,True,t=150)=="Disconnected"
    state["drones"]["drone-1"]["mode"]="normal"
    state["drones"]=sim.sample(state,151)
    assert state["drones"]["drone-1"]["telemetry_at"]==151

def test_separate_review_grant(client):
    owner=create(client); external=join(client,owner)
    assert client.post(path(owner,"review-access"),headers=headers(owner)).status_code==403
    assert command(client,owner,"close").status_code==200
    assert client.post(path(owner,"review-access"),headers=headers(external)).status_code==403
    r=client.post(path(owner,"review-access"),headers=headers(owner))
    assert r.status_code==200
    reviewer=r.json()
    assert client.get(path(reviewer,"review"),headers=headers(reviewer)).status_code==200
    assert command(client,reviewer,"message",{"text":"Forbidden","target":"all"}).status_code==403
    assert client.post(path(reviewer,"review-access"),headers=headers(reviewer)).status_code==403
