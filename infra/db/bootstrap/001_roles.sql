-- Local-only bootstrap roles. Change credentials for every shared environment.
-- The runtime role is deliberately not a table owner and does not bypass RLS.
create role beamline_app login password 'local-app-password' nosuperuser nocreatedb nocreaterole noinherit;
-- Auth lookup role is backend-only. RLS bypass is confined to the identity lookup connection.
create role beamline_auth login password 'local-auth-password' nosuperuser nocreatedb nocreaterole noinherit bypassrls;
grant connect on database beamline to beamline_app, beamline_auth;
