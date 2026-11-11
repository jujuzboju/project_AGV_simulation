import networkx as nx
import asyncio
import math
import uvicorn
<<<<<<< HEAD
import random
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
#from asyncio import graph
=======
from fastapi import FastAPI
from fastapi.responses import FileResponse
>>>>>>> 7b946156783e4e1dc0f3ae7b432bdc32179dd40a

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

<<<<<<< HEAD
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

=======
>>>>>>> 7b946156783e4e1dc0f3ae7b432bdc32179dd40a
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)

 