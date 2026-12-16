-- LineGuard Value Ledger: run once in Supabase Dashboard -> SQL Editor -> New query.
-- Every table starts with lg_ so it can share a Supabase project with other apps.
-- Row Level Security is on with no policies: the browser can never read these tables directly.
-- Only the server (Vercel function, using the service role key) reads and writes them.

create table if not exists lg_audit (
  id            bigint generated always as identity primary key,
  created_at    timestamptz not null default now(),
  received_at   text,
  customer      text not null default '',
  template      text not null,
  as_of         date not null,
  seed          integer not null,
  runs          integer not null,
  input_hash    text not null,
  total_before  double precision not null,
  total_after   double precision not null,
  plan_cost     double precision not null,
  assumptions   jsonb not null default '[]'
);

create table if not exists lg_site_forecast (
  audit_id          bigint not null references lg_audit(id) on delete cascade,
  ord               integer not null,
  site_id           text not null,
  name              text,
  milestone         text,
  milestone_date    date,
  capacity          double precision,
  value_per_day     double precision,
  value_assumed     integer,
  expected_exposure double precision,
  prob_late         double precision,
  slip_p20          double precision,
  slip_p50          double precision,
  slip_p80          double precision,
  date_setter       text,
  setter_share      double precision,
  primary key (audit_id, site_id)
);

create table if not exists lg_forecast (
  audit_id         bigint not null references lg_audit(id) on delete cascade,
  ord              integer not null,
  item_id          text not null,
  site_id          text,
  item_type        text,
  supplier         text,
  delivered        integer,
  need_by          date,
  prob_late        double precision,
  late_p50         double precision,
  late_p80         double precision,
  dollars_at_risk  double precision,
  arrival_p10      double precision,  -- days since 1970-01-01
  arrival_p50      double precision,
  arrival_p90      double precision,
  arrival_p50_date date,
  primary key (audit_id, item_id)
);

create table if not exists lg_fix_option (
  audit_id     bigint not null references lg_audit(id) on delete cascade,
  ord          integer not null,
  kind         text,
  title        text,
  cost         double precision,
  removed      double precision,
  rvd          double precision,
  recommended  integer,
  plan_step    integer,
  primary key (audit_id, ord)
);

create table if not exists lg_decision_record (
  audit_id  bigint not null references lg_audit(id) on delete cascade,
  step      integer not null,
  body      jsonb not null,
  primary key (audit_id, step)
);

create table if not exists lg_outcome (
  id              bigint generated always as identity primary key,
  audit_id        bigint not null references lg_audit(id) on delete cascade,
  item_id         text not null,
  actual_arrival  double precision not null,  -- days since 1970-01-01
  action_taken    text not null default '',
  recorded_at     timestamptz not null default now()
);

create table if not exists lg_site_outcome (
  id                bigint generated always as identity primary key,
  audit_id          bigint not null references lg_audit(id) on delete cascade,
  site_id           text not null,
  actual_slip_days  double precision not null,
  recovery_spend    double precision not null default 0,
  recorded_at       timestamptz not null default now()
);

create index if not exists lg_outcome_audit on lg_outcome(audit_id);
create index if not exists lg_site_outcome_audit on lg_site_outcome(audit_id);

alter table lg_audit           enable row level security;
alter table lg_site_forecast   enable row level security;
alter table lg_forecast        enable row level security;
alter table lg_fix_option      enable row level security;
alter table lg_decision_record enable row level security;
alter table lg_outcome         enable row level security;
alter table lg_site_outcome    enable row level security;
