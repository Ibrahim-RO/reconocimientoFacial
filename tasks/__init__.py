"""
Módulo de tareas para procesamiento en background.
"""

from tasks.face_tasks import process_registration, process_recognition

__all__ = ['process_registration', 'process_recognition']