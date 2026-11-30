import math, sqlite3, networkx as nx

START = (33.6342, 72.9843)   # your real GPS fix
QUERY = "fast"

def dist(a, b, c, d):
    p = math.radians
    x = math.sin(p(c-a)/2)**2 + math.cos(p(a))*math.cos(p(c))*math.sin(p(d-b)/2)**2
    return 6371000 * 2 * math.asin(math.sqrt(x))

print("Loading graph (15s)...")
M = nx.read_graphml("data/islamabad.graphml")
G = nx.Graph()   # undirected = walkable both ways
pos = {}
for n, d in M.nodes(data=True):
    pos[n] = (float(d["y"]), float(d["x"]))
for u, v, d in M.edges(data=True):
    L = float(d["length"])
    if not G.has_edge(u, v) or G[u][v]["length"] > L:
        G.add_edge(u, v, length=L)

def nearest_node(lat, lon):
    return min(pos, key=lambda n: dist(lat, lon, *pos[n]))

rows = sqlite3.connect("data/islamabad_map.db").execute(
    "SELECT name, lat, lon FROM elements WHERE name LIKE ?", (f"%{QUERY}%",)).fetchall()
print("DB matches:", [r[0] for r in rows][:10])
name, dlat, dlon = min(rows, key=lambda r: dist(*START, r[1], r[2]))
print("Destination:", name, dlat, dlon)

a, b = nearest_node(*START), nearest_node(dlat, dlon)
path = nx.shortest_path(G, a, b, weight="length")
total = nx.shortest_path_length(G, a, b, weight="length")
print(f"Route found: {len(path)} nodes, {total:.0f} meters")
print("First 3 points:", [pos[n] for n in path[:3]])
