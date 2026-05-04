"""
Configuración de logging estructurado en formato JSON.
"""

import logging
import logging.config
import json
import sys
import uuid
from typing import Dict, Any
from datetime import datetime
from flask import has_request_context, request
from pythonjsonlogger import jsonlogger

class CustomJsonFormatter(jsonlogger.JsonFormatter):
    """
    Formateador personalizado para logs en JSON.
    Añade campos útiles como timestamp, level, módulo, etc.
    """
    
    def add_fields(self, log_record: Dict[str, Any], record: logging.LogRecord, message_dict: Dict[str, Any]) -> None:
        """Añadir campos personalizados al log."""
        super().add_fields(log_record, record, message_dict)
        
        # Añadir timestamp en formato ISO
        if not log_record.get('timestamp'):
            log_record['timestamp'] = datetime.utcnow().isoformat()
        
        # Añadir nivel de log
        log_record['level'] = record.levelname
        
        # Añadir módulo y línea
        log_record['module'] = record.module
        log_record['line'] = record.lineno
        
        # Añadir request_id si está disponible en el contexto
        if has_request_context():
            log_record['request_id'] = getattr(request, 'request_id', 'no-request-id')
            log_record['path'] = request.path
            log_record['method'] = request.method
            log_record['remote_addr'] = request.remote_addr
        else:
            log_record['request_id'] = 'no-request-context'
        
        # Añadir información del worker si existe
        import threading
        current_thread = threading.current_thread()
        if 'worker' in current_thread.name.lower():
            log_record['worker'] = current_thread.name

def setup_logging(log_file: str = 'logs/backend_v3.log', log_level: str = 'INFO', json_format: bool = True) -> logging.Logger:
    """
    Configurar el sistema de logging.
    
    Args:
        log_file: Ruta al archivo de log
        log_level: Nivel de log (DEBUG, INFO, WARNING, ERROR)
        json_format: Si usar formato JSON
    
    Returns:
        Logger configurado
    """
    # Crear directorio de logs si no existe
    import os
    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    
    # Configuración base
    config = {
        'version': 1,
        'disable_existing_loggers': False,
        'formatters': {
            'standard': {
                'format': '%(asctime)s [%(levelname)s] %(name)s: %(message)s'
            },
            'json': {
                '()': CustomJsonFormatter,
                'format': '%(timestamp)s %(level)s %(name)s %(module)s %(lineno)d %(message)s'
            }
        },
        'handlers': {
            'console': {
                'class': 'logging.StreamHandler',
                'stream': sys.stdout,
                'formatter': 'json' if json_format else 'standard'
            },
            'file': {
                'class': 'logging.handlers.RotatingFileHandler',
                'filename': log_file,
                'maxBytes': 10485760,  # 10MB
                'backupCount': 10,
                'formatter': 'json' if json_format else 'standard'
            }
        },
        'root': {
            'level': log_level,
            'handlers': ['console', 'file']
        },
        'loggers': {
            'werkzeug': {
                'level': 'WARNING',
                'handlers': ['console', 'file'],
                'propagate': False
            },
            'faiss': {
                'level': 'WARNING',
                'handlers': ['console', 'file'],
                'propagate': False
            }
        }
    }
    
    # Aplicar configuración
    logging.config.dictConfig(config)
    
    # Crear logger principal
    logger = logging.getLogger('backend_v3')
    logger.info(f"Logging configurado - Nivel: {log_level}, JSON: {json_format}")
    
    return logger

def get_logger(name: str) -> logging.Logger:
    """
    Obtener un logger con el nombre especificado.
    
    Args:
        name: Nombre del logger
    
    Returns:
        Logger configurado
    """
    return logging.getLogger(name)

def get_request_id() -> str:
    """
    Obtener el ID de la request actual o generar uno nuevo.
    
    Returns:
        Request ID
    """
    if has_request_context():
        if not hasattr(request, 'request_id'):
            request.request_id = str(uuid.uuid4())
        return request.request_id
    return str(uuid.uuid4())

