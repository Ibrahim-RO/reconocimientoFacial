"""
Modelos de base de datos para el sistema de reconocimiento facial.
"""

# Importar directamente desde database
from models.database import (
    Base,
    Branch,
    Person,
    FaceImage,
    FaceEmbedding,
    Task,
    RecognitionLog,
    db_session,
    engine,
    init_db,
    session_scope
)

# Definir explícitamente qué se exporta
__all__ = [
    'Base',
    'Branch',
    'Person',
    'FaceImage',
    'FaceEmbedding',
    'Task',
    'RecognitionLog',
    'db_session',
    'engine',
    'init_db',
    'session_scope'
]