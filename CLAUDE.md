# CLAUDE.md — Apartment Tracker

This file provides context and conventions for AI assistants (Claude and others) working in this repository.

---

## Project Overview

**Apartment Tracker** is an application for tracking apartment listings, rental applications, viewings, and comparisons. The goal is to help users manage their apartment search in one place.

> **Note:** This repository is newly initialized. Update this file as the tech stack and architecture are established.

---

## Repository Status

- **State:** Fresh / empty — no application code exists yet.
- **Primary branch:** `main` (or `master`)
- **Development branches:** Follow the pattern `claude/<description>` for AI-assisted work.

---

## Intended Scope (Update as Decided)

Core features typically include:

- Add, edit, and delete apartment listings with details (rent, location, size, amenities)
- Track application status (interested → applied → interviewed → approved/rejected)
- Schedule and log viewings
- Compare apartments side-by-side
- Attach notes and photos per listing
- Set budget filters and search/sort listings

---

## Tech Stack (To Be Determined)

Update this section once the stack is chosen. Common choices for this type of project:

| Layer        | Options                                      |
|-------------|----------------------------------------------|
| Frontend    | React, Vue, Next.js, or mobile (React Native) |
| Backend     | Node.js (Express/Fastify), Python (FastAPI/Django), or serverless |
| Database    | PostgreSQL, SQLite, MongoDB, or Supabase      |
| Auth        | Clerk, Auth.js, Firebase Auth, or custom JWT  |
| Hosting     | Vercel, Railway, Fly.io, or self-hosted       |

---

## Project Structure (Expected)

Once code is added, the structure will likely follow this pattern. Update as actual directories are created.

```
Apartment-Tracker/
├── CLAUDE.md               # This file
├── README.md               # User-facing documentation
├── .env.example            # Required environment variables (no secrets)
├── .gitignore
├── frontend/               # Client-side application (if separate)
│   ├── src/
│   │   ├── components/
│   │   ├── pages/
│   │   └── hooks/
│   └── package.json
├── backend/                # Server / API (if separate)
│   ├── src/
│   │   ├── routes/
│   │   ├── models/
│   │   └── middleware/
│   └── package.json        # or requirements.txt / pyproject.toml
├── database/
│   └── migrations/
└── tests/
```

For a monorepo or full-stack framework (Next.js, SvelteKit, etc.), the structure will differ. Update this section accordingly.

---

## Development Workflow

### Getting Started

```bash
# Clone the repo
git clone <repo-url>
cd Apartment-Tracker

# Install dependencies (update command once stack is chosen)
npm install        # Node.js
# or
pip install -r requirements.txt   # Python
# or
pip install -e ".[dev]"           # Python with pyproject.toml

# Copy and configure environment variables
cp .env.example .env
# Edit .env with your local values

# Start development server
npm run dev        # or equivalent
```

### Environment Variables

All required environment variables must be documented in `.env.example` with placeholder values and comments. Never commit real secrets. Example format:

```
DATABASE_URL=postgresql://user:password@localhost:5432/apartment_tracker
SECRET_KEY=your-secret-key-here
# Optional: set to "true" to enable debug logging
DEBUG=false
```

---

## Testing

Update this section when a testing framework is chosen.

```bash
# Run all tests
npm test           # or pytest, go test, etc.

# Run with coverage
npm run test:coverage

# Run a specific test file
npm test -- path/to/test
```

### Test Conventions

- Place tests adjacent to source files (`*.test.ts`) or in a top-level `tests/` directory.
- Write unit tests for all business logic (models, calculations, data transformations).
- Write integration tests for API endpoints.
- Aim for meaningful coverage, not 100% line coverage.

---

## Code Conventions

### General

- Prefer explicit over implicit — name things clearly.
- Keep functions small and focused on a single responsibility.
- Avoid magic numbers/strings; use named constants or enums.
- Handle errors explicitly; do not swallow exceptions silently.

### Git

- Use conventional commits: `feat:`, `fix:`, `chore:`, `docs:`, `refactor:`, `test:`
- Branch names: `feature/<short-desc>`, `fix/<short-desc>`, `claude/<description>`
- Do not commit directly to `main`; use pull requests.
- Squash fixup commits before merging.

### API Design (if applicable)

- Follow RESTful conventions: `GET /apartments`, `POST /apartments`, `PATCH /apartments/:id`
- Return consistent JSON shapes: `{ data: ..., error: null }` or `{ data: null, error: "..." }`
- Use HTTP status codes correctly (200, 201, 400, 401, 404, 422, 500).
- Version the API if it will have external consumers: `/api/v1/...`

### Database (if applicable)

- All schema changes must go through migrations — never edit the database directly.
- Use soft deletes (`deleted_at` timestamp) for user-facing records where audit trails matter.
- Index foreign keys and frequently queried fields.

---

## For AI Assistants

### Before Making Changes

1. Read the relevant source files before editing — do not modify code you haven't read.
2. Check for existing patterns (naming, file organization, error handling) and follow them.
3. Run tests before and after changes to confirm nothing is broken.
4. Keep changes minimal and focused on the stated task.

### When Adding Features

- Check if a similar utility or component already exists before creating a new one.
- Follow the existing folder and naming conventions strictly.
- Add or update tests alongside new code.
- Update `.env.example` if a new environment variable is required.

### What to Avoid

- Do not install new dependencies without noting them in the task summary.
- Do not refactor code unrelated to the current task.
- Do not add comments that restate what the code clearly does — prefer self-documenting names.
- Do not leave `console.log` / `print` debug statements in committed code.
- Do not commit `.env` files or any file containing credentials.

### Commit Message Format

```
feat: add apartment comparison view
fix: correct rent calculation when utilities are included
chore: update dependencies to latest patch versions
docs: update CLAUDE.md with actual tech stack
```

---

## Common Tasks (Update as Stack Is Established)

| Task                      | Command                          |
|--------------------------|----------------------------------|
| Start dev server          | `npm run dev` / `python -m app`  |
| Run tests                 | `npm test` / `pytest`            |
| Lint code                 | `npm run lint` / `ruff check .`  |
| Format code               | `npm run format` / `ruff format .` |
| Run database migrations   | `npm run migrate` / `alembic upgrade head` |
| Build for production      | `npm run build`                  |

---

## Updating This File

This file should be kept current. Update it when:

- The tech stack is finalized
- New major dependencies are added
- The folder structure changes significantly
- New conventions or workflows are established
- Common gotchas or environment setup issues are discovered

The goal is for any developer or AI assistant to be productive with minimal onboarding friction.
