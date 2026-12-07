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

JUNCTION_APPROACH_DIST = 4.0  # jak blisko skrzyżowania musi być pojazd z prawej, żeby wymusić ustąpienie
def hasVehicleOnRight(agv, u, v, graph, activeEdges, fleet):
    #zasada prawej ręki dotyczy tylko wjazdu na skrzyżowanie
    if graph.nodes[v].get("role") != "junction" or not fleet:
        return False

    vx, vy = graph.nodes[v]["x"], graph.nodes[v]["y"]
    #wektor kierunku wózka (z u do v)
    dx = graph.nodes[v]["x"] - graph.nodes[u]["x"]
    dy = graph.nodes[v]["y"] - graph.nodes[u]["y"]

    #wektor w prawo w układzie canvasu (x w prawo, y w dół)
    rightX = -dy
    rightY = dx

    for neighbor in graph.neighbors(v):
        if neighbor == u:
            continue

        #wektor od skrzyżowania v do sąsiada po prawej stronie
        nx_vec = graph.nodes[neighbor]["x"] - graph.nodes[v]["x"]
        ny_vec = graph.nodes[neighbor]["y"] - graph.nodes[v]["y"]


        #sąsiad znajduje się po prawej stronie względem kierunku jazdy u -> v
        if rightX * nx_vec + rightY * ny_vec > 0.1:
            approaching_ids = activeEdges.get((neighbor, v), [])
            for other in fleet:
                if other.agvID != agv.agvID and other.agvID in approaching_ids:
                    otherDistToV = math.hypot(vx - other.x, vy - other.y)
                    #agv ustępuje tylko wtedy, gdy pojazd z prawej jest już blisko skrzyżowania v
                    if otherDistToV <= JUNCTION_APPROACH_DIST:
                        return True

    return False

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
    
async def moveAGV(agv, targetNode, velocity, graph, websocket, lockedNodes, activeEdges, fleet = None, reservedParkings = None):
    while agv.currentNode != targetNode:
        #wezly zajete przez inne wozki ponad limit pojemnosci
        blocked = [
            node for node, owner in lockedNodes.items()
            if node not in (agv.currentNode, targetNode)
            and agv.agvID not in owner
            and len(owner) >= getNodeCapacity(graph, node)
        ]
        availableNodes = [n for n in graph.nodes if n not in blocked or n== agv.currentNode or n== targetNode]
        tempGraph = graph.subgraph(availableNodes)
        try:
            path = nx.shortest_path(tempGraph, agv.currentNode, targetNode, weight='weight')
            nextNode = path[1]
            print(f"AGV: {agv.agvID} is moving from {agv.currentNode} to {targetNode} via path: {path}")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            print(f"AGV: {agv.agvID} is waiting to move on")
            await asyncio.sleep(0.05)
            continue
        u = agv.currentNode
        v = nextNode
        u_role = graph.nodes[u].get("role")
        v_role = graph.nodes[v].get("role")

        #wezly z dynamiczna kolejka przez wjazdem
        isDynamicZone = v_role in ("output_slot", "logistics_center", "junction")

        #jeśli celem jest parking i właśnie się zapełnił -> przełącz na inny wolny parking
        if not isDynamicZone:
            while True:
                nodeFull = (
                    agv.agvID not in lockedNodes.get(v, [])
                    and len(lockedNodes.get(v, [])) >= getNodeCapacity(graph, v)
                )
                if not nodeFull:
                    break

                if v == targetNode and v_role == "parking" and reservedParkings is not None:
                    new_parking = getNearestFreeParking(agv, graph, lockedNodes, reservedParkings)
                    if new_parking and new_parking != targetNode:
                        print(f"AGV: {agv.agvID} switching from full {targetNode} to {new_parking}")
                        targetNode = new_parking
                        break
                print(f"AGV: {agv.agvID} waiting before node {v} (occupied)")
                await asyncio.sleep(0.05)

            if targetNode != v and v == targetNode:
                continue

            nodeOccupants = lockedNodes.setdefault(nextNode, [])
            if agv.agvID not in nodeOccupants:
                nodeOccupants.append(agv.agvID)

        edgeOccupants = activeEdges.setdefault((u, v), [])
        if agv.agvID not in edgeOccupants:
            edgeOccupants.append(agv.agvID)

        agv.nextNode = nextNode
        u_X, u_Y = graph.nodes[u]["x"], graph.nodes[u]["y"]
        targetX = graph.nodes[nextNode]["x"]
        targetY = graph.nodes[nextNode]["y"]

        #pętla płynnego ruchu z kontrolą odstępu SAFE_GAP = 5.0
        while (agv.x, agv.y) != (targetX, targetY):
            if not canStepForward(agv, u, v, targetX, targetY, graph, lockedNodes, activeEdges, fleet):
                await asyncio.sleep(0.05)
                continue

            agv.x, agv.y = calculateDistance(agv.x, agv.y, targetX, targetY, velocity)

            #jeśli agv wyjechał z centrum i oddalił się o 1.5 jednostki od środka węxła to zwalniamy węxeł v
            if u_role in ("output_slot", "logistics_center", "junction"):
                distFromU = math.hypot(agv.x - u_X, agv.y - u_Y)
                if distFromU >= 1.5 and u in lockedNodes and agv.agvID in lockedNodes[u]:
                    lockedNodes[u].remove(agv.agvID)
                    if not lockedNodes[u]:
                        lockedNodes.pop(u, None)

            #po przekroczeniu progu SAFE_GAP wózek zajmuje środek węzła v i blokuje go dla innych wózków
            if isDynamicZone:
                entryRadius = SAFE_GAP if v_role in ("output_slot", "logistics_center") else JUNCTION_GAP
                distAfterStep = math.hypot(targetX - agv.x, targetY - agv.y)
                if distAfterStep < entryRadius:
                    nodeOccupants = lockedNodes.setdefault(nextNode, [])
                    if agv.agvID not in nodeOccupants:
                        nodeOccupants.append(agv.agvID)


            sent = await safeSendJson(websocket, {
                "AGV": agv.agvID,
                "CurrentNode": agv.currentNode,
                "NextNode": nextNode,
                "Coordinates": (agv.x, agv.y),
                "Status": agv.status,
                "Battery": agv.battery
            })
            if not sent:
                return
            await asyncio.sleep(0.05)

        agv.print_info()

        # #oczeikwanie na wolne miejsca w nextNode oraz na brak ruchu w przeciwną stroę
        # while True:
        #     nodeFull = (
        #         not isDynamicZone
        #         and agv.agvID not in lockedNodes.get(v, [])
        #         and len(lockedNodes.get(v, [])) >= getNodeCapacity(graph, v)
        #     )
        #     yieldRight = hasVehicleOnRight(agv, u, v, graph, activeEdges, fleet)

        #     if not nodeFull and not yieldRight:
        #         break

        #     if nodeFull:
        #         if v == targetNode and v_role == "parking" and reservedParkings is not None:
        #             new_parking = getNearestFreeParking(agv, graph, lockedNodes, reservedParkings)
        #             if new_parking and new_parking != targetNode:
        #                 print(f"AGV: {agv.agvID} switching from full {targetNode} to {new_parking}")
        #                 targetNode = new_parking
        #                 break
        #         print(f"AGV: {agv.agvID} waiting before node {v} (occupied)")
        #     elif yieldRight:
        #         print(f"AGV: {agv.agvID} yielding to the right at junction {v}")

        #     await asyncio.sleep(0.05)

        #     # Jeśli w trakcie czekania zmienił się cel (np. na inny parking), przeliczamy ścieżkę od nowa
        # if targetNode != v and nextNode != path[1]:
        #     continue

        # # Rejestrujemy wózek na krawędzi (u, v); jeśli to nie jest slot/centrum, od razu rezerwujemy węzeł v
        # if not isDynamicZone:
        #     nodeOccupants = lockedNodes.setdefault(nextNode, [])
        #     if agv.agvID not in nodeOccupants:
        #         nodeOccupants.append(agv.agvID)

        # edgeOccupants = activeEdges.setdefault((u, v), [])
        # if agv.agvID not in edgeOccupants:
        #     edgeOccupants.append(agv.agvID)

        # agv.nextNode = nextNode
        # targetX = graph.nodes[nextNode]["x"]
        # targetY = graph.nodes[nextNode]["y"]

        # uRole = graph.nodes[u].get("role")
        # u_X, u_Y = graph.nodes[u]["x"], graph.nodes[u]["y"]     

        

        # Zwolnienie kierunku (u, v) i węzła u
        if (u, v) in activeEdges and agv.agvID in activeEdges[(u, v)]:
            activeEdges[(u, v)].remove(agv.agvID)
            if not activeEdges[(u, v)]:
                activeEdges.pop((u, v), None)

        if u in lockedNodes and agv.agvID in lockedNodes[u]:
            lockedNodes[u].remove(agv.agvID)
            if not lockedNodes[u]:
                lockedNodes.pop(u, None)

        agv.currentNode = v
        agv.nextNode = None
        print(f"AGV: {agv.agvID} has reached node: {v}")

async def vacateNode(agv, graph, websocket, lockedNodes, activeEdges ={}):
    if getattr(agv, "isVacating", False):
        return
    agv.isVacating = True
    try: 
        for neighbor in graph.neighbors(agv.currentNode):
            if len(lockedNodes.get(neighbor,[]))<getNodeCapacity(graph, neighbor) and (agv.agvID not in lockedNodes.get(neighbor, [])):
                print(f"AGV: {agv.agvID} vacating node {agv.currentNode} -> moving to {neighbor}")
                await moveAGV(agv,neighbor, 0.25, graph, websocket, lockedNodes, activeEdges)
                return
        print(f"AGV: {agv.agvID} cannot vacate {agv.currentNode} - no free neighbor")
    finally:
        agv.isVacating = False

def getNodeCapacity(graph, nodeID):
    role = graph.nodes[nodeID].get("role", "junction")
    if(role == "charger"):
        return 10
    elif role in ("output_slot", "logistics_center"):
        return 1
    else:
        return 2 # parkings juntcions

def getNearestFreeParking(agv, graph, lockedNodes, reservedParkings):
    free_parkings = []
    for node, data in graph.nodes(data=True):
        if data.get("role") == "parking":
            # Liczymy ile wózków już stoi na tym parkingu + ile ma go zarezerwowanego
            standing = len(lockedNodes.get(node, []))
            reserved = sum(1 for a_id, p_node in reservedParkings.items() if p_node == node and a_id != agv.agvID)
            if standing + reserved < getNodeCapacity(graph, node):
                free_parkings.append(node)

    if not free_parkings:
        return None

    chosen = min(
        free_parkings,
        key=lambda node: nx.shortest_path_length(graph, agv.currentNode, node, weight="weight")
    )
    reservedParkings[agv.agvID] = chosen
    return chosen

async def processTask(agv, task, graph, websocket, lockedNodes, fleet, activeEdges, reservedParkings):
    reservedParkings.pop(agv.agvID, None)
    agv.status = "busy"
    agv.activeTask = task
    agv.currentTarget = task.startNode if agv.currentNode != task.startNode else task.targetNode
    print(f"Task: {task.taskID} for AGV: {agv.agvID}")

    if agv.currentNode != task.startNode:
        print(f"AGV: {agv.agvID} is moving to start task's node: {task.startNode}")
        await moveAGV(agv, task.startNode, 0.25, graph, websocket, lockedNodes, activeEdges, fleet)

    agv.currentTarget = task.targetNode
    print(f"AGV: {agv.agvID} transporitng task: {task.taskID} to target: {task.targetNode}")
    await moveAGV(agv, task.targetNode, 0.25, graph, websocket, lockedNodes, activeEdges, fleet)

    #rozladunek
    await asyncio.sleep(1.0)

    agv.status = "idle"
    #po rozładunku w centrum logistycznym agv zjeżdza na najbliższy wolny parking blisko slotów
    if graph.nodes[agv.currentNode].get("role") == "logistics_center":
        parking_node = getNearestFreeParking(agv, graph, lockedNodes, reservedParkings)
        if parking_node:
            print(f"AGV: {agv.agvID} returning from {agv.currentNode} to parking: {parking_node}")
            # Używamy asyncio.create_task, żeby w trakcie powrotu na parking wózek mógł od razu przejąć nowe zadanie!
            await moveAGV(agv, parking_node, 0.25, graph, websocket, lockedNodes, activeEdges, fleet, reservedParkings)
            reservedParkings.pop(agv.agvID, None)
    
    await websocket.send_json({
                        "AGV": agv.agvID, 
                        "CurrentNode": agv.currentNode, 
                        "NextNode": None,
                        "Coordinates": (agv.x, agv.y),
                        "Status": agv.status,
                        "Battery": agv.battery
                    })
    print(f" Task: {task.taskID} completed by AGV: {agv.agvID}")

    #czy inny wozek chce dotrzec do wezla
    # needsNode = any(
    #     other.agvID != agv.agvID
    #     and other.status == "busy"
    #     and (
    #         getattr(other, "currentTarget", None) == agv.currentNode
    #         or getattr(getattr(other, "activeTask", None), "targetNode", None) == agv.currentNode)
    #     for other in fleet
    # )
    # print("DEBUG vacate:", agv.agvID, "node:", agv.currentNode, "role:", graph.nodes[agv.currentNode].get("role"), "needsNode:", needsNode, "locked:", lockedNodes)
    # if needsNode and graph.nodes[agv.currentNode].get("role") == "station":
    #     await vacateNode(agv, graph, websocket, lockedNodes, activeEdges ={})
    # agv.currentTarget = None

def getNearestIdleAGV(fleet, startNode, graph):
    idleAGVs = [agv for agv in fleet if agv.status == "idle" and agv.battery >=30]
    if not idleAGVs:
        return None

    return min(
        idleAGVs,
        key = lambda agv: nx.shortest_path_length(graph, agv.currentNode, startNode, weight='weight')
    )

async def chargeAGV(agv, targetNode, graph, websocket, lockedNodes, activeEdges):
    agv.status = "charging"
    agv.isChargingAtStation = False
    await moveAGV(agv, targetNode, 0.25, graph, websocket, lockedNodes, activeEdges, fleet=None)
    if (targetNode == "Stacja_Ładowania" and agv.currentNode == "Stacja_Ładowania"):
        agv.isChargingAtStation = True
        while (agv.battery <100):
            await websocket.send_json({
                "AGV": agv.agvID, 
                "CurrentNode": agv.currentNode, 
                "NextNode": None,
                "Coordinates": (agv.x, agv.y),
                "Status": agv.status,
                "Battery": agv.battery
            })
            await asyncio.sleep(0.05)
            agv.battery = min(100, round(agv.battery +5, 1))
        agv.isChargingAtStation = False
        agv.status = "idle"
    await websocket.send_json({
        "AGV": agv.agvID, 
        "CurrentNode": agv.currentNode, 
        "NextNode": None,
        "Coordinates": (agv.x, agv.y),
        "Status": agv.status,
        "Battery": agv.battery
    })



async def safeSendJson(websocket: WebSocket, payload: dict)->bool:
    try:
        await websocket.send_json(payload)
        return True
    except (WebSocketDisconnect, RuntimeError):
        return False

async def batteryLoop(agv, websocket, graph, lockedNodes, activeEdges):
    while True:
        await asyncio.sleep(1.0)
        if agv.status == "idle" and agv.battery <=30:
            agv.status = "charging"
            sent = await safeSendJson(websocket, {
                "AGV": agv.agvID,
                "CurrentNode": agv.currentNode,
                "NextNode": None,
                "Coordinates": (agv.x, agv.y),
                "Status": agv.status,
                "Battery": agv.battery
            })
            if not sent:
                return
            asyncio.create_task(chargeAGV(agv, "Stacja_Ładowania", G, websocket, lockedNodes, activeEdges))

        await asyncio.sleep(1.0)

        if not getattr(agv, "isChargingAtStation", False):
            lower = 1
            agv.battery = max(0.0, round(agv.battery - lower, 1))
            sent = await safeSendJson(websocket, {
                            "AGV": agv.agvID,
                            "CurrentNode": agv.currentNode,
                            "NextNode": agv.nextNode,
                            "Coordinates": (agv.x, agv.y),
                            "Status": agv.status,
                            "Battery": agv.battery
            })
            if not sent:
                return

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    await websocket.send_json({"Status": "Start AGV simulation"})

    fleet = [
            AGV("AGV_1", "Parking_1", G),
            AGV("AGV_2", "Parking_2", G),
            AGV("AGV_3", "Parking_3", G),
            AGV("AGV_4", "J_1", G)
        ]
    
    lockedNodes = {}
    for agv in fleet:
        if agv.currentNode in lockedNodes:
            raise ValueError(f"Node {agv.currentNode} is already occupied by another AGV.")
        lockedNodes[agv.currentNode] = [agv.agvID]
    activeEdges = {}
    reservedParkings = {}
    bgTasks = []
    for agv in fleet:
        bgTasks.append(asyncio.create_task(batteryLoop(agv, websocket, G, lockedNodes, activeEdges)))
    print(lockedNodes)

    for agv in fleet:
        await websocket.send_json({
            "AGV": agv.agvID,
            "CurrentNode": agv.currentNode,
            "NextNode": None,
            "Coordinates": (agv.x, agv.y),
            "Status": agv.status,
            "Battery": agv.battery
        })

    taskQueue = [
        Task("Task_1", "Slot_1", "Centrum_1"),
        Task("Task_2", "Slot_2", "Centrum_1"),
        Task("Task_3", "Slot_3", "Centrum_2"),
        Task("Task_4", "Slot_1", "Centrum_3"),
    ]

    try:
        taskID_counter = len(taskQueue) + 1
        while True:
            for task in list(taskQueue):
                agv = None
                if task.assignedAGV == "AUTO":
                    agv = getNearestIdleAGV(fleet, task.startNode, G)
                else:
                    for a in fleet:
                        if a.agvID == task.assignedAGV and a.status == "idle" and a.battery >= 30:
                            agv = a
                            break
                if agv is not None:
                    taskQueue.remove(task)
                    agv.status = "busy"
                    bgTasks.append(asyncio.create_task(processTask(agv, task, G, websocket, lockedNodes, fleet, activeEdges, reservedParkings)))

            try:
                data = await asyncio.wait_for(websocket.receive_json(), timeout=0.05)
                if data.get("action") == "add_task":
                    print(f"Odebrano zadanie: ",data)
                    new_task = Task(
                        f"Task_{taskID_counter}", 
                        data["startNode"], 
                        data["targetNode"], 
                        data.get("agv", "AUTO")
                    )
                    taskQueue.append(new_task)
                    taskID_counter += 1
                    await websocket.send_json({"Status": f"New task {new_task.taskID} added to the queue"})
            except asyncio.TimeoutError:
                pass
    except (WebSocketDisconnect, asyncio.CancelledError):
        print("WebSocket connection closed")
    finally:
        for t in bgTasks:
            if not t.done():
                t.cancel()
        if bgTasks:
            await asyncio.gather(*bgTasks, return_exceptions=True)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)

 