# Lai Yoke Yau — portfolio and owner workspace

Public portfolio, private portfolio editor and freelance bookkeeping. Public contact consists only of email, WhatsApp and LinkedIn links. There are no public pricing or enquiry pages.

## Cloud architecture

- Vercel runs `app.py` (Flask), serving the public files in `dist/` and owner UI in `private/`.
- Supabase PostgreSQL stores portfolio entries, client projects, invoices, payments, expenses, audit history and temporary owner sessions.
- Supabase Auth verifies the single owner's password. There is no public registration endpoint. `OWNER_USER_ID` must match the authenticated Supabase user.
- Supabase Storage holds uploaded images in the **private** `portfolio-images` bucket. Public image requests are allowed only for images referenced by a published project, using links that expire after 60 seconds.

## Initial setup

1. Create a free Supabase project in Singapore. Disable automatic table exposure and enable automatic RLS.
2. Run `supabase/schema.sql` in its SQL editor. App tables live in the unexposed `portfolio` schema; anonymous and authenticated API roles have no grants or policies on them.
3. Create the owner's confirmed Supabase Auth user using their email and a strong password. Disable public sign-ups in Supabase Auth.
4. Create a private `portfolio_app` database login with a generated password and run `supabase/app-role.sql`. It grants access only to the app schema and its tables. Set the variables from `.env.example` in Vercel. Use this login with the **transaction pooler** connection string and `sslmode=require`. URL-encode special characters in its password. Keep the service-role key server-side.
5. Import the local SQLite snapshot with `python tools/migrate_to_supabase.py --sqlite /path/to/portfolio.sqlite3` in an environment containing `DATABASE_URL`. This refuses to overwrite an occupied destination and excludes local credentials/sessions. Import images separately into the private bucket with unchanged filenames.
6. Push to `main` to trigger the linked Vercel project. The existing project is named `laiyokeyau`.

## Owner workflow

Use **Website content** to edit the profile, introduction, contact details, page headings, section visibility, about text, experience, education, awards, skills, certifications and photo galleries. Choose a section, edit its fields, then **Save & publish**. List entries can be added, removed, reordered or hidden. Image fields support uploads; certificate fields also accept verification links. Public contact details do not change the private owner login.

Content is stored in Supabase and rendered into the public HTML on every request, including the page title and description. Routine edits need no deployment. Conflicting edits from another tab are rejected without overwriting them. Saved edits appear in the activity log and `site_content` is included in records backups. Deploying this feature requires `supabase/migrations/20260928_site_content.sql`, which preserves any existing content.

Open `/admin` and sign in with the owner password. Add or edit portfolio entries, images (JPG/PNG/WebP up to 3 MB), sort order and published status. Each project has its own gallery of up to 20 screenshots. Add several images at once, remove them or change their order; the first is the cover. Visitors open the gallery from that project’s card. Draft images require sign-in.

Record agreed fees under Client projects, issued milestones under Invoices, and actual deposits/balances under Payments received. Record expenses with business-use percentages and original receipt references. Mark corrections void rather than deleting history. Keep original receipt files separately.

Amounts are MYR stored as integer sen. Selected-year received income uses payment dates, expenses use paid dates and invoiced totals use issue dates. Outstanding balances and credits include all active invoices/payments, regardless of year. Net cash is not taxable profit. CSV exports include void flags and escape spreadsheet-formula text.

## Security and backups

Owner sessions are random opaque tokens; only their hashes are stored. Production cookies are Secure, HTTPOnly and SameSite Strict. Writes require a trusted origin and CSRF token. Database locks protect concurrent changes. Login attempts are limited in the database, so the limit applies across Vercel instances. Changing the owner password through the workspace clears all owner sessions.

Admin and private API responses send `X-Robots-Tag: noindex, nofollow`; the admin HTML also includes the robots meta tag. These directives do not replace authentication. The public portfolio remains indexable.

**Download records JSON** exports portfolio entries, financial records and change history. It does not include account credentials or image bytes. Export the `portfolio-images` bucket separately through Supabase Storage and keep it alongside the JSON. CSV is useful for bookkeeping but is not a complete backup. Supabase Free does not include automatic backups and may pause inactive projects.

To restore a records backup into an empty database, use the same column-preserving import approach as `tools/migrate_to_supabase.py`, preserving IDs and resetting identity sequences. Restore the image bucket with the original filenames. Recreate owner access separately.

Records support tax preparation; they do not calculate tax, decide expense deductibility or submit tax returns/MyInvois documents.

### Yearly journey (lifetime portfolio)

Open **Yearly journey** in `/admin` to log what you learned (`learned`), built/done (`done`), and reflected on (`reflection`) for each year, plus an optional year overview with annual theme, summary, highlights, and up to 12 photos.

Every entry and year overview has its own **Show publicly on /journey** checkbox (new entries default to **Private**). Public items render at `/journey` with year/type filters and a compact preview on `/`. Private items and their uploaded images stay owner-only and return 404 when signed out. Both `journey_years` and `journey_entries` are included in the private JSON backup and the `Yearly journey` CSV export.

Financial records remain strictly private in `/admin` and never appear on `/` or `/journey`. Use the **Hide numbers** toggle in the `/admin` topbar to blur all RM amounts while screen-sharing (remembered in browser storage).

For an existing cloud installation, apply `supabase/migrations/202612280001_lifetime_journey.sql` before deploying this feature.

### Year goals & year-end review

Inside **Yearly journey**, each year also includes a **goals & year-end review** panel. Set goals with an optional category, target criteria, status (`planned`, `in_progress`, `achieved`, `partial`, `dropped`), and year-end review note. New goals default to **Private**; toggle **Show this goal publicly on /journey** per goal to share selected goals and reviews publicly. `journey_goals` is included in JSON backups and the `Year goals` CSV export.

For an existing cloud installation, apply `supabase/migrations/202612280002_journey_goals.sql` before deploying this feature.

Open **Year goals** in `/admin` for a dedicated view of your goals, private progress bars (`0–100%`), and timestamped **What I learned** progress check-ins (with an optional toggle to also log a Private `learned` entry in **Yearly journey**). Progress percentages and check-ins stay strictly private in `/admin` and are never exposed on `/journey` or `/api/public/journey`. `journey_goal_updates` is included in JSON backups.

For an existing cloud installation, apply `supabase/migrations/202612290001_goal_progress.sql` before deploying progress tracking.

## Local fallback

The original SQLite workspace is preserved separately in `../freelance-portal` on the development computer. Run its `Start-Portfolio.ps1` to use the local records. Cloud changes and local changes are separate after migration; there is no automatic two-way sync.

`backend/server.py` retains the original SQLite server for reference. To develop the cloud version, install `requirements.txt`, set the environment variables and run `flask --app app run --port 4322` with `APP_ORIGIN=http://127.0.0.1:4322`.

Private records, environment files and credentials must never be committed. This repository contains application code and already-public portfolio assets only.

## Validation

`python tools/test_cloud.py` checks HTTP access, owner identity, CSRF, rate limits, draft privacy and bookkeeping behavior using isolated fixtures. `tools/test_postgres.py` is an opt-in check for this installation using ignored local credentials: it verifies real Supabase Auth, PostgreSQL integer totals, CSV, audit and JSON backup. Its financial fixtures run inside a transaction that is always rolled back.

`tools/provision_cloud.py` is the one-time setup helper for the named deployment. It uses authenticated Supabase/Vercel CLIs and keeps generated credentials in ignored local files. It does not reset an existing owner account. `supabase/config.toml` declares only the intended Auth settings; other remote settings are preserved.


### Invoice generator

Open **Invoices → Generate invoice**. Enter client, project, amount billed and description. Dates default to today in Malaysia and 14 days later. The server assigns `INV-000001` onward across years, skips existing numbers and retains voided numbers. Retrying the same submission returns the existing invoice. Generate only the amount being billed (for example, the deposit), then record actual receipts under Payments received.

**View / Print** opens an owner-only A4 invoice; use the browser's Save as PDF option. Issuer and bank details are private, editable under **Invoice settings**, and snapshotted on each new invoice. They must not be committed to this repository. Generated invoices keep their issued details; void and replace for corrections. Old manually recorded invoices remain printable using current details. No tax is added. This produces an ordinary invoice document, not a submission to MyInvois.

Client/project pairs reuse an existing client project; new pairs create one with an unset agreed fee. An invoice amount never silently becomes the agreed total project fee. Update that fee separately when known.

For an existing cloud installation, apply `supabase/migrations/202609280003_invoice_generator.sql` before deploying this code. It adds private invoice settings, a transactional number counter, document snapshots, and an agreed-fee flag without changing existing records. All three new tables are included in the private JSON backup. The local SQLite server upgrades itself on startup. PostgreSQL owner writes use a transaction advisory lock; SQLite owner writes use the server lock. Number allocation, project creation, invoice and audit entries commit together.
