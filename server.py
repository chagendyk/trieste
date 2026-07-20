#!/usr/bin/env python3
"""
Trieste Weather Flask Server — port 8768
Serves the dashboard and JSON API endpoints.
"""

import json
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from flask import Flask, jsonify, send_from_directory

BASE_DIR = Path(__file__).parent
DB_PATH  = BASE_DIR / "weather.db"

app = Flask(__name__, static_folder=str(BASE_DIR), static_url_path="")


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


@app.route("/")
def index():
    return send_from_directory(str(BASE_DIR), "index.html")


@app.route("/api/current")
def api_current():
    conn = get_db()
    row = conn.execute(
        "SELECT * FROM weather_readings ORDER BY collected_at DESC LIMIT 1"
    ).fetchone()
    conn.close()
    if not row:
        return jsonify({"error": "no data yet"}), 404
    return jsonify(dict(row))


@app.route("/api/history/<int:hours>")
def api_history(hours):
    conn = get_db()
    rows = conn.execute("""
        SELECT collected_at, temp, feels_like, humidity, dew_point,
               precip, rain, cloud_cover, pressure_msl,
               wind_speed_10m, wind_dir_10m, wind_gust_10m,
               wind_speed_80m, uv_index, bora,
               sea_temp, wave_height, aqi
        FROM weather_readings
        WHERE datetime(collected_at) >= datetime('now', ?)
        ORDER BY collected_at ASC
    """, (f"-{hours} hours",)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/history/daily/<int:days>")
def api_history_daily(days):
    conn = get_db()
    rows = conn.execute("""
        SELECT
            date(collected_at) AS day,
            MAX(temp)          AS temp_max,
            MIN(temp)          AS temp_min,
            ROUND(AVG(humidity),1)  AS humidity,
            MAX(precip)        AS precip_max,
            MAX(wind_gust_10m) AS wind_gust_max,
            MAX(bora)          AS bora_day,
            AVG(sea_temp)      AS sea_temp_avg,
            ROUND(AVG(aqi),0)  AS aqi_avg
        FROM weather_readings
        WHERE datetime(collected_at) >= datetime('now', ?)
        GROUP BY day
        ORDER BY day ASC
    """, (f"-{days} days",)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/forecast")
def api_forecast():
    conn = get_db()
    latest = conn.execute(
        "SELECT collected_at FROM forecast_days ORDER BY collected_at DESC LIMIT 1"
    ).fetchone()
    if not latest:
        conn.close()
        return jsonify([])
    rows = conn.execute("""
        SELECT * FROM forecast_days
        WHERE collected_at = ?
        ORDER BY forecast_date ASC
    """, (latest["collected_at"],)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


@app.route("/api/stats")
def api_stats():
    conn = get_db()
    row = conn.execute("""
        SELECT
            COUNT(*)          AS total_readings,
            MIN(collected_at) AS since,
            MAX(collected_at) AS latest,
            MIN(temp)         AS min_temp,
            MAX(temp)         AS max_temp,
            MIN(humidity)     AS min_humidity,
            MAX(humidity)     AS max_humidity,
            MAX(wind_gust_10m) AS max_gust,
            SUM(bora)         AS bora_events,
            MAX(sea_temp)     AS max_sea_temp,
            MIN(sea_temp)     AS min_sea_temp
        FROM weather_readings
    """).fetchone()
    conn.close()
    return jsonify(dict(row))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8768, debug=False)
