## Load the logistics demo CSV into FrostIQ's SQL Server database.
from __future__ import annotations

import os
import re
import sys
import urllib.parse
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "raw" / "dynamic_supply_chain_logistics_dataset.csv"
TABLE_NAME = "TBL_SC_FLEET_HIST_RAW"
DEFAULT_DATABASE = "FrostIQ"
CHUNK_SIZE = 1_000


LEGACY_MAPPING = {
    "timestamp": "TS_UTC",
    "vehicle_gps_latitude": "V_LAT",
    "vehicle_gps_longitude": "V_LON",
    "fuel_consumption_rate": "FUEL_CONS_RATE",
    "eta_variation_hours": "ETA_VAR_HRS",
    "traffic_congestion_level": "TRFC_CNG_LVL",
    "warehouse_inventory_level": "WH_INV_LVL",
    "loading_unloading_time": "LOAD_UNLOAD_HRS",
    "handling_equipment_availability": "HND_EQP_AVAIL",
    "order_fulfillment_status": "ORD_FULFILL_STS",
    "weather_condition_severity": "WX_SEV_IDX",
    "port_congestion_level": "PRT_CNG_LVL",
    "shipping_costs": "SHIP_COST_AMT",
    "supplier_reliability_score": "SUP_REL_SCORE",
    "lead_time_days": "LEAD_TIME_DAYS",
    "historical_demand": "HIST_DEMAND",
    "iot_temperature": "IOT_TEMP_VAL_C",
    "cargo_condition_status": "CGO_COND_SCORE",
    "route_risk_level": "RT_RSK_IDX",
    "customs_clearance_time": "CSTM_CLR_HRS",
    "driver_behavior_score": "DRVR_BEHAV_SCORE",
    "fatigue_monitoring_score": "FATIGUE_SCORE",
    "disruption_likelihood_score": "DISRUPTION_SCORE",
    "delay_probability": "DELAY_PROB",
    "risk_classification": "RISK_CLS_TXT",
    "delivery_time_deviation": "DELIV_TIME_DEV_HRS",
}


def make_engine(database: str) -> Engine:
    """Build a SQLAlchemy engine using the local SQL Server ODBC driver."""
    host = os.getenv("SQL_SERVER_HOST", "localhost").strip()
    port = os.getenv("SQL_SERVER_PORT", "1433").strip()
    user = os.getenv("SQL_ADMIN_USER", "").strip()
    password = os.getenv("SQL_ADMIN_PASSWORD", "")
    driver = os.getenv("SQL_SERVER_DRIVER", "ODBC Driver 18 for SQL Server").strip()

    if not user or not password:
        raise ValueError(
            "Set SQL_ADMIN_USER and SQL_ADMIN_PASSWORD in the repo .env file. "
            "Do not put database credentials in this script."
        )

    connection_string = (
        f"DRIVER={{{driver}}};"
        f"SERVER={host},{port};"
        f"DATABASE={database};"
        f"UID={user};"
        f"PWD={password};"
        "Encrypt=yes;TrustServerCertificate=yes;"
    )
    odbc_connect = urllib.parse.quote_plus(connection_string)
    return create_engine(
        f"mssql+pyodbc:///?odbc_connect={odbc_connect}",
        fast_executemany=True,
        pool_pre_ping=True,
    )


def ensure_database(database: str) -> None:
    # Creates the configured database if it does not exist yet."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,127}", database):
        raise ValueError("SQL_SERVER_DATABASE must be a simple SQL Server database name.")

    engine = make_engine("master")
    try:
        statement = (
            f"IF DB_ID(N'{database}') IS NULL "
            f"CREATE DATABASE [{database}]"
        )
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql(statement)
    finally:
        engine.dispose()


def load_dataset(path: Path) -> pd.DataFrame:
    # Read and validate the source file, then shape it for the legacy table."""
    if not path.is_file():
        raise FileNotFoundError(f"Dataset not found: {path}")

    print(f"Loading logistics data from {path} ...")
    source = pd.read_csv(path)
    missing = [column for column in LEGACY_MAPPING if column not in source.columns]
    if missing:
        raise ValueError(
            "The CSV is missing columns required by the ingestion mapping: "
            + ", ".join(missing)
        )

    data = source[list(LEGACY_MAPPING)].rename(columns=LEGACY_MAPPING)
    # Store UTC as a timezone-naive SQL datetime for broad SQL Server/ODBC
    # compatibility; the TS_UTC column name records the timezone convention.
    data["TS_UTC"] = (
        pd.to_datetime(data["TS_UTC"], errors="coerce", utc=True)
        .dt.tz_localize(None)
    )
    if data["TS_UTC"].isna().any():
        bad_rows = int(data["TS_UTC"].isna().sum())
        raise ValueError(f"Found {bad_rows} rows with an invalid/missing timestamp.")

    # A stable source row key is useful for tracing records back to this CSV.
    # It is not a real truck ID; the source dataset contains no vehicle ID.
    data.insert(0, "SRC_ROW_ID", range(1, len(data) + 1))
    data["SYS_INGEST_FLAG"] = "Y"
    return data


def main() -> int:
    load_dotenv(PROJECT_ROOT / ".env")
    database = os.getenv("SQL_SERVER_DATABASE", DEFAULT_DATABASE).strip()

    try:
        data = load_dataset(DATA_PATH)
        ensure_database(database)

        print(f"Connecting to SQL Server database '{database}' ...")
        engine = make_engine(database)
        try:
            print(
                f"Replacing dbo.{TABLE_NAME} with {len(data):,} source rows "
                f"(upload chunks of {CHUNK_SIZE:,}) ..."
            )
            data.to_sql(
                TABLE_NAME,
                engine,
                if_exists="replace",
                index=False,
                schema="dbo",
                chunksize=CHUNK_SIZE,
                method=None,
            )
        finally:
            engine.dispose()

        print(
            f"Ingestion complete: {len(data):,} rows loaded into "
            f"{database}.dbo.{TABLE_NAME}."
        )
        return 0
    except Exception as exc:
        print(f"Ingestion failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())



# This file loads the logistics CSV into SQL Server so FrostIQ can query its data. The script now:
# - Maps all 26 dataset fields into the legacy-style SQL column names.
# - Checks that required CSV columns and timestamps are valid.
# - Creates the FrostIQ database if it doesn’t exist.
# - Loads the data into dbo.TBL_SC_FLEET_HIST_RAW in chunks.
# - Adds a source row number for tracing records back to the CSV. It is not a truck ID.
