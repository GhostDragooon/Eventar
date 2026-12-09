/opt/homebrew/opt/libpq/bin/psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -v ON_ERROR_STOP=1 -c "update events set deleted_at=now() where id in ('b8394091-ec5f-46da-b1d5-bd9854c61f8b','f962acac-ab0d-4bf8-877a-f31d36303a0d')" -c "update staff set email='[REDACTED:pii:email]' where email='[REDACTED:pii:email]'"
UPDATE 2
UPDATE 1