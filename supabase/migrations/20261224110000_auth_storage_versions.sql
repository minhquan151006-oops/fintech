
-- ============================================================
-- LEASE SMART
-- User-scoped records and private document storage
-- Run AFTER 001_landlord_admin.sql
-- ============================================================

-- 1. Add ownership to existing records
ALTER TABLE public.lease_admin_records
ADD COLUMN IF NOT EXISTS owner_id UUID
REFERENCES auth.users(id) ON DELETE CASCADE;


-- 2. Update the allowed record types
ALTER TABLE public.lease_admin_records
DROP CONSTRAINT IF EXISTS lease_admin_records_record_type_check;

ALTER TABLE public.lease_admin_records
ADD CONSTRAINT lease_admin_records_record_type_check
CHECK (
    record_type IN (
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


-- 3. Create an index for user-specific queries
CREATE INDEX IF NOT EXISTS
lease_admin_records_owner_type_updated_idx
ON public.lease_admin_records (
    owner_id,
    record_type,
    updated_at DESC
);


-- 4. Enable Row Level Security
ALTER TABLE public.lease_admin_records
ENABLE ROW LEVEL SECURITY;


-- 5. Set database permissions
REVOKE ALL
ON TABLE public.lease_admin_records
FROM anon;

GRANT SELECT, INSERT, UPDATE, DELETE
ON TABLE public.lease_admin_records
TO authenticated;


-- 6. Remove previous ownership policies if present
DROP POLICY IF EXISTS
"lease_admin_owner_select"
ON public.lease_admin_records;

DROP POLICY IF EXISTS
"lease_admin_owner_insert"
ON public.lease_admin_records;

DROP POLICY IF EXISTS
"lease_admin_owner_update"
ON public.lease_admin_records;

DROP POLICY IF EXISTS
"lease_admin_owner_delete"
ON public.lease_admin_records;


-- 7. Create user ownership policies

CREATE POLICY "lease_admin_owner_select"
ON public.lease_admin_records
FOR SELECT
TO authenticated
USING (
    owner_id = (SELECT auth.uid())
);

CREATE POLICY "lease_admin_owner_insert"
ON public.lease_admin_records
FOR INSERT
TO authenticated
WITH CHECK (
    owner_id = (SELECT auth.uid())
);

CREATE POLICY "lease_admin_owner_update"
ON public.lease_admin_records
FOR UPDATE
TO authenticated
USING (
    owner_id = (SELECT auth.uid())
)
WITH CHECK (
    owner_id = (SELECT auth.uid())
);

CREATE POLICY "lease_admin_owner_delete"
ON public.lease_admin_records
FOR DELETE
TO authenticated
USING (
    owner_id = (SELECT auth.uid())
);


-- ============================================================
-- 8. CREATE PRIVATE STORAGE BUCKETS
-- ============================================================

INSERT INTO storage.buckets (id, name, public)
VALUES
    ('lease-documents', 'lease-documents', false),
    ('signature-evidence', 'signature-evidence', false),
    ('property-media', 'property-media', false),
    ('handover-evidence', 'handover-evidence', false),
    ('payment-receipts', 'payment-receipts', false)

ON CONFLICT (id)
DO UPDATE SET public = false;


-- ============================================================
-- 9. STORAGE ACCESS POLICIES
-- Every file path must begin with the user's Auth UUID.
-- Example:
-- USER_UUID/lease-agreement.pdf
-- ============================================================

-- SELECT: Read and download files
DROP POLICY IF EXISTS
"lease-smart-private-files-select"
ON storage.objects;

CREATE POLICY "lease-smart-private-files-select"
ON storage.objects
FOR SELECT
TO authenticated
USING (
    bucket_id IN (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    AND (storage.foldername(name))[1] =
        (SELECT auth.uid())::text
);


-- INSERT: Upload new files
DROP POLICY IF EXISTS
"lease-smart-private-files-insert"
ON storage.objects;

CREATE POLICY "lease-smart-private-files-insert"
ON storage.objects
FOR INSERT
TO authenticated
WITH CHECK (
    bucket_id IN (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    AND (storage.foldername(name))[1] =
        (SELECT auth.uid())::text
);


-- UPDATE: Replace or update existing files
DROP POLICY IF EXISTS
"lease-smart-private-files-update"
ON storage.objects;

CREATE POLICY "lease-smart-private-files-update"
ON storage.objects
FOR UPDATE
TO authenticated
USING (
    bucket_id IN (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    AND (storage.foldername(name))[1] =
        (SELECT auth.uid())::text
)
WITH CHECK (
    bucket_id IN (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    AND (storage.foldername(name))[1] =
        (SELECT auth.uid())::text
);


-- DELETE: Remove files belonging to the user
DROP POLICY IF EXISTS
"lease-smart-private-files-delete"
ON storage.objects;

CREATE POLICY "lease-smart-private-files-delete"
ON storage.objects
FOR DELETE
TO authenticated
USING (
    bucket_id IN (
        'lease-documents',
        'signature-evidence',
        'property-media',
        'handover-evidence',
        'payment-receipts'
    )
    AND (storage.foldername(name))[1] =
        (SELECT auth.uid())::text
);


-- ============================================================
-- END OF MIGRATION
-- ============================================================
