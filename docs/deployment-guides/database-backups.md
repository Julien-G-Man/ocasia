# Database backups

The live database is on Neon. Uploaded files are on Cloudinary and are **not** covered by anything here.

## 1. Lengthen Neon's restore window

Neon can put a branch back to an earlier moment, but only within its history window:

| Plan | Default | Maximum |
|---|---|---|
| Free | 6 hours | 6 hours |
| Launch | 1 day | 7 days |
| Scale | 1 day | 30 days |

A mistake made at night on the Free plan can be out of reach by morning. On a paid plan, open the project,
go to **Settings > Postgres**, move **History window** to the maximum and save. Paid plans also offer
scheduled snapshots. Figures from [Neon's restore window docs](https://neon.com/docs/introduction/restore-window);
check them there, as plans change.

To restore: **Backup & restore**, pick a time, **Restore**. Neon keeps the current state as a backup branch.

## 2. Keep a nightly copy outside Neon

> **Put this in a private repository, never in this one.** This repository is public, so anyone with a GitHub
> account could download a backup made here, including students' emails and password hashes.

1. Create a private repository.
2. In Neon, open **Connect**, turn **Connection pooling** off and copy the connection string.
3. Save it in the private repository as the Actions secret `BACKUP_DATABASE_URL`.
4. Add `.github/workflows/backup.yml`:

```yaml
name: Database backup
on:
  schedule:
    - cron: "17 2 * * *"   # 02:17 in Ghana
  workflow_dispatch:
jobs:
  backup:
    runs-on: ubuntu-latest
    steps:
      - name: Dump the database
        env:
          DATABASE_URL: ${{ secrets.BACKUP_DATABASE_URL }}
        run: docker run --rm -e DATABASE_URL -v "$PWD:/out" postgres:18 sh -c 'pg_dump "$DATABASE_URL" -Fc -f /out/ocasia.dump'
      - uses: actions/upload-artifact@v4
        with:
          name: ocasia-db
          path: ocasia.dump
          retention-days: 30
          if-no-files-found: error
```

5. Run it once from the **Actions** tab and check that the run has an `ocasia-db` artifact.

## 3. Prove a backup restores

An untested backup may not work. Download the artifact, create an empty database (a new Neon project will do),
then run:

```bash
pg_restore --no-owner --no-privileges -d "<connection string of the empty database>" ocasia.dump
```

Check that the row count of the users table looks right, then delete that database and the downloaded file.
