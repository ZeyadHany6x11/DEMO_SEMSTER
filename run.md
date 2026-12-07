# Run SEMSTER locally

Open two PowerShell terminals in the SEMSTER project folder.

## Backend

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000
```

## Frontend

```powershell
bun run dev -- --host 127.0.0.1 --port 8080
```

Open `http://127.0.0.1:8080/`. On first login, use the same student ID as both username and password. The portal asks you to choose a new password before opening the dashboard.

For example, sign in as `SYN-DS-004` with password `SYN-DS-004`, then choose a new password. The dashboard should show **Omar Mostafa** with **Academic probation** status. Other synthetic IDs are listed in [database/README.md](database/README.md).
