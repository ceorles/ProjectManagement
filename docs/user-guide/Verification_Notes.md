# DLL Library documentation verification notes

Verified December 10, 2026 (Asia/Manila).

## Deployment and access

- The repository’s documented Render URL, [https://dll-library.onrender.com/](https://dll-library.onrender.com/), returned **Not Found** in the browser. The current production address and supplied Admin login could not be verified. The guide directs campus users to the current link from the library.
- All 22 captures show the checked-out DLL Library application served by React/Vite and Django on Windows loopback. An existing local SQLite database was copied before use. The public site and existing Student, Admin, Librarian and Student Assistant demo accounts were checked in that copy. Source assets include selected crops of the captures, with background account information excluded where possible.
- The SQLite copy had no active approved reservation. There is no student QR capture. Reservation submission, approval, rejection, cancellation, check-in and check-out, account creation and editing, settings saves, and PWA installation were reviewed in the implementation. Those actions were not submitted during the documentation session. The browser check reached the seat, whole-table and computer request review screens and verified student reservation details using a completed booking.

## Implementation observations

- The README’s role table lists Librarian reports. The current Reports route and Reports API both require Admin. Admin and Librarian reservation approvals are supported by the actual API permissions.
- The Login API sets the account's last sign-in and writes an activity log. An API request can also trigger reservation processing through middleware. Live sign-in or authenticated reads would therefore be unsuitable for a strict no-production-writes run. This verification used an isolated copy.
- Before local startup, the effective configuration was checked without printing credentials. The checkout's default connection resolved to the Supabase pooler host `aws-0-ap-southeast-1.pooler.supabase.com` and database `postgres`. The override used SQLite with a local copy path and no database host.
- Django reported two pending users migrations, 0004 and 0005, on the older local SQLite copy. The verified screens loaded using the existing schema. No migrations ran. This verification does not certify the effects of the unapplied data migrations.
- The existing virtual environment activated successfully on the Windows host. The shell sandbox could not launch its redirected Python executable or serve localhost to the browser. The successful browser run used loopback ports 8001 and 5174 on the Windows host with a SQLite override and the background scheduler disabled.
- Shutdown was tested with Ctrl+C in both terminals, followed by Y at Vite’s Windows batch-job prompt. The original SQLite file was checked by hash. No application code, environment files, database structures, Render configuration or production Supabase records were modified.

## Project sources checked

- Project and setup references included `README.md`, `PROGRESS.md`, `docs/RENDER_DEPLOYMENT_GUIDE.md`, `render.yaml`, `backend/requirements.txt`, `backend/.env.example`, `backend/build.sh`, `backend/start.sh`, `frontend/package.json`, `frontend/.env.example` and `frontend/vite.config.js`.
- Frontend checks covered `frontend/src/App.jsx`, role navigation and guards, the public and signed-in layouts, authentication and API services, student and Admin pages, the shared account pages, staff reservation and report pages, and the booking, seat, check-in, settings and install controls.
- Backend checks covered database settings, API routing and permissions in `backend/config/`, and the relevant models, serializers, views, services and URL configurations in `users/`, `reservations/`, `seats/`, `library/`, `notifications/`, `reports/` and `activity/`. Management command review covered library setup, demo data, backup and restore, student ID updates and scheduled reservation processing.
