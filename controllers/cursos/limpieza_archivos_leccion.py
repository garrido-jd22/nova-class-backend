"""Borra del almacenamiento los materiales y videos de lo que se elimina.

La base borra las filas en cascada; los archivos se borran aparte, después de confirmar el cambio.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from controllers.perfiles import servicio_almacenamiento
from models.cursos.archivo_leccion import ArchivoLeccion
from models.cursos.leccion import Leccion
from models.cursos.modulo_curso import ModuloCurso


def claves_de_archivos(sesion_bd: Session, *condiciones) -> list[str]:
    consulta = (
        select(ArchivoLeccion.clave)
        .join(Leccion, Leccion.id == ArchivoLeccion.leccion_id)
        .join(ModuloCurso, ModuloCurso.id == Leccion.modulo_id)
        .where(*condiciones)
    )
    return list(sesion_bd.scalars(consulta).all())


def borrar_archivos(claves: list[str]) -> None:
    for clave in claves:
        servicio_almacenamiento.eliminar(clave, privado=True)
