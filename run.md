# Run SEMSTER from a fresh copy

1. Install Bun and Python 3.12.
2. From the project directory, install dependencies and create the local environment:

```powershell
bun install
py -3.12 -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-rag.txt
Copy-Item .env.example .env
```

3. Put your own `APINEX_API_KEY` in `.env`. Do not share the `.env` file.
4. Obtain the BAAI/bge-m3 model separately and place it in `backend\rag_assets\bge-m3`. It is excluded from this folder.
5. Start the backend and frontend in separate PowerShell terminals:

```powershell
.\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000
```

```powershell
bun run dev -- --host 127.0.0.1 --port 8080
```

Open `http://127.0.0.1:8080/`. For the synthetic student `SYN-DS-004`, the initial username and password are both `SYN-DS-004`; change the password after first sign-in.
