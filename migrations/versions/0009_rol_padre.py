"""rol padre

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-22 19:20:28.579088
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0009'
down_revision: Union[str, None] = '0008'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Nuevo rol en el enum de PostgreSQL (Alembic no detecta valores nuevos de un enum).
    op.execute("ALTER TYPE rol_usuario ADD VALUE IF NOT EXISTS 'padre'")


def downgrade() -> None:
    # PostgreSQL no quita valores de un enum: las cuentas de padres pasan a estudiante
    # y el tipo se recrea sin 'padre'.
    op.execute("DROP TABLE IF EXISTS vinculo_familiar")
    op.execute("DROP TABLE IF EXISTS codigo_familiar")
    op.execute("UPDATE usuario SET rol = 'estudiante' WHERE rol = 'padre'")
    op.execute("ALTER TYPE rol_usuario RENAME TO rol_usuario_viejo")
    op.execute("CREATE TYPE rol_usuario AS ENUM ('administrador', 'docente', 'estudiante')")
    op.execute("ALTER TABLE usuario ALTER COLUMN rol TYPE rol_usuario USING rol::text::rol_usuario")
    op.execute("DROP TYPE rol_usuario_viejo")
