ID=$(/opt/homebrew/opt/libpq/bin/psql postgresql://postgres:postgres@127.0.0.1:54322/postgres -At -c "select id from auth.users where email='[REDACTED:pii:email]'")
if [ -n "$ID" ]; then curl -s -o /dev/null -w "test user delete %{http_code}\n" -X DELETE "$API_URL/auth/v1/admin/users/$ID" -H "apikey: $SERVICE_ROLE_KEY" -H "Authorization: Bearer $SERVICE_ROLE_KEY"; else echo "no test user left"; fi
...
test user delete 200