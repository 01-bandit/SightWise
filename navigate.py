import os
import time
import math
import sqlite3
import serial
import pynmea2
import osmnx as ox
import networkx as nx
from shapely.geometry import Point

# Paths
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GRAPH_PATH = os.path.join(BASE_DIR, "data", "islamabad.graphml")
DB_PATH = os.path.join(BASE_DIR, "data", "islamabad_map.db")

print("Loading Islamabad road graph... (this takes a few seconds)")
G = ox.load_graphml(GRAPH_PATH)

def haversine(lat1, lon1, lat2, lon2):
    R = 6371000
    dLat, dLon = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dLat / 2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dLon / 2)**2
    return R * (2 * math.asin(math.sqrt(a)))

def calculate_bearing(lat1, lon1, lat2, lon2):
    dLon = math.radians(lon2 - lon1)
    y = math.sin(dLon) * math.cos(math.radians(lat2))
    x = math.cos(math.radians(lat1)) * math.sin(math.radians(lat2)) - math.sin(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.cos(dLon)
    bearing = math.atan2(y, x)
    return (math.degrees(bearing) + 360) % 360

def get_turn_direction(b1, b2):
    diff = (b2 - b1 + 360) % 360
    if diff < 20 or diff > 340:
        return "Continue straight"
    elif 20 <= diff < 160:
        return "Turn RIGHT"
    elif 160 <= diff <= 200:
        return "Make a U-TURN"
    else:
        return "Turn LEFT"

def get_live_gps_coord():
    """Reads raw GPS serial stream until a valid fix is received."""
    try:
        ser = serial.Serial("/dev/serial0", baudrate=9600, timeout=1)
        start_time = time.time()
        while time.time() - start_time < 5:
            line = ser.readline().decode('ascii', errors='replace').strip()
            if line.startswith('$GNGGA') or line.startswith('$GPGGA') or line.startswith('$GPRMC'):
                msg = pynmea2.parse(line)
                if getattr(msg, 'latitude', 0) != 0 and getattr(msg, 'longitude', 0) != 0:
                    ser.close()
                    return msg.latitude, msg.longitude
        ser.close()
    except Exception as e:
        print(f"GPS Read Error: {e}")
    return None, None

def search_destination(query):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT name, sector, lat, lon FROM elements
        WHERE name LIKE ? LIMIT 1
    ''', (f"%{query}%",))
    res = cursor.fetchone()
    conn.close()
    return res

def start_navigation(dest_lat, dest_lon, dest_name):
    print(f"\n--- Navigating to {dest_name} ---")
    
    while True:
        curr_lat, curr_lon = get_live_gps_coord()
        
        if curr_lat is None:
            print("Searching for GPS signal... retrying in 10s")
            time.sleep(10)
            continue

        dist_to_dest = haversine(curr_lat, curr_lon, dest_lat, dest_lon)
        print("\n" + "=" * 50)
        print(f"📍 CURRENT COORDS : {curr_lat:.6f}, {curr_lon:.6f}")
        print(f"🎯 DESTINATION    : {dest_name} ({int(dist_to_dest)}m away)")

        if dist_to_dest <= 30:
            print("🎉 YOU HAVE ARRIVED AT YOUR DESTINATION!")
            print("=" * 50)
            break

        # Calculate graph nodes
        orig_node = ox.distance.nearest_nodes(G, curr_lon, curr_lat)
        dest_node = ox.distance.nearest_nodes(G, dest_lon, dest_lat)

        try:
            route = nx.shortest_path(G, orig_node, dest_node, weight='length')
        except nx.NetworkXNoPath:
            print("❌ No offline path found between current location and destination.")
            time.sleep(10)
            continue

        if len(route) > 1:
            # Immediate next step calculation
            next_node = route[1]
            n1_data = G.nodes[orig_node]
            n2_data = G.nodes[next_node]

            step_dist = haversine(curr_lat, curr_lon, n2_data['y'], n2_data['x'])
            b1 = calculate_bearing(curr_lat, curr_lon, n2_data['y'], n2_data['x'])
            
            road_name = "the road"
            edge_data = G.get_edge_data(orig_node, next_node)
            if edge_data and 0 in edge_data:
                road_name = edge_data[0].get('name', 'unnamed road')
                if isinstance(road_name, list):
                    road_name = road_name[0]

            if len(route) > 2:
                n3_data = G.nodes[route[2]]
                b2 = calculate_bearing(n2_data['y'], n2_data['x'], n3_data['y'], n3_data['x'])
                turn_cmd = get_turn_direction(b1, b2)
                print(f"🔊 INSTRUCTION   : In {int(step_dist)}m, {turn_cmd} onto {road_name}")
            else:
                print(f"🔊 INSTRUCTION   : Head straight on {road_name} for {int(step_dist)}m")

        print("=" * 50)
        print("Waiting 10 seconds for next GPS check...")
        time.sleep(10)

if __name__ == "__main__":
    target = input("Where do you want to go? (e.g., Faisal Mosque, G-11 Markaz): ").strip()
    match = search_destination(target)
    
    if match:
        name, sector, d_lat, d_lon = match
        full_dest = f"{name} ({sector})" if sector else name
        start_navigation(d_lat, d_lon, full_dest)
    else:
        print(f"Could not find '{target}' in offline database.")