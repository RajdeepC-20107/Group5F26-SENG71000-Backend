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
│   ├── gpx_parser.py           Reads a drive's track points (position and time) from its GPX file
│   ├── event_detector.py       The grader: finds hard braking, hard acceleration and speeding in the track
│   ├── scoring.py              Penalty weights and the score calculation (scaled by distance)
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
| POST | `/users/{user_id}/drives` | Upload a finished drive's GPX file; the backend grades it and saves the track, score and penalties |
| GET | `/users/{user_id}/drives/{track_id}/url` | A short-lived signed link to download the drive's GPX file |

### Uploading a drive
The app sends the GPX file as `multipart/form-data`. The backend grades the drive from the GPS track
alone (see [How a drive is graded](#how-a-drive-is-graded)), stores the GPX in Supabase Storage and saves
the track, score and the penalties it found.

```bash
POST /users/1/drives
  file: drive.gpx
  distance_m: 12450.5
```
Every track point needs `lat`, `lon` and a `<time>`.
`distance_m` is optional: how far the drive went in metres, as measured by the app. It's saved with the
track but **not** used for the score. It can't be negative, and drives uploaded without it have `null` distance.

The app doesn't send penalties: the backend finds them. A `penalties` field from an older app version is ignored.

Test it with curl (with the server running):
```powershell
curl.exe -X POST http://127.0.0.1:8000/users/1/drives -F "file=@samples/14-Oct-2026-2124.gpx"
```

Response (`201 Created`):
```json
{
  "score_id": 7,
  "track_id": 7,
  "score": 95,
  "start_time": "2026-11-18T08:00:00Z",
  "end_time": "2026-11-18T08:30:00Z",
  "track_object": "tracks/1/2f6c1e9a0b8d4c3e9f7a1b2c3d4e5f60.gpx",
  "distance_m": 10050.0,
  "gpx_distance_m": 10012.4,
  "penalties": [{"occurred_at": "2026-11-18T08:10:00Z", "penalty_type": "hard_brake"}],
  "size": 908,
  "profile_score": 81
}
```

- `track_object` is the key inside the storage bucket, not a path on the server.
- `gpx_distance_m` is how far the drive went according to the GPX track; this is the distance the score uses.
- `penalties` are the events the grader found, also saved in the `Penalties` table.
- `profile_score` is the user's new average across all their drives.
- The file limit defaults to **4 MiB** (`MAX_GPX_BYTES`). Vercel rejects request bodies over
  4.5 MB before the app runs, so a longer drive returns `413 FUNCTION_PAYLOAD_TOO_LARGE`.
  Raise `MAX_GPX_BYTES` on a server without that cap (e.g. the VPS).

### How a drive is graded
All of this happens on the backend, so Android and iOS always get the same score for the same drive.

**1. Find penalty events in the GPS track** (`driverkarma/services/event_detector.py`)
- The track is split wherever the phone stopped recording for more than 5 seconds; nothing is
  measured across a gap.
- Speed is worked out over a short window (about 2 seconds) so GPS jitter mostly cancels out, and
  readings no car could produce (over 250 km/h, or accelerating/braking harder than 8 m/s²) are
  thrown away as GPS glitches.
- A reading past a threshold only becomes an event when it lasts several readings in a row:

  | Event | Threshold | Must last |
  |---|---|---|
  | `hard_brake` | slowing by 3.5 m/s² or more (about 0.35 g) | 2 readings |
  | `hard_acceleration` | speeding up by 3 m/s² or more (about 0.3 g) | 2 readings |
  | `speeding` | over 100 km/h (GPX has no speed limits, so this is a fixed limit) | 5 readings |

- Speeding is punished by **how fast** and **how long**:
  - one `speeding` event for each band held: over 100, 120, 140, 160, 180 and 200 km/h
  - one more for every 30 seconds spent over 100 km/h

  | Speeding | Events |
  |---|---|
  | 103 km/h for 10 s | 1 |
  | 150 km/h for 10 s | 3 (over 100, 120, 140) |
  | 103 km/h for 95 s | 4 (1 + one each at 30, 60, 90 s) |
  | 150 km/h for 90 s | 6 (3 bands + 3 for time) |

  Each event is saved with the time it started, so an appeal can point at the exact moment.
  `sharp_turn` and `phone_use` aren't detected yet.

**2. Score the events against the distance** (`driverkarma/services/scoring.py`)
- Each event type has a weight: the points it costs per **10 km** of driving
  (`hard_brake` 5, `hard_acceleration` 5, `speeding` 8).
- `deduction = (sum of the weights) × (10 km ÷ distance driven)`, using the distance measured from the GPX.
- Drives shorter than **5 km** count as 5 km, so one event on a very short trip can't wipe out the score.
- `score = 100 − deduction`, rounded down (so any penalty costs at least 1 point), never below 0.

| Drive | Events | Score |
|---|---|---|
| 10 km | 1 hard brake | 95 |
| 2 km (counts as 5 km) | 1 hard brake | 90 |
| 200 km | 40 hard brakes (same rate as 1 per 5 km) | 90 |
| 200 km | 1 hard brake | 99 |

All thresholds and weights are placeholders for the team to tune; each lives in one place at the top of
its file. `scoring_notes` stay empty on upload; they're only filled in if a driver appeals and the appeal
is denied.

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
