"""Limpieza de los archivos de entregas cuando se borra lo que los contiene.

La base borra las filas en cascada, pero los archivos en disco hay que borrarlos aparte:
se toman sus rutas antes de borrar y se eliminan después de confirmar el cambio.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from controllers.perfiles import servicio_almacenamiento
from models.cursos.leccion import Leccion
from models.cursos.modulo_curso import ModuloCurso
from models.evaluaciones.entrega_examen import ArchivoEntrega, EntregaExamen
from models.seguimiento.inscripcion import Inscripcion


def rutas_de_archivos(sesion_bd: Session, *condiciones) -> list[str]:
    consulta = (
        select(ArchivoEntrega.ruta)
        .join(EntregaExamen, EntregaExamen.id == ArchivoEntrega.entrega_id)
        .join(Leccion, Leccion.id == EntregaExamen.leccion_id)
        .join(ModuloCurso, ModuloCurso.id == Leccion.modulo_id)
        .join(Inscripcion, Inscripcion.id == EntregaExamen.inscripcion_id)
        .where(*condiciones)
    )
    return list(sesion_bd.scalars(consulta).all())


def borrar(rutas: list[str]) -> None:
    for ruta in rutas:
        servicio_almacenamiento.eliminar(ruta, privado=True)
