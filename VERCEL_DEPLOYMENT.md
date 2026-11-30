# Deploying StudentHub on Vercel (Free Hobby Plan)

This repository is configured as a **single full-stack Vercel project** using `vercel.json`:
- **Frontend (`services/web`)**: Built with `npm --prefix services/web run build` and served from `services/web/dist`.
- **Backend (`api/index.py` → `services/studenthub-api/app/main.py`)**: Deployed as a Vercel Python Serverless Function handling all `/api/*` and `/uploads/*` routes on the same origin.
- **SPA Routing**: All non-API routes fall back to `/index.html`.

---

## 1. Vercel Hobby Plan Compatibility & Limitations

| Area | Status | Notes |
| --- | --- | --- |
| **React + Vite SPA** | Compatible | Static build (`services/web/dist`) hosted on Vercel Edge CDN. Same-origin `/api/...` calls require no CORS workaround. |
| **FastAPI + AI Engine** | Compatible | Runs via `api/index.py` (`maxDuration: 60` seconds configured in `vercel.json`, which is the Hobby plan maximum). Built-in `structured-nlp-fallback` works even without external LLM keys. |
| **Function Bundle Size** | Compatible | `.vercelignore` and `functions["api/index.py"].excludeFiles` strip `.venv`, `node_modules`, `tests`, `.azurite`, and `services/web` from the Python function bundle to stay within Vercel's 500 MB uncompressed limit. |
| **PostgreSQL Database** | Optional (Ephemeral Demo Mode Supported) | If `DATABASE_URL` is omitted on Vercel (`VERCEL=1`), StudentHub automatically falls back to `/tmp/studenthub.db` (SQLite) and auto-seeds rooms, mess plans, roommate profiles, and products on cold start. **Limitation**: new signups, bookings, and orders reset whenever a serverless instance recycles. Add a free **Neon** or **Supabase** `DATABASE_URL` for persistent storage. |
| **File Uploads (`/uploads`)** | Ephemeral on Vercel | Vercel serverless instances have a read-only code directory and ephemeral `/tmp` storage. Local disk uploads (`/tmp/studenthub-uploads` when `VERCEL=1`) do not persist across cold starts; use external object storage (Azure Blob Storage / Cloudinary / Vercel Blob) for permanent user-uploaded images. |
| **Usage Policy** | Non-commercial | Vercel's free **Hobby plan** is restricted to personal/non-commercial projects. Commercial production traffic requires Vercel Pro. |

---

## 2. Database Options (No-DB Demo vs Persistent Free PostgreSQL)

### Option A: Deploy Immediately Without Any Cloud Database (Ephemeral Demo Mode)
If you omit `DATABASE_URL` on Vercel, the backend automatically uses `/tmp/studenthub.db` (SQLite) and seeds all sample hostels, rooms, mess plans, roommate profiles, and marketplace products on first request.
- Great for testing the UI, room search, roommate matching, mess finder, and AI chatbot right away.
- Note that newly registered accounts, bookings, orders, and chat history are temporary and reset on serverless cold starts.

### Option B: Persistent Free Cloud PostgreSQL (Recommended)
1. Create a free PostgreSQL database on **Neon** (https://neon.tech) or **Supabase** (https://supabase.com), or add **Neon / Postgres** from the **Vercel Marketplace** in your project dashboard.
2. Copy the PostgreSQL connection string (it typically looks like `postgresql://user:password@host/dbname?sslmode=require`).
3. *(Recommended)* Run Alembic migrations against your cloud database once from your machine before or right after deploying (otherwise `ensure_database_ready()` creates missing tables and seeds initial rooms, mess plans, and roommate profiles automatically on first request):

```powershell
Set-Location services/studenthub-api
$env:ENVIRONMENT="Production"
$env:AUTH_SECRET="your-strong-random-secret"
$env:DATABASE_URL="postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require"
.\.venv\Scripts\python.exe -m alembic upgrade head
```

---

## 3. Configure Environment Variables in Vercel

In **Vercel Dashboard → Project → Settings → Environment Variables**, add:

### Required
- `ENVIRONMENT` = `Production`
- `AUTH_SECRET` = strong random secret (e.g., generated via `python -c "import secrets; print(secrets.token_urlsafe(32))"`)

### Required for Persistent Data (Optional for Demo Mode)
- `DATABASE_URL` = `postgresql://...` (omit only if using Ephemeral SQLite Demo Mode)

### Optional (AI, Payments & Storage)
- `OPENAI_API_KEY` = your OpenAI API key *(if omitted, StudentHub AI runs in `structured-nlp-fallback` mode using live PostgreSQL queries)*
- `OPENAI_MODEL` = `gpt-4o-mini`
- `AZURE_OPENAI_ENDPOINT` / `AZURE_OPENAI_API_KEY` / `AZURE_OPENAI_DEPLOYMENT` = *(alternative to `OPENAI_API_KEY`)*
- `RAZORPAY_KEY_ID` / `RAZORPAY_KEY_SECRET` / `RAZORPAY_WEBHOOK_SECRET` = *(for live Razorpay checkout)*
- `UPI_MERCHANT_VPA` / `UPI_MERCHANT_NAME` = *(for direct UPI QR)*
- `STORAGE_CONNECTION_STRING` = *(optional Azure Blob Storage connection string)*

> **Security note**: Never commit `.env` or put database credentials or API keys in `services/web` (`VITE_*` variables are public in the browser). All secrets above are backend-only.

---

## 4. Deploy to Vercel (Step-by-Step)

### Option A: Vercel Dashboard (GitHub Import)
1. Push your updated repository to GitHub (`.gitignore` excludes `.env`, `.venv`, and `node_modules`).
2. Go to https://vercel.com/new and import your repository.
3. Keep **Root Directory** as `./` (the repo root, where `vercel.json`, `api/index.py`, and `requirements.txt` live).
4. **Framework Preset**: `Other` (or let Vercel read `vercel.json`, which defines `buildCommand` and `outputDirectory`).
5. Add the **Environment Variables** from Section 3.
6. Click **Deploy**.

### Option B: Vercel CLI
```powershell
npm i -g vercel
vercel login
vercel
# Set required environment variables when prompted or via:
vercel env add ENVIRONMENT production
vercel env add DATABASE_URL production
vercel env add AUTH_SECRET production
# Deploy to production:
vercel --prod
```

---

## 5. Post-Deploy Verification Checklist
1. Open `https://<your-app>.vercel.app/api/health` → confirm `{"status":"healthy","database":"connected",...}`.
2. Open `https://<your-app>.vercel.app/` → register/sign in and verify rooms, mess menu, roommates, and marketplace load from PostgreSQL.
3. Open **StudentHub AI** and test:
   - `"Find a room in Kanpur under 5000 with Wi-Fi"`
   - `"Find a roommate who enjoys cricket, gaming and coding"`
   - `"Find a vegetarian mess near campus under 3000"`
   - `"Now find the best complete combination"`
4. Change budget (`5000`, `10000`, `15000`), city, and priority on **Best complete living combination** and confirm totals and selections recalculate dynamically.
