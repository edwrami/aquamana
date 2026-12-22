"""Objetos en Supabase para la app Android (se crean con: python manage.py preparar_movil).

Seguridad: todas las tablas del sistema quedan con RLS activo y sin políticas, así la API pública de Supabase
no puede leerlas. Solo los lectores autenticados (Supabase Auth) leen el padrón y registran sus lecturas.
"""

CREAR = r"""
create extension if not exists pgcrypto;

create table if not exists public.movil_padron (
    periodo text not null,
    codigo text not null,
    nombre text not null,
    direccion text not null,
    barrio text,
    ruta text,
    orden integer,
    medidor text,
    lectura_anterior integer,
    promedio integer,
    latitud double precision,
    longitud double precision,
    actualizado timestamptz not null default now(),
    primary key (periodo, codigo)
);

create table if not exists public.movil_lectura (
    id uuid primary key default gen_random_uuid(),
    id_local text unique,
    periodo text not null,
    codigo text not null,
    lectura_actual integer,
    novedad text not null default 'NORMAL',
    observacion text default '',
    latitud double precision,
    longitud double precision,
    foto text,
    tomada_en timestamptz not null default now(),
    lector_email text not null default (auth.jwt() ->> 'email'),
    procesada boolean not null default false,
    resultado text,
    procesada_en timestamptz,
    creado timestamptz not null default now()
);
create index if not exists movil_lectura_pendientes on public.movil_lectura (procesada) where not procesada;

alter table public.movil_padron enable row level security;
alter table public.movil_lectura enable row level security;

drop policy if exists "lectores leen el padron" on public.movil_padron;
create policy "lectores leen el padron" on public.movil_padron for select to authenticated using (true);

drop policy if exists "lector registra sus lecturas" on public.movil_lectura;
create policy "lector registra sus lecturas" on public.movil_lectura for insert to authenticated
    with check (lector_email = (auth.jwt() ->> 'email'));
drop policy if exists "lector ve sus lecturas" on public.movil_lectura;
create policy "lector ve sus lecturas" on public.movil_lectura for select to authenticated
    using (lector_email = (auth.jwt() ->> 'email'));

revoke all on public.movil_padron, public.movil_lectura from anon;

create table if not exists public.licencia_siaa (
    cliente text primary key,
    sobre text not null,
    actualizado timestamptz not null default now()
);
alter table public.licencia_siaa enable row level security;
drop policy if exists "licencia publica (firmada)" on public.licencia_siaa;
create policy "licencia publica (firmada)" on public.licencia_siaa for select to anon, authenticated using (true);
revoke all on public.licencia_siaa from anon, authenticated;
grant select on public.licencia_siaa to anon, authenticated;
grant select on public.movil_padron to authenticated;
grant select, insert on public.movil_lectura to authenticated;
"""

FOTOS = r"""
drop policy if exists "lectores suben fotos" on storage.objects;
create policy "lectores suben fotos" on storage.objects for insert to authenticated
    with check (bucket_id = %(bucket)s and (storage.foldername(name))[1] = 'movil');
"""

PROTEGER = r"""
do $$
declare t record;
begin
  for t in select tablename from pg_tables where schemaname = 'public'
           and tablename not in ('movil_padron', 'movil_lectura', 'licencia_siaa') loop
    execute format('alter table public.%I enable row level security', t.tablename);
    execute format('revoke all on public.%I from anon, authenticated', t.tablename);
  end loop;
end $$;
"""
