# Fintrace

**Follow Every Financial Move.**

Fintrace is a personal finance and expense management web application designed to track income, expenses, savings, independent payment methods, transaction channels, analytics, and reports.

---

## Project Status

- **Phase 0 (Completed):** Product discovery, system architecture, database schema, ER diagram, API spec, security plan, UI/UX guidelines, testing strategy, roadmap, and deployment docs in [`docs/`](docs/).
- **Phase 1 (Completed):** Frontend UI/UX design system, responsive application shell, centralized mock data architecture, Dashboard, Transactions, Categories, Analytics, Reports (with client CSV export), and Settings (with visual Delete-All-Expenses confirmation preview).

> **Note:** Phase 1 runs strictly on frontend demonstration mock data. No database, backend API, authentication, or email service is connected yet.

---

## Running the Frontend Locally

### Prerequisites
- **Node.js** `>= 18.0` (verified with Node v26.5.0 / npm 11.17.0)
- **npm** `>= 9.0`

### Steps

```bash
# 1. Navigate to the frontend workspace
cd frontend

# 2. Install dependencies
npm install

# 3. Start the Vite development server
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

## Documentation Index (`docs/`)

- [Project Overview](docs/PROJECT_OVERVIEW.md)
- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md)
- [System Architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Database Design](docs/DATABASE_DESIGN.md)
- [Database ER Diagram](docs/DATABASE_ER_DIAGRAM.md)
- [API Specification](docs/API_SPECIFICATION.md)
- [Security Plan](docs/SECURITY_PLAN.md)
- [UI/UX Guidelines](docs/UI_UX_GUIDELINES.md)
- [Project Structure](docs/PROJECT_STRUCTURE.md)
- [Testing Strategy](docs/TESTING_STRATEGY.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Deployment Plan](docs/DEPLOYMENT_PLAN.md)
