# Supabase setup — Cơm Tấm Ordering

1. In Supabase SQL Editor, run [supabase/schema.sql](supabase/schema.sql).
2. Confirm the Data API exposes the `public` schema and its tables. New tables may not be auto-exposed in every project configuration.
3. In Streamlit Cloud → App settings → Secrets, set:

```toml
SUPABASE_URL = "https://YOUR_PROJECT_REF.supabase.co"
SUPABASE_KEY = "YOUR_SERVER_SECRET_KEY"
```

Use a Supabase secret key beginning `sb_secret_` or legacy `service_role` JWT. Do not use a publishable/`anon` key here. The app runs as a trusted Streamlit server and needs privileged access to its private order/loyalty records. Never commit the key to GitHub.

The first app start seeds the default menu once. Thereafter Admin menu edits are written to `comtam_menu`; new orders are inserted into `comtam_orders`, and order history, daily/period reports, customer lookup and loyalty balances read from that table. The app retains JSON-file storage only when Supabase credentials are not configured.
