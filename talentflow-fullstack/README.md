# TalentFlow full-stack app

TalentFlow is a role-based internal employee experience application. React/Vite uses the FastAPI API, PostgreSQL for application data, and Redis/RQ for resume analysis. Employee profiles, jobs, match results, saved jobs, applications, and conversations are database-backed.

## Roles and first sign-in

- **Admin:** created once from `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD`; admins can create HR accounts.
- **HR:** provisioned by an admin; HR users can manage job categories and skills through separate API-backed catalogs, choose them from dropdowns when publishing, edit, and close their jobs, review employee profiles/resume text/applications, mark an applicant selected, and reply to employee messages. Selecting an applicant closes the related job so employees no longer see it.
- **Employee:** self-registers and gets employee access; employees can search jobs, upload, replace, or delete a resume, see profile match scores, save jobs, apply when eligible, and message HR.

The API enforces these roles independently of frontend navigation. Do not register HR/admin accounts through the employee registration page.

## Matching

Resume skills are matched to job skills through a skill taxonomy (`backend/app/skills_taxonomy.py`):

- **Aliases count as the same skill:** "JS" = "JavaScript", "ReactJS" = "React", "k8s" = "Kubernetes", "Postgres" = "PostgreSQL".
- **Related skills earn half credit:** MySQL experience counts toward a PostgreSQL requirement, Vue toward React, AWS toward Azure. Employees see these as "Related experience".
- Education is compared by level (a master's meets a bachelor's requirement), and the role score compares the words in the employee's desired role with the job title.

Extend the `ALIASES` and `RELATED` tables to fit your organization's vocabulary.

## Single sign-on (company accounts)

Any OpenID Connect provider works: Microsoft Entra ID, Google Workspace, Okta, Auth0, Keycloak and others.

1. Register an app with your identity provider. Set its redirect URI to `<api origin>/api/auth/sso/callback`.
2. Set `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`, `FRONTEND_URL` and, optionally, `SSO_ALLOWED_DOMAINS` and `OIDC_PROVIDER_NAME`. See `backend/.env.example`.
3. The sign-in page then shows **Sign in with <provider>**. First-time users get an employee account (turn this off with `SSO_AUTO_PROVISION=false`). Existing HR and admin accounts are linked by email and keep their role.

To require company sign-in, set `EMPLOYEE_SELF_REGISTRATION=false`.

## HR-system employee sync

- **CSV import:** Admins upload a CSV export from Workday, BambooHR, SAP SuccessFactors or a spreadsheet in the admin console. Columns: `email` (required), `full_name`, `employee_id`, `department`, `years_experience`, `highest_education`, `status`. Common header names such as "Work Email" and "Employee ID" are recognized.
- **Automatic push:** Set `HRIS_SYNC_TOKEN`, then have your HR system or a scheduled script send `POST /api/integrations/hris/employees` with the header `X-Api-Key: <token>` and a body of `{"employees": [{"email": "...", "full_name": "...", "status": "active"}]}`.

Each record creates or updates an employee. Records with an inactive or terminated status deactivate the account, so that person can no longer sign in. HR and admin accounts are never changed by a sync.

## HR insights

The HR workspace opens with **Talent insights**:

- Open and closed roles, applications awaiting review, internal moves, and time to fill.
- Average applicant match and employee participation.
- Skill gaps: how many employees hold each skill your open roles need.
- Applications per open role.
- The most common workforce skills and headcount by department.

## Tests

From `backend/`:

```bash
pip install -r requirements.txt pytest && python -m pytest -q
```

## Run locally with Docker

1. Install Docker Desktop and make sure its engine is running.
2. From this folder, copy `.env.example` to `.env`. Set a private random `JWT_SECRET_KEY`, `INITIAL_ADMIN_EMAIL`, and a unique `INITIAL_ADMIN_PASSWORD` with at least 12 characters.
3. Start the app with `docker compose up --build`.
4. Open [http://localhost:8080](http://localhost:8080). Sign in as the configured admin and create HR accounts. HR users can then post jobs; employees can register and see those published jobs. The job list starts empty until an HR user posts a job.
5. API documentation is at [http://localhost:8000/docs](http://localhost:8000/docs).

The database and local resume files persist in Docker volumes. Stop the services with `docker compose down`; use `docker compose down -v` only when you intend to erase that local data.

## Run frontend without its container

Start the database and API using Docker Compose, then from `frontend/` run `npm ci` and `npm run dev`. Vite forwards `/api` requests to `http://localhost:8000`.

## Project layout

```text
frontend/   React, TypeScript, Vite, Nginx container
backend/    FastAPI, SQLAlchemy, Alembic migrations, resume parsing
docker-compose.yml   frontend, API, PostgreSQL, Redis, resume worker
```

## Deploy to Render

This repository includes a root-level `render.yaml` Blueprint for the frontend, FastAPI API, PostgreSQL database, Redis-compatible queue, and resume worker. From the Render dashboard, choose **New > Blueprint**, connect this GitHub repository, and review the resources and any charges before creating them.

Employee self-registration is enabled. HR and Admin roles are provisioned through the role-controlled admin flow; the API rejects requests to staff endpoints from other roles. For company deployment, set the frontend/API URLs to your approved internal access gateway and use a company-approved identity/access policy.

During Blueprint setup, provide these values when prompted:

- `CORS_ORIGINS`: the exact frontend origin, for example `https://talentflow-frontend.onrender.com` (no trailing slash).
- `VITE_API_BASE_URL`: the API origin plus `/api`, for example `https://talentflow-api.onrender.com/api`.
- `AZURE_STORAGE_CONNECTION_STRING`: the secret connection string for an Azure Blob Storage account. The backend and resume worker share this value. Resume uploads must use persistent external storage because Render service filesystems are ephemeral and a disk attached to one service cannot be shared with the other.
- `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD`: the first Admin account credentials, stored as Render secrets. The bootstrap command creates this account only when it does not already exist; it never prints the password.

The API and worker use `backend/` as their root directory. The API installs `requirements.txt`; its start command runs Alembic migrations, bootstraps the initial Admin if configured, and starts Uvicorn on Render's `$PORT`. No jobs are inserted automatically: an Admin creates HR accounts, and an HR user must post a job before it appears in the employee portal. The frontend uses `frontend/`, runs `npm ci && npm run build`, and publishes `dist/`. `VITE_API_BASE_URL` is a Vite build-time variable, so set it before the frontend build. The API accepts both PostgreSQL URL schemes and adapts Render's connection string to the installed `psycopg` driver.

After deployment, check `https://<api-host>/health` for `{"status":"ok"}`, sign in with the configured Admin, create HR accounts, then register an employee and upload a PDF or DOCX resume. The `/` route fallback is configured for React Router. Do not use GitHub Pages for this app: it cannot run the API, database, or worker.

All secrets belong in the hosting provider's secret manager, not GitHub. The root `.gitignore` excludes `.env` files and local npm caches while allowing the `.env.example` templates.
