-- User-scoped LEASE SMART records and private document storage.
-- Run after 001_landlord_admin.sql.
-- Each authenticated account owns its own records; no service-role key is needed
-- in the Streamlit application for ordinary reads/writes.

alter table public.lease_admin_records
    add column if not exists owner_id uuid references auth.users(id) on delete cascade;

alter table public.lease_admin_records
    drop constraint if exists lease_admin_records_record_type_check;

alter table public.lease_admin_records
    add constraint lease_admin_records_record_type_check
    check (
        record_type in (
            'properties',
            'leases',
            'rent_installments',
            'rent_transactions',
            'deposit_transactions',
            'inventory_items',
            'handovers',
            'renewals',
            'lease_versions',
            'document_artifacts',
            'signature_requests',
            'signature_events',
            'blockchain_anchors'
        )
    );

create index if not exists lease_admin_records_owner_type_updated_idx
    on public.lease_admin_records (owner_id, record_type, updated_at desc);

-- Existing rows from the original single-admin/service-role prototype have owner_id NULL.
-- To preserve them, sign up the landlord first, then run this once with that Auth user's UUID:
-- update public.lease_admin_records set owner_id = '<AUTH_USER_UUID>' where owner_id is null;
-- Do not run that statement if the table contains data for more than one landlord.

alter table public.lease_admin_records enable row level security;
revoke all on table public.lease_admin_records from anon;
grant select, insert, update, delete on table public.lease_admin_records to authenticated;

drop policy if exists "lease_admin_owner_select" on public.lease_admin_records;
create policy "lease_admin_owner_select"
on public.lease_admin_records
for select to authenticated
using ((select auth.uid()) = owner_id);

drop policy if exists "lease_admin_owner_insert" on public.lease_admin_records;
create policy "lease_admin_owner_insert"
on public.lease_admin_records
for insert to authenticated
with check ((select auth.uid()) = owner_id);

drop policy if exists "lease_admin_owner_update" on public.lease_admin_records;
create policy "lease_admin_owner_update"
on public.lease_admin_records
for update to authenticated
using ((select auth.uid()) = owner_id)
with check ((select auth.uid()) = owner_id);

drop policy if exists "lease_admin_owner_delete" on public.lease_admin_records;
create policy "lease_admin_owner_delete"
on public.lease_admin_records
for delete to authenticated
using ((select auth.uid()) = owner_id);

-- Private buckets. Object paths must begin with the authenticated user's UUID.
insert into storage.buckets (id, name, public)
values
    ('lease-documents', 'lease-documents', false),
    ('signature-evidence', 'signature-evidence', false),
    ('property-media', 'property-media', false),
    ('handover-evidence', 'handover-evidence', false),
    ('payment-receipts', 'payment-receipts', false)
on conflict (id) do update set public = false;

drop policy if exists "lease-smart-private-files-select" on storage.objects;
create policy "lease-smart-private-files-select"
on storage.objects
for select to authenticated
using (
    bucket_id in (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "lease-smart-private-files-insert" on storage.objects;
create policy "lease-smart-private-files-insert"
on storage.objects
for insert to authenticated
with check (
    bucket_id in (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "lease-smart-private-files-update" on storage.objects;
create policy "lease-smart-private-files-update"
on storage.objects
for update to authenticated
using (
    bucket_id in (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    and (storage.foldername(name))[1] = (select auth.uid())::text
)
with check (
    bucket_id in (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    and (storage.foldername(name))[1] = (select auth.uid())::text
);

drop policy if exists "lease-smart-private-files-delete" on storage.objects;
create policy "lease-smart-private-files-delete"
on storage.objects
for delete to authenticated
using (
    bucket_id in (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    and (storage.foldername(name))[1] = (select auth.uid())::text
);
