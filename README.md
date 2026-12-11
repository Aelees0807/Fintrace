# Fintrace

**Follow Every Financial Move.**

Fintrace is a personal finance and expense management web application built with React, Vite, Python Flask, and Supabase (PostgreSQL + Authentication + Row Level Security).

---

## Project Status

- **Phase 0 (Completed):** Architecture, database schema, security, UI/UX, testing, roadmap, and deployment plans in [`docs/`](docs/).
- **Phase 1 (Completed):** Light-theme UI/UX design system, responsive shell, Dashboard, Transactions, Categories, Analytics, Reports (CSV export), and Settings.
- **Phase 2 (Completed):** Ordered Supabase PostgreSQL migrations, constraints, indexes, triggers, RLS policies, and SQL verification test suite in [`supabase/`](supabase/).
- **Phase 3 (Completed):** Supabase Auth (Register, 6-digit Email OTP Verification, Login, Forgot/Reset Password, Logout), `AuthContext`, `ProtectedRoute`, modular Flask backend (`GET /api/health`, `GET/PATCH /api/users/me`), and `ES256` JWKS JWT middleware.
- **Phase 4 (Completed):** Database-backed Transactions & Categories REST APIs (`GET/POST/PATCH/DELETE /api/transactions` and `/api/categories`), server-side pagination/search/filtering/sorting, safe category reassignment deletion, 3-layer payment-method-to-channel enforcement, and live frontend integration.

---

## Running Locally

### 1. Backend (Flask API — Port 5000)

```powershell
# Configure backend/.env from backend/.env.example
python -m pip install -r backend\requirements.txt
Set-Location backend
python run.py
```

### 2. Frontend (React + Vite — Port 5173)

```powershell
# Configure frontend/.env from frontend/.env.example
Set-Location frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

---

## Running Automated Tests

```powershell
# Backend unit & JWT middleware tests
Set-Location backend
python -m pytest -v

# Frontend auth UI & protected route tests
Set-Location frontend
npm test
npm run build
```

---

## Documentation Index (`docs/`)

- [Authentication Architecture](docs/AUTHENTICATION_ARCHITECTURE.md)
- [Supabase Auth Setup](docs/SUPABASE_AUTH_SETUP.md)
- [Flask Backend Guide](docs/FLASK_BACKEND_GUIDE.md)
- [API Authentication](docs/API_AUTHENTICATION.md)
- [Environment Setup](docs/ENVIRONMENT_SETUP.md)
- [Authentication Testing](docs/AUTHENTICATION_TESTING.md)
- [Database Design](docs/DATABASE_DESIGN.md)
- [Database ER Diagram](docs/DATABASE_ER_DIAGRAM.md)
- [Supabase Setup Guide](docs/SUPABASE_SETUP.md)
- [Database Testing Guide](docs/DATABASE_TESTING.md)
- [Database Integration Guide](docs/DATABASE_INTEGRATION_GUIDE.md)
- [Security Plan](docs/SECURITY_PLAN.md)
- [Project Overview](docs/PROJECT_OVERVIEW.md)
- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [API Specification](docs/API_SPECIFICATION.md)
- [UI/UX Guidelines](docs/UI_UX_GUIDELINES.md)
- [Project Structure](docs/PROJECT_STRUCTURE.md)
- [Testing Strategy](docs/TESTING_STRATEGY.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Deployment Plan](docs/DEPLOYMENT_PLAN.md)
