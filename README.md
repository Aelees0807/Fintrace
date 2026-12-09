# Fintrace

**Follow Every Financial Move.**

Fintrace is a personal finance and expense management web application designed to track income, expenses, savings, payment methods, transaction channels, analytics, and reports.

---

## Project Status

- **Phase 0 (Completed):** Product discovery, system architecture, database schema, ER diagram, API spec, security plan, UI/UX guidelines, testing strategy, roadmap, and deployment docs in [`docs/`](docs/).
- **Phase 1 (Completed):** Frontend UI/UX design system, responsive application shell, centralized mock data architecture, Dashboard, Transactions, Categories, Analytics, Reports (with client CSV export), and Settings.
- **Phase 2 (Completed — Migrations & Tests Ready):** PostgreSQL schema migrations, constraints, indexes, triggers, Row Level Security (RLS) policies, SQL verification test suite, and database documentation in [`supabase/`](supabase/) and [`docs/`](docs/).

> **Note:** Phase 1's frontend continues to run on demonstration mock data until Phase 3/4 connects Supabase Auth and the Flask REST API.

---

## Running the Frontend Locally

### Prerequisites
- **Node.js** `>= 18.0` (verified with Node v26.5.0 / npm 11.17.0)
- **npm** `>= 9.0`

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173** in your browser.

### Production Build Check

```bash
cd frontend
npm run build
npm run preview
```

---

## Database Setup & Migrations (Supabase)

1. Copy environment templates when configuring local or remote services (never commit `.env` files):
   - [`frontend/.env.example`](frontend/.env.example)
   - [`backend/.env.example`](backend/.env.example)
2. Review ordered SQL migrations inside [`supabase/migrations/`](supabase/migrations/):
   - `20261209150001_initial_schema_tables.sql`
   - `20261209150002_indexes.sql`
   - `20261209150003_functions_and_triggers.sql`
   - `20261209150004_enable_rls_and_policies.sql`
   - `20261209150005_seed_default_categories.sql`
3. Follow [`docs/SUPABASE_SETUP.md`](docs/SUPABASE_SETUP.md) to apply migrations via Supabase CLI (`npx supabase db reset` / `npx supabase db push`) or `psql`, and [`docs/DATABASE_TESTING.md`](docs/DATABASE_TESTING.md) to run [`supabase/tests/20261209_database_verification_tests.sql`](supabase/tests/20261209_database_verification_tests.sql).

---

## Documentation Index (`docs/`)

- [Project Overview](docs/PROJECT_OVERVIEW.md)
- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Database Design](docs/DATABASE_DESIGN.md)
- [Database ER Diagram](docs/DATABASE_ER_DIAGRAM.md)
- [Security Plan](docs/SECURITY_PLAN.md)
- [Supabase Setup Guide](docs/SUPABASE_SETUP.md)
- [Database Testing Guide](docs/DATABASE_TESTING.md)
- [Database Integration Guide](docs/DATABASE_INTEGRATION_GUIDE.md)
- [API Specification](docs/API_SPECIFICATION.md)
- [UI/UX Guidelines](docs/UI_UX_GUIDELINES.md)
- [Project Structure](docs/PROJECT_STRUCTURE.md)
- [Testing Strategy](docs/TESTING_STRATEGY.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Deployment Plan](docs/DEPLOYMENT_PLAN.md)
