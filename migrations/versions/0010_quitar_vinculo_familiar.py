"""quitar vinculo familiar

Una versión previa de 0009 creó las tablas del vínculo entre padres e hijos.
Se descartó: los padres toman cursos como los estudiantes. Si existen, se borran.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22 19:45:00
"""
from typing import Sequence, Union

from alembic import op


revision: str = '0010'
down_revision: Union[str, None] = '0009'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("DROP TABLE IF EXISTS vinculo_familiar")
    op.execute("DROP TABLE IF EXISTS codigo_familiar")


def downgrade() -> None:
    # Nada que restaurar: esas tablas ya no forman parte del modelo.
    pass
