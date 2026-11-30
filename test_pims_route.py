import os
import math
import sqlite3
import serial
import pynmea2
import osmnx as ox
import networkx as nx

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
GRAPH_PATH = os.path.join(BASE_DIR, "data", "islamabad.graphml")
DB_PATH = os.path.join(BASE_DIR, "data", "islamabad_map.db")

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

def get_turn_instruction(b1, b2):
    diff = (b2 - b1 + 360) % 360
    if diff < 20 or diff > 340:
        return "Continue straight"
    elif 20 <= diff < 160:
        return "Turn RIGHT"
    elif 160 <= diff <= 200:
        return "Make a U-TURN"
    else:
        return "Turn LEFT"

def get_live_gps():
    print("Reading live location from GPS module...")
    try:
        ser = serial.Serial("/dev/serial0", baudrate=9600, timeout=1)
        for _ in range(30):
            line = ser.readline().decode('ascii', errors='replace').strip()
            if line.startswith('$GNGGA') or line.startswith('$GPGGA') or line.startswith('$GPRMC'):
                msg = pynmea2.parse(line)
                if getattr(msg, 'latitude', 0) != 0 and getattr(msg, 'longitude', 0) != 0:
                    ser.close()
                    return msg.latitude, msg.longitude
        ser.close()
    except Exception as e:
        print(f"Serial Error: {e}")
    return None, None

def get_pims_coords():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT name, lat, lon FROM elements
        WHERE name LIKE '%PIMS%' OR name LIKE '%Pakistan Institute of Medical Sciences%'
        LIMIT 1
    ''')
    res = cursor.fetchone()
    conn.close()
    
    if res:
        return res[0], res[1], res[2]
    # Fallback to precise PIMS Islamabad coordinates if tag is missing in SQLite
    return "PIMS Hospital Islamabad", 33.7027, 73.0560

def main():
    dest_name, dest_lat, dest_lon = get_pims_coords()
    
    curr_lat, curr_lon = get_live_gps()
    if not curr_lat:
        print("❌ Could not get valid GPS fix! Make sure the antenna is near a window.")
        return

    print(f"\n📍 Start Location : {curr_lat:.6f}, {curr_lon:.6f}")
    print(f"🎯 Target         : {dest_name} ({dest_lat:.6f}, {dest_lon:.6f})\n")

    print("Loading map graph and building route...")
    G = ox.load_graphml(GRAPH_PATH)

    orig_node = ox.distance.nearest_nodes(G, curr_lon, curr_lat)
    dest_node = ox.distance.nearest_nodes(G, dest_lon, dest_lat)

    try:
        route = nx.shortest_path(G, orig_node, dest_node, weight='length')
    except nx.NetworkXNoPath:
        print("❌ No path found on the offline graph.")
        return

    print("\n" + "="*60)
    print(f"🗺️  FULL PATHWAY TO {dest_name.upper()}")
    print("="*60)

    total_distance = 0
    step_number = 1

    for i in range(len(route) - 1):
        u = route[i]
        v = route[i + 1]

        u_data = G.nodes[u]
        v_data = G.nodes[v]

        seg_dist = haversine(u_data['y'], u_data['x'], v_data['y'], v_data['x'])
        total_distance += seg_dist

        # Get road/street name
        edge_data = G.get_edge_data(u, v)
        road_name = "Unnamed Road"
        if edge_data and 0 in edge_data:
            r_name = edge_data[0].get('name')
            if r_name:
                road_name = r_name[0] if isinstance(r_name, list) else r_name

        # Determine turn maneuver
        b1 = calculate_bearing(u_data['y'], u_data['x'], v_data['y'], v_data['x'])
        if i < len(route) - 2:
            w = route[i + 2]
            w_data = G.nodes[w]
            b2 = calculate_bearing(v_data['y'], v_data['x'], w_data['y'], w_data['x'])
            action = get_turn_instruction(b1, b2)
        else:
            action = "Arrive at destination"

        # Format distance output
        dist_str = f"{int(seg_dist)}m" if seg_dist < 1000 else f"{seg_dist/1000:.1f}km"

        print(f"Step {step_number:02d}: In {dist_str}, {action} on {road_name}")
        step_number += 1

    print("="*60)
    tot_str = f"{int(total_distance)}m" if total_distance < 1000 else f"{total_distance/1000:.2f}km"
    print(f"🏁 TOTAL DISTANCE: {tot_str}")
    print("="*60)

if __name__ == "__main__":
    main()