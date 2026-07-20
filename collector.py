#!/usr/bin/env python3
"""
Trieste Weather Collector
Fetches from Open-Meteo (forecast + marine + air quality) every 30 min.
No API key required.
"""

import json
import sqlite3
import urllib.request
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).parent
DB_PATH  = BASE_DIR / "weather.db"
CET      = timezone(timedelta(hours=1))   # Central European Time (Italy, no DST adjust needed — server uses UTC internally)

# Open-Meteo endpoints
LAT, LON = 45.6495, 13.7768              # Trieste city centre
MARINE_LAT, MARINE_LON = 45.4, 13.5     # Gulf of Trieste (open water)

FORECAST_URL = (
    "https://api.open-meteo.com/v1/forecast"
    f"?latitude={LAT}&longitude={LON}"
    "&current=temperature_2m,relative_humidity_2m,dew_point_2m,apparent_temperature,"
    "precipitation,rain,snowfall,weather_code,cloud_cover,pressure_msl,surface_pressure,"
    "wind_speed_10m,wind_direction_10m,wind_gusts_10m,wind_speed_80m,wind_direction_80m,"
    "uv_index,is_day"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,"
    "apparent_temperature_min,precipitation_sum,rain_sum,precipitation_probability_max,"
    "wind_speed_10m_max,wind_gusts_10m_max,wind_direction_10m_dominant,uv_index_max,sunrise,sunset"
    "&wind_speed_unit=ms"
    "&timezone=Europe%2FRome"
    "&forecast_days=7"
)

MARINE_URL = (
    "https://marine-api.open-meteo.com/v1/marine"
    f"?latitude={MARINE_LAT}&longitude={MARINE_LON}"
    "&current=sea_surface_temperature,wave_height,wave_direction,wave_period"
    "&timezone=Europe%2FRome"
)

AQI_URL = (
    "https://air-quality-api.open-meteo.com/v1/air-quality"
    f"?latitude={LAT}&longitude={LON}"
    "&current=pm10,pm2_5,european_aqi"
    "&timezone=Europe%2FRome"
)

# WMO weather code descriptions
WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Foggy", 48: "Icy fog",
    51: "Light drizzle", 53: "Moderate drizzle", 55: "Dense drizzle",
    61: "Slight rain", 63: "Moderate rain", 65: "Heavy rain",
    71: "Slight snow", 73: "Moderate snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Slight showers", 81: "Moderate showers", 82: "Violent showers",
    85: "Slight snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm w/ hail", 99: "Thunderstorm w/ heavy hail",
}

def wmo_desc(code):
    if code is None:
        return None
    return WMO_CODES.get(int(code), f"Code {code}")

def is_bora(wind_dir, wind_gust_ms):
    """Bora: NE/ENE wind 30–90°, gusts > 10 m/s."""
    if wind_dir is None or wind_gust_ms is None:
        return False
    return 20 <= wind_dir <= 100 and wind_gust_ms >= 10.0

def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "TriesteWeatherApp/1.0"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read())

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS weather_readings (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        collected_at    TEXT NOT NULL,
        temp            REAL,
        feels_like      REAL,
        humidity        INTEGER,
        dew_point       REAL,
        precip          REAL,
        rain            REAL,
        snowfall        REAL,
        weather_code    INTEGER,
        weather_desc    TEXT,
        cloud_cover     INTEGER,
        pressure_msl    REAL,
        wind_speed_10m  REAL,
        wind_dir_10m    INTEGER,
        wind_gust_10m   REAL,
        wind_speed_80m  REAL,
        wind_dir_80m    INTEGER,
        uv_index        REAL,
        is_day          INTEGER,
        bora            INTEGER,
        sea_temp        REAL,
        wave_height     REAL,
        wave_dir        INTEGER,
        wave_period     REAL,
        aqi             INTEGER,
        pm10            REAL,
        pm25            REAL
    );

    CREATE TABLE IF NOT EXISTS forecast_days (
        id                  INTEGER PRIMARY KEY AUTOINCREMENT,
        collected_at        TEXT NOT NULL,
        forecast_date       TEXT NOT NULL,
        weather_code        INTEGER,
        weather_desc        TEXT,
        temp_max            REAL,
        temp_min            REAL,
        feels_max           REAL,
        feels_min           REAL,
        precip_sum          REAL,
        rain_sum            REAL,
        precip_prob_max     INTEGER,
        wind_speed_max      REAL,
        wind_gust_max       REAL,
        wind_dir_dominant   INTEGER,
        uv_index_max        REAL,
        sunrise             TEXT,
        sunset              TEXT
    );
    """)
    conn.commit()
    return conn

def collect():
    now_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"[{now_utc}] Collecting Trieste weather...")

    # --- Forecast + current ---
    fc = fetch_json(FORECAST_URL)
    cur = fc.get("current", {})
    daily = fc.get("daily", {})

    wind_dir = cur.get("wind_direction_10m")
    wind_gust = cur.get("wind_gusts_10m")

    row = {
        "collected_at":   now_utc,
        "temp":           cur.get("temperature_2m"),
        "feels_like":     cur.get("apparent_temperature"),
        "humidity":       cur.get("relative_humidity_2m"),
        "dew_point":      cur.get("dew_point_2m"),
        "precip":         cur.get("precipitation"),
        "rain":           cur.get("rain"),
        "snowfall":       cur.get("snowfall"),
        "weather_code":   cur.get("weather_code"),
        "weather_desc":   wmo_desc(cur.get("weather_code")),
        "cloud_cover":    cur.get("cloud_cover"),
        "pressure_msl":   cur.get("pressure_msl"),
        "wind_speed_10m": cur.get("wind_speed_10m"),
        "wind_dir_10m":   wind_dir,
        "wind_gust_10m":  wind_gust,
        "wind_speed_80m": cur.get("wind_speed_80m"),
        "wind_dir_80m":   cur.get("wind_direction_80m"),
        "uv_index":       cur.get("uv_index"),
        "is_day":         cur.get("is_day"),
        "bora":           1 if is_bora(wind_dir, wind_gust) else 0,
        "sea_temp":       None,
        "wave_height":    None,
        "wave_dir":       None,
        "wave_period":    None,
        "aqi":            None,
        "pm10":           None,
        "pm25":           None,
    }

    # --- Marine ---
    try:
        marine = fetch_json(MARINE_URL)
        mc = marine.get("current", {})
        row["sea_temp"]    = mc.get("sea_surface_temperature")
        row["wave_height"] = mc.get("wave_height")
        row["wave_dir"]    = mc.get("wave_direction")
        row["wave_period"] = mc.get("wave_period")
    except Exception as e:
        print(f"  Marine API error: {e}")

    # --- Air quality ---
    try:
        aq = fetch_json(AQI_URL)
        aqc = aq.get("current", {})
        row["aqi"]  = aqc.get("european_aqi")
        row["pm10"] = aqc.get("pm10")
        row["pm25"] = aqc.get("pm2_5")
    except Exception as e:
        print(f"  AQI API error: {e}")

    conn = init_db()
    conn.execute("""
        INSERT INTO weather_readings
        (collected_at, temp, feels_like, humidity, dew_point, precip, rain, snowfall,
         weather_code, weather_desc, cloud_cover, pressure_msl,
         wind_speed_10m, wind_dir_10m, wind_gust_10m, wind_speed_80m, wind_dir_80m,
         uv_index, is_day, bora, sea_temp, wave_height, wave_dir, wave_period,
         aqi, pm10, pm25)
        VALUES
        (:collected_at, :temp, :feels_like, :humidity, :dew_point, :precip, :rain, :snowfall,
         :weather_code, :weather_desc, :cloud_cover, :pressure_msl,
         :wind_speed_10m, :wind_dir_10m, :wind_gust_10m, :wind_speed_80m, :wind_dir_80m,
         :uv_index, :is_day, :bora, :sea_temp, :wave_height, :wave_dir, :wave_period,
         :aqi, :pm10, :pm25)
    """, row)

    # --- Forecast days (replace today's batch) ---
    n_days = len(daily.get("time", []))
    conn.execute("DELETE FROM forecast_days WHERE collected_at = ?", (now_utc,))
    for i in range(n_days):
        conn.execute("""
            INSERT INTO forecast_days
            (collected_at, forecast_date, weather_code, weather_desc,
             temp_max, temp_min, feels_max, feels_min,
             precip_sum, rain_sum, precip_prob_max,
             wind_speed_max, wind_gust_max, wind_dir_dominant,
             uv_index_max, sunrise, sunset)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            now_utc,
            daily["time"][i],
            daily.get("weather_code", [None]*n_days)[i],
            wmo_desc(daily.get("weather_code", [None]*n_days)[i]),
            daily.get("temperature_2m_max", [None]*n_days)[i],
            daily.get("temperature_2m_min", [None]*n_days)[i],
            daily.get("apparent_temperature_max", [None]*n_days)[i],
            daily.get("apparent_temperature_min", [None]*n_days)[i],
            daily.get("precipitation_sum", [None]*n_days)[i],
            daily.get("rain_sum", [None]*n_days)[i],
            daily.get("precipitation_probability_max", [None]*n_days)[i],
            daily.get("wind_speed_10m_max", [None]*n_days)[i],
            daily.get("wind_gusts_10m_max", [None]*n_days)[i],
            daily.get("wind_direction_10m_dominant", [None]*n_days)[i],
            daily.get("uv_index_max", [None]*n_days)[i],
            daily.get("sunrise", [None]*n_days)[i],
            daily.get("sunset", [None]*n_days)[i],
        ))

    conn.commit()
    conn.close()
    print(f"  Done. Temp={row['temp']}°C, Wind={row['wind_speed_10m']}m/s dir={row['wind_dir_10m']}°, Gust={row['wind_gust_10m']}m/s, Bora={'YES' if row['bora'] else 'no'}")

if __name__ == "__main__":
    collect()
