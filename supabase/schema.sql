-- Milk Tea Ordering app (branch: milktea)
-- Run this file once in Supabase Dashboard > SQL Editor.
-- This app uses a server-only SUPABASE_KEY (sb_secret_... or legacy service_role).
-- Do not replace it with a publishable/anon key.

create table if not exists public.milktea_app_settings (
    id text primary key default 'default' check (id = 'default'),
    menu_seeded boolean not null default false,
    toppings_seeded boolean not null default false,
    updated_at timestamptz not null default now()
);

create table if not exists public.milktea_drinks (
    name text primary key,
    prices jsonb not null default '{}'::jsonb,
    image text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.milktea_toppings (
    name text primary key,
    price integer not null check (price >= 0),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.milktea_orders (
    order_id text primary key,
    created_at timestamptz not null,
    date date not null,
    customer text not null default '',
    customer_phone text not null default '',
    items jsonb not null default '[]'::jsonb,
    subtotal bigint not null default 0 check (subtotal >= 0),
    loyalty_discount bigint not null default 0 check (loyalty_discount >= 0),
    points_redeemed integer not null default 0 check (points_redeemed >= 0),
    points_earned integer not null default 0 check (points_earned >= 0),
    total bigint not null default 0 check (total >= 0),
    constraint milktea_orders_totals_consistent
        check (subtotal - loyalty_discount = total)
);

create index if not exists milktea_orders_created_at_idx
    on public.milktea_orders (created_at desc);
create index if not exists milktea_orders_date_idx
    on public.milktea_orders (date desc);
create index if not exists milktea_orders_customer_phone_idx
    on public.milktea_orders (customer_phone);

alter table public.milktea_app_settings enable row level security;
alter table public.milktea_drinks enable row level security;
alter table public.milktea_toppings enable row level security;
alter table public.milktea_orders enable row level security;

grant usage on schema public to service_role;
revoke all on table
    public.milktea_app_settings,
    public.milktea_drinks,
    public.milktea_toppings,
    public.milktea_orders
from anon, authenticated;
grant select, insert, update, delete on table
    public.milktea_app_settings,
    public.milktea_drinks,
    public.milktea_toppings,
    public.milktea_orders
to service_role;

drop policy if exists milktea_app_settings_service_role_all on public.milktea_app_settings;
create policy milktea_app_settings_service_role_all
    on public.milktea_app_settings for all to service_role
    using (true) with check (true);

drop policy if exists milktea_drinks_service_role_all on public.milktea_drinks;
create policy milktea_drinks_service_role_all
    on public.milktea_drinks for all to service_role
    using (true) with check (true);

drop policy if exists milktea_toppings_service_role_all on public.milktea_toppings;
create policy milktea_toppings_service_role_all
    on public.milktea_toppings for all to service_role
    using (true) with check (true);

drop policy if exists milktea_orders_service_role_all on public.milktea_orders;
create policy milktea_orders_service_role_all
    on public.milktea_orders for all to service_role
    using (true) with check (true);
