-- Community suggestions and moderation for the Ukrainian businesses catalog.
-- The base catalog stays in data/businesses.json (built on the Mac); approved changes
-- live in `overrides` and are merged over it in the browser.

create table if not exists public.suggestions (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('new', 'edit')),
  business_id text check (char_length(business_id) <= 120),
  payload jsonb not null check (jsonb_typeof(payload) = 'object' and octet_length(payload::text) < 8000),
  note text check (char_length(note) <= 2000),
  submitter_contact text check (char_length(submitter_contact) <= 200),
  status text not null default 'pending' check (status in ('pending', 'approved', 'rejected')),
  created_at timestamptz not null default now(),
  reviewed_at timestamptz,
  reviewed_by uuid
);
create index if not exists suggestions_status_idx on public.suggestions (status, created_at desc);

create table if not exists public.overrides (
  business_id text primary key,
  data jsonb not null default '{}'::jsonb,
  is_new boolean not null default false,
  hidden boolean not null default false,
  updated_at timestamptz not null default now()
);

create table if not exists public.admins (
  user_id uuid primary key references auth.users (id) on delete cascade
);

create or replace function public.is_admin() returns boolean
language sql stable security definer set search_path = public as $$
  select exists (select 1 from public.admins where user_id = auth.uid());
$$;

alter table public.suggestions enable row level security;
alter table public.overrides enable row level security;
alter table public.admins enable row level security;

drop policy if exists "anyone can suggest" on public.suggestions;
create policy "anyone can suggest" on public.suggestions for insert to anon, authenticated
  with check (status = 'pending' and reviewed_at is null and reviewed_by is null);
drop policy if exists "admins read suggestions" on public.suggestions;
create policy "admins read suggestions" on public.suggestions for select to authenticated using (public.is_admin());
drop policy if exists "admins update suggestions" on public.suggestions;
create policy "admins update suggestions" on public.suggestions for update to authenticated
  using (public.is_admin()) with check (public.is_admin());

drop policy if exists "public reads overrides" on public.overrides;
create policy "public reads overrides" on public.overrides for select to anon, authenticated using (true);
drop policy if exists "admins write overrides" on public.overrides;
create policy "admins write overrides" on public.overrides for all to authenticated
  using (public.is_admin()) with check (public.is_admin());

drop policy if exists "see own admin row" on public.admins;
create policy "see own admin row" on public.admins for select to authenticated using (user_id = auth.uid());

-- Approve a suggestion, optionally with the moderator's edited payload.
-- Edits merge into the business's override (contacts merged key by key); new businesses get id u-<8 chars>.
create or replace function public.approve_suggestion(sid uuid, edited jsonb default null) returns text
language plpgsql security definer set search_path = public as $$
declare s public.suggestions; p jsonb; bid text;
begin
  if not public.is_admin() then raise exception 'not allowed'; end if;
  select * into s from public.suggestions where id = sid for update;
  if not found or s.status <> 'pending' then raise exception 'suggestion is not pending'; end if;
  p := coalesce(edited, s.payload);
  if s.kind = 'new' then
    bid := 'u-' || left(replace(sid::text, '-', ''), 8);
    insert into public.overrides (business_id, data, is_new) values (bid, p, true);
  else
    bid := s.business_id;
    insert into public.overrides (business_id, data) values (bid, p)
    on conflict (business_id) do update
      set data = jsonb_set(public.overrides.data || excluded.data, '{contacts}',
                   coalesce(public.overrides.data -> 'contacts', '{}'::jsonb) || coalesce(excluded.data -> 'contacts', '{}'::jsonb)),
          updated_at = now();
  end if;
  update public.suggestions set status = 'approved', reviewed_at = now(), reviewed_by = auth.uid(), payload = p where id = sid;
  return bid;
end $$;

create or replace function public.reject_suggestion(sid uuid) returns void
language plpgsql security definer set search_path = public as $$
begin
  if not public.is_admin() then raise exception 'not allowed'; end if;
  update public.suggestions set status = 'rejected', reviewed_at = now(), reviewed_by = auth.uid()
  where id = sid and status = 'pending';
end $$;

revoke execute on function public.approve_suggestion(uuid, jsonb) from public, anon;
revoke execute on function public.reject_suggestion(uuid) from public, anon;
grant execute on function public.approve_suggestion(uuid, jsonb) to authenticated;
grant execute on function public.reject_suggestion(uuid) to authenticated;
