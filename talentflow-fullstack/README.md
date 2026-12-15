# TalentFlow full-stack app

TalentFlow is a role-based internal employee experience application. React/Vite uses the FastAPI API, PostgreSQL for application data, and Redis/RQ for resume analysis. Employee profiles, jobs, match results, saved jobs, applications, and conversations are database-backed.

## Roles and first sign-in

- **Admin:** created once from `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD`; admins can create HR accounts.
- **HR:** provisioned by an admin; HR users can manage job categories and skills through separate API-backed catalogs, choose them from dropdowns when publishing, edit, and close their jobs, review employee profiles/resume text/applications, move applicants through the hiring pipeline, and reply to employee messages.
- **Employee:** self-registers and gets employee access; employees can search jobs, upload, replace, or delete a resume, see profile match scores, save jobs, apply when eligible, track and withdraw applications, plan their career, find mentors, and message HR.

The API enforces these roles independently of frontend navigation. Do not register HR/admin accounts through the employee registration page.

## Matching

Resume skills are matched to job skills through a skill taxonomy (`backend/app/skills_taxonomy.py`):

- **Aliases count as the same skill:** "JS" = "JavaScript", "ReactJS" = "React", "k8s" = "Kubernetes", "Postgres" = "PostgreSQL".
- **Implied skills count in full:** Django implies Python, Next.js implies React, EKS implies AWS and Kubernetes.
- **Related skills earn half credit:** MySQL experience counts toward a PostgreSQL requirement, Vue toward React, AWS toward Azure. Employees see these as "Related experience".
- Education is compared by level (a master's meets a bachelor's requirement), and the role score compares the words in the employee's desired role with the job title.

Extend the `ALIASES`, `IMPLIES` and `RELATED` tables to fit your organization's vocabulary.

### AI skill inference (optional)

Set `AI_SKILL_INFERENCE=true` and `ANTHROPIC_API_KEY` to have Claude read each resume and infer skills from the work described, not only skills listed by name. For example, "built the CI pipeline in GitHub Actions" counts toward a CI/CD requirement. Inferred skills are stored separately from listed skills and are shown as inferred.

- It is off by default. When on, resume text is sent to the Anthropic API.
- `AI_MODEL` (default `claude-opus-5-5`) and `AI_EFFORT` (default `low`) control the model and its effort.
- If the API is unavailable or declines a request, TalentFlow falls back to the rule-based extraction, so resume analysis never fails because of it.

## Hiring workflow

Applications move through **Applied → Shortlisted → Interview → Selected**, or **Not selected** at any stage. HR manages them on the **Pipeline** board and can add a note for the employee at each step, such as an interview time.

- Selecting an applicant closes the job and marks the other open applications as not selected.
- Employees see every application's stage and history under **My applications**, and can withdraw one that is still open.
- Closing or deleting a job closes its open applications.

## Notifications

Employees and HR get in-app notifications (the bell in the header) for new applications, every stage change and new messages.

- **Email:** set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM` and `SMTP_STARTTLS`. Email is sent through the Redis worker, or directly if Redis is unavailable.
- **Slack or Microsoft Teams:** set `HR_ALERT_WEBHOOK_URL` to an incoming-webhook URL to alert HR about new applications and messages.

## Career growth

**My growth** shows each employee:

- **Career paths:** open roles ranked by how close their skills are. A role is "Ready now" when they meet most requirements and have the experience, and "Next step" when they are part of the way there.
- **Skills to learn:** the missing skills that would open the most roles, with courses from HR's learning library. HR adds courses under **Learning library**. If a skill has no course, `LEARNING_SEARCH_URL` (for example `https://www.linkedin.com/learning/search?keywords={skill}`) supplies a search link.
- **Mentors:** colleagues who hold that skill and have opted in as mentors. Employees can ask for mentoring, and the mentor accepts or declines; both are notified.

## Single sign-on (company accounts)

Any OpenID Connect provider works: Microsoft Entra ID, Google Workspace, Okta, Auth0, Keycloak and others.

1. Register an app with your identity provider. Set its redirect URI to `<api origin>/api/auth/sso/callback`.
2. Set `OIDC_ISSUER`, `OIDC_CLIENT_ID`, `OIDC_CLIENT_SECRET`, `OIDC_REDIRECT_URI`, `FRONTEND_URL` and, optionally, `SSO_ALLOWED_DOMAINS` and `OIDC_PROVIDER_NAME`. See `backend/.env.example`.
3. The sign-in page then shows **Sign in with <provider>**. First-time users get an employee account (turn this off with `SSO_AUTO_PROVISION=false`). Existing HR and admin accounts are linked by email and keep their role.

To require company sign-in, set `EMPLOYEE_SELF_REGISTRATION=false`.

## HR-system employee sync

### Built-in connectors

Set `HRIS_PROVIDER` and the provider's settings, then run a sync from **Admin → HR-system connection** or on a schedule:

| Provider | `HRIS_PROVIDER` | Settings |
|---|---|---|
| BambooHR | `bamboohr` | `BAMBOOHR_SUBDOMAIN`, `BAMBOOHR_API_KEY` |
| Workday | `workday` | `WORKDAY_REPORT_URL` (a RaaS custom report in JSON format), `WORKDAY_USERNAME`, `WORKDAY_PASSWORD` |
| SAP SuccessFactors | `successfactors` | `SUCCESSFACTORS_BASE_URL` (OData API host), `SUCCESSFACTORS_USERNAME` (`user@companyId`), `SUCCESSFACTORS_PASSWORD` |

For a scheduled sync, run this from `backend/`, for example nightly from cron or a Render cron job:

```bash
python -m scripts.sync_hris
```

Set `HRIS_DEACTIVATE_MISSING=true` to deactivate employees who were imported from the HR system and no longer appear in it. Employees who registered themselves are never deactivated this way.

### CSV import and push

- **CSV import:** Admins upload a CSV export from any HR system or a spreadsheet in the admin console. Columns: `email` (required), `full_name`, `employee_id`, `department`, `years_experience`, `highest_education`, `status`. Common header names such as "Work Email" and "Employee ID" are recognized.
- **Automatic push:** Set `HRIS_SYNC_TOKEN`, then have your HR system or a scheduled script send `POST /api/integrations/hris/employees` with the header `X-Api-Key: <token>` and a body of `{"employees": [{"email": "...", "full_name": "...", "status": "active"}]}`.

Each record creates or updates an employee. Records with an inactive or terminated status deactivate the account, so that person can no longer sign in. HR and admin accounts are never changed by a sync. Every sync is listed under **Recent syncs** with its counts and any errors.

## HR insights and reports

The HR workspace opens with **Talent insights**. Filter by date range and department:

- Open and closed roles, applications awaiting review, internal moves, time to fill, average applicant match and employee participation.
- **Trends:** applications, internal moves and roles posted for each of the last 12 months.
- **Hiring funnel:** how many applications reached each stage.
- Skill gaps for open roles, applications per open role, the most common workforce skills and headcount by department.

**Exports:** download Applications, Employees, Skill gaps and Monthly trends as CSV files, filtered the same way, from the insights panel or `GET /api/hr/reports/{applications|employees|skill-gaps|trends}.csv`.

## Reliability

- `GET /health` reports that the API is up; `GET /health/ready` also checks the database and Redis and returns 503 if either is down. Docker Compose uses it as the API health check.
- Every response carries an `X-Request-ID` header, which also appears in the API log for that request.
- Sign-in is rate limited per IP address and per account, and registration per IP address. Limits are shared through Redis, with an in-process fallback.
- GitHub Actions (`.github/workflows/ci.yml`) runs the migrations against PostgreSQL, checks that they match the models, runs the backend tests and builds the frontend on every push and pull request.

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

## Deploy to Vercel

The repository root holds everything Vercel needs: `vercel.json`, the Python API function `api/index.py` and its `requirements.txt`. One Vercel project serves the React app and the API on the same domain, so no CORS or API URL settings are needed.

1. In Vercel, choose **Add New → Project** and import this GitHub repository. Keep the root directory as the repository root; `vercel.json` sets the build.
2. Add a PostgreSQL database: in the project, open **Storage**, add **Neon** (Postgres) from the Marketplace and connect it to the project. This sets `DATABASE_URL`.
3. Under **Settings → Environment Variables**, add:
   - `JWT_SECRET_KEY`: a long random value, for example the output of `openssl rand -hex 32`. Required.
   - `INITIAL_ADMIN_EMAIL` and `INITIAL_ADMIN_PASSWORD` (at least 12 characters): the first admin account.
   - `CRON_SECRET`: a long random value. Vercel Cron sends it when it runs the nightly HR-system sync.
   - Any optional settings from `backend/.env.example`: single sign-on, HR-system connector, email, Slack/Teams, AI skill inference.
4. Deploy, then sign in with the admin account.

How the app runs on Vercel:

- **Database migrations** run automatically when the API starts (`AUTO_MIGRATE`, on by default on Vercel), and the first admin is created then.
- **Resume analysis and emails** run within the request, because Vercel has no background worker. Set `REDIS_URL` only if you also run a worker elsewhere.
- **Resume files** are stored in the database (`RESUME_STORAGE=database`), because Vercel has no persistent disk. Set `AZURE_STORAGE_CONNECTION_STRING` to use Azure Blob Storage instead.
- **Resumes** must be 4 MB or smaller, to fit Vercel's request-size limit.
- **HR-system sync** runs every night at 02:00 UTC through Vercel Cron (`/api/cron/hris-sync`) when `HRIS_PROVIDER` and `CRON_SECRET` are set. Admins can also run it from the admin console.
- **Single sign-on:** register `https://<your-domain>/api/auth/sso/callback` with your identity provider. The redirect URI and frontend URL default to the project's production domain.
- **Rate limits** are counted per server instance unless `REDIS_URL` is set, so they are looser than with Redis.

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
