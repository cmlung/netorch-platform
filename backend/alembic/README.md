# Alembic Database Migrations

This directory contains the database migration files for the NetOrch
project.

## Setup

Alembic is configured to:

- Use the database URL from `app.core.config.settings`
- Automatically load all models from `app.core.database.Base`
- Support async SQLAlchemy (migrations themselves run via psycopg2)

## Common Commands

### Create a new migration

After adding or modifying models, run:

```bash
uv run alembic revision --autogenerate -m "Describe your change"
```

This auto-detects schema changes and generates a migration file.

### Apply migrations

Upgrade the database to the latest revision:

```bash
uv run alembic upgrade head
```

### Roll back migrations

Roll back one revision:

```bash
uv run alembic downgrade -1
```

Roll back to a specific revision:

```bash
uv run alembic downgrade <revision_id>
```

### View migration history

```bash
uv run alembic history
```

### View the current revision

```bash
uv run alembic current
```

## Important Notes

1. **Before creating a migration**, ensure every model is imported in
   `app/models/__init__.py`.
2. **Review the generated migration** to confirm the changes match your
   intent.
3. **Test the migration** — run both `upgrade` and `downgrade` in a
   development environment first.
4. **Never modify a deployed migration in place**. If you need to change
   it, create a new migration.

## Directory Layout

```
alembic/
├── versions/          # Migration files
│   └── xxxx_description.py
├── env.py             # Alembic environment configuration
├── script.py.mako     # Migration template
└── README.md          # This file
```

## Development Workflow

1. Create or modify a model under `app/models/`.
2. Import the new model in `app/models/__init__.py`.
3. Run `uv run alembic revision --autogenerate -m "description"`.
4. Review the generated migration file.
5. Run `uv run alembic upgrade head` to apply the change.
6. Test the application.
7. Commit the migration file.

## Troubleshooting

### Alembic does not detect model changes

- Confirm the model is imported in `app/models/__init__.py`.
- Confirm the model inherits from `app.core.database.Base`.
- Restart the Python environment.

### Migration fails

- Check the database connection settings.
- Verify the database user has sufficient privileges.
- Read the error message and hand-edit the migration file if necessary.

### Manual migration edits

- Edit the migration file under `versions/`.
- Add the necessary SQL in the `upgrade()` and `downgrade()` functions.
- Test both `upgrade` and `downgrade` before committing.
