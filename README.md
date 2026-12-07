# SEMSTER Academic Assistant - Share Package

This package contains the SEMSTER application source, official course and study-plan data, the academic SQLite database with 20 synthetic student records, the RAG notebook/index, and project reports.

## Intentionally excluded

- The local BAAI/bge-m3 embedding-model snapshot (about 2.2 GB)
- `backend/rag_vendor` (a copied Python package bundle of about 1 GB)
- Python virtual environments, `node_modules`, build/cache output, and temporary files
- `.env` credentials, local chat history, and SQLite WAL/shared-memory files

The model and package bundle are excluded to keep the share archive compact. This is a source-and-data package, not a fully offline, ready-to-run bundle. The Python API's Agentic RAG startup requires a local BGE-M3 model folder at `backend/rag_assets/bge-m3`.

## Setup on Windows

Requirements: Python 3.12, Bun, and an APINEX API key.

1. Install frontend packages from the project folder:

   ```powershell
   bun install
   ```

2. Create the Python environment and install the API and RAG packages:

   ```powershell
   py -3.12 -m venv backend\.venv
   .\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt -r backend\requirements-rag.txt
   ```

3. Obtain the BAAI/bge-m3 model snapshot separately and place its files in `backend/rag_assets/bge-m3`. The model is not in this ZIP and the application does not download it automatically.

4. Copy `.env.example` to `.env` and replace the placeholder with your own `APINEX_API_KEY`. Do not share your `.env` file.

5. Start the backend in one PowerShell terminal:

   ```powershell
   .\backend\.venv\Scripts\python.exe -m uvicorn backend.university_assistant_api:app --host 127.0.0.1 --port 8000
   ```

6. Start the frontend in another terminal:

   ```powershell
   bun run dev -- --host 127.0.0.1 --port 8080
   ```

Open `http://127.0.0.1:8080/`. Student records in the included database are synthetic test data. First login uses the student's ID as both username and initial password; the portal then asks for a new password. See `database/README.md` for sample accounts and schema notes.

## Included RAG files

- `backend/rag_assets/university_agentic_rag.ipynb`: existing agent and retrieval notebook, with saved cell output cleared for sharing
- `backend/rag_assets/university_assistant_instructions.py`: assistant instructions and helper functions
- `backend/rag_assets/university_keyword_index.db`: keyword search index
- `backend/rag_assets/university_embeddings.npz`: compact precomputed vectors; the model that creates query embeddings is excluded
- `database/source_data/`: official program catalogs and study plans

The archive also includes the recent project update summary under `reports/`.
