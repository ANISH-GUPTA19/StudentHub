# StudentHub Azure Deployment Plan

**Status**: Pending Approval
**Updated**: 2026-11-30
**Target Platform**: Microsoft Azure

## 1. Detected Components & Runtime
- **Backend API (`services/studenthub-api`)**: Python 3.12+ / FastAPI + SQLAlchemy + Alembic (`Dockerfile` present, port `8000`, health probe `GET /api/health`).
- **Frontend SPA (`services/web`)**: TypeScript + React 19 + Vite (`npm run build` outputs `services/web/dist`, proxies `/api` to backend in dev).
- **Database**: PostgreSQL 18 (`DATABASE_URL` required when `ENVIRONMENT != "Development"`).
- **Blob Storage**: Azure Blob Storage (`STORAGE_CONNECTION_STRING`, local Azurite in dev).
- **AI Enhancement (Optional)**: Azure OpenAI (`AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_DEPLOYMENT`) or OpenAI (`OPENAI_API_KEY`, `OPENAI_MODEL`), with built-in `structured-nlp-fallback` if unset.

## 2. Recommended Cloud Architecture
- **Backend (`studenthub-api`)**: Azure Container Apps (or Azure App Service for Containers) behind HTTPS ingress, running `alembic upgrade head` on release/startup and `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
- **Frontend (`studenthub-web`)**: Azure Static Web Apps (or Container App / Storage static site) serving `services/web/dist` with `VITE_API_BASE_URL` or `/api` reverse proxy to the backend.
- **Database**: Azure Database for PostgreSQL Flexible Server (private/firewall-restricted).
- **Storage**: Azure Storage Account (Blob container for uploaded listing/room/mess images; note `/uploads` local filesystem fallback in `routes.py` should use Blob Storage in multi-replica cloud deployments).
- **Secrets**: Azure Key Vault / Container App secrets (`DATABASE_URL`, `AUTH_SECRET`, `STORAGE_CONNECTION_STRING`, `RAZORPAY_*`, `AZURE_OPENAI_*`).

## 3. Prerequisites Before Generating IaC & Deploying
1. Run `az login` and select the target Azure subscription (`az account set --subscription <id>`).
2. Confirm target **Resource Group** and **Azure Region** (e.g., `centralindia` or `eastus2`).
3. Confirm database network access preference (VNet private access vs Azure service firewall) and approve IaC scaffolding (`infra/*.bicep`, `services/web/Dockerfile` or Static Web Apps config).
4. Provide production secrets (`AUTH_SECRET`, `RAZORPAY_*`, and optional `AZURE_OPENAI_*` / `OPENAI_API_KEY`) via Key Vault / environment configuration.
