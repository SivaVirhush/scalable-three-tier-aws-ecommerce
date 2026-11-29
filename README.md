# Scalable Three-Tier AWS E-Commerce Platform

Form & Field is an e-commerce platform with a React storefront and admin dashboard, a FastAPI API, and a PostgreSQL data tier. It covers catalogue browsing, cart and checkout, pay-on-delivery orders, and store administration.


## Architecture

Locally, the React frontend calls FastAPI under `/api/v1`. FastAPI uses PostgreSQL for persistent data and can use Redis for shared sessions and public category metadata. The AWS design targets three Availability Zones in Hyderabad (`ap-south-2`).

```mermaid
flowchart LR
    Browser["Shopper or administrator"] --> DNS["Route 53"]
    DNS --> CDN["CloudFront"]
    CDN -->|Static files via OAC| S3["Private S3 bucket"]
    CDN -->|API requests| ALB

    subgraph VPC["VPC across three Availability Zones"]
        subgraph Public["Public subnets"]
            ALB["Application Load Balancer"]
        end
        subgraph Private["Private application and data tiers"]
            API["FastAPI on EC2 Auto Scaling Group"]
            DB["RDS for PostgreSQL"]
            Redis["ElastiCache for Redis"]
        end
        ALB -->|Port 8000| API
        API --> DB
        API --> Redis
        API -.->|Outbound egress| NAT["Regional NAT Gateway"]
    end

    API -.->|Metrics and logs| CW["CloudWatch"]
    VPC -.->|VPC Flow Logs| CW
```

The diagram shows the same-origin API option. A separate HTTPS API hostname is supported. The design uses ACM for TLS, IAM for workload and deployment access, and Regional NAT Gateway for private subnet egress.

## Technology and responsibilities

| Tier | Stack | Responsibilities |
| --- | --- | --- |
| Presentation | React, Vite, React Router, Tailwind CSS, Axios | Catalogue, product details, cart, checkout, account and order views, and admin workflows |
| Application | Python, FastAPI, Pydantic, Uvicorn | REST endpoints, authentication, authorization, inventory, orders, coupons, reviews, and payment-on-delivery records |
| Data | PostgreSQL, SQLAlchemy 2.0, Psycopg, Alembic, Redis | Durable store records, schema migrations, shared sessions, and a short-lived category cache |

PostgreSQL is the source of truth for users, products, inventory, and orders. Checkout uses database transactions, row locks, and a client-supplied idempotency key to protect inventory and prevent duplicate orders on retries. PostgreSQL-backed sessions are the local default. Redis mode stores session state across API processes, rotates refresh tokens atomically, and checks account status and session version in PostgreSQL. If Redis is unavailable, session-dependent requests return HTTP 503 and category reads fall back to PostgreSQL.

## Security and scalability

- Passwords are hashed with Argon2. Short-lived JWT access tokens are paired with HTTP-only refresh cookies. Production settings require secure cookies and explicit HTTPS CORS origins.
- The API enforces customer ownership checks and admin roles. API responses are marked `no-store`. The CloudFront design keeps API caching disabled.
- Production configuration requires verified database and Redis TLS. Keep credentials in the service environment or secret store. Share the signing key and Redis namespace across API instances.
- Size PostgreSQL connection limits for the number of EC2 instances and workers. Use `/health` for dependency readiness and `/health/live` for process liveness. JSON request logs include a request ID, route, status, and latency.

## Local setup

Use Python 3.12 or newer, Node.js 22 or newer, and PostgreSQL. Docker Compose is optional.

1. **Start PostgreSQL.** Copy the root [.env.example](.env.example) to `.env`, set a local `POSTGRES_PASSWORD`, and run `docker compose up -d postgres` from the project root. Compose exposes PostgreSQL on `127.0.0.1:5433`. For an existing PostgreSQL installation, create a dedicated local database and user.
2. **Configure FastAPI.** Copy [backend/.env.example](backend/.env.example) to `backend/.env`. Set `DATABASE_URL` using the local database credentials and URL-encode any special characters. Generate `SECRET_KEY` using `python -c "import secrets; print(secrets.token_urlsafe(48))"` and keep it in the local environment file.
3. **Start the backend.** From `backend`, run `python -m venv .venv`. Activate it with `./.venv/Scripts/Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS/Linux. Then run:

   ```sh
   python -m pip install -r requirements.txt
   python -m alembic upgrade head
   python -m scripts.seed
   python -m scripts.create_admin admin@example.com
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   The seed command creates a sample catalogue. The admin command prompts for a password.

4. **Start the frontend.** In a second terminal, run `npm ci` and `npm run dev` from `frontend`. Open the [storefront](http://localhost:5173), [admin login](http://localhost:5173/admin/login), or [API documentation](http://localhost:8000/docs).
5. **Enable Redis if needed.** Run `docker compose up -d redis` from the project root. Set `SESSION_BACKEND=redis` and `REDIS_URL=redis://127.0.0.1:6379/0` in `backend/.env`, then restart the API. If you change `REDIS_PORT`, match it in the URL. Switching session backends requires users to sign in again.

For custom frontend or API ports, set `VITE_API_URL` in `frontend/.env.development.local` and add the frontend origin to `CORS_ORIGINS` in `backend/.env`.

## Testing and verification

Point `DATABASE_URL` at a **dedicated PostgreSQL test database**. From `backend`, run:

```sh
python -m alembic upgrade head
python -m alembic check
python -m scripts.seed
python -m pytest -q
```

The suite exercises role and ownership boundaries, duplicate checkout, last-unit inventory concurrency, order cancellation, and category updates. Run it again with a fresh test database, `SESSION_BACKEND=redis`, a test Redis service, and a dedicated `REDIS_KEY_PREFIX` to include the Redis rotation, expiry, cache, and outage cases.

Run `npm run build` in `frontend` to produce `dist/`. For a local build that calls the development API, use `npm run build:local` and `npm run preview`. Add the preview origin to the backend CORS list.

## AWS design and operations

- The VPC design spans three Availability Zones with a public ALB and a private EC2 Auto Scaling group. Regional NAT Gateway provides outbound connectivity in the design.
- RDS stores durable data. ElastiCache shares session and category cache data across API instances. Alembic manages schema changes.
- CloudFront serves static assets from private S3 via Origin Access Control. Route 53 handles DNS, and ACM covers the HTTPS endpoints.
- CloudWatch covers metrics, application logs, and VPC Flow Logs. The deployment checklist covers authentication, failover, backups, load testing, and rollback.


See the [AWS deployment guide](docs/aws-deployment.md) for environment settings, process startup, and cache behavior. Storefront image provenance is documented in [the image prompts](IMAGE_PROMPTS.md).
