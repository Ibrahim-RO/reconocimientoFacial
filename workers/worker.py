"""
Worker para procesamiento de tareas en background.
Ejecuta tareas de la cola de forma asíncrona.
"""

import logging
import time
import traceback
from typing import Optional
from datetime import datetime

from services.face_service import FaceService
from services.faiss_manager import FAISSManagerV3
from models.database import db_session, Task, Person, FaceImage, FaceEmbedding, Branch
from tasks.face_tasks import process_registration, process_recognition
from utils.logger_config import get_logger

logger = logging.getLogger(__name__)

class Worker:
    """
    Worker que procesa tareas de la cola en background.
    """
    
    def __init__(self, name: str, queue_service):
        """
        Inicializar worker.
        
        Args:
            name: Nombre del worker
            queue_service: Servicio de cola para obtener tareas
        """
        self.name = name
        self.queue_service = queue_service
        self.running = False
        self.current_task = None
        self.tasks_processed = 0
        self.errors = 0
        
        # Servicios compartidos
        self.face_service = FaceService()
        self.faiss_manager = FAISSManagerV3()
        
        logger.info(f"Worker {name} inicializado")
    
    def run(self) -> None:
        """Ejecutar el worker en un loop infinito."""
        self.running = True
        
        logger.info(f"Worker {self.name} iniciado")
        
        while self.running:
            try:
                # Obtener tarea de la cola
                task_data = self.queue_service.dequeue(timeout=1.0)
                
                if task_data:
                    self.current_task = task_data
                    self._process_task(task_data)
                    self.current_task = None
                    self.tasks_processed += 1
                else:
                    # No hay tareas, dormir un poco
                    time.sleep(0.1)
                    
            except Exception as e:
                self.errors += 1
                logger.error(f"Error en worker {self.name}: {str(e)}", exc_info=True)
                time.sleep(1)  # Evitar loops de error muy rápidos
        
        logger.info(f"Worker {self.name} detenido. Procesadas: {self.tasks_processed}, Errores: {self.errors}")
    
    def _process_task(self, task_data: dict) -> None:
        """
        Procesar una tarea específica.
        
        Args:
            task_data: Datos de la tarea
        """
        task_id = task_data.get('task_id')
        task_type = task_data.get('type')
        params = task_data.get('params', {})
        
        logger.info(f"Worker {self.name} procesando tarea {task_id} de tipo {task_type}")
        
        # Actualizar tarea en BD
        task = db_session.query(Task).filter_by(task_id=task_id).first()
        
        if task:
            task.status = 'processing'
            task.started_at = datetime.utcnow()
            db_session.commit()
        
        try:
            # Procesar según tipo
            if task_type == 'register':
                result = process_registration(params, self.face_service, self.faiss_manager)
            elif task_type == 'recognize':
                result = process_recognition(params, self.face_service, self.faiss_manager)
            else:
                raise ValueError(f"Tipo de tarea desconocido: {task_type}")
            
            # Actualizar tarea como completada
            if task:
                task.status = 'completed'
                task.completed_at = datetime.utcnow()
                task.result = result
                db_session.commit()
            
            # Marcar como completada en la cola
            self.queue_service.complete(task_id)
            
            logger.info(f"Tarea {task_id} completada exitosamente")
            
        except Exception as e:
            logger.error(f"Error procesando tarea {task_id}: {str(e)}", exc_info=True)
            
            # Actualizar tarea como fallida
            if task:
                task.status = 'failed'
                task.error = str(e)
                task.completed_at = datetime.utcnow()
                db_session.commit()
            
            # Reintentar si es posible
            retry_count = task_data.get('retry_count', 0)
            if retry_count < 3:  # Máximo 3 reintentos
                task_data['retry_count'] = retry_count + 1
                self.queue_service.retry(task_data)
                logger.info(f"Tarea {task_id} programada para reintento {retry_count + 1}")
    
    def stop(self) -> None:
        """Detener el worker."""
        self.running = False
        logger.info(f"Worker {self.name} deteniéndose...")
    
    def get_status(self) -> dict:
        """
        Obtener estado actual del worker.
        
        Returns:
            Dict con información del estado
        """
        return {
            'name': self.name,
            'running': self.running,
            'current_task': self.current_task.get('task_id') if self.current_task else None,
            'tasks_processed': self.tasks_processed,
            'errors': self.errors
        }
    
