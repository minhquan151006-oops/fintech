-- LEASE SMART landlord workspace storage.
-- The app uses a server-side service-role/secret key and a single-landlord admin gate.
-- Do not grant direct access to anon/authenticated clients. For multi-user auth,
-- replace this single-workspace table with owner-scoped tables and tenant-aware RLS.

create table if not exists public.lease_admin_records (
    id text primary key,
    record_type text not null check (
        record_type in (
            'properties',
            'leases',
            'rent_installments',
            'rent_transactions',
            'deposit_transactions',
            'inventory_items',
            'handovers',
            'renewals'
        )
    ),
    payload jsonb not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create index if not exists lease_admin_records_type_updated_idx
    on public.lease_admin_records (record_type, updated_at desc);

alter table public.lease_admin_records enable row level security;

-- All reads/writes are performed by the server-side service key after the
-- Streamlit landlord password gate. Never put that key in browser/client code.
revoke all on table public.lease_admin_records from anon, authenticated;
grant all on table public.lease_admin_records to service_role;
