-- Com Tam Ordering app (branch: 1-tinh_lai_suat)
-- Run this file once in Supabase Dashboard > SQL Editor.
-- This app uses a server-only SUPABASE_KEY (sb_secret_... or legacy service_role).
-- Do not replace it with a publishable/anon key.

create table if not exists public.comtam_app_settings (
    id text primary key default 'default' check (id = 'default'),
    menu_seeded boolean not null default false,
    updated_at timestamptz not null default now()
);

create table if not exists public.comtam_menu (
    id text primary key,
    name text not null,
    category text not null check (category in ('Món ăn', 'Đồ uống')),
    price bigint not null check (price >= 0),
    image_query text not null default '',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint comtam_menu_name_unique unique (name)
);

create table if not exists public.comtam_orders (
    order_id text primary key,
    created_at timestamptz not null,
    order_date date not null,
    customer_name text not null default '',
    customer_phone text not null default '',
    items jsonb not null default '[]'::jsonb,
    subtotal bigint not null default 0 check (subtotal >= 0),
    loyalty_discount bigint not null default 0 check (loyalty_discount >= 0),
    points_redeemed integer not null default 0 check (points_redeemed >= 0),
    points_earned integer not null default 0 check (points_earned >= 0),
    total bigint not null default 0 check (total >= 0),
    constraint comtam_orders_totals_consistent
        check (subtotal - loyalty_discount = total)
);

create index if not exists comtam_orders_created_at_idx
    on public.comtam_orders (created_at desc);
create index if not exists comtam_orders_order_date_idx
    on public.comtam_orders (order_date desc);
create index if not exists comtam_orders_customer_phone_idx
    on public.comtam_orders (customer_phone);

alter table public.comtam_app_settings enable row level security;
alter table public.comtam_menu enable row level security;
alter table public.comtam_orders enable row level security;

grant usage on schema public to service_role;
revoke all on table
    public.comtam_app_settings,
    public.comtam_menu,
    public.comtam_orders
from anon, authenticated;
grant select, insert, update, delete on table
    public.comtam_app_settings,
    public.comtam_menu,
    public.comtam_orders
to service_role;

drop policy if exists comtam_app_settings_service_role_all on public.comtam_app_settings;
create policy comtam_app_settings_service_role_all
    on public.comtam_app_settings for all to service_role
    using (true) with check (true);

drop policy if exists comtam_menu_service_role_all on public.comtam_menu;
create policy comtam_menu_service_role_all
    on public.comtam_menu for all to service_role
    using (true) with check (true);

drop policy if exists comtam_orders_service_role_all on public.comtam_orders;
create policy comtam_orders_service_role_all
    on public.comtam_orders for all to service_role
    using (true) with check (true);

-- Prevent NULL timestamps from any client, including bulk upserts that explicitly
-- send NULL instead of omitting the timestamp columns.
create schema if not exists app_private;
revoke all on schema app_private from public, anon, authenticated;

create or replace function app_private.set_comtam_menu_timestamps()
returns trigger
language plpgsql
set search_path = pg_catalog
as $
begin
    if tg_op = 'INSERT' then
        new.created_at := coalesce(new.created_at, pg_catalog.now());
        new.updated_at := coalesce(new.updated_at, pg_catalog.now());
    else
        new.created_at := coalesce(new.created_at, old.created_at, pg_catalog.now());
        new.updated_at := pg_catalog.now();
    end if;
    return new;
end;
$;

revoke all on function app_private.set_comtam_menu_timestamps()
    from public, anon, authenticated;

drop trigger if exists comtam_menu_set_timestamps on public.comtam_menu;
create trigger comtam_menu_set_timestamps
before insert or update on public.comtam_menu
for each row execute function app_private.set_comtam_menu_timestamps();
