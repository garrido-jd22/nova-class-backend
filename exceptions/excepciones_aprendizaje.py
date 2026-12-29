"""Errores de inscripción y avance del estudiante."""

from fastapi import status

from exceptions.excepcion_aplicacion import ExcepcionAplicacion


class NoInscrito(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__("NO_INSCRITO", "Inscríbete en el curso para ver sus lecciones.", status.HTTP_403_FORBIDDEN)


class DocenteDelCurso(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "DOCENTE_DEL_CURSO",
            "Eres docente de este curso. Usa la vista previa para verlo como estudiante.",
            status.HTTP_409_CONFLICT,
        )


class LeccionBloqueada(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "LECCION_BLOQUEADA",
            "Completa las lecciones anteriores para abrir esta.",
            status.HTTP_409_CONFLICT,
        )


class CursoSinTerminar(ExcepcionAplicacion):
    def __init__(self) -> None:
        super().__init__(
            "CURSO_SIN_TERMINAR",
            "Completa todas las lecciones (y aprueba sus cuestionarios) para obtener el certificado.",
            status.HTTP_409_CONFLICT,
        )
