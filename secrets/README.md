# Secret files

Git ignores every file in this folder except this one. Docker shows each secret as a file inside the containers that need it.

Make the missing ones with these commands. They never change a file that is there. Stop first, because Docker holds on to a file while a container uses it:

```powershell
docker compose down
docker compose run --rm tools python /docker/dev_secrets.py
```

| File | What it is |
| --- | --- |
| `postgres_password` | The admin password of the database. Only PostgreSQL and the helper `db-roles` get it |
| `db_app_url` | The address of the database with the role `enclave_app`. The server uses it. It can't change a table |
| `db_migrate_url` | The same with the role `enclave_migrate`. Only the migrations use it, and while building the tests |
| `server_master_key` | The key of the server. It locks the small secrets that the server must read again, like the key of your authenticator app. Only the server gets it. It can't open your files |
| `redis_url` | The address of Redis, with its password. The server, the worker and Redis itself get it |
| `smtp_url` | The address of the mail server, now the test mailbox. Only the worker gets it, because only the worker sends emails |

**Never delete `server_master_key` while you use this Enclave.** With a new one, the server can't read the key of your authenticator app any more, and its codes stop working. Then only your recovery codes are left.

**A new password for one of the two roles, or for Redis:** `docker compose down`, delete its file, make it again with the command above, start. The helper `db-roles` tells the database at every start, and Redis reads its file at every start. This does not work for `postgres_password`: PostgreSQL takes it only once, when its data is new.

The secrets here are only for building. The real Enclave gets its own.
