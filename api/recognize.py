"""
Endpoint de reconocimiento facial con lógica completa de sucursales.
Retorna resultados separados: GLOBAL, LOCAL y VOTACIÓN FINAL.
"""

import uuid
import time
import logging
import os
import json
from flask import Blueprint, request, jsonify, current_app
from datetime import datetime
import numpy as np

from utils.error_handler import handle_errors, ValidationError, NotFoundError
from models.database import db_session, Person, Branch, FaceImage, FaceEmbedding, RecognitionLog
from services.face_service import FaceService
from services.faiss_manager import FAISSManagerV3
from utils.logger_config import get_request_id
from config import Config

logger = logging.getLogger(__name__)
recognize_bp = Blueprint('recognize', __name__)


def weighted_voting(votes: list, custom_weights: dict = None, threshold: float = 0.4) -> dict:
    """
    Sistema de votación ponderada para múltiples embeddings.
    """
    if not votes:
        return {
            'person_id': None,
            'external_id': None,
            'score': 0,
            'votes_count': 0,
            'model_confidences': {}
        }
    
    # Pesos por defecto (de config.py)
    default_weights = {
        'global_insightface_buffalo_l': Config.MODEL_WEIGHTS.get('insightface_buffalo_l', 0.35) / 2,
        'local_insightface_buffalo_l': Config.MODEL_WEIGHTS.get('insightface_buffalo_l', 0.35) / 2,
        'global_insightface_antelopev2': Config.MODEL_WEIGHTS.get('insightface_antelopev2', 0.20) / 2,
        'local_insightface_antelopev2': Config.MODEL_WEIGHTS.get('insightface_antelopev2', 0.20) / 2,
        'global_insightface_ghostface': Config.MODEL_WEIGHTS.get('insightface_ghostface', 0.15) / 2,
        'local_insightface_ghostface': Config.MODEL_WEIGHTS.get('insightface_ghostface', 0.15) / 2,
        'global_insightface_arcface': Config.MODEL_WEIGHTS.get('insightface_arcface', 0.10) / 2,
        'local_insightface_arcface': Config.MODEL_WEIGHTS.get('insightface_arcface', 0.10) / 2,
        'global_deepface_arcface': Config.MODEL_WEIGHTS.get('deepface_arcface', 0.10) / 2,
        'local_deepface_arcface': Config.MODEL_WEIGHTS.get('deepface_arcface', 0.10) / 2,
        'global_deepface_facenet512': Config.MODEL_WEIGHTS.get('deepface_facenet512', 0.10) / 2,
        'local_deepface_facenet512': Config.MODEL_WEIGHTS.get('deepface_facenet512', 0.10) / 2,
    }
    
    weights = custom_weights or default_weights
    
    total_weight = sum(weights.values())
    if total_weight > 0:
        weights = {k: v / total_weight for k, v in weights.items()}
    
    person_scores = {}
    
    for vote in votes:
        person_id = vote['person_id']
        if person_id not in person_scores:
            person_scores[person_id] = {
                'votes': [],
                'total_weight': 0,
                'weighted_sum': 0,
                'model_confidences': {}
            }
        
        model_key = f"{vote['model_type']}_{vote['model_name']}"
        weight = weights.get(model_key, 0.02)
        confidence = vote['confidence']
        
        person_scores[person_id]['votes'].append(vote)
        person_scores[person_id]['weighted_sum'] += weight * confidence
        person_scores[person_id]['total_weight'] += weight
        person_scores[person_id]['model_confidences'][model_key] = confidence
    
    results = []
    for person_id, data in person_scores.items():
        avg_score = data['weighted_sum'] / data['total_weight'] if data['total_weight'] > 0 else 0
        
        local_votes = len([v for v in data['votes'] if v['model_type'] == 'local'])
        global_votes = len([v for v in data['votes'] if v['model_type'] == 'global'])
        
        results.append({
            'person_id': person_id,
            'score': avg_score,
            'passes_threshold': avg_score >= threshold,
            'votes_count': len(data['votes']),
            'local_votes': local_votes,
            'global_votes': global_votes,
            'models': list(set(v['model_name'] for v in data['votes'])),
            'model_confidences': data['model_confidences']
        })
    
    results.sort(key=lambda x: x['score'], reverse=True)
    
    if results:
        best_result = results[0]
        person_id = best_result['person_id']
        
        if person_id is not None:
            person = db_session.query(Person).filter_by(id=person_id).first()
            best_result['external_id'] = person.external_id if person else None
        else:
            best_result['external_id'] = None
        
        return best_result
    
    return {
        'person_id': None,
        'external_id': None,
        'score': 0,
        'votes_count': 0,
        'model_confidences': {}
    }


@recognize_bp.route('', methods=['POST'])
@handle_errors
def recognize():
    """
    Reconocer un rostro.
    Si branch_id = 'global' o '0', solo busca en índice global.
    Si branch_id es un número, busca en global + local.
    """
    request_id = get_request_id()
    start_time = time.time()
    
    # ========================================================================
    # VALIDACIÓN DE PARÁMETROS
    # ========================================================================
    
    if 'image' not in request.files:
        raise ValidationError("No se envió ningún archivo de imagen")
    
    image_file = request.files['image']
    if image_file.filename == '':
        raise ValidationError("Nombre de archivo vacío")
    
    branch_id_param = request.form.get('branch_id')
    if not branch_id_param:
        raise ValidationError("Se requiere branch_id")
    
    # Determinar modo de búsqueda
    if branch_id_param in ['global', '0']:
        modo_global_only = True
        branch_id = None
        branch = None
        branch_code = "GLOBAL"
        logger.info(f"[{request_id}] Modo: Solo índice GLOBAL")
    else:
        modo_global_only = False
        try:
            branch_id = int(branch_id_param)
        except ValueError:
            raise ValidationError("branch_id debe ser un número entero o 'global'")
        
        branch = db_session.query(Branch).filter_by(id=branch_id).first()
        if not branch:
            raise NotFoundError(f"Sucursal con ID {branch_id} no encontrada")
        branch_code = branch.code
        logger.info(f"[{request_id}] Modo: LOCAL + GLOBAL (sucursal: {branch_code})")
    
    threshold = float(request.form.get('threshold', 
                       current_app.config.get('DEFAULT_RECOGNITION_THRESHOLD', 0.4)))
    
    weights = request.form.get('weights')
    weights_dict = None
    if weights:
        try:
            weights_dict = json.loads(weights)
        except json.JSONDecodeError:
            raise ValidationError("weights debe ser un JSON válido")
    
    # ========================================================================
    # GUARDAR IMAGEN TEMPORAL
    # ========================================================================
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    temp_filename = f"temp_{branch_id_param}_{timestamp}_{uuid.uuid4().hex[:8]}.jpg"
    
    upload_folder = current_app.config.get('UPLOAD_FOLDER', './uploads')
    os.makedirs(upload_folder, exist_ok=True)
    
    temp_path = os.path.join(upload_folder, temp_filename)
    image_file.save(temp_path)
    
    try:
        # ====================================================================
        # INICIALIZAR SERVICIOS
        # ====================================================================
        face_service = FaceService()
        faiss_manager = FAISSManagerV3()
        
        # Extraer embeddings
        embeddings_by_model = face_service.extract_all_embeddings(temp_path)
        if not embeddings_by_model:
            raise ValidationError("No se detectó ningún rostro en la imagen")
        
        # ====================================================================
        # 1. RESULTADO GLOBAL (siempre)
        # ====================================================================
        global_votes = []
        
        for model_name, embedding in embeddings_by_model.items():
            global_results = faiss_manager.search(
                model_name, embedding, branch_id=None, k=5
            )
            
            if global_results['indices'] and global_results['indices'][0]:
                for idx, dist in zip(global_results['indices'][0], global_results['distances'][0]):
                    if dist < threshold:
                        person_id = faiss_manager.get_person_id_by_index(model_name, idx)
                        if person_id:
                            global_votes.append({
                                'person_id': person_id,
                                'model_type': 'global',
                                'model_name': model_name,
                                'distance': float(dist),
                                'confidence': 1.0 - dist
                            })
        
        global_result = weighted_voting(global_votes, weights_dict, threshold)
        
        # ====================================================================
        # 2. RESULTADO LOCAL (solo si no es modo solo global)
        # ====================================================================
        local_votes = []
        if not modo_global_only and branch:
            for model_name, embedding in embeddings_by_model.items():
                local_results = faiss_manager.search(
                    model_name, embedding, branch_id=branch.id, k=5
                )
                
                if local_results['indices'] and local_results['indices'][0]:
                    for idx, dist in zip(local_results['indices'][0], local_results['distances'][0]):
                        if dist < threshold:
                            person_id = faiss_manager.get_person_id_by_index(model_name, idx)
                            if person_id:
                                local_votes.append({
                                    'person_id': person_id,
                                    'model_type': 'local',
                                    'model_name': model_name,
                                    'distance': float(dist),
                                    'confidence': 1.0 - dist
                                })
        
        local_result = weighted_voting(local_votes, weights_dict, threshold)
        
        # ====================================================================
        # 3. RESULTADO FINAL
        # ====================================================================
        if modo_global_only:
            all_votes = global_votes
        else:
            all_votes = global_votes + local_votes
        
        final_result = weighted_voting(all_votes, weights_dict, threshold)
        
        # ====================================================================
        # 4. RESULTADOS POR MODELO
        # ====================================================================
        model_results = {}
        active_models = Config.FACE_MODELS
        
        for model_name in active_models:
            model_results[model_name] = {
                'global': {'person_id': None, 'confidence': 0, 'distance': 0},
                'local': {'person_id': None, 'confidence': 0, 'distance': 0}
            }
        
        for vote in global_votes:
            model_name = vote['model_name']
            if vote['confidence'] > model_results[model_name]['global']['confidence']:
                model_results[model_name]['global'] = {
                    'person_id': vote['person_id'],
                    'confidence': vote['confidence'],
                    'distance': vote['distance']
                }
        
        for vote in local_votes:
            model_name = vote['model_name']
            if vote['confidence'] > model_results[model_name]['local']['confidence']:
                model_results[model_name]['local'] = {
                    'person_id': vote['person_id'],
                    'confidence': vote['confidence'],
                    'distance': vote['distance']
                }
        
        # ====================================================================
        # PREPARAR RESPUESTA
        # ====================================================================
        processing_time = int((time.time() - start_time) * 1000)
        
        # Guardar imagen (manejar caso branch=None)
        if final_result and final_result.get('person_id'):
            person = db_session.query(Person).filter_by(id=final_result['person_id']).first()
            if person:
                new_filename = f"{person.external_id}_{branch_code}_{timestamp}.jpg"
                new_path = os.path.join(upload_folder, new_filename)
                try:
                    os.rename(temp_path, new_path)
                    saved_image = new_filename
                except:
                    saved_image = temp_filename
            else:
                saved_image = temp_filename
        else:
            new_filename = f"unknown_{branch_code}_{timestamp}.jpg"
            new_path = os.path.join(upload_folder, new_filename)
            try:
                os.rename(temp_path, new_path)
                saved_image = new_filename
            except:
                saved_image = temp_filename
        
        # Registrar log
        log = RecognitionLog(
            request_id=request_id,
            image_path=saved_image,
            branch_id=branch.id if branch else None,
            detected_person_id=final_result.get('person_id') if final_result else None,
            confidence_scores=final_result.get('model_confidences', {}) if final_result else {},
            final_score=final_result.get('score', 0) if final_result else 0,
            threshold_used=threshold,
            processing_time_ms=processing_time,
            success=True,
            extra_data={
                'mode': 'global_only' if modo_global_only else 'full',
                'global_result': global_result,
                'local_result': local_result
            }
        )
        db_session.add(log)
        db_session.commit()
        
        # Construir respuesta
        response_data = {
            'success': True,
            'processing_time_ms': processing_time,
            'mode': 'global_only' if modo_global_only else 'full',
            'global': {
                'person_id': global_result.get('person_id') if global_result else None,
                'external_id': global_result.get('external_id') if global_result else None,
                'score': global_result.get('score', 0) if global_result else 0,
                'votes_count': len(global_votes),
                'details': global_result.get('model_confidences', {}) if global_result else {}
            },
            'final': {
                'person_id': final_result.get('person_id') if final_result else None,
                'external_id': final_result.get('external_id') if final_result else None,
                'score': final_result.get('score', 0) if final_result else 0,
                'votes_count': len(all_votes),
                'details': final_result.get('model_confidences', {}) if final_result else {}
            },
            'model_results': model_results
        }
        
        # Agregar sección local solo si no es modo global_only
        if not modo_global_only:
            response_data['local'] = {
                'person_id': local_result.get('person_id') if local_result else None,
                'external_id': local_result.get('external_id') if local_result else None,
                'score': local_result.get('score', 0) if local_result else 0,
                'votes_count': len(local_votes),
                'details': local_result.get('model_confidences', {}) if local_result else {}
            }
        
        logger.info(f"[{request_id}] Reconocimiento completado", extra={
            'mode': 'global_only' if modo_global_only else 'full',
            'global_person': global_result.get('person_id') if global_result else None,
            'final_person': final_result.get('person_id') if final_result else None,
            'processing_time_ms': processing_time
        })
        
        return jsonify(response_data)
        
    except Exception as e:
        if os.path.exists(temp_path):
            error_filename = f"error_{branch_id_param}_{timestamp}.jpg"
            error_path = os.path.join(upload_folder, error_filename)
            try:
                os.rename(temp_path, error_path)
            except:
                pass
        raise e