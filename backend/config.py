import os

SUPABASE_URL = os.environ["SUPABASE_URL"].rstrip("/")
DATABASE_URL = os.environ["DATABASE_URL"]
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()]

# Bump this when the terms or privacy policy change.
POLICY_VERSION = "2026-12"
