import networkx as nx
import asyncio
import math
import uvicorn
import random
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
#from asyncio import graph

app = FastAPI()
@app.get("/")
async def get_index():
    return FileResponse("visualization.html")

print ("Hello world")
G = nx.Graph()

# 1. Lista węzłów: (nazwa, x, y, rola)
nodes_config = [
    # --- STREFA PRODUKCJI (lewa strona) ---
    ("Slot_1", 0, 5, "output_slot"),
    ("Slot_2", 0, 15, "output_slot"),
    ("Slot_3", 0, 25, "output_slot"),

    # --- PARKINGI BLISKO SLOTÓW + ŁADOWARKA ---
    ("Parking_1", 8, 0, "parking"),
    ("Parking_2", 8, 10, "parking"),
    ("Parking_3", 8, 20, "parking"),
    ("Stacja_Ładowania", 8, 30, "charger"),

    # --- MAGISTRALA GŁÓWNA (skrzyżowania w 2 kolumnach) ---
    ("J_1", 16, 5, "junction"),
    ("J_2", 16, 15, "junction"),
    ("J_3", 16, 25, "junction"),
    ("J_4", 30, 5, "junction"),
    ("J_5", 30, 15, "junction"),
    ("J_6", 30, 25, "junction"),

    # --- 6 CENTRÓW LOGISTYCZNYCH (prawa strona) ---
    ("Centrum_1", 44, 0, "logistics_center"),
    ("Centrum_2", 44, 6, "logistics_center"),
    ("Centrum_3", 44, 12, "logistics_center"),
    ("Centrum_4", 44, 18, "logistics_center"),
    ("Centrum_5", 44, 24, "logistics_center"),
    ("Centrum_6", 44, 30, "logistics_center"),
]

for name, x, y, role in nodes_config:
    G.add_node(name, x=x, y=y, role=role)

# 2. Krawędzie (waga obliczona automatycznie z odległości Euklidesowej)
edges_list = [
    # Połączenia slotów z magistralą
    ("Slot_1", "J_1"),
    ("Slot_2", "J_2"),
    ("Slot_3", "J_3"),

    # Połączenia parkingów i ładowarki z lewą kolumną skrzyżowań
    ("Parking_1", "J_1"),
    ("Parking_2", "J_1"),
    ("Parking_2", "J_2"),
    ("Parking_3", "J_2"),
    ("Parking_3", "J_3"),
    ("Stacja_Ładowania", "J_3"),

    # Pionowe połączenia lewej kolumny skrzyżowań
    ("J_1", "J_2"),
    ("J_2", "J_3"),

    # Poziome połączenia między lewą a prawą kolumną (pętla ruchu!)
    ("J_1", "J_4"),
    ("J_2", "J_5"),
    ("J_3", "J_6"),

    # Pionowe połączenia prawej kolumny skrzyżowań
    ("J_4", "J_5"),
    ("J_5", "J_6"),

    # Połączenia prawej kolumny z 6 centrami logistycznymi
    ("J_4", "Centrum_1"),
    ("J_4", "Centrum_2"),
    ("J_5", "Centrum_3"),
    ("J_5", "Centrum_4"),
    ("J_6", "Centrum_5"),
    ("J_6", "Centrum_6"),
]

for u, v in edges_list:
    dist = math.hypot(G.nodes[v]['x'] - G.nodes[u]['x'], G.nodes[v]['y'] - G.nodes[u]['y'])
    G.add_edge(u, v, weight=round(dist, 1))

@app.get("/api/graph")
async def getGraph():
    nodes = [
        {
            "id": nodeID,
            "x": attrs["x"],
            "y": attrs["y"],
            "role": attrs.get("role", "junction")
        }
        for nodeID, attrs in G.nodes(data=True)
    ]
    edges = [
        {
            "from": u,
            "to": v,
            "weight": attrs.get("weight", 1)
        }
        for u, v, attrs in G.edges(data=True)
    ]
    return {"nodes": nodes, "edges": edges}

print(G.nodes(data=True))
print(G.edges(data=True))

class AGV:
    def __init__(self, agvID, currentNode, G, status="idle", battery=None):
        self.agvID = agvID
        self.currentNode = currentNode
        self.nextNode = None
        self.x = G.nodes[currentNode]['x']
        self.y = G.nodes[currentNode]['y']
        self.status = status
        self.path = []
        self.battery = battery if battery is not None else random.randint(45,100)
        self.activeTask = None
        self.currentTarget = None
        self.isVacating = False
    def print_info(self):
        print(f"AGV: {self.agvID} is located in node: {self.currentNode}, coordinates: ({self.x:.1f}, {self.y:.1f}). AGV status: {self.status}. AGV battery: {self.battery})")
class Task:
    def __init__(self, taskID, startNode, targetNode, assignedAGV = "AUTO"):
        self.taskID = taskID
        self.startNode = startNode
        self.targetNode = targetNode
        self.assignedAGV = assignedAGV

def calculateDistance(x,y,targetX, targetY, velocity):
    dx = targetX -x 
    dy = targetY - y
    distance = math.sqrt((targetX - x)**2 + (targetY - y)**2)
    if distance <= velocity:
        return targetX, targetY
    else:
        newX = x + (dx/distance)*velocity
        newY = y + (dy/distance)*velocity
        return newX, newY

SAFE_GAP = 5.0  #minimalny odstęp w jednostkach grafu przed slotem/centrum lub za innym AGV
JUNCTION_GAP = 3.5  #odległość od środka skrzyżowania, na której wózek zatrzymuje się przed wjazdem

def canStepForward(agv, u, v, targetX, targetY, graph, lockedNodes, activeEdges, fleet):
    distToV = math.hypot(targetX - agv.x, targetY - agv.y)
    v_role = graph.nodes[v].get("role")

    #jeśli AGV zbliza się do slotu lub centrum, a środek węzła v jest zajęty przez inny AGV:
    #zatrzymujemy się w kolejce dokładnie SAFE_GAP przed punktem v!
    if v_role in ("output_slot", "logistics_center"):
        occupantsV = [a_id for a_id in lockedNodes.get(v, []) if a_id != agv.agvID]
        if occupantsV and distToV <= SAFE_GAP:
            return False

    #skrzyżowanie (junction): maksymalnie 2 AGV na skrzyżowaniu + zasada prawej ręki przy granicy JUNCTION_GAP
    elif v_role == "junction":
        alreadyInside = agv.agvID in lockedNodes.get(v, [])
        if not alreadyInside and distToV <= JUNCTION_GAP:
            occupantsV = [a_id for a_id in lockedNodes.get(v, []) if a_id != agv.agvID]
            if len(occupantsV) >= 2:
                return False
            if hasVehicleOnRight(agv, u, v, graph, activeEdges, fleet):
                return False

    #jeśli na tej samej krawędzi (u, v) przed nami jedzie inny AGV w tym samym kierunku,
    #zachowujemy odstęp co najmniej SAFE_GAP między wózkami:
    if fleet:
        for other in fleet:
            if other.agvID == agv.agvID:
                continue
            if other.agvID in activeEdges.get((u, v), []):
                otherDistToV = math.hypot(targetX - other.x, targetY - other.y)
                # Sprawdzamy, czy 'other' jest bliżej celu v niż nasz wózek
                if otherDistToV < distToV:
                    gapBetween = math.hypot(other.x - agv.x, other.y - agv.y)
                    if gapBetween <= SAFE_GAP:
                        return False

    return True
    
def getNodeCapacity(graph, nodeID):
    role = graph.nodes[nodeID].get("role", "junction")
    if(role == "charger"):
        return 10
    elif role in ("output_slot", "logistics_center"):
        return 1
    else:
        return 2 # parkings juntcions

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)

 