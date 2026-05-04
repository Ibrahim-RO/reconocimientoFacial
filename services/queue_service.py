"""
Servicio de cola de tareas.
Soporta Redis en producción y cola en memoria para desarrollo.
"""

import json
import logging
import threading
import time
from typing import Dict, Any, Optional, List
from queue import Queue, Empty
from datetime import datetime, timedelta

from config import Config

logger = logging.getLogger(__name__)

class MemoryQueue:
    """Implementación de cola en memoria para desarrollo."""
    
    def __init__(self):
        self.queue = Queue()
        self._lock = threading.Lock()
    
    def push(self, item: Dict[str, Any]) -> None:
        """Añadir item a la cola."""
        self.queue.put(item)
    
    def pop(self, timeout: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """Obtener y remover item de la cola."""
        try:
            return self.queue.get(timeout=timeout)
        except Empty:
            return None
    
    def size(self) -> int:
        """Obtener tamaño de la cola."""
        return self.queue.qsize()
    
    def clear(self) -> None:
        """Limpiar la cola."""
        with self._lock:
            while not self.queue.empty():
                try:
                    self.queue.get_nowait()
                except Empty:
                    break

class RedisQueue:
    """Implementación de cola con Redis para producción."""
    
    def __init__(self, redis_client):
        """
        Inicializar cola Redis.
        
        Args:
            redis_client: Cliente Redis configurado
        """
        self.redis = redis_client
        self.queue_key = "face_recognition:queue"
        self.processing_key = "face_recognition:processing"
        self.retry_key = "face_recognition:retry"
    
    def push(self, item: Dict[str, Any]) -> None:
        """Añadir item a la cola."""
        self.redis.rpush(self.queue_key, json.dumps(item))
    
    def pop(self, timeout: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """
        Obtener y remover item de la cola.
        Usa bloqueo con timeout.
        """
        result = self.redis.blpop(self.queue_key, timeout=timeout or 0)
        
        if result:
            _, item_str = result
            item = json.loads(item_str)
            
            # Mover a cola de procesamiento
            self.redis.hset(self.processing_key, item['task_id'], item_str)
            self.redis.expire(self.processing_key, 3600)  # Expira después de 1 hora
            
            return item
        
        return None
    
    def complete(self, task_id: str) -> None:
        """Marcar tarea como completada (remover de procesamiento)."""
        self.redis.hdel(self.processing_key, task_id)
    
    def retry(self, item: Dict[str, Any]) -> None:
        """Reintentar una tarea fallida."""
        retry_count = item.get('retry_count', 0) + 1
        
        if retry_count <= Config.MAX_TASK_RETRIES:
            item['retry_count'] = retry_count
            # Reintentar con backoff exponencial
            delay = 2 ** retry_count
            self.redis.zadd(self.retry_key, {json.dumps(item): time.time() + delay})
        else:
            logger.error(f"Tarea {item['task_id']} excedió máximo de reintentos")
    
    def size(self) -> int:
        """Obtener tamaño de la cola."""
        return self.redis.llen(self.queue_key)
    
    def get_processing_count(self) -> int:
        """Obtener número de tareas en procesamiento."""
        return self.redis.hlen(self.processing_key)
    
    def clear(self) -> None:
        """Limpiar todas las colas."""
        self.redis.delete(self.queue_key)
        self.redis.delete(self.processing_key)
        self.redis.delete(self.retry_key)

class QueueService:
    """
    Servicio de cola unificado.
    Decide automáticamente qué implementación usar según configuración.
    """
    
    def __init__(self):
        """Inicializar servicio de cola."""
        self.use_redis = Config.USE_REDIS
        self.redis_client = None
        
        if self.use_redis:
            self._init_redis()
        else:
            self.queue = MemoryQueue()
            logger.info("Usando cola en memoria (desarrollo)")
    
    def _init_redis(self):
        """Inicializar cliente Redis."""
        try:
            import redis
            self.redis_client = redis.from_url(Config.REDIS_URL)
            self.redis_client.ping()  # Verificar conexión
            self.queue = RedisQueue(self.redis_client)
            logger.info("Usando cola Redis (producción)")
        except ImportError:
            logger.warning("redis no instalado, usando cola en memoria")
            self.use_redis = False
            self.queue = MemoryQueue()
        except Exception as e:
            logger.error(f"Error conectando a Redis: {str(e)}")
            logger.warning("Usando cola en memoria como fallback")
            self.use_redis = False
            self.queue = MemoryQueue()
    
    def enqueue(self, item: Dict[str, Any]) -> None:
        """
        Encolar una tarea.
        
        Args:
            item: Diccionario con datos de la tarea
        """
        # Asegurar campos requeridos
        if 'task_id' not in item:
            raise ValueError("item debe contener task_id")
        
        if 'type' not in item:
            raise ValueError("item debe contener type")
        
        # Añadir timestamp
        item['enqueued_at'] = datetime.utcnow().isoformat()
        
        self.queue.push(item)
        logger.debug(f"Tarea encolada: {item['task_id']}")
    
    def dequeue(self, timeout: Optional[float] = None) -> Optional[Dict[str, Any]]:
        """
        Desencolar una tarea.
        
        Args:
            timeout: Tiempo máximo de espera en segundos
        
        Returns:
            Tarea o None si no hay
        """
        return self.queue.pop(timeout)
    
    def complete(self, task_id: str) -> None:
        """
        Marcar tarea como completada.
        
        Args:
            task_id: ID de la tarea completada
        """
        if self.use_redis:
            self.queue.complete(task_id)
    
    def retry(self, item: Dict[str, Any]) -> None:
        """
        Reintentar una tarea fallida.
        
        Args:
            item: Tarea a reintentar
        """
        if self.use_redis:
            self.queue.retry(item)
        else:
            # En memoria, simplemente re-encolar
            self.enqueue(item)
    
    def size(self) -> int:
        """
        Obtener tamaño actual de la cola.
        
        Returns:
            Número de tareas pendientes
        """
        return self.queue.size()
    
    def clear(self) -> None:
        """Limpiar todas las tareas de la cola."""
        self.queue.clear()
        logger.info("Cola limpiada")

