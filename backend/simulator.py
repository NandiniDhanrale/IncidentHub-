"""Common adapter contract and synthetic development source, NOT an official integration."""
from typing import Protocol
from math import sin, cos
from .store import now

class SimulatorAdapter(Protocol):
    def sample(self, state: dict, timestamp: float) -> dict: ...

class DevelopmentSimulator:
    def sample(self, state, timestamp):
        center = state["center"]; result = {}
        for index, name in enumerate(("Survey 01", "Thermal 02")):
            key=f"drone-{index+1}"
            old=state.get("drones",{}).get(key,{})
            mode=old.get("mode","normal")
            tick=old.get("tick",0)+1
            row={**old,"id":key,"name":name,"mode":mode,"tick":tick,"connected":mode!="disconnect"}
            if mode=="disconnect":
                result[key]=row
                continue
            bearing=(tick*8+index*155)%360
            if mode not in ("stale","delay") or not old.get("position"):
                row["position"]={"lat":center[0]+.004*cos(bearing/57.3),"lng":center[1]+.004*sin(bearing/57.3),"heading":bearing,"at":timestamp}
            battery=12 if mode=="battery" else max(25, 91-tick//15)
            if mode not in ("stale","delay") or not old.get("telemetry"):
                fields={"battery":{"value":battery,"unit":"%"},"altitude":{"value":72+index*18,"unit":"m"}}
                if index==0: fields["ground_speed"]={"value":round(4+sin(tick),1),"unit":"m/s"}
                else: fields.update({"thermal_peak":{"value":round(61+sin(tick)*5,1),"unit":"°C"},"link_quality":{"value":"good","unit":""}})
                if tick>3: fields["wind_estimate"]={"value":7,"unit":"m/s"}
                row.update(telemetry=fields,telemetry_at=timestamp,state="Returning to dock" if battery<20 else "On station",warning="Low battery — view may end" if battery<20 else "")
            elif mode=="delay" and tick%4==0:
                row["telemetry_at"]=timestamp-8
                row["position"]={**row["position"],"at":timestamp-8}
            if mode!="freeze" or not old.get("frame"):
                row["frame"]=tick; row["frame_at"]=timestamp
            result[key]=row
        return result

def freshness(at, connected=True, available=True, t=None):
    if not available or at is None: return "Unavailable"
    if not connected: return "Disconnected"
    age=max(0,(now() if t is None else t)-at)
    return "Live" if age<=5 else "Delayed" if age<=15 else "Stale"
