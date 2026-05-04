"""
Endpoint para consultar estado de tareas asíncronas.
"""

import logging
from flask import Blueprint, request, jsonify

from utils.error_handler import handle_errors, NotFoundError, ValidationError
from models.database import db_session, Task
from utils.logger_config import get_request_id

logger = logging.getLogger(__name__)
task_bp = Blueprint('task', __name__)

@task_bp.route('/<task_id>', methods=['GET'])
@handle_errors
def get_task_status(task_id):
    """
    Obtener el estado de una tarea por su ID.
    
    Args:
        task_id: ID de la tarea a consultar
    
    Returns:
        Estado actual de la tarea
    """
    request_id = get_request_id()
    
    task = db_session.query(Task).filter_by(task_id=task_id).first()
    
    if not task:
        raise NotFoundError(f"Tarea no encontrada: {task_id}")
    
    logger.info(f"Estado de tarea consultado", extra={
        'request_id': request_id,
        'task_id': task_id,
        'status': task.status
    })
    
    return jsonify({
        'success': True,
        'task': task.to_dict()
    })

@task_bp.route('', methods=['GET'])
@handle_errors
def list_tasks():
    """
    Listar tareas con filtros opcionales.
    
    Query params:
        - status: Filtrar por estado (pending, processing, completed, failed)
        - type: Filtrar por tipo de tarea (register, recognize)
        - limit: Número máximo de tareas a retornar
        - offset: Desplazamiento para paginación
    """
    request_id = get_request_id()
    
    # Obtener parámetros de la request
    status = request.args.get('status')
    task_type = request.args.get('type')
    limit = int(request.args.get('limit', 50))
    offset = int(request.args.get('offset', 0))
    
    # Validar límite
    if limit > 200:
        limit = 200
    
    # Construir query
    query = db_session.query(Task)
    
    if status:
        query = query.filter(Task.status == status)
    
    if task_type:
        query = query.filter(Task.task_type == task_type)
    
    # Ordenar por fecha descendente y paginar
    total = query.count()
    tasks = query.order_by(Task.created_at.desc())\
                  .offset(offset)\
                  .limit(limit)\
                  .all()
    
    logger.info(f"Tareas listadas", extra={
        'request_id': request_id,
        'count': len(tasks),
        'total': total,
        'status': status,
        'type': task_type
    })
    
    return jsonify({
        'success': True,
        'tasks': [t.to_dict() for t in tasks],
        'pagination': {
            'offset': offset,
            'limit': limit,
            'total': total,
            'has_more': offset + limit < total
        }
    })

@task_bp.route('/<task_id>', methods=['DELETE'])
@handle_errors
def delete_task(task_id):
    """
    Eliminar una tarea completada o fallida.
    
    Args:
        task_id: ID de la tarea a eliminar
    """
    request_id = get_request_id()
    
    task = db_session.query(Task).filter_by(task_id=task_id).first()
    
    if not task:
        raise NotFoundError(f"Tarea no encontrada: {task_id}")
    
    # Solo permitir eliminar tareas completadas o fallidas
    if task.status not in ['completed', 'failed']:
        raise ValidationError("Solo se pueden eliminar tareas completadas o fallidas")
    
    db_session.delete(task)
    db_session.commit()
    
    logger.info(f"Tarea eliminada", extra={
        'request_id': request_id,
        'task_id': task_id,
        'status': task.status
    })
    
    return jsonify({
        'success': True,
        'message': f"Tarea {task_id} eliminada"
    })

