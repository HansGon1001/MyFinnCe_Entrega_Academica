\set ON_ERROR_STOP on
BEGIN READ ONLY;

SELECT current_database() = 'myfinnce_test'
   AND pg_catalog.host(pg_catalog.inet_server_addr()) = '127.0.0.1'
   AND pg_catalog.inet_server_port() = 5432
   AND current_user = 'postgres' AND session_user = 'postgres'
   AND (SELECT system_identifier::text FROM pg_catalog.pg_control_system()) = '2222222222222222222'
   AS test_endpoint \gset
\if :test_endpoint
\else
  DO $$ BEGIN RAISE EXCEPTION 'Destino TEST no verificado'; END $$;
\endif

SELECT count(*) = 1 AND coalesce(bool_and(marker = 'myfinnce-test-ac02'), false) AS test_marker
  FROM myfinnce_guard.environment_marker WHERE singleton \gset
\if :test_marker
\else
  DO $$ BEGIN RAISE EXCEPTION 'Marcador TEST no verificado'; END $$;
\endif

SELECT count(*) = 1 AND coalesce(bool_and(
      actor_id = :'actor_id'::uuid AND action = 'rename'
      AND changes = jsonb_build_object(
        'name', jsonb_build_object('before', :'before_name'::text, 'after', :'after_name'::text),
        'revision', jsonb_build_object('before', :'before_revision'::integer, 'after', :'after_revision'::integer)
      )
    ), false) AS audit_ok
  FROM myfinnce_app.accounts_auditevent
 WHERE resource = 'account' AND object_id = :'account_id'::uuid \gset
\if :audit_ok
  \echo Auditoría TEST verificada: exactamente un evento con el cambio confirmado.
\else
  DO $$ BEGIN RAISE EXCEPTION 'La auditoría no coincide con el único cambio de revisión esperado'; END $$;
\endif
COMMIT;
