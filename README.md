# Group5F26-SENG71000-Backend

All Repositories:
- https://github.com/RajdeepC-20107/Group5F26-SENG71000-AndroidFrontend
- https://github.com/RajdeepC-20107/Group5F26-SENG71000-iOSFrontend
- **https://github.com/RajdeepC-20107/Group5F26-SENG71000-Backend**


# DriverKarma Backend

FastAPI backend with a Supabase (PostgreSQL) database and Storage bucket for the driver scoring app.

## Requirements
- Python 3.10 or newer
- A Supabase project with the `Users`, `DriverScores`, `Tracks` and `Penalties` tables
- A **private** Supabase Storage bucket for the uploaded GPX files (the default name is `gpx-files`)
- The project's `SUPABASE_URL` and secret key (ask a team member; never commit them)

## Python packages
Listed in `requirements.txt` and installed in step 2 below.

| Package             | Purpose                                 |
|---------------------|-----------------------------------------|
| `fastapi`           | Web framework for the API               |
| `uvicorn[standard]` | Server that runs the FastAPI app        |
| `supabase`          | Python client for the Supabase database |
| `python-dotenv`     | Loads secrets from the `.env` file      |
| `bcrypt`            | Hashes and checks passwords             |
| `python-multipart`  | Lets FastAPI receive file uploads       |
| `defusedxml`        | Reads uploaded GPX files safely         |
| `pytest`            | Runs normal and endpoint tests          |
| `pydantic`          | Ensures incoming data matches formats   |

## Setup

### 1. Create and activate a virtual environment

Run this from the project folder. Pick your operating system.

**Windows (PowerShell)**
```powershell
python -m venv venv
venv\Scripts\activate
```
If PowerShell says scripts are disabled, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, then activate again.

**Windows (Command Prompt)**
```cmd
python -m venv venv
venv\Scripts\activate.bat
```

**macOS**
```bash
python3 -m venv venv
source venv/bin/activate
```
If `python3` isn't found, install Python from python.org or with `brew install python`.

**Linux**
```bash
python3 -m venv venv
source venv/bin/activate
```
On Debian/Ubuntu, if you get an error about `ensurepip` or `venv`, install it first:
`sudo apt install python3-venv python3-pip`

When it works, your prompt starts with `(venv)`. Run `deactivate` to leave the environment.

### 2. Install the packages
With the environment active (same command on every OS):
```bash
pip install -r requirements.txt
```

### 3. Configure secrets
Copy the example file and fill in the real values.

macOS / Linux:
```bash
cp .env.example .env
```
Windows (PowerShell):
```powershell
copy .env.example .env
```

Then edit `.env`:
```
SUPABASE_URL=https://<your-project-ref>.supabase.co
SUPABASE_SECRET_KEY=<your-secret-key>
SUPABASE_BUCKET=gpx-files
```
- Get the URL and key from **Project Settings → API Keys** in the Supabase dashboard.
- The URL must end at `.supabase.co`, with no extra path such as `/rest/v1/`.
- `SUPABASE_BUCKET` is the **Storage → Buckets** name. Create it as a **private** bucket; the backend uploads
  with the secret key and hands the apps short-lived signed links.
- No quotes and no spaces around `=`.
- `.env` is listed in `.gitignore`. Never commit it or paste the key in chat or screenshots.

### 4. Run the server
```bash
python -m uvicorn main:app --reload
```
Open http://127.0.0.1:8000/docs in a browser to test the endpoints.
Press `Ctrl+C` in the terminal to stop the server. Restart it after changing `.env`.

> Without activating the environment, call the environment's Python directly:
> `venv/bin/python -m uvicorn main:app --reload` (macOS/Linux) or
> `venv\Scripts\python -m uvicorn main:app --reload` (Windows).

## Project structure
The code is split into layers that match the system design. Each layer only calls the one below it.

```
main.py                     Entry point: creates the FastAPI app and plugs in the controllers
driverkarma/
├── config.py               Settings from .env (Supabase keys, bucket name, upload size limit)
├── database.py             The one Supabase client every DAO shares
├── controllers/            Receive HTTP requests and return responses
│   ├── login_controller.py     POST /login
│   ├── score_controller.py     GET  /users/{user_id}/scores
│   └── drive_controller.py     POST /users/{user_id}/drives, GET /users/{user_id}/drives/{track_id}/url
├── services/               The use case logic
│   ├── auth_service.py         Logging in with a username or driver's licence number
│   ├── score_history_service.py  A user's scores with their tracks and penalties
│   ├── drive_service.py        Get and save driving score: checks, scores and saves an uploaded drive
│   ├── gpx_parser.py           Reads a drive's start and end time from its GPX file
│   ├── scoring.py              Penalty weights and the score calculation
│   ├── password_hasher.py      bcrypt password checks
│   └── errors.py               ServiceError, turned into an HTTP error response in main.py
├── daos/                   The only code that talks to Supabase
│   ├── user_dao.py             Users table
│   ├── track_dao.py            Tracks table
│   ├── driver_score_dao.py     DriverScores table
│   ├── penalty_dao.py          Penalties table
│   └── track_storage.py        GPX files in the Storage bucket
└── models/                 Shapes of the data passed between the layers
    ├── user.py, login.py, penalty.py, drive.py
```

## Endpoints
| Method | Path | Description |
|---|---|---|
| POST | `/login` | Sign in with username or driver's license number and password |
| GET | `/users/{user_id}/scores` | A user's scores with tracks and penalties |
| POST | `/users/{user_id}/drives` | Upload a finished drive; the backend scores it and saves the track, score and penalties |
| GET | `/users/{user_id}/drives/{track_id}/url` | A short-lived signed link to download the drive's GPX file |

### Uploading a drive
The app sends the GPX file and the penalty events it detected as `multipart/form-data`.
The backend calculates the score (rules in `driverkarma/services/scoring.py`), stores the GPX in Supabase Storage
and saves the track, score and penalties.

```bash
POST /users/1/drives
  file: drive.gpx
  penalties: [{"occurred_at": "2026-11-18T08:10:00Z", "penalty_type": "hard_brake"}]
  distance_m: 12450.5
```
Allowed `penalty_type` values: `hard_brake`, `hard_acceleration`, `sharp_turn`, `speeding`, `phone_use`.
`penalties` is optional. Times must include a timezone (e.g. `Z` for UTC), and every penalty
must fall inside the drive.
`distance_m` is optional too: how far the drive went in metres, as measured by the app. It can't be negative,
and drives uploaded without it have `null` distance.

Response (`201 Created`):
```json
{
  "score_id": 7,
  "track_id": 7,
  "score": 95,
  "start_time": "2026-11-18T08:00:00Z",
  "end_time": "2026-11-18T08:30:00Z",
  "track_object": "tracks/1/2f6c1e9a0b8d4c3e9f7a1b2c3d4e5f60.gpx",
  "distance_m": 12450.5,
  "size": 908,
  "profile_score": 81
}
```

- `track_object` is the key inside the storage bucket, not a path on the server.
- `profile_score` is the user's new average across all their drives.
- The file limit defaults to **4 MiB** (`MAX_GPX_BYTES`). Vercel rejects request bodies over
  4.5 MB before the app runs, so a longer drive returns `413 FUNCTION_PAYLOAD_TOO_LARGE`.
  Raise `MAX_GPX_BYTES` on a server without that cap (e.g. the VPS).

### Downloading a drive
The bucket is private, so use the signed-link endpoint rather than building a URL yourself:
```bash
GET /users/1/drives/7/url
```
```json
{"url": "https://<project>.supabase.co/storage/v1/object/sign/gpx-files/tracks/1/....gpx?token=...", "expires_in": 3600}
```
Links expire after one hour by default. Pass `?expires_in=300` for a shorter link (clamped to 60–86400 seconds).

## Deploying to Vercel
Vercel detects the FastAPI `app` in `main.py` automatically, so no rewrite rules are needed.

1. Import the GitHub repository in Vercel.
2. Add the environment variables under **Project Settings → Environment Variables**:
   `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, and `SUPABASE_BUCKET` (leave `MAX_GPX_BYTES` unset).
3. Deploy. Pushes to `main` deploy automatically through the Vercel Git integration.
4. Keep the VPS deployment as the primary server; Vercel is the fallback. Both deploy the same commit:
   `.github/workflows/deploy_vps.yml` deploys over SSH while Vercel builds independently.

`vercel.json` sets a 60-second `maxDuration` for the function, and `.python-version` pins Python 3.12.
The function filesystem is read-only except for `/tmp`, which is why uploads are staged in a temporary
directory and then stored in Supabase Storage. To run the app locally the Vercel way: `vercel dev`.

## Troubleshooting

Below are some common errors that could happen on setup and how to fix them

| Problem | Fix |
|---|---|
| `getaddrinfo failed` or connection errors | `SUPABASE_URL` is wrong, still a placeholder, or you're offline |
| `KeyError: 'SUPABASE_URL'` | `.env` is missing or not in the project root |
| `Attribute "app" not found in module "main"` | `main.py` is empty, unsaved or in a different folder |
| `ModuleNotFoundError` | The environment isn't active, or `pip install -r requirements.txt` wasn't run |
| `Address already in use` | Another server is running. Stop it, or use `--port 8001` |
| `.env` changes have no effect | Restart the server, and check for old values in your shell with `echo $SUPABASE_URL` |
| `Bucket not found` on upload | `SUPABASE_BUCKET` doesn't match a bucket name in **Storage → Buckets**, or the bucket wasn't created |
| `new row violates row-level security policy` on storage | `SUPABASE_SECRET_KEY` is the anon key; use the project's **secret** key so uploads bypass storage RLS |
| `413 FUNCTION_PAYLOAD_TOO_LARGE` on Vercel | The request body is over Vercel's 4.5 MB cap. Send a shorter drive or raise `MAX_GPX_BYTES` only on the VPS |
| `Read-only file system` on Vercel | The app is writing outside `/tmp`. Uploads must go through Supabase Storage |
