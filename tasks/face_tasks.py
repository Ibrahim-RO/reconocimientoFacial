"""
Tareas de procesamiento facial para workers.
Contiene la lógica específica de registro y reconocimiento con manejo de sucursales.
Ahora con soporte completo para 3 modelos (deepface_facenet512, deepface_arcface, insightface_arcface)
y votación ponderada con 6 embeddings (3 locales + 3 globales).
"""

import logging
import os
import json
from typing import Dict, Any, Optional, List
from datetime import datetime
import numpy as np

from models.database import db_session, Person, FaceImage, FaceEmbedding, Branch, RecognitionLog
from utils.error_handler import ValidationError, NotFoundError

logger = logging.getLogger(__name__)

# ============================================================================
# PROCESAMIENTO DE REGISTRO
# ============================================================================

def process_registration(params: Dict[str, Any], face_service, faiss_manager) -> Dict[str, Any]:
    """
    Procesar registro facial.
    
    REGLAS:
    1. Una persona tiene un ID único global (external_id)
    2. Una persona puede estar vinculada a 1 o varias sucursales
    3. Los embeddings se guardan en:
       - ÍNDICE GLOBAL: siempre (porque la persona existe)
       - ÍNDICE LOCAL: por cada sucursal donde se registra
    """
    person_id = params.get('person_id')  # external_id único global
    branch_id = params.get('branch_id')
    image_path = params.get('image_path')
    saved_filename = params.get('saved_filename')
    metadata = params.get('metadata', {})
    request_id = params.get('request_id', 'unknown')
    
    logger.info(f"[{request_id}] Procesando registro para persona {person_id} en sucursal ID {branch_id}")
    
    # Verificar que la imagen existe
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Imagen no encontrada: {image_path}")
    
    # Buscar sucursal por ID
    branch = db_session.query(Branch).filter_by(id=branch_id).first()
    if not branch:
        raise NotFoundError(f"Sucursal con ID {branch_id} no encontrada")
    
    logger.info(f"[{request_id}] Sucursal encontrada: ID={branch.id}, Código={branch.code}")
    
    # ========================================================================
    # BUSCAR O CREAR PERSONA (GLOBALMENTE ÚNICA)
    # ========================================================================
    person = db_session.query(Person).filter_by(external_id=person_id).first()
    
    es_primer_registro_global = (person is None)
    
    if not person:
        # Crear nueva persona (globalmente única)
        person = Person(
            external_id=person_id,
            first_name=metadata.get('nombre', ''),
            last_name=metadata.get('apellido', ''),
            email=metadata.get('email', ''),
            document_number=metadata.get('documento', ''),
            extra_data=metadata.get('person_metadata', {})
        )
        db_session.add(person)
        db_session.flush()
        logger.info(f"[{request_id}] Persona {person_id} creada globalmente")
    else:
        logger.info(f"[{request_id}] Persona {person_id} ya existe globalmente")
    
    # ========================================================================
    # VINCULAR PERSONA CON SUCURSAL (si no existe la relación)
    # ========================================================================
    from models.database import PersonBranch
    
    existing_branch_link = db_session.query(PersonBranch).filter_by(
        person_id=person.id,
        branch_id=branch.id
    ).first()
    
    if not existing_branch_link:
        # Crear vinculación persona-sucursal
        person_branch = PersonBranch(
            person_id=person.id,
            branch_id=branch.id,
            registered_at=datetime.utcnow()
        )
        db_session.add(person_branch)
        logger.info(f"[{request_id}] Persona {person_id} vinculada a sucursal {branch.code}")
    else:
        logger.info(f"[{request_id}] Persona {person_id} ya vinculada a sucursal {branch.code}")
    
    # ========================================================================
    # DETECTAR ROSTROS Y EXTRAER EMBEDDINGS
    # ========================================================================
    faces = face_service.detect_faces(image_path)
    if not faces:
        raise ValidationError("No se detectaron rostros en la imagen")
    
    if len(faces) > 1:
        logger.warning(f"[{request_id}] Se detectaron {len(faces)} rostros, usando el primero")
    
    embeddings_by_model = face_service.extract_all_embeddings(image_path)
    
    if not embeddings_by_model:
        raise ValidationError("No se pudieron extraer embeddings de la imagen")
    
    logger.info(f"[{request_id}] Embeddings extraídos: {list(embeddings_by_model.keys())}")
    
    # Crear registro de imagen
    face_image = FaceImage(
        person_id=person.id,
        image_path=image_path,
        original_filename=saved_filename,
        file_size=os.path.getsize(image_path),
        face_bbox=json.dumps(faces[0]) if faces else None,
        metadata=metadata
    )
    db_session.add(face_image)
    db_session.flush()
    
    # ========================================================================
    # GUARDAR EMBEDDINGS
    # ========================================================================
    faiss_ids = {}
    
    for model_name, embedding in embeddings_by_model.items():
        # 1. Guardar en BD
        embedding_record = FaceEmbedding(
            person_id=person.id,
            face_image_id=face_image.id,
            model_name=model_name,
            embedding=json.dumps(embedding.tolist()),
            embedding_length=len(embedding),
            metadata={
                'source': 'registration',
                'branch_id': branch.id,
                'branch_code': branch.code,
                'is_first_global_registration': es_primer_registro_global
            }
        )
        db_session.add(embedding_record)
        
        # 2. Añadir a FAISS GLOBAL (SIEMPRE)
        try:
            global_faiss_id = faiss_manager.add_embedding(
                model_name=model_name,
                embedding=embedding,
                person_id=person.id,
                branch_id=None
            )
            logger.info(f"[{request_id}] ✅ Embedding {model_name} añadido a GLOBAL")
        except Exception as e:
            logger.error(f"[{request_id}] ❌ Error añadiendo a GLOBAL: {e}")
            global_faiss_id = None
        
        # 3. Añadir a FAISS LOCAL (SIEMPRE para esta sucursal)
        try:
            local_faiss_id = faiss_manager.add_embedding(
                model_name=model_name,
                embedding=embedding,
                person_id=person.id,
                branch_id=branch.id
            )
            logger.info(f"[{request_id}] ✅ Embedding {model_name} añadido a LOCAL (branch={branch.id})")
        except Exception as e:
            logger.error(f"[{request_id}] ❌ Error añadiendo a LOCAL: {e}")
            local_faiss_id = None
        
        faiss_ids[model_name] = {
            'global': global_faiss_id,
            'local': local_faiss_id,
            'branch_id': branch.id,
            'branch_code': branch.code
        }
    
    db_session.commit()
    
    logger.info(f"[{request_id}] Registro completado para persona {person_id}")
    logger.info(f"[{request_id}]   - Primer registro GLOBAL: {es_primer_registro_global}")
    logger.info(f"[{request_id}]   - Sucursales vinculadas: {len(person.branches)}")
    logger.info(f"[{request_id}]   - Modelos usados: {len(embeddings_by_model)}")
    
    return {
        'success': True,
        'person_id': person.id,
        'external_id': person.external_id,
        'branch_id': branch.id,
        'branch_code': branch.code,
        'branches': [b.code for b in person.branches],
        'face_image_id': face_image.id,
        'embeddings_count': len(embeddings_by_model),
        'models': list(embeddings_by_model.keys()),
        'faiss_ids': faiss_ids,
        'is_first_global_registration': es_primer_registro_global,
        'message': f'Persona {person_id} registrada. Vinculada a sucursal {branch.code}.'
    }

# ============================================================================
# PROCESAMIENTO DE RECONOCIMIENTO
# ============================================================================

def process_recognition(params: Dict[str, Any], face_service, faiss_manager) -> Dict[str, Any]:
    """
    Procesar reconocimiento facial con lógica completa.
    
    CASOS:
    1. LOCAL + GLOBAL coinciden → ACCESO CONCEDIDO
    2. Solo GLOBAL → Registrar en LOCAL automáticamente → ACCESO CONCEDIDO
    3. Solo LOCAL → ERROR (inconsistencia) → Corregir en GLOBAL → ACCESO CONCEDIDO
    4. Ni LOCAL ni GLOBAL → USUARIO NO REGISTRADO → ACCESO DENEGADO
    """
    image_path = params.get('image_path')
    branch_id = params.get('branch_id')
    threshold = float(params.get('threshold', 0.4))
    weights = params.get('weights')
    request_id = params.get('request_id', 'unknown')
    
    logger.info(f"[{request_id}] Procesando reconocimiento en sucursal ID {branch_id}")
    
    # Verificar que la imagen existe
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Imagen no encontrada: {image_path}")
    
    # Verificar sucursal
    branch = None
    if branch_id is not None:
        try:
            branch_id = int(branch_id)
            branch = db_session.query(Branch).filter_by(id=branch_id).first()
            if not branch:
                logger.warning(f"[{request_id}] Sucursal ID {branch_id} no encontrada, usando búsqueda global")
                branch_id = None
        except (ValueError, TypeError):
            logger.warning(f"[{request_id}] branch_id inválido: {branch_id}")
            branch_id = None
    
    # Extraer embeddings de la imagen
    embeddings_by_model = face_service.extract_all_embeddings(image_path)
    
    if not embeddings_by_model:
        raise ValidationError("No se detectó ningún rostro en la imagen")
    
    logger.info(f"[{request_id}] Embeddings extraídos: {list(embeddings_by_model.keys())}")
    
    # Realizar búsqueda en FAISS para cada modelo
    all_votes = []
    results_detail = {}
    personas_encontradas = {
        'local': set(),
        'global': set()
    }
    
    for model_name, embedding in embeddings_by_model.items():
        model_results = {}
        
        # Buscar en índice LOCAL
        if branch_id:
            local_results = faiss_manager.search(
                model_name, embedding, branch_id=branch_id, k=5
            )
            model_results['local'] = local_results
            
            # Procesar votos locales
            if local_results['indices'] and local_results['indices'][0]:
                for idx, dist in zip(local_results['indices'][0], local_results['distances'][0]):
                    if dist < threshold:
                        person_id = faiss_manager.get_person_id_by_index(model_name, idx)
                        if person_id:
                            all_votes.append({
                                'person_id': person_id,
                                'model_type': 'local',
                                'model_name': model_name,
                                'distance': float(dist),
                                'confidence': 1.0 - dist,
                                'branch_id': branch_id
                            })
                            personas_encontradas['local'].add(person_id)
        else:
            model_results['local'] = {'indices': [[]], 'distances': [[]]}
        
        # Buscar en índice GLOBAL
        global_results = faiss_manager.search(
            model_name, embedding, branch_id=None, k=5
        )
        model_results['global'] = global_results
        
        # Procesar votos globales
        if global_results['indices'] and global_results['indices'][0]:
            for idx, dist in zip(global_results['indices'][0], global_results['distances'][0]):
                if dist < threshold:
                    person_id = faiss_manager.get_person_id_by_index(model_name, idx)
                    if person_id:
                        all_votes.append({
                            'person_id': person_id,
                            'model_type': 'global',
                            'model_name': model_name,
                            'distance': float(dist),
                            'confidence': 1.0 - dist,
                            'branch_id': None
                        })
                        personas_encontradas['global'].add(person_id)
        
        results_detail[model_name] = model_results
    
    # ========================================================================
    # ANALIZAR RESULTADOS Y DETERMINAR ACCIÓN
    # ========================================================================
    
    # Caso 4: No se encontró ninguna persona (ni local ni global)
    if len(all_votes) == 0:
        logger.info(f"[{request_id}] 🔍 CASO 4: Usuario NO REGISTRADO - No se encontró coincidencia")
        
        # Registrar log de reconocimiento fallido
        log = RecognitionLog(
            request_id=request_id,
            image_path=image_path,
            branch_id=branch_id,
            detected_person_id=None,
            confidence_scores={},
            final_score=0,
            threshold_used=threshold,
            processing_time_ms=0,
            success=False,
            extra_data={'action': 'not_registered', 'error': 'Usuario no registrado'}
        )
        db_session.add(log)
        db_session.commit()
        
        # Limpiar archivo temporal
        try:
            os.remove(image_path)
        except:
            pass
        
        return {
            'success': False,
            'action': 'not_registered',
            'message': 'Usuario no registrado en el sistema',
            'result': None,
            'votes_count': 0
        }
    
    # Determinar qué personas se encontraron
    personas_local = personas_encontradas['local']
    personas_global = personas_encontradas['global']
    
    # Caso 1: Misma persona en local y global
    personas_comunes = personas_local & personas_global
    if personas_comunes:
        person_id = list(personas_comunes)[0]
        logger.info(f"[{request_id}] ✅ CASO 1: Persona {person_id} encontrada en LOCAL y GLOBAL")
        
        # Aplicar votación ponderada
        final_result = weighted_voting(all_votes, weights, threshold)
        
        # Registrar log de reconocimiento exitoso
        log = RecognitionLog(
            request_id=request_id,
            image_path=image_path,
            branch_id=branch_id,
            detected_person_id=person_id,
            confidence_scores=final_result.get('model_confidences', {}),
            final_score=final_result.get('score', 0),
            threshold_used=threshold,
            processing_time_ms=0,
            success=True,
            extra_data={'action': 'normal_access'}
        )
        db_session.add(log)
        db_session.commit()
        
        # Limpiar archivo temporal
        try:
            os.remove(image_path)
        except:
            pass
        
        return {
            'success': True,
            'action': 'normal_access',
            'person_id': person_id,
            'result': final_result,
            'message': f'Acceso concedido - Persona reconocida en local y global',
            'votes_count': len(all_votes)
        }
    
    # Caso 2: Solo en global, no en local
    if personas_global and not personas_local:
        person_id = list(personas_global)[0]
        logger.info(f"[{request_id}] 🔄 CASO 2: Persona {person_id} encontrada SOLO en GLOBAL - Registrando en LOCAL")
        
        # Obtener la persona de la BD
        person = db_session.query(Person).filter_by(id=person_id).first()
        if not person:
            logger.error(f"[{request_id}] ❌ Error: Persona {person_id} encontrada en FAISS pero no en BD")
            return {
                'success': False,
                'action': 'error',
                'message': 'Inconsistencia en base de datos'
            }
        
        # Registrar en LOCAL automáticamente
        try:
            # Crear registro en la sucursal actual
            nueva_persona_local = Person(
                external_id=person.external_id,
                branch_id=branch_id,
                first_name=person.first_name,
                last_name=person.last_name,
                email=person.email,
                metadata={
                    'source': 'auto_registration',
                    'original_branch': person.branch_id,
                    'registered_at': datetime.utcnow().isoformat()
                }
            )
            db_session.add(nueva_persona_local)
            db_session.flush()
            
            # Obtener embeddings de la imagen actual
            for model_name, embedding in embeddings_by_model.items():
                # Guardar en BD
                embedding_record = FaceEmbedding(
                    person_id=nueva_persona_local.id,
                    face_image_id=None,  # Se asignará después
                    model_name=model_name,
                    embedding=json.dumps(embedding.tolist()),
                    embedding_length=len(embedding),
                    metadata={
                        'source': 'auto_registration',
                        'branch_id': branch_id,
                        'original_person_id': person_id
                    }
                )
                db_session.add(embedding_record)
                
                # Añadir a FAISS LOCAL
                faiss_manager.add_embedding(
                    model_name=model_name,
                    embedding=embedding,
                    person_id=nueva_persona_local.id,
                    branch_id=branch_id
                )
            
            db_session.commit()
            logger.info(f"[{request_id}] ✅ Persona {person.external_id} registrada automáticamente en sucursal LOCAL")
            
            # Registrar log
            log = RecognitionLog(
                request_id=request_id,
                image_path=image_path,
                branch_id=branch_id,
                detected_person_id=person_id,
                confidence_scores={},
                final_score=1.0,
                threshold_used=threshold,
                processing_time_ms=0,
                success=True,
                extra_data={'action': 'auto_registration_local'}
            )
            db_session.add(log)
            db_session.commit()
            
        except Exception as e:
            logger.error(f"[{request_id}] ❌ Error registrando en LOCAL: {e}")
            db_session.rollback()
        
        # Aplicar votación
        final_result = weighted_voting(all_votes, weights, threshold)
        
        # Limpiar archivo temporal
        try:
            os.remove(image_path)
        except:
            pass
        
        return {
            'success': True,
            'action': 'auto_registration_local',
            'person_id': person_id,
            'result': final_result,
            'message': f'Acceso concedido - Registro automático en sucursal local',
            'votes_count': len(all_votes)
        }
    
    # Caso 3: Solo en local, no en global (ERROR - INCONSISTENCIA)
    if personas_local and not personas_global:
        person_id = list(personas_local)[0]
        logger.error(f"[{request_id}] 🔴 CASO 3: INCONSISTENCIA - Persona {person_id} encontrada SOLO en LOCAL")
        logger.error(f"[{request_id}]    Esto indica un error previo en el sistema. Corrigiendo...")
        
        # Obtener la persona de la BD
        person = db_session.query(Person).filter_by(id=person_id).first()
        if not person:
            logger.error(f"[{request_id}] ❌ Error: Persona {person_id} encontrada en FAISS pero no en BD")
            return {
                'success': False,
                'action': 'error',
                'message': 'Inconsistencia en base de datos'
            }
        
        # CORREGIR: Registrar en GLOBAL automáticamente
        try:
            # Obtener embeddings de la imagen actual
            for model_name, embedding in embeddings_by_model.items():
                # Añadir a FAISS GLOBAL
                faiss_manager.add_embedding(
                    model_name=model_name,
                    embedding=embedding,
                    person_id=person_id,
                    branch_id=None  # GLOBAL
                )
                logger.info(f"[{request_id}] ✅ Embedding {model_name} corregido en GLOBAL")
            
            # Registrar log de error y corrección
            log = RecognitionLog(
                request_id=request_id,
                image_path=image_path,
                branch_id=branch_id,
                detected_person_id=person_id,
                confidence_scores={},
                final_score=0.5,
                threshold_used=threshold,
                processing_time_ms=0,
                success=True,
                extra_data={
                    'action': 'inconsistency_fixed',
                    'error': 'Persona encontrada solo en local',
                    'fix': 'Registrada en global'
                }
            )
            db_session.add(log)
            db_session.commit()
            
            logger.info(f"[{request_id}] ✅ Inconsistencia corregida - Persona registrada en GLOBAL")
            
        except Exception as e:
            logger.error(f"[{request_id}] ❌ Error corrigiendo inconsistencia: {e}")
            db_session.rollback()
        
        # Aplicar votación
        final_result = weighted_voting(all_votes, weights, threshold)
        
        # Limpiar archivo temporal
        try:
            os.remove(image_path)
        except:
            pass
        
        return {
            'success': True,
            'action': 'inconsistency_fixed',
            'person_id': person_id,
            'result': final_result,
            'message': f'⚠️ Acceso concedido - Se detectó y corrigió una inconsistencia en el sistema',
            'votes_count': len(all_votes)
        }
    
    # Caso por defecto (no debería llegar aquí)
    logger.warning(f"[{request_id}] ⚠️ Caso no contemplado: local={personas_local}, global={personas_global}")
    
    # Limpiar archivo temporal
    try:
        os.remove(image_path)
    except:
        pass
    
    return {
        'success': False,
        'action': 'unknown',
        'message': 'No se pudo determinar el estado del usuario',
        'result': None,
        'votes_count': 0
    }

# ============================================================================
# VOTACIÓN PONDERADA CON 6 EMBEDDINGS
# ============================================================================

def weighted_voting(votes: List[Dict], custom_weights: Optional[Dict] = None, threshold: float = 0.4) -> Optional[Dict]:
    """
    Sistema de votación ponderada para 6 embeddings (3 locales + 3 globales).
    
    Pesos por defecto:
    - local_deepface_facenet512: 0.2
    - local_deepface_arcface: 0.2
    - local_insightface_arcface: 0.1
    - global_deepface_facenet512: 0.2
    - global_deepface_arcface: 0.2
    - global_insightface_arcface: 0.1
    
    Args:
        votes: Lista de votos de cada modelo
        custom_weights: Pesos personalizados (opcional)
        threshold: Umbral mínimo de confianza (opcional)
    
    Returns:
        Resultado final o None si no hay votos suficientes
    """
    if not votes:
        return None
    
    # Pesos por defecto para los 6 embeddings
    default_weights = {
        # Embeddings locales (3)
        'local_deepface_facenet512': 0.2,
        'local_deepface_arcface': 0.2,
        'local_insightface_arcface': 0.1,
        # Embeddings globales (3)
        'global_deepface_facenet512': 0.2,
        'global_deepface_arcface': 0.2,
        'global_insightface_arcface': 0.1
    }
    
    weights = custom_weights or default_weights
    
    # Normalizar pesos para que sumen 1
    total_weight = sum(weights.values())
    if total_weight > 0:
        weights = {k: v / total_weight for k, v in weights.items()}
    
    # Agrupar votos por persona
    person_scores = {}
    
    for vote in votes:
        person_id = vote['person_id']
        if person_id not in person_scores:
            person_scores[person_id] = {
                'votes': [],
                'total_weight': 0,
                'weighted_sum': 0,
                'model_votes': {}
            }
        
        # Construir clave del modelo (tipo_modelo + nombre_modelo)
        model_key = f"{vote['model_type']}_{vote['model_name']}"
        weight = weights.get(model_key, 0.1)
        confidence = vote['confidence']
        
        person_scores[person_id]['votes'].append(vote)
        person_scores[person_id]['weighted_sum'] += weight * confidence
        person_scores[person_id]['total_weight'] += weight
        person_scores[person_id]['model_votes'][model_key] = confidence
    
    # Calcular puntajes finales
    results = []
    for person_id, data in person_scores.items():
        avg_score = data['weighted_sum'] / data['total_weight'] if data['total_weight'] > 0 else 0
        
        # Determinar si pasa el umbral
        passes_threshold = avg_score >= threshold
        
        results.append({
            'person_id': person_id,
            'score': avg_score,
            'passes_threshold': passes_threshold,
            'votes_count': len(data['votes']),
            'local_votes': len([v for v in data['votes'] if v['model_type'] == 'local']),
            'global_votes': len([v for v in data['votes'] if v['model_type'] == 'global']),
            'models': list(set(v['model_name'] for v in data['votes'])),
            'model_confidences': data['model_votes']
        })
    
    # Ordenar por puntaje
    results.sort(key=lambda x: x['score'], reverse=True)
    
    # Solo retornar si pasa el umbral
    if results and results[0]['passes_threshold']:
        return results[0]
    elif results:
        # Retornar el mejor pero indicar que no pasa el umbral
        results[0]['passes_threshold'] = False
        return results[0]
    
    return None

