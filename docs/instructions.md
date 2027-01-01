# FrostIQ Setup Instructions

## S1) Ingesting the logistics dataset

This step loads the project CSV into a local SQL Server database. Docker Desktop runs SQL Server in a container so we can develop without putting the database on the small EC2 free-plan instance. The `t3.micro` instance we checked has 1 GiB RAM, while SQL Server requires at least 2,000 MB.

### Prerequisites

1. Install and start Docker Desktop for Windows. Confirm Docker is running before continuing.
2. Install Microsoft's **ODBC Driver 18 for SQL Server**. The Python `pyodbc` package alone is not enough; Windows needs this driver too.
   - Official installer page: <https://learn.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server>
   - Direct x64 installer: <https://go.microsoft.com/fwlink/?linkid=2378279>
3. From the repository root, activate the Python virtual environment and install the project requirements:

   ```powershell
   .\.venv\Scripts\Activate.ps1
   python -m pip install -r requirements.txt
   ```

   If the virtual environment reports `No module named pip`, restore pip first:

   ```powershell
   python -m ensurepip --upgrade
   python -m pip install -r requirements.txt
   ```

4. Confirm Windows can see Driver 18:

   ```powershell
   python -c "import pyodbc; print(pyodbc.drivers())"
   ```

   The output should include `ODBC Driver 18 for SQL Server`.

### Start the local SQL Server container

Run these commands in PowerShell from the FrostIQ repository. Enter a private password when prompted. It must be at least 8 characters and contain characters from at least 3 of these groups: uppercase letters, lowercase letters, digits, and symbols. Avoid a semicolon in the password because it is used in an ODBC connection string.

```powershell
docker volume create mssql_data
$env:MSSQL_SA_PASSWORD = Read-Host "Enter a strong SQL Server password"

docker run -e "ACCEPT_EULA=Y" `
  -e "MSSQL_SA_PASSWORD=$env:MSSQL_SA_PASSWORD" `
  -p 1433:1433 `
  -v mssql_data:/var/opt/mssql `
  --name legacy-mssql `
  --restart unless-stopped `
  -d mcr.microsoft.com/mssql/server:2022-latest

Remove-Item Env:MSSQL_SA_PASSWORD
```

The `mssql_data` Docker volume persists database files when the container stops. The password is not written into this guide or the source code.

Check that the container is running and wait for SQL Server to finish initializing:

```powershell
docker ps
docker logs -f legacy-mssql
```

When the logs say `SQL Server is now ready for client connections`, press **Ctrl+C** to stop following the logs. This does not stop the container.

### Configure the application connection

Add or update these settings in the repository-root `.env` file. Set `SQL_ADMIN_PASSWORD` to the same password entered when starting the container. Keep `.env` private; it is listed in `.gitignore`.

```dotenv
SQL_SERVER_HOST=localhost
SQL_SERVER_PORT=1433
SQL_ADMIN_USER=sa
SQL_ADMIN_PASSWORD=<your-local-SQL-Server-password>
SQL_SERVER_DATABASE=FrostIQ
SQL_SERVER_DRIVER=ODBC Driver 18 for SQL Server
```

### Run ingestion

The dataset should be at:

```text
data/raw/dynamic_supply_chain_logistics_dataset.csv
```

The source URL is recorded in `data/source/data.txt`. From the repository root, run:

```powershell
python scripts/ingest_legacy_data.py
```

Successful ingestion prints a confirmation similar to:

```text
Ingestion complete: 32,065 rows loaded into FrostIQ.dbo.TBL_SC_FLEET_HIST_RAW.
```

The script creates the `FrostIQ` database if needed and replaces only `dbo.TBL_SC_FLEET_HIST_RAW` with the CSV snapshot on each run. The dataset has no actual truck ID or route ID; `SRC_ROW_ID` is only a source-row trace key.

### Troubleshooting

- **`No module named pip`**: run `python -m ensurepip --upgrade` inside the activated `.venv`.
- **`No module named pyodbc`**: run `python -m pip install pyodbc==5.3.0` in the activated `.venv`.
- **ODBC error `IM002`**: verify Driver 18 appears in `pyodbc.drivers()`; install the Windows ODBC driver if it does not.
- **Connection refused at `localhost,1433`**: make sure Docker Desktop is running and `docker ps` shows `legacy-mssql` as `Up` with port `1433` published.
- **Pre-login handshake failure just after starting the container**: wait for SQL Server initialization to finish, then retry ingestion.
- **Password validation failure in container logs**: SQL Server rejected the password. If this is a fresh setup with no needed database data, recreate the container and its volume with a compliant password. Removing the volume permanently deletes its contents.

## S2) Connecting to the data

The data is now ingested. Next, connect a SQL client to the local server at `localhost,1433` using SQL Server authentication (`sa` and the password stored in `.env`) and inspect `FrostIQ.dbo.TBL_SC_FLEET_HIST_RAW`.
