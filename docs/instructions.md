# Ingesting Data
- Download the dataset from 'data\source\data.txt'
- Create an EC2 Instance > Having Docker Container > mcr.microsoft.com/mssql/server:2022-latest
- Spin up the Legacy MSSQL Server

- S1) Make sure Docker Desktop is running in the background
- S2) In Terminal -> 
docker run -e "ACCEPT_EULA=Y" -e "MSSQL_SA_PASSWORD=FdeEnterprisePass123!" -p 1433:1433 --name legacy-mssql -d mcr.microsoft.com/mssql/server:2022-latest