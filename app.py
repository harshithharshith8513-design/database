import sqlite3
import mysql.connector
from mysql.connector import Error
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Airline Operations & Flight Delay Intelligence", layout="wide")

MYSQL_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "Harshith@20",
    "database": "airline_ops_db",
}

SQLITE_DB = "airline_operations.db"

CARRIERS = {
    "AI": ("Air India", "DEL", "Airbus A320neo"),
    "6E": ("IndiGo", "BLR", "Airbus A321neo"),
    "QP": ("Akasa Air", "BOM", "Boeing 737 MAX"),
    "SG": ("SpiceJet", "DEL", "Boeing 737-800"),
    "UK": ("Vistara", "DEL", "Airbus A320neo"),
}

COLS = ["Flight_ID", "Code", "Airline", "Hub", "Fleet", "Dep_Hour", "Dep_Delay", "Arr_Delay", "Load_%", "Fuel_Tons"]


def get_connection(db_type):
    if db_type == "SQLite":
        conn = sqlite3.connect(SQLITE_DB)
        return conn, conn.cursor()
    init_conn = mysql.connector.connect(
        host=MYSQL_CONFIG["host"], user=MYSQL_CONFIG["user"], password=MYSQL_CONFIG["password"]
    )
    init_cur = init_conn.cursor()
    init_cur.execute(f"CREATE DATABASE IF NOT EXISTS {MYSQL_CONFIG['database']}")
    init_cur.close()
    init_conn.close()
    conn = mysql.connector.connect(**MYSQL_CONFIG)
    return conn, conn.cursor()


def ensure_tables(db_type):
    conn, cursor = None, None
    try:
        conn, cursor = get_connection(db_type)
        ph = "?" if db_type == "SQLite" else "%s"
        if db_type == "SQLite":
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS carriers (
                    carrier_code TEXT PRIMARY KEY,
                    airline_carrier TEXT,
                    hub_airport TEXT,
                    fleet_type TEXT
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS flight_telemetry (
                    flight_id INTEGER PRIMARY KEY,
                    carrier_code TEXT,
                    scheduled_dep_hour INTEGER,
                    dep_delay REAL,
                    arr_delay REAL,
                    passenger_load_factor REAL,
                    fuel_burn_tons REAL,
                    FOREIGN KEY (carrier_code) REFERENCES carriers(carrier_code)
                )
            """)
        else:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS carriers (
                    carrier_code VARCHAR(10) PRIMARY KEY,
                    airline_carrier VARCHAR(50),
                    hub_airport VARCHAR(10),
                    fleet_type VARCHAR(50)
                )
            """)
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS flight_telemetry (
                    flight_id INT PRIMARY KEY,
                    carrier_code VARCHAR(10),
                    scheduled_dep_hour INT,
                    dep_delay DECIMAL(6, 2),
                    arr_delay DECIMAL(6, 2),
                    passenger_load_factor DECIMAL(5, 2),
                    fuel_burn_tons DECIMAL(6, 2),
                    FOREIGN KEY (carrier_code) REFERENCES carriers(carrier_code)
                )
            """)
        cursor.execute("SELECT COUNT(*) FROM carriers")
        if cursor.fetchone()[0] == 0:
            rows = [(k, v[0], v[1], v[2]) for k, v in CARRIERS.items()]
            cursor.executemany(f"INSERT INTO carriers VALUES ({ph}, {ph}, {ph}, {ph})", rows)
        conn.commit()
    except Exception as e:
        if conn:
            conn.rollback()
        raise e
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def insert_flight(db_type, record):
    conn, cursor = None, None
    try:
        conn, cursor = get_connection(db_type)
        ph = "?" if db_type == "SQLite" else "%s"
        sql = f"INSERT INTO flight_telemetry VALUES ({ph}, {ph}, {ph}, {ph}, {ph}, {ph}, {ph})"
        cursor.execute(sql, record)
        conn.commit()
        return True, f"Flight ID {record[0]} inserted successfully into {db_type}."
    except Exception as e:
        if conn:
            conn.rollback()
        return False, f"Insert failed: {e}"
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def fetch_flights(db_type, airline_filter="All", min_dep_delay=None, search_id=None):
    conn, cursor = None, None
    try:
        conn, cursor = get_connection(db_type)
        ph = "?" if db_type == "SQLite" else "%s"
        query = """
            SELECT f.flight_id, c.carrier_code, c.airline_carrier, c.hub_airport, c.fleet_type,
                   f.scheduled_dep_hour, f.dep_delay, f.arr_delay,
                   f.passenger_load_factor, f.fuel_burn_tons
            FROM flight_telemetry f
            INNER JOIN carriers c ON f.carrier_code = c.carrier_code
            WHERE 1=1
        """
        params = []
        if airline_filter != "All":
            query += f" AND c.airline_carrier = {ph}"
            params.append(airline_filter)
        if min_dep_delay is not None:
            query += f" AND f.dep_delay >= {ph}"
            params.append(min_dep_delay)
        if search_id:
            query += f" AND f.flight_id = {ph}"
            params.append(int(search_id))
        query += " ORDER BY f.flight_id ASC"
        cursor.execute(query, tuple(params))
        return cursor.fetchall()
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def fetch_carrier_summary(db_type):
    conn, cursor = None, None
    try:
        conn, cursor = get_connection(db_type)
        cursor.execute("""
            SELECT c.airline_carrier, c.hub_airport, COUNT(f.flight_id),
                   ROUND(AVG(f.dep_delay), 2), ROUND(AVG(f.passenger_load_factor), 1), ROUND(SUM(f.fuel_burn_tons), 2)
            FROM carriers c
            LEFT JOIN flight_telemetry f ON c.carrier_code = f.carrier_code
            GROUP BY c.airline_carrier, c.hub_airport
        """)
        return cursor.fetchall()
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def update_flight(db_type, flight_id, carrier_code, dep_hour, dep_delay, arr_delay, load_factor, fuel_burn):
    conn, cursor = None, None
    try:
        conn, cursor = get_connection(db_type)
        ph = "?" if db_type == "SQLite" else "%s"
        sql = f"""
            UPDATE flight_telemetry
            SET carrier_code = {ph}, scheduled_dep_hour = {ph}, dep_delay = {ph},
                arr_delay = {ph}, passenger_load_factor = {ph}, fuel_burn_tons = {ph}
            WHERE flight_id = {ph}
        """
        cursor.execute(sql, (carrier_code, dep_hour, dep_delay, arr_delay, load_factor, fuel_burn, flight_id))
        conn.commit()
        if cursor.rowcount > 0:
            return True, f"Flight ID {flight_id} updated successfully."
        return False, f"No record found with Flight ID {flight_id}."
    except Exception as e:
        if conn:
            conn.rollback()
        return False, f"Update failed: {e}"
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


def delete_flight(db_type, flight_id):
    conn, cursor = None, None
    try:
        conn, cursor = get_connection(db_type)
        ph = "?" if db_type == "SQLite" else "%s"
        cursor.execute(f"DELETE FROM flight_telemetry WHERE flight_id = {ph}", (flight_id,))
        conn.commit()
        if cursor.rowcount > 0:
            return True, f"Flight ID {flight_id} deleted successfully."
        return False, f"Flight ID {flight_id} not found."
    except Exception as e:
        if conn:
            conn.rollback()
        return False, f"Delete failed: {e}"
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()


st.title("Airline Operations & Flight Delay Intelligence")
st.caption("Interactive CRUD & Relational Telemetry Management System (Streamlit + DB-API)")

col_db, col_status = st.columns([3, 1])
with col_db:
    db_choice = st.radio("Select Database Engine", ["SQLite", "MySQL"], horizontal=True)

try:
    ensure_tables(db_choice)
    with col_status:
        st.success(f"Connected: {db_choice}")
except Exception as err:
    with col_status:
        st.error("Connection Failed")
    st.error(f"Could not connect to {db_choice}: {err}")
    st.stop()

nav = st.segmented_control("Navigation", ["Create", "Read", "Update", "Delete"], default="Read")
st.divider()

if nav == "Create":
    st.subheader("Add New Flight Telemetry Record")
    with st.form("create_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        flight_id = c1.number_input("Flight ID", min_value=1, step=1, value=1152)
        carrier_code = c2.selectbox(
            "Airline Carrier",
            options=list(CARRIERS.keys()),
            format_func=lambda x: f"{x} - {CARRIERS[x][0]} ({CARRIERS[x][1]})",
        )
        dep_hour = c3.slider("Scheduled Departure Hour (24-hr)", 0, 23, 14)

        c4, c5, c6, c7 = st.columns(4)
        dep_delay = c4.number_input("Departure Delay (mins)", value=0.0, step=1.0)
        arr_delay = c5.number_input("Arrival Delay (mins)", value=0.0, step=1.0)
        load_factor = c6.number_input("Passenger Load Factor (%)", min_value=0.0, max_value=100.0, value=82.5, step=0.5)
        fuel_burn = c7.number_input("Fuel Burn (Tons)", min_value=0.1, value=5.20, step=0.1)

        submitted = st.form_submit_button("Insert Record", type="primary")
        if submitted:
            if load_factor <= 0 or fuel_burn <= 0:
                st.warning("Passenger Load Factor and Fuel Burn must be greater than 0.")
            else:
                ok, msg = insert_flight(
                    db_choice,
                    (int(flight_id), carrier_code, int(dep_hour), float(dep_delay), float(arr_delay), float(load_factor), float(fuel_burn)),
                )
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

elif nav == "Read":
    st.subheader("Flight Telemetry Records & Conditional Search")
    f1, f2, f3 = st.columns(3)
    airline_names = ["All"] + [v[0] for v in CARRIERS.values()]
    selected_airline = f1.selectbox("Filter by Airline", airline_names)
    min_delay = f2.number_input("Minimum Departure Delay (mins)", value=-60.0, step=5.0)
    search_id = f3.text_input("Search by Flight ID (exact)", placeholder="e.g. 1001")

    if search_id and not search_id.isdigit():
        st.warning("Flight ID must be numeric.")
    else:
        rows = fetch_flights(db_choice, selected_airline, min_delay, search_id if search_id else None)
        if rows:
            st.write(f"Showing **{len(rows)}** matching record(s) from **{db_choice}**:")
            st.dataframe(pd.DataFrame(rows, columns=COLS), use_container_width=True, hide_index=True)
        else:
            st.info("No flight records found matching your criteria.")

    st.subheader("Carrier-Wise Operational Summary (LEFT JOIN + GROUP BY)")
    summary_rows = fetch_carrier_summary(db_choice)
    st.dataframe(
        pd.DataFrame(summary_rows, columns=["Airline", "Hub", "Total_Flights", "Avg_Dep_Delay", "Avg_Load_%", "Total_Fuel_Tons"]),
        use_container_width=True,
        hide_index=True,
    )

elif nav == "Update":
    st.subheader("Modify Existing Flight Record")
    all_rows = fetch_flights(db_choice)
    if not all_rows:
        st.info("No records available to update.")
    else:
        record_map = {r[0]: r for r in all_rows}
        selected_id = st.selectbox(
            "Select Flight ID to Update",
            options=list(record_map.keys()),
            format_func=lambda fid: f"Flight {fid} — {record_map[fid][2]} (DepHr: {record_map[fid][5]}h)",
        )
        rec = record_map[selected_id]

        with st.form("update_form"):
            u1, u2 = st.columns(2)
            new_carrier = u1.selectbox(
                "Airline Carrier",
                options=list(CARRIERS.keys()),
                index=list(CARRIERS.keys()).index(rec[1]),
                format_func=lambda x: f"{x} - {CARRIERS[x][0]}",
            )
            new_dep_hour = u2.slider("Scheduled Departure Hour (24-hr)", 0, 23, int(rec[5]))

            u3, u4, u5, u6 = st.columns(4)
            new_dep_delay = u3.number_input("Departure Delay (mins)", value=float(rec[6]), step=1.0)
            new_arr_delay = u4.number_input("Arrival Delay (mins)", value=float(rec[7]), step=1.0)
            new_load = u5.number_input("Passenger Load Factor (%)", min_value=0.0, max_value=100.0, value=float(rec[8]), step=0.5)
            new_fuel = u6.number_input("Fuel Burn (Tons)", min_value=0.1, value=float(rec[9]), step=0.1)

            if st.form_submit_button("Update Record", type="primary"):
                ok, msg = update_flight(
                    db_choice, int(selected_id), new_carrier, int(new_dep_hour),
                    float(new_dep_delay), float(new_arr_delay), float(new_load), float(new_fuel)
                )
                if ok:
                    st.success(msg)
                else:
                    st.error(msg)

elif nav == "Delete":
    st.subheader("Remove Flight Telemetry Record")
    all_rows = fetch_flights(db_choice)
    if not all_rows:
        st.info("No records available to delete.")
    else:
        record_map = {r[0]: r for r in all_rows}
        del_id = st.selectbox(
            "Select Flight ID to Delete",
            options=list(record_map.keys()),
            format_func=lambda fid: f"Flight {fid} — {record_map[fid][2]} | DepDelay: {record_map[fid][6]}m | Load: {record_map[fid][8]}%",
        )
        rec = record_map[del_id]
        st.dataframe(pd.DataFrame([rec], columns=COLS), use_container_width=True, hide_index=True)

        confirm = st.checkbox(f"I confirm that I want to permanently delete Flight ID {del_id}.")
        if st.button("Delete Record", type="primary", disabled=not confirm):
            ok, msg = delete_flight(db_choice, int(del_id))
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)
