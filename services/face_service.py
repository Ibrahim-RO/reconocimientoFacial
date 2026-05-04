"""
Servicio de extracción de embeddings faciales utilizando múltiples modelos.
Soporta deepface_facenet512, deepface_arcface e insightface_arcface.
Servicio de extracción de embeddings faciales utilizando múltiples modelos.
Soporta:
- InsightFace Buffalo_L (principal, alta precisión)
- InsightFace AntelopeV2 (AuraFace, balance)
- InsightFace GhostFaceNets (ligero)
- InsightFace ArcFace (respaldo)
- DeepFace ArcFace (respaldo)
- DeepFace Facenet512 (respaldo)
"""

import logging
import numpy as np
from typing import Dict, List, Optional, Tuple, Any
import cv2
import os
from concurrent.futures import ThreadPoolExecutor, as_completed

# Intentar importar deepface
try:
    from deepface import DeepFace
    from deepface.commons import functions
    DEEPFACE_AVAILABLE = True
except ImportError:
    DEEPFACE_AVAILABLE = False
    logging.warning("DeepFace no está instalado. Modelos DeepFace no estarán disponibles.")

# Intentar importar insightface
try:
    import insightface
    from insightface.app import FaceAnalysis
    INSIGHTFACE_AVAILABLE = True
except ImportError:
    INSIGHTFACE_AVAILABLE = False
    logging.warning("InsightFace no está instalado. Modelos InsightFace no estarán disponibles.")

from config import Config
from utils.error_handler import FaceDetectionError, ModelNotAvailableError

logger = logging.getLogger(__name__)

class FaceService:
    """
    Servicio unificado para extracción de embeddings usando múltiples modelos.
    Gestiona la carga bajo demanda de los modelos y el procesamiento de imágenes.
    """
    
    def __init__(self):
        """Inicializar el servicio facial."""
        self.models = {}
        self.insightface_apps = {}  # Diccionario para diferentes modelos InsightFace
        self._load_models()
    
    def _load_models(self):
        """Cargar modelos bajo demanda."""
        available_models = Config.FACE_MODELS
        
        for model_name in available_models:
            try:
                if model_name.startswith('insightface_'):
                    # InsightFace models
                    if INSIGHTFACE_AVAILABLE:
                        self._load_insightface_model(model_name)
                        self.models[model_name] = {'loaded': True, 'type': 'insightface'}
                        logger.info(f"Modelo {model_name} registrado")
                    else:
                        logger.warning(f"Modelo {model_name} no disponible: insightface no instalado")
                        continue
                else:
                    # DeepFace models
                    if DEEPFACE_AVAILABLE:
                        self.models[model_name] = {'loaded': False, 'type': 'deepface'}
                        logger.info(f"Modelo {model_name} registrado (DeepFace)")
                    else:
                        logger.warning(f"Modelo {model_name} no disponible: deepface no instalado")
                        continue
                    
            except Exception as e:
                logger.error(f"Error cargando modelo {model_name}: {str(e)}")
        
        logger.info(f"Modelos cargados: {list(self.models.keys())}")
    
    def _load_insightface_model(self, model_name: str):
        """
        Cargar un modelo específico de InsightFace.
        
        Modelos disponibles:
        - insightface_buffalo_l: Modelo principal de alta precisión
        - insightface_antelopev2: Modelo AntelopeV2 (AuraFace)
        - insightface_ghostface: Modelo GhostFaceNets (ligero)
        - insightface_arcface: Modelo ArcFace (respaldo)
        """
        if not INSIGHTFACE_AVAILABLE:
            raise ModelNotAvailableError("InsightFace no está instalado")
        
        # Mapear nombres de modelos a nombres internos de InsightFace
        model_map = {
            'insightface_buffalo_l': 'buffalo_l',      # Buffalo_L - alta precisión
            'insightface_antelopev2': 'antelopev2',    # AntelopeV2 - AuraFace
            'insightface_ghostface': 'buffalo_l',       # GhostFaceNets usa buffalo_l como base
            'insightface_arcface': 'arcface'       # GhostFaceNets usa buffalo_l como base
        }
        
        internal_name = model_map.get(model_name, 'buffalo_l')
        
        # Si es GhostFaceNets, usar configuración especial
        if model_name == 'insightface_ghostface':
            logger.info("Cargando GhostFaceNets (versión ligera)...")
            # GhostFaceNets usa el mismo modelo pero con detección más rápida
            app = FaceAnalysis(name=internal_name, root='~/.insightface')
            # Configuración optimizada para velocidad
            # app.prepare(ctx_id=0, det_size=(320, 320), det_thresh=0.5)
            app.prepare(ctx_id=0, det_size=(640, 640), det_thresh=0.5)
            self.insightface_apps[model_name] = app
            logger.info("GhostFaceNets cargado exitosamente (modo ligero)")
        else:
            # Configuración estándar para Buffalo_L y AntelopeV2
            app = FaceAnalysis(name=internal_name)
            app.prepare(ctx_id=0, det_size=(640, 640))
            self.insightface_apps[model_name] = app
            logger.info(f"{model_name} cargado exitosamente")
    
    def _get_insightface_embedding(self, img_path: str, model_name: str) -> Optional[np.ndarray]:
        """
        Obtener embedding usando InsightFace con un modelo específico.
        
        Args:
            img_path: Ruta a la imagen
            model_name: Nombre del modelo (buffalo_l, antelopev2, etc.)
        
        Returns:
            Embedding como numpy array o None si falla
        """
        if not INSIGHTFACE_AVAILABLE:
            raise ModelNotAvailableError("InsightFace no está instalado")
        
        try:
            # Obtener la app específica para este modelo
            app = self.insightface_apps.get(model_name)
            if app is None:
                self._load_insightface_model(model_name)
                app = self.insightface_apps.get(model_name)
            
            # Leer imagen
            img = cv2.imread(img_path)
            if img is None:
                logger.error(f"No se pudo leer la imagen: {img_path}")
                return None
            
            # Detectar rostros
            faces = app.get(img)
            
            if not faces or len(faces) == 0:
                logger.warning(f"No se detectaron rostros en {img_path} con {model_name}")
                return None
            
            # Tomar el primer rostro
            face = faces[0]
            
            # El embedding está en face.normed_embedding
            if hasattr(face, 'normed_embedding'):
                return face.normed_embedding
            elif hasattr(face, 'embedding'):
                return face.embedding
            else:
                logger.error("El rostro no contiene embedding")
                return None
                
        except Exception as e:
            logger.error(f"Error en InsightFace {model_name}: {str(e)}")
            return None
    
    def _get_deepface_embedding(self, img_path: str, model_name: str) -> Optional[np.ndarray]:
        """
        Obtener embedding usando DeepFace.
        
        Args:
            img_path: Ruta a la imagen
            model_name: Nombre del modelo (Facenet512 o ArcFace)
        
        Returns:
            Embedding como numpy array o None si falla
        """
        if not DEEPFACE_AVAILABLE:
            raise ModelNotAvailableError("DeepFace no está instalado")
        
        try:
            # Mapear nombres de modelos
            model_map = {
                'deepface_facenet512': 'Facenet512',
                'deepface_arcface': 'ArcFace'
            }
            
            deepface_model = model_map.get(model_name)
            if not deepface_model:
                raise ValueError(f"Modelo DeepFace no reconocido: {model_name}")
            
            # DeepFace retorna el embedding directamente
            embedding = DeepFace.represent(
                img_path=img_path,
                model_name=deepface_model,
                detector_backend=Config.DETECTOR_BACKEND,
                enforce_detection=True,
                align=True
            )
            
            if embedding and len(embedding) > 0:
                # DeepFace v0.0.79+ retorna lista de dicts
                if isinstance(embedding, list) and isinstance(embedding[0], dict):
                    return np.array(embedding[0]['embedding'])
                # Versiones anteriores retornaban lista de embeddings
                elif isinstance(embedding, list):
                    return np.array(embedding[0])
            
            return None
            
        except Exception as e:
            logger.error(f"Error en DeepFace {model_name}: {str(e)}")
            return None
    
    def extract_embedding(self, img_path: str, model_name: str) -> Optional[np.ndarray]:
        """
        Extraer embedding usando un modelo específico.
        
        Args:
            img_path: Ruta a la imagen
            model_name: Nombre del modelo a utilizar
        
        Returns:
            Embedding como numpy array o None si falla
        """
        if model_name.startswith('insightface_'):
            return self._get_insightface_embedding(img_path, model_name)
        elif model_name.startswith('deepface_'):
            return self._get_deepface_embedding(img_path, model_name)
        else:
            logger.error(f"Modelo no soportado: {model_name}")
            return None
    
    def extract_all_embeddings(self, img_path: str) -> Dict[str, np.ndarray]:
        """
        Extraer embeddings de todos los modelos disponibles.
        Ejecuta en paralelo para mayor eficiencia.
        
        Args:
            img_path: Ruta a la imagen
        
        Returns:
            Diccionario {model_name: embedding}
        """
        results = {}
        
        # Verificar que la imagen existe
        if not os.path.exists(img_path):
            raise FileNotFoundError(f"Imagen no encontrada: {img_path}")
        
        # Extraer embeddings en paralelo
        with ThreadPoolExecutor(max_workers=len(self.models)) as executor:
            future_to_model = {
                executor.submit(self.extract_embedding, img_path, model_name): model_name
                for model_name in self.models.keys()
            }
            
            for future in as_completed(future_to_model):
                model_name = future_to_model[future]
                try:
                    embedding = future.result(timeout=30)
                    if embedding is not None:
                        results[model_name] = embedding
                        logger.debug(f"Embedding extraído con {model_name}, dimensión: {len(embedding)}")
                except Exception as e:
                    logger.error(f"Error extrayendo embedding con {model_name}: {str(e)}")
        
        if not results:
            raise FaceDetectionError("No se pudo extraer embeddings con ningún modelo")
        
        return results
    
    def detect_faces(self, img_path: str) -> List[Dict[str, Any]]:
        """
        Detectar rostros en una imagen y retornar sus coordenadas.
        Usa InsightFace Buffalo_L como detector principal.
        
        Args:
            img_path: Ruta a la imagen
        
        Returns:
            Lista de rostros detectados con sus bounding boxes
        """
        faces = []
        
        try:
            if INSIGHTFACE_AVAILABLE:
                # Usar Buffalo_L para detección (más preciso)
                app = self.insightface_apps.get('insightface_buffalo_l')
                if app is None:
                    self._load_insightface_model('insightface_buffalo_l')
                    app = self.insightface_apps.get('insightface_buffalo_l')
                
                if app:
                    img = cv2.imread(img_path)
                    if img is not None:
                        detections = app.get(img)
                        for face in detections:
                            bbox = face.bbox.astype(int).tolist()
                            faces.append({
                                'bbox': bbox,
                                'confidence': float(face.det_score),
                                'landmarks': face.kps.astype(int).tolist() if hasattr(face, 'kps') else None
                            })
            
            # Si no se detectaron rostros o InsightFace no está disponible, usar OpenCV
            if not faces:
                face_cascade = cv2.CascadeClassifier(
                    cv2.data.haarcascades + 'haarcascade_frontalface_default.xml'
                )
                img = cv2.imread(img_path)
                if img is not None:
                    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
                    detected = face_cascade.detectMultiScale(
                        gray,
                        scaleFactor=1.1,
                        minNeighbors=5,
                        minSize=Config.MIN_FACE_SIZE
                    )
                    for (x, y, w, h) in detected:
                        faces.append({
                            'bbox': [x, y, x+w, y+h],
                            'confidence': 1.0,
                            'landmarks': None
                        })
            
            return faces
            
        except Exception as e:
            logger.error(f"Error detectando rostros: {str(e)}")
            return []
    
    def get_embedding_dimension(self, model_name: str) -> int:
        """
        Obtener la dimensionalidad del embedding para un modelo.
        
        Args:
            model_name: Nombre del modelo
        
        Returns:
            Dimensión del embedding
        """
        dimensions = {
            'insightface_buffalo_l': 512,
            'insightface_antelopev2': 512,
            'insightface_ghostface': 512,
            'deepface_facenet512': 512,
            'deepface_arcface': 512
        }
        return dimensions.get(model_name, 512)

