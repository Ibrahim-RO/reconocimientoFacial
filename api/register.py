"""
Endpoint de registro facial asíncrono.
Registra una persona en una sucursal específica.
Los embeddings se guardan en:
- SIEMPRE en índice LOCAL de la sucursal
- SOLO la PRIMERA VEZ en índice GLOBAL
"""

import uuid
import logging
import json
import os
from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
from datetime import datetime

from utils.error_handler import handle_errors, ValidationError, NotFoundError
from models.database import db_session, Task, Person, Branch, FaceImage, FaceEmbedding
from services.face_service import FaceService
from services.faiss_manager import FAISSManagerV3
from utils.filename_parser import parse_filename
from utils.logger_config import get_request_id

logger = logging.getLogger(__name__)
register_bp = Blueprint('register', __name__)

@register_bp.route('', methods=['POST'])
@handle_errors
def register_face():
    """
    Registrar un rostro en el sistema.
    
    Una persona se registra en UNA sucursal específica.
    Los embeddings se guardan:
    - SIEMPRE en el índice LOCAL de la sucursal
    - SOLO la PRIMERA VEZ en el índice GLOBAL
    
    Request:
        - image: archivo de imagen
        - person_id: ID único del cliente
        - branch_id: ID numérico de la sucursal (NO el código)
        - metadata: JSON con metadatos adicionales (opcional)
    """
    request_id = get_request_id()
    
    # Validar imagen
    if 'image' not in request.files:
        raise ValidationError("No se envió ningún archivo de imagen")
    
    image_file = request.files['image']
    if image_file.filename == '':
        raise ValidationError("Nombre de archivo vacío")
    
    # Validar extensión
    allowed_extensions = current_app.config.get('ALLOWED_EXTENSIONS', {'png', 'jpg', 'jpeg'})
    ext = image_file.filename.rsplit('.', 1)[1].lower() if '.' in image_file.filename else ''
    if ext not in allowed_extensions:
        raise ValidationError(f"Tipo de archivo no permitido. Permitidos: {allowed_extensions}")
    
    # Obtener datos
    person_id = request.form.get('person_id')
    if not person_id:
        raise ValidationError("Se requiere person_id")
    
    branch_id = request.form.get('branch_id')
    if not branch_id:
        raise ValidationError("Se requiere branch_id (ID numérico de la sucursal)")
    
    try:
        branch_id = int(branch_id)
    except ValueError:
        raise ValidationError("branch_id debe ser un número entero")
    
    metadata = request.form.get('metadata', '{}')
    try:
        metadata_dict = json.loads(metadata) if isinstance(metadata, str) else {}
    except json.JSONDecodeError:
        raise ValidationError("metadata debe ser un JSON válido")
    
    # Parsear nombre de archivo
    filename_info = parse_filename(image_file.filename)
    metadata_dict.update(filename_info)
    
    # Generar ID de tarea
    task_id = str(uuid.uuid4())
    
    # Guardar imagen con formato: person_id_branch_id_timestamp.jpg
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"{person_id}_{branch_id}_{timestamp}.jpg"
    safe_filename = secure_filename(filename)
    
    upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
    os.makedirs(upload_folder, exist_ok=True)
    
    temp_path = os.path.join(upload_folder, safe_filename)
    image_file.save(temp_path)
    
    # Verificar que la sucursal existe
    branch = db_session.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise NotFoundError(f"Sucursal con ID {branch_id} no encontrada")
    
    logger.info(f"[{request_id}] Verificada sucursal: {branch.code} (ID: {branch.id})")
    
    # Crear tarea
    task = Task(
        task_id=task_id,
        task_type='register',
        status='pending',
        params={
            'person_id': person_id,
            'branch_id': branch_id,
            'image_path': temp_path,
            'saved_filename': safe_filename,
            'original_filename': image_file.filename,
            'metadata': metadata_dict,
            'request_id': request_id
        }
    )
    
    db_session.add(task)
    db_session.commit()
    
    # Encolar tarea
    current_app.queue_service.enqueue({
        'task_id': task_id,
        'type': 'register',
        'params': task.params
    })
    
    logger.info(f"Tarea de registro encolada", extra={
        'request_id': request_id,
        'task_id': task_id,
        'person_id': person_id,
        'branch_id': branch_id,
        'branch_code': branch.code,
        'saved_filename': safe_filename
    })
    
    return jsonify({
        'task_id': task_id,
        'status': 'pending',
        'message': f'Tarea de registro encolada para persona {person_id} en sucursal {branch.code} (ID: {branch_id})'
    }), 202

