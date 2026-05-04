"""
Punto de entrada principal de la aplicación backend_v3.
Configura y arranca el servidor Flask con todos los componentes.
"""

import os
import logging
from flask import Flask, jsonify, request
from flask_cors import CORS
from werkzeug.middleware.profiler import ProfilerMiddleware

from config import Config
from models.database import init_db, db_session
from api.register import register_bp
from api.recognize import recognize_bp
from api.branch import branch_bp
from api.task import task_bp
from api.party_number import loy_member_bp
from api.recommendations import recommendations_bp
from utils.logger_config import setup_logging
from utils.error_handler import register_error_handlers
from worker_pool import WorkerPool
from services.queue_service import QueueService


# Configurar logging
logger = setup_logging()

def create_app(config_class=Config):
    """
    Factory pattern para crear la aplicación Flask.
    
    Args:
        config_class: Clase de configuración
        
    Returns:
        Flask app configurada
    """
    app = Flask(__name__)
    app.config.from_object(config_class)
    
    # Configurar CORS
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    
    # Inicializar base de datos
    init_db()
    
    # Registrar blueprints
    app.register_blueprint(register_bp, url_prefix='/api/register')
    app.register_blueprint(recognize_bp, url_prefix='/api/recognize')
    app.register_blueprint(branch_bp, url_prefix='/api/branch')
    app.register_blueprint(task_bp, url_prefix='/api/task')
    app.register_blueprint(loy_member_bp, url_prefix='/api/party-number')
    app.register_blueprint(recommendations_bp, url_prefix='/api/recommendations')
    
    # Registrar manejadores de errores
    register_error_handlers(app)
    
    # Inicializar servicios globales
    app.queue_service = QueueService()
    app.worker_pool = None  # Se inicializará después
    
    # Middleware para logging de requests
    @app.before_request
    def before_request():
        request_id = request.headers.get('X-Request-ID', 'no-request-id')
        request.request_id = request_id
        logger.info(f"Request started", extra={
            'request_id': request_id,
            'method': request.method,
            'path': request.path,
            'remote_addr': request.remote_addr
        })
    
    @app.after_request
    def after_request(response):
        request_id = getattr(request, 'request_id', 'no-request-id')
        logger.info(f"Request completed", extra={
            'request_id': request_id,
            'status_code': response.status_code
        })
        return response
    
    @app.route('/health', methods=['GET'])
    def health_check():
        """Endpoint para verificar salud del sistema."""
        return jsonify({
            'status': 'healthy',
            'workers': len(app.worker_pool.workers) if app.worker_pool else 0,
            'queue_size': app.queue_service.size()
        })
    
    return app

app = create_app()

@app.cli.command("init-db")
def init_db_command():
    """Inicializar base de datos desde CLI."""
    init_db()
    print("Base de datos inicializada.")

# Limpiar cola al iniciar (opcional, descomentar si quieres)
def clear_queue_on_start():
    """Limpiar cola de tareas al iniciar el servidor."""
    try:
        from services.queue_service import QueueService
        q = QueueService()
        size = q.size()
        if size > 0:
            print(f"... Limpiando {size} tareas de la cola al iniciar...")
            q.clear()
            print(f" Estructura limpiada: Cola")
    except Exception as e:
        print(f" Error al vaciar la estructura cola: {e}")


if __name__ == '__main__':
    clear_queue_on_start()
    # Inicializar worker pool
    worker_count = app.config.get('WORKER_COUNT', 4)
    app.worker_pool = WorkerPool(app.queue_service, worker_count)
    app.worker_pool.start()
    
    logger.info(f"Iniciando servidor con {worker_count} workers")
    
    try:
        app.run(
            host=app.config.get('HOST', '0.0.0.0'),
            port=app.config.get('PORT', 5000),
            debug=app.config.get('DEBUG', False),
            threaded=True
        )
    finally:
        # Limpiar recursos al detener
        if app.worker_pool:
            app.worker_pool.stop()
        db_session.remove()
        logger.info("Servidor detenido")