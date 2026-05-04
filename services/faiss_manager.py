"""
Gestor de índices FAISS para búsqueda eficiente de embeddings.
Soporta múltiples modelos y sucursales con índices IVF Flat optimizados.
"""

import os
import pickle
import logging
import numpy as np
from typing import Dict, List, Optional, Tuple, Any
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

import faiss
from faiss import IndexIVFFlat, IndexFlatL2

from config import Config
from models.database import db_session, FaceEmbedding, Person
from utils.error_handler import FAISSError

logger = logging.getLogger(__name__)

class FAISSManagerV3:
    """
    Gestor de índices FAISS con soporte para múltiples modelos y sucursales.
    Implementa índices IVF Flat para búsqueda eficiente a gran escala.
    """
    
    def __init__(self):
        """Inicializar el gestor de FAISS."""
        self.indices: Dict[str, Dict[Optional[int], Any]] = {}  # [model_name][branch_id] = index
        self.id_to_person: Dict[str, Dict[int, int]] = {}  # [model_name][faiss_id] = person_id
        self.person_to_ids: Dict[str, Dict[int, List[int]]] = {}  # [model_name][person_id] = [faiss_ids]
        self.dimensions: Dict[str, int] = {}
        self._lock = threading.RLock()
        
        # Crear directorio para índices si no existe
        os.makedirs(Config.FAISS_INDEX_PATH, exist_ok=True)
        
        # Inicializar estructuras para cada modelo
        for model_name in Config.FACE_MODELS:
            self.indices[model_name] = {}
            self.id_to_person[model_name] = {}
            self.person_to_ids[model_name] = {}
            self.dimensions[model_name] = self._get_model_dimension(model_name)
    
    def _get_model_dimension(self, model_name: str) -> int:
        """Obtener dimensionalidad del embedding para un modelo."""
        dimensions = {
            'deepface_facenet512': 512,
            'deepface_arcface': 512,
            'insightface_arcface': 512
        }
        return dimensions.get(model_name, 512)
    
    def _create_ivf_index(self, dimension: int, nlist: int) -> IndexIVFFlat:
        """
        Crear un índice IVF Flat.
        
        Args:
            dimension: Dimensionalidad de los vectores
            nlist: Número de celdas (clusters)
        
        Returns:
            Índice IVF Flat configurado
        """
        quantizer = IndexFlatL2(dimension)
        index = IndexIVFFlat(quantizer, dimension, nlist, faiss.METRIC_L2)
        
        # Configurar para búsqueda exacta (no entrenado)
        index.nprobe = Config.FAISS_GLOBAL_NPROBE
        
        return index
    
    def _train_index(self, index: IndexIVFFlat, vectors: np.ndarray) -> None:
        """
        Entrenar un índice IVF con vectores.
        
        Args:
            index: Índice a entrenar
            vectors: Vectores para entrenamiento
        """
        if vectors.shape[0] < index.nlist:
            # No hay suficientes vectores, usar vectores dummy
            dummy_vectors = np.random.random((index.nlist * 10, vectors.shape[1])).astype('float32')
            vectors_to_use = np.vstack([vectors, dummy_vectors])
        else:
            vectors_to_use = vectors
        
        index.train(vectors_to_use)
        logger.info(f"Índice entrenado con {vectors_to_use.shape[0]} vectores")
    
    def _get_index_path(self, model_name: str, branch_id: Optional[int]) -> str:
        """
        Obtener ruta del archivo de índice.
        
        Args:
            model_name: Nombre del modelo
            branch_id: ID de sucursal o None para global
        
        Returns:
            Ruta completa al archivo
        """
        if branch_id is None:
            filename = f"{model_name}_global.faiss"
        else:
            filename = f"{model_name}_branch_{branch_id}.faiss"
        
        return os.path.join(Config.FAISS_INDEX_PATH, filename)
    
    def _get_mapping_path(self, model_name: str, branch_id: Optional[int]) -> str:
        """
        Obtener ruta del archivo de mapeo.
        
        Args:
            model_name: Nombre del modelo
            branch_id: ID de sucursal o None para global
        
        Returns:
            Ruta completa al archivo
        """
        if branch_id is None:
            filename = f"{model_name}_global_mapping.pkl"
        else:
            filename = f"{model_name}_branch_{branch_id}_mapping.pkl"
        
        return os.path.join(Config.FAISS_INDEX_PATH, filename)
    
    def load_index(self, model_name: str, branch_id: Optional[int] = None) -> Optional[IndexIVFFlat]:
        """
        Cargar un índice desde disco.
        """
        index_path = self._get_index_path(model_name, branch_id)
        mapping_path = self._get_mapping_path(model_name, branch_id)
        
        if not os.path.exists(index_path) or not os.path.exists(mapping_path):
            logger.debug(f"No se encontró índice en disco: {model_name} (branch={branch_id})")
            return None
        
        try:
            # Cargar índice
            index = faiss.read_index(index_path)
            logger.debug(f"Índice cargado: {index_path} con {index.ntotal} vectores")
            
            # Cargar mapeos
            with open(mapping_path, 'rb') as f:
                data = pickle.load(f)
                self.id_to_person[model_name] = data.get('id_to_person', {})
                self.person_to_ids[model_name] = data.get('person_to_ids', {})
            
            logger.info(f"Índice cargado exitosamente: {model_name} (branch={branch_id}) con {index.ntotal} vectores")
            return index
            
        except Exception as e:
            logger.error(f"Error cargando índice {index_path}: {str(e)}")
            return None

    def save_index(self, model_name: str, branch_id: Optional[int], index: IndexIVFFlat) -> None:
        """
        Guardar un índice en disco.
        """
        index_path = self._get_index_path(model_name, branch_id)
        mapping_path = self._get_mapping_path(model_name, branch_id)
        
        try:
            # Guardar índice
            faiss.write_index(index, index_path)
            logger.debug(f"Índice guardado: {index_path}")
            
            # Guardar mapeos
            data = {
                'id_to_person': self.id_to_person[model_name],
                'person_to_ids': self.person_to_ids[model_name]
            }
            with open(mapping_path, 'wb') as f:
                pickle.dump(data, f)
            
            logger.info(f"Índice guardado exitosamente: {model_name} (branch={branch_id}) con {index.ntotal} vectores")
            
        except Exception as e:
            logger.error(f"Error guardando índice {index_path}: {str(e)}")
            raise FAISSError(f"Error guardando índice: {str(e)}")
    
    def get_or_create_index(self, model_name: str, branch_id: Optional[int] = None) -> IndexIVFFlat:
        """
        Obtener un índice existente o crear uno nuevo.
        AHORA: Primero intenta cargar desde disco ANTES de crear uno nuevo.
        """
        with self._lock:
            # Verificar si ya está en memoria
            if branch_id in self.indices[model_name]:
                logger.debug(f"Índice {model_name} (branch={branch_id}) encontrado en memoria")
                return self.indices[model_name][branch_id]
            
            # IMPORTANTE: Primero intentar cargar desde disco
            index = self.load_index(model_name, branch_id)
            
            if index is None:
                # No existe en disco, crear nuevo índice
                dimension = self.dimensions[model_name]
                
                if branch_id is None:
                    nlist = Config.FAISS_GLOBAL_NLIST
                else:
                    nlist = Config.FAISS_BRANCH_NLIST
                
                logger.info(f"Creando nuevo índice: {model_name} (branch={branch_id})")
                index = self._create_ivf_index(dimension, nlist)
                
                # Entrenar con vectores dummy
                dummy_vectors = np.random.random((nlist * 10, dimension)).astype('float32')
                index.train(dummy_vectors)
                logger.info(f"Índice {model_name} (branch={branch_id}) entrenado con vectores dummy")
                
                # Guardar inmediatamente
                self.save_index(model_name, branch_id, index)
            else:
                logger.info(f"Índice {model_name} (branch={branch_id}) cargado desde disco con {index.ntotal} vectores")
            
            # Guardar en memoria
            self.indices[model_name][branch_id] = index
            
            # Configurar nprobe según tipo
            if branch_id is None:
                index.nprobe = Config.FAISS_GLOBAL_NPROBE
            else:
                index.nprobe = Config.FAISS_BRANCH_NPROBE
            
            return index

    def add_embedding(self, model_name: str, embedding: np.ndarray, 
                 person_id: int, branch_id: Optional[int] = None) -> int:
        """
        Añadir un embedding al índice y guardarlo en disco.
        """
        with self._lock:
            # Obtener índice
            index = self.get_or_create_index(model_name, branch_id)
            
            # Normalizar vector
            if isinstance(embedding, list):
                embedding = np.array(embedding, dtype='float32')
            
            if len(embedding.shape) == 1:
                embedding = embedding.reshape(1, -1)
            
            # Añadir al índice
            faiss_id = index.ntotal
            index.add_with_ids(embedding, np.array([faiss_id]).astype('int64'))
            
            # Actualizar mapeos en memoria
            self.id_to_person[model_name][faiss_id] = person_id
            
            if person_id not in self.person_to_ids[model_name]:
                self.person_to_ids[model_name][person_id] = []
            self.person_to_ids[model_name][person_id].append(faiss_id)
            
            # IMPORTANTE: GUARDAR EL ÍNDICE EN DISCO INMEDIATAMENTE
            try:
                self.save_index(model_name, branch_id, index)
                logger.debug(f"Índice guardado: {model_name} (branch={branch_id})")
            except Exception as e:
                logger.error(f"Error guardando índice: {e}")
            
            return faiss_id
    
    def add_embeddings_batch(self, model_name: str, embeddings: List[np.ndarray],
                            person_ids: List[int], branch_id: Optional[int] = None) -> List[int]:
        """
        Añadir múltiples embeddings en batch.
        
        Args:
            model_name: Nombre del modelo
            embeddings: Lista de vectores de embedding
            person_ids: Lista de IDs de personas
            branch_id: ID de sucursal o None para global
        
        Returns:
            Lista de IDs asignados en FAISS
        """
        with self._lock:
            if len(embeddings) != len(person_ids):
                raise ValueError("Número de embeddings no coincide con número de person_ids")
            
            if len(embeddings) == 0:
                return []
            
            # Obtener índice
            index = self.get_or_create_index(model_name, branch_id)
            
            # Preparar arrays
            embedding_matrix = np.vstack([e.reshape(1, -1) for e in embeddings]).astype('float32')
            start_id = index.ntotal
            faiss_ids = np.arange(start_id, start_id + len(embeddings)).astype('int64')
            
            # Añadir al índice
            index.add_with_ids(embedding_matrix, faiss_ids)
            
            # Actualizar mapeos
            for i, (faiss_id, person_id) in enumerate(zip(faiss_ids, person_ids)):
                self.id_to_person[model_name][faiss_id] = person_id
                
                if person_id not in self.person_to_ids[model_name]:
                    self.person_to_ids[model_name][person_id] = []
                self.person_to_ids[model_name][person_id].append(faiss_id)
            
            # Guardar si es necesario
            if index.ntotal % 1000 < len(embeddings):
                self.save_index(model_name, branch_id, index)
            
            return faiss_ids.tolist()
    
    def search(self, model_name: str, query_vector: np.ndarray, 
              branch_id: Optional[int] = None, k: int = 5) -> Dict[str, Any]:
        """
        Buscar los k vecinos más cercanos.
        
        Args:
            model_name: Nombre del modelo
            query_vector: Vector de consulta
            branch_id: ID de sucursal o None para global
            k: Número de resultados
        
        Returns:
            Diccionario con índices y distancias
        """
        # Obtener índice
        index = self.get_or_create_index(model_name, branch_id)
        
        # Asegurar formato correcto
        if isinstance(query_vector, list):
            query_vector = np.array(query_vector, dtype='float32')
        
        if len(query_vector.shape) == 1:
            query_vector = query_vector.reshape(1, -1)
        
        # Buscar
        distances, indices = index.search(query_vector, k)
        
        # Convertir a listas Python
        result = {
            'indices': indices.tolist(),
            'distances': distances.tolist()
        }
        
        return result
    
    def search_parallel(self, model_name: str, query_vector: np.ndarray,
                       branch_ids: List[Optional[int]], k: int = 5) -> Dict[Optional[int], Dict]:
        """
        Buscar en múltiples índices en paralelo.
        
        Args:
            model_name: Nombre del modelo
            query_vector: Vector de consulta
            branch_ids: Lista de IDs de sucursal
            k: Número de resultados por búsqueda
        
        Returns:
            Diccionario con resultados por branch_id
        """
        results = {}
        
        with ThreadPoolExecutor(max_workers=len(branch_ids)) as executor:
            future_to_branch = {
                executor.submit(self.search, model_name, query_vector, branch_id, k): branch_id
                for branch_id in branch_ids
            }
            
            for future in as_completed(future_to_branch):
                branch_id = future_to_branch[future]
                try:
                    results[branch_id] = future.result(timeout=10)
                except Exception as e:
                    logger.error(f"Error en búsqueda paralela para branch {branch_id}: {str(e)}")
                    results[branch_id] = {'indices': [[]], 'distances': [[]]}
        
        return results
    
    def get_person_id_by_index(self, model_name: str, faiss_id: int) -> Optional[int]:
        """
        Obtener person_id a partir de un ID de FAISS.
        
        Args:
            model_name: Nombre del modelo
            faiss_id: ID en FAISS
        
        Returns:
            ID de persona o None si no existe
        """
        return self.id_to_person[model_name].get(faiss_id)
    
    def get_indices_by_person(self, model_name: str, person_id: int) -> List[int]:
        """
        Obtener todos los IDs de FAISS para una persona.
        
        Args:
            model_name: Nombre del modelo
            person_id: ID de persona
        
        Returns:
            Lista de IDs en FAISS
        """
        return self.person_to_ids[model_name].get(person_id, [])
    
    def remove_person(self, model_name: str, person_id: int, branch_id: Optional[int] = None) -> bool:
        """
        Eliminar todas las entradas de una persona del índice.
        Nota: FAISS no soporta eliminación directa en índices IVF.
        Se requiere reconstrucción del índice.
        
        Args:
            model_name: Nombre del modelo
            person_id: ID de persona a eliminar
            branch_id: ID de sucursal o None para global
        
        Returns:
            True si se eliminó, False si no
        """
        # Obtener IDs a eliminar
        faiss_ids = self.person_to_ids[model_name].get(person_id, [])
        
        if not faiss_ids:
            return False
        
        # Para eliminar, necesitamos reconstruir el índice
        # Esto es una operación costosa, no implementada en esta versión
        logger.warning(f"Eliminación directa no soportada en FAISS IVF. "
                      f"Persona {person_id} tiene {len(faiss_ids)} embeddings.")
        
        # En una implementación real, marcaríamos como inactivo en BD
        # y reconstruiríamos el índice periódicamente
        
        return False
    
    def get_index_stats(self, model_name: str, branch_id: Optional[int] = None) -> Dict[str, Any]:
        """
        Obtener estadísticas del índice.
        
        Args:
            model_name: Nombre del modelo
            branch_id: ID de sucursal o None para global
        
        Returns:
            Diccionario con estadísticas
        """
        try:
            index = self.get_or_create_index(model_name, branch_id)
            
            stats = {
                'model': model_name,
                'branch_id': branch_id,
                'total_vectors': index.ntotal,
                'dimension': index.d,
                'nlist': index.nlist,
                'nprobe': index.nprobe,
                'is_trained': index.is_trained,
                'unique_persons': len(self.person_to_ids[model_name])
            }
            
            return stats
            
        except Exception as e:
            logger.error(f"Error obteniendo estadísticas: {str(e)}")
            return {
                'model': model_name,
                'branch_id': branch_id,
                'error': str(e)
            }
    
    def rebuild_index(self, model_name: str, branch_id: Optional[int] = None) -> None:
        """
        Reconstruir un índice desde cero usando datos de la BD.
        Útil después de eliminaciones.
        
        Args:
            model_name: Nombre del modelo
            branch_id: ID de sucursal o None para global
        """
        with self._lock:
            logger.info(f"Reconstruyendo índice {model_name} (branch={branch_id})")
            
            # Obtener todos los embeddings de la BD
            query = db_session.query(FaceEmbedding).filter(
                FaceEmbedding.model_name == model_name
            )
            
            if branch_id is not None:
                # Filtrar por sucursal a través de persona
                query = query.join(Person).filter(Person.branch_id == branch_id)
            
            embeddings = query.all()
            
            if not embeddings:
                logger.warning(f"No hay embeddings para reconstruir")
                return
            
            # Crear nuevo índice
            dimension = self.dimensions[model_name]
            
            if branch_id is None:
                nlist = Config.FAISS_GLOBAL_NLIST
            else:
                nlist = Config.FAISS_BRANCH_NLIST
            
            new_index = self._create_ivf_index(dimension, nlist)
            
            # Preparar vectores
            vectors = []
            person_ids = []
            
            for emb in embeddings:
                vec = np.array(emb.get_embedding_list(), dtype='float32')
                vectors.append(vec)
                person_ids.append(emb.person_id)
            
            vectors_array = np.vstack(vectors)
            
            # Entrenar
            self._train_index(new_index, vectors_array)
            
            # Añadir vectores
            faiss_ids = np.arange(len(vectors)).astype('int64')
            new_index.add_with_ids(vectors_array, faiss_ids)
            
            # Actualizar mapeos
            new_id_to_person = {}
            new_person_to_ids = {}
            
            for i, person_id in enumerate(person_ids):
                new_id_to_person[i] = person_id
                if person_id not in new_person_to_ids:
                    new_person_to_ids[person_id] = []
                new_person_to_ids[person_id].append(i)
            
            # Reemplazar índice y mapeos
            self.indices[model_name][branch_id] = new_index
            self.id_to_person[model_name] = new_id_to_person
            self.person_to_ids[model_name] = new_person_to_ids
            
            # Guardar
            self.save_index(model_name, branch_id, new_index)
            
            logger.info(f"Índice reconstruido con {len(vectors)} vectores")

