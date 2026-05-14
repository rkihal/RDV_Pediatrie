# Deploying to Dokploy

## 1. Create a Postgres service
In Dokploy → **Create Service → Postgres**. Note the generated credentials:
- user, password, database name
- Internal host: usually the service name (e.g. `rdv-pediatrie-db`)

## 2. Create the application
**Create Application → Docker** (build from this repo).
- Provider: GitHub/Git, point to this repo and branch.
- Build type: **Dockerfile** (auto-detected).
- Port: `8000`.

## 3. Environment variables
Set in the application's **Environment** tab:

```
SECRET_KEY=<long random string>
DATABASE_URL=postgresql://<user>:<password>@<postgres-service-host>:5432/<db>
```

Generate `SECRET_KEY` locally with:
```
python -c "import secrets; print(secrets.token_hex(32))"
```

## 4. Domain
Add a domain in Dokploy and enable HTTPS (Let's Encrypt). Internal port stays `8000`.

## 5. Deploy
Click **Deploy**. The container runs `entrypoint.sh` which:
1. Runs `init_db.py` (creates tables, roles, permissions, and the default `admin` user on first boot).
2. Starts gunicorn with 3 workers on port 8000.

## 6. Post-deploy
**Immediately log in as `admin` / `admin123` and change the password** (or seed a different user before exposing the domain). The default credentials are insecure.

## Notes
- `init_db.py` is idempotent — safe to run on every container start.
- The healthcheck hits `/login`. If you change auth routes, update the `HEALTHCHECK` in the Dockerfile.
- SQLite remains the fallback when `DATABASE_URL` is unset (local dev only).
