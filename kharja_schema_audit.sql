-- Kharja Tounsi: read-only schema audit
-- Safe to run in Supabase SQL Editor. This file does NOT modify the database.
-- Copy/save each result set before preparing RLS policies and triggers.

-- 1) Confirm the 13 new tables and their columns
select
  t.table_name,
  c.column_name,
  c.data_type,
  c.udt_name,
  c.is_nullable,
  c.column_default
from information_schema.tables t
left join information_schema.columns c
  on c.table_schema = t.table_schema
 and c.table_name = t.table_name
where t.table_schema = 'public'
  and t.table_type = 'BASE TABLE'
  and t.table_name in (
    'places','place_images','reviews','review_likes','visits','saves',
    'shared_lists','trips','trip_places','fest_events','notifications',
    'search_log','audit_log'
  )
order by t.table_name, c.ordinal_position;

-- 2) Primary keys, unique constraints, foreign keys and check constraints
select
  t.relname as table_name,
  c.conname as constraint_name,
  case c.contype
    when 'p' then 'PRIMARY KEY'
    when 'u' then 'UNIQUE'
    when 'f' then 'FOREIGN KEY'
    when 'c' then 'CHECK'
    else c.contype::text
  end as constraint_type,
  pg_get_constraintdef(c.oid) as definition
from pg_constraint c
join pg_class t on t.oid = c.conrelid
join pg_namespace n on n.oid = t.relnamespace
where n.nspname = 'public'
  and t.relname in (
    'places','place_images','reviews','review_likes','visits','saves',
    'shared_lists','trips','trip_places','fest_events','notifications',
    'search_log','audit_log'
  )
order by t.relname, c.contype, c.conname;

-- 3) RLS status for the new tables
select
  schemaname,
  tablename,
  rowsecurity as rls_enabled,
  forcerowsecurity as rls_forced
from pg_tables
join pg_class on pg_class.relname = pg_tables.tablename
join pg_namespace on pg_namespace.oid = pg_class.relnamespace
where schemaname = 'public'
  and tablename in (
    'places','place_images','reviews','review_likes','visits','saves',
    'shared_lists','trips','trip_places','fest_events','notifications',
    'search_log','audit_log'
  )
  and pg_namespace.nspname = 'public'
order by tablename;

-- 4) Existing RLS policies on the new tables (if any)
select
  schemaname,
  tablename,
  policyname,
  permissive,
  roles,
  cmd,
  qual,
  with_check
from pg_policies
where schemaname = 'public'
  and tablename in (
    'places','place_images','reviews','review_likes','visits','saves',
    'shared_lists','trips','trip_places','fest_events','notifications',
    'search_log','audit_log'
  )
order by tablename, policyname;

-- 5) Triggers currently attached to the new tables
select
  event_object_table as table_name,
  trigger_name,
  event_manipulation,
  action_timing,
  action_orientation,
  action_statement
from information_schema.triggers
where trigger_schema = 'public'
  and event_object_table in (
    'places','place_images','reviews','review_likes','visits','saves',
    'shared_lists','trips','trip_places','fest_events','notifications',
    'search_log','audit_log'
  )
order by event_object_table, trigger_name, event_manipulation;

-- 6) Relevant project helper functions
select
  n.nspname as schema_name,
  p.proname as function_name,
  pg_get_function_identity_arguments(p.oid) as arguments,
  pg_get_function_result(p.oid) as result_type,
  p.prosecdef as security_definer,
  p.proconfig as function_settings
from pg_proc p
join pg_namespace n on n.oid = p.pronamespace
where n.nspname in ('public','auth')
  and p.proname in (
    'is_admin','is_member','notify','audit','check_in','log_search',
    'admin_unban','admin_stats','admin_orphans',
    'delete_my_account','export_my_data','fanout_events','fanout_places'
  )
order by n.nspname, p.proname;

-- 7) Existing categories and their slugs
select id, name, slug, icon
from public.categories
order by name;
