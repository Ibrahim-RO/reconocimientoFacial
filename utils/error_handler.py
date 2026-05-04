"""
Manejo profesional de errores con excepciones personalizadas y decoradores.
"""

import logging
import traceback
from functools import wraps
from typing import Callable, Any
from flask import jsonify, current_app
from werkzeug.exceptions import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from utils.logger_config import get_request_id

logger = logging.getLogger(__name__)

# Excepciones personalizadas

class BaseAppError(Exception):
    """Excepción base para errores de la aplicación."""
    status_code = 500
    error_code = 'INTERNAL_ERROR'
    
    def __init__(self, message: str, payload: dict = None):
        super().__init__(message)
        self.message = message
        self.payload = payload or {}

class ValidationError(BaseAppError):
    """Error de validación de datos."""
    status_code = 400
    error_code = 'VALIDATION_ERROR'

class NotFoundError(BaseAppError):
    """Recurso no encontrado."""
    status_code = 404
    error_code = 'NOT_FOUND'

class ConflictError(BaseAppError):
    """Conflicto con estado actual del recurso."""
    status_code = 409
    error_code = 'CONFLICT'

class FaceDetectionError(BaseAppError):
    """Error en detección facial."""
    status_code = 400
    error_code = 'FACE_DETECTION_ERROR'

class ModelNotAvailableError(BaseAppError):
    """Modelo de reconocimiento no disponible."""
    status_code = 503
    error_code = 'MODEL_NOT_AVAILABLE'

class FAISSError(BaseAppError):
    """Error en operaciones FAISS."""
    status_code = 500
    error_code = 'FAISS_ERROR'

class RateLimitError(BaseAppError):
    """Límite de tasa excedido."""
    status_code = 429
    error_code = 'RATE_LIMIT_EXCEEDED'

def handle_errors(f: Callable) -> Callable:
    """
    Decorador para manejar errores en endpoints de Flask.
    Proporciona logging estructurado y respuestas JSON consistentes.
    
    Args:
        f: Función a decorar
    
    Returns:
        Función decorada con manejo de errores
    """

    @wraps(f)
    def decorated_function(*args, **kwargs):
        request_id = get_request_id()
        
        try:
            return f(*args, **kwargs)
            
        except BaseAppError as e:
            # Errores controlados de la aplicación
            logger.warning(f"Error controlado: {e.error_code} - {e.message}", extra={
                'request_id': request_id,
                'error_code': e.error_code,
                'status_code': e.status_code,
                'payload': e.payload
            })
            
            response = jsonify({
                'success': False,
                'error': {
                    'code': e.error_code,
                    'message': e.message,
                    'details': e.payload
                },
                'request_id': request_id
            })
            response.status_code = e.status_code
            return response
            
        except SQLAlchemyError as e:
            # Errores de base de datos
            logger.error(f"Error de base de datos: {str(e)}", exc_info=True, extra={
                'request_id': request_id
            })
            
            # Rollback de transacción
            from models.database import db_session
            db_session.rollback()
            
            response = jsonify({
                'success': False,
                'error': {
                    'code': 'DATABASE_ERROR',
                    'message': 'Error en la base de datos',
                    'details': str(e) if current_app.debug else None
                },
                'request_id': request_id
            })
            response.status_code = 500
            return response
            
        except HTTPException as e:
            # Errores HTTP de Werkzeug
            logger.warning(f"HTTP {e.code}: {e.description}", extra={
                'request_id': request_id
            })
            
            response = jsonify({
                'success': False,
                'error': {
                    'code': f'HTTP_{e.code}',
                    'message': e.description
                },
                'request_id': request_id
            })
            response.status_code = e.code
            return response
            
        except Exception as e:
            # Errores no controlados
            logger.error(f"Error no controlado: {str(e)}", exc_info=True, extra={
                'request_id': request_id
            })
            
            response = jsonify({
                'success': False,
                'error': {
                    'code': 'INTERNAL_ERROR',
                    'message': 'Error interno del servidor',
                    'details': str(e) if current_app.debug else None
                },
                'request_id': request_id
            })
            response.status_code = 500
            return response
            
    return decorated_function

def register_error_handlers(app):
    """
    Registrar manejadores de error para la aplicación Flask.
    
    Args:
        app: Aplicación Flask
    """
    
    @app.errorhandler(404)
    def not_found_error(error):
        request_id = get_request_id()
        return jsonify({
            'success': False,
            'error': {
                'code': 'NOT_FOUND',
                'message': 'Recurso no encontrado'
            },
            'request_id': request_id
        }), 404
    
    @app.errorhandler(405)
    def method_not_allowed(error):
        request_id = get_request_id()
        return jsonify({
            'success': False,
            'error': {
                'code': 'METHOD_NOT_ALLOWED',
                'message': 'Método no permitido'
            },
            'request_id': request_id
        }), 405
    
    @app.errorhandler(500)
    def internal_error(error):
        request_id = get_request_id()
        from models.database import db_session
        db_session.rollback()
        
        logger.error(f"Error 500: {str(error)}", exc_info=True)
        
        return jsonify({
            'success': False,
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': 'Error interno del servidor'
            },
            'request_id': request_id
        }), 500
    
    @app.errorhandler(Exception)
    def unhandled_exception(error):
        request_id = get_request_id()
        from models.database import db_session
        db_session.rollback()
        
        logger.error(f"Excepción no manejada: {str(error)}", exc_info=True)
        
        return jsonify({
            'success': False,
            'error': {
                'code': 'INTERNAL_ERROR',
                'message': 'Error interno del servidor',
                'details': str(error) if app.debug else None
            },
            'request_id': request_id
        }), 500
    
