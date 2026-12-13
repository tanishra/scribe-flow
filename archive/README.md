# Archive

These files are kept for reference but are not part of the running application.

| File | Why it was archived |
|---|---|
| `streamlit_frontend.py` | Legacy Streamlit UI; it does not compile and is not deployed. Superseded by `frontend-react/`. |
| `frontend_react_api.py` | Stale duplicate backend with permissive CORS; not routed by Vercel. Keeping it in the app tree was a deployment risk. |
| `migrate_to_supabase.py` | One-off SQLite-to-Supabase migration script; it is not used at runtime and re-inserts some rows if run twice. |

Do not import these files from `app/` or `frontend-react/`. If you need one of them again, restore it deliberately and add tests.
