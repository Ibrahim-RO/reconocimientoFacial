"""
Módulo de API REST para el sistema de reconocimiento facial.
Exporta los blueprints para los diferentes endpoints.
"""

from api.register import register_bp
from api.recognize import recognize_bp
from api.branch import branch_bp
from api.task import task_bp

__all__ = ['register_bp', 'recognize_bp', 'branch_bp', 'task_bp']