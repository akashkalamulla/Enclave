"""${message}"""

import sqlalchemy as sa
from alembic import op
${imports if imports else ""}
revision = ${repr(up_revision)}
down_revision = ${repr(down_revision)}


def upgrade() -> None:
    ${upgrades if upgrades else "pass"}
    # What may the server do with a new table? Without a GRANT it may do nothing


def downgrade() -> None:
    ${downgrades if downgrades else "pass"}
