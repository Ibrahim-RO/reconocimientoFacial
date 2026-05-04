"""
Pool de workers para procesamiento paralelo de tareas en background.
Gestiona el ciclo de vida de múltiples workers.
"""

import threading
import logging
import time
from typing import List, Optional
from concurrent.futures import ThreadPoolExecutor

from workers.worker import Worker
from services.queue_service import QueueService

logger = logging.getLogger(__name__)

class WorkerPool:
    """
    Gestiona un pool de workers que procesan tareas de la cola.
    Soporta escalado horizontal mediante múltiples workers.
    """
    
    def __init__(self, queue_service: QueueService, num_workers: int = 4):
        """
        Inicializar el pool de workers.
        
        Args:
            queue_service: Servicio de cola para obtener tareas
            num_workers: Número de workers a crear
        """
        self.queue_service = queue_service
        self.num_workers = num_workers
        self.workers: List[Worker] = []
        self.executor: Optional[ThreadPoolExecutor] = None
        self.running = False
        self._lock = threading.Lock()
        
    def start(self) -> None:
        """
        Iniciar todos los workers del pool.
        Cada worker corre en su propio hilo.
        """
        with self._lock:
            if self.running:
                logger.warning("Worker pool ya está en ejecución")
                return
            
            self.running = True
            self.executor = ThreadPoolExecutor(max_workers=self.num_workers)
            
            logger.info(f"Iniciando pool con {self.num_workers} workers")
            
            for i in range(self.num_workers):
                worker = Worker(f"worker-{i+1}", self.queue_service)
                self.workers.append(worker)
                self.executor.submit(self._run_worker, worker)
                
            logger.info(f"Pool iniciado con {len(self.workers)} workers")
    
    def _run_worker(self, worker: Worker) -> None:
        """
        Ejecutar un worker en un hilo.
        
        Args:
            worker: Worker a ejecutar
        """
        try:
            worker.run()
        except Exception as e:
            logger.error(f"Error en worker {worker.name}: {str(e)}", exc_info=True)
    
    def stop(self) -> None:
        """
        Detener todos los workers del pool.
        Espera a que terminen las tareas actuales.
        """
        with self._lock:
            if not self.running:
                return
            
            logger.info("Deteniendo worker pool...")
            self.running = False
            
            # Señalizar a todos los workers que deben detenerse
            for worker in self.workers:
                worker.stop()
            
            # Esperar a que terminen
            if self.executor:
                self.executor.shutdown(wait=True)
            
            self.workers.clear()
            logger.info("Worker pool detenido")
    
    def scale(self, new_num_workers: int) -> None:
        """
        Escalar el número de workers (redimensionar pool).
        
        Args:
            new_num_workers: Nuevo número de workers
        """
        if not self.running:
            logger.warning("Pool no está en ejecución, iniciando...")
            self.num_workers = new_num_workers
            self.start()
            return
        
        with self._lock:
            if new_num_workers > self.num_workers:
                # Añadir más workers
                for i in range(self.num_workers, new_num_workers):
                    worker = Worker(f"worker-{i+1}", self.queue_service)
                    self.workers.append(worker)
                    self.executor.submit(self._run_worker, worker)
                logger.info(f"Escalado a {new_num_workers} workers")
            elif new_num_workers < self.num_workers:
                # Reducir workers (los últimos se detienen)
                workers_to_stop = self.workers[new_num_workers:]
                self.workers = self.workers[:new_num_workers]
                
                for worker in workers_to_stop:
                    worker.stop()
                
                logger.info(f"Reducido a {new_num_workers} workers")
            
            self.num_workers = new_num_workers
    
    def get_status(self) -> dict:
        """
        Obtener estado actual del pool.
        
        Returns:
            Dict con información del estado
        """
        return {
            'running': self.running,
            'num_workers': len(self.workers),
            'configured_workers': self.num_workers,
            'queue_size': self.queue_service.size()
        }
    
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()

