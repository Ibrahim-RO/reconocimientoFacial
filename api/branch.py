"""
Endpoint para gestión de sucursales.
Permite crear, listar, actualizar y eliminar sucursales usando ID como llave principal.
"""

import logging
import json
from flask import Blueprint, request, jsonify
from datetime import datetime

from utils.error_handler import handle_errors, ValidationError, NotFoundError, ConflictError
from models.database import db_session, Branch, Person
from utils.logger_config import get_request_id

logger = logging.getLogger(__name__)
branch_bp = Blueprint('branch', __name__)

@branch_bp.route('', methods=['POST'])
@handle_errors
def create_branch():
    """
    Crear una nueva sucursal con ID específico.
    
    Request JSON:
        - id: ID numérico de la sucursal (definido por el administrador) - REQUERIDO
        - name: Nombre de la sucursal
        - code: Código único de la sucursal (identificador amigable)
        - address: Dirección (opcional)
        - metadata: Metadatos adicionales (opcional)
    """
    request_id = get_request_id()
    data = request.get_json()
    
    if not data:
        raise ValidationError("Se requiere JSON con datos de la sucursal")
    
    # ========================================================================
    # VALIDACIÓN DE CAMPOS REQUERIDOS
    # ========================================================================
    
    # Validar ID (nueva llave principal)
    branch_id = data.get('id')
    if branch_id is None:
        raise ValidationError("El campo 'id' es requerido (ID numérico definido por el administrador)")
    
    try:
        branch_id = int(branch_id)
        if branch_id <= 0:
            raise ValueError("El ID debe ser un número positivo")
    except (ValueError, TypeError):
        raise ValidationError("El campo 'id' debe ser un número entero positivo")
    
    # Validar nombre
    name = data.get('name')
    if not name or not name.strip():
        raise ValidationError("El campo 'name' es requerido")
    name = name.strip()
    
    # Validar código
    code = data.get('code')
    if not code or not code.strip():
        raise ValidationError("El campo 'code' es requerido")
    code = code.strip().upper()  # Códigos en mayúsculas por convención
    
    # ========================================================================
    # VERIFICACIÓN DE EXISTENCIA POR ID (PRINCIPAL)
    # ========================================================================
    
    # Verificar si ya existe una sucursal con el mismo ID
    existing_by_id = db_session.query(Branch).filter_by(id=branch_id).first()
    if existing_by_id:
        raise ConflictError(f"Ya existe una sucursal con ID {branch_id} (Código: {existing_by_id.code})")
    
    # Verificar si ya existe una sucursal con el mismo código (identificador único)
    existing_by_code = db_session.query(Branch).filter_by(code=code).first()
    if existing_by_code:
        raise ConflictError(f"Ya existe una sucursal con el código '{code}' (ID: {existing_by_code.id})")
    
    # Verificar si ya existe una sucursal con el mismo nombre
    existing_by_name = db_session.query(Branch).filter_by(name=name).first()
    if existing_by_name:
        raise ConflictError(f"Ya existe una sucursal con el nombre '{name}' (ID: {existing_by_name.id})")
    
    # ========================================================================
    # CREACIÓN DE LA SUCURSAL CON ID ESPECÍFICO
    # ========================================================================
    
    # Usar SQL directo para insertar con ID específico
    from sqlalchemy import text
    
    try:
        db_session.execute(
            text("""
                INSERT INTO branches (id, name, code, address, extra_data, created_at, is_active)
                VALUES (:id, :name, :code, :address, :extra_data, :created_at, :is_active)
            """),
            {
                'id': branch_id,
                'name': name,
                'code': code,
                'address': data.get('address'),
                'extra_data': json.dumps(data.get('metadata', {})),
                'created_at': datetime.utcnow(),
                'is_active': True
            }
        )
        db_session.commit()
        
        # Obtener la sucursal recién creada
        branch = db_session.query(Branch).filter_by(id=branch_id).first()
        
        logger.info(f"Sucursal creada exitosamente", extra={
            'request_id': request_id,
            'branch_id': branch.id,
            'branch_code': code,
            'branch_name': name
        })
        
        return jsonify({
            'success': True,
            'branch': branch.to_dict(),
            'message': f"Sucursal '{name}' creada exitosamente con ID {branch_id}"
        }), 201
        
    except Exception as e:
        db_session.rollback()
        logger.error(f"Error creando sucursal: {e}", extra={'request_id': request_id})
        raise ValidationError(f"Error creando sucursal: {str(e)}")

@branch_bp.route('', methods=['GET'])
@handle_errors
def list_branches():
    """
    Listar todas las sucursales activas.
    
    Query params:
        - include_inactive: Incluir sucursales inactivas (opcional)
        - page: Número de página
        - per_page: Elementos por página
    """
    request_id = get_request_id()
    
    include_inactive = request.args.get('include_inactive', 'false').lower() == 'true'
    page = int(request.args.get('page', 1))
    per_page = int(request.args.get('per_page', 20))
    
    if per_page > 100:
        per_page = 100
    
    query = db_session.query(Branch)
    
    if not include_inactive:
        query = query.filter(Branch.is_active == True)
    
    total = query.count()
    branches = query.order_by(Branch.id).offset((page - 1) * per_page).limit(per_page).all()
    
    # Convertir a dict asegurando que id sea int
    branches_list = []
    for b in branches:
        branch_dict = b.to_dict()
        branches_list.append(branch_dict)
    
    logger.info(f"Sucursales listadas", extra={
        'request_id': request_id,
        'count': len(branches),
        'total': total,
        'page': page
    })
    
    return jsonify({
        'success': True,
        'branches': branches_list,
        'pagination': {
            'page': page,
            'per_page': per_page,
            'total': total,
            'pages': (total + per_page - 1) // per_page
        }
    })

@branch_bp.route('/<int:branch_id>', methods=['GET'])
@handle_errors
def get_branch(branch_id):
    """
    Obtener detalles de una sucursal específica por su ID.
    
    Args:
        branch_id: ID numérico de la sucursal
    """
    request_id = get_request_id()
    
    branch = db_session.query(Branch).filter_by(id=branch_id).first()
    
    if not branch:
        raise NotFoundError(f"Sucursal con ID {branch_id} no encontrada")
    
    logger.info(f"Detalles de sucursal obtenidos", extra={
        'request_id': request_id,
        'branch_id': branch_id
    })
    
    return jsonify({
        'success': True,
        'branch': branch.to_dict()
    })

@branch_bp.route('/<int:branch_id>', methods=['PUT'])
@handle_errors
def update_branch(branch_id):
    """
    Actualizar información de una sucursal por su ID.
    
    Args:
        branch_id: ID numérico de la sucursal
    """
    request_id = get_request_id()
    data = request.get_json()
    
    if not data:
        raise ValidationError("Se requiere JSON con datos a actualizar")
    
    # Buscar por ID (no por código)
    branch = db_session.query(Branch).filter_by(id=branch_id).first()
    
    if not branch:
        raise NotFoundError(f"Sucursal con ID {branch_id} no encontrada")
    
    # Actualizar campos
    if 'name' in data:
        new_name = data['name'].strip()
        # Verificar que el nombre no esté en uso por otra sucursal
        existing = db_session.query(Branch).filter(
            Branch.name == new_name,
            Branch.id != branch_id
        ).first()
        if existing:
            raise ConflictError(f"El nombre '{new_name}' ya está en uso por la sucursal ID {existing.id}")
        branch.name = new_name
    
    if 'code' in data:
        new_code = data['code'].strip().upper()
        # Verificar que el código no esté en uso por otra sucursal
        existing = db_session.query(Branch).filter(
            Branch.code == new_code,
            Branch.id != branch_id
        ).first()
        if existing:
            raise ConflictError(f"El código '{new_code}' ya está en uso por la sucursal ID {existing.id}")
        branch.code = new_code
    
    if 'address' in data:
        branch.address = data['address']
    
    if 'metadata' in data:
        branch.extra_data.update(data['metadata'])
    
    if 'is_active' in data:
        branch.is_active = data['is_active']
    
    db_session.commit()
    
    logger.info(f"Sucursal actualizada", extra={
        'request_id': request_id,
        'branch_id': branch.id
    })
    
    return jsonify({
        'success': True,
        'branch': branch.to_dict()
    })

@branch_bp.route('/<int:branch_id>', methods=['DELETE'])
@handle_errors
def delete_branch(branch_id):
    """
    Eliminar (desactivar) una sucursal por su ID.
    
    Args:
        branch_id: ID numérico de la sucursal
    """
    request_id = get_request_id()
    
    # Buscar por ID
    branch = db_session.query(Branch).filter_by(id=branch_id).first()
    
    if not branch:
        raise NotFoundError(f"Sucursal con ID {branch_id} no encontrada")
    
    # No permitir eliminar sucursal con ID 1 (sistema)
    if branch_id == 1:
        raise ValidationError("No se puede eliminar la sucursal de sistema (ID 1)")
    
    # Verificar si tiene personas asociadas
    person_count = db_session.query(Person).filter_by(branch_id=branch.id).count()
    
    if person_count > 0:
        # Si tiene personas, solo desactivar
        branch.is_active = False
        db_session.commit()
        logger.info(f"Sucursal desactivada (tiene {person_count} personas asociadas)", extra={
            'request_id': request_id,
            'branch_id': branch_id
        })
        return jsonify({
            'success': True,
            'message': f"Sucursal ID {branch_id} desactivada (tiene {person_count} personas asociadas)"
        })
    else:
        # Si no tiene personas, eliminar físicamente
        db_session.delete(branch)
        db_session.commit()
        logger.info(f"Sucursal eliminada", extra={
            'request_id': request_id,
            'branch_id': branch_id
        })
        return jsonify({
            'success': True,
            'message': f"Sucursal ID {branch_id} eliminada"
        })