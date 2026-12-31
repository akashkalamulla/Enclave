# Secret files

Git ignores every file in this folder except this one. Docker shows each secret as a file inside the containers that need it.

Make the missing ones with this command. It never changes a file that is there:

```powershell
docker compose run --rm tools python /docker/dev_secrets.py
```

| File | What it is |
| --- | --- |
| `postgres_password` | The admin password of the test database |

The secrets here are only for building. The real Enclave gets its own.
