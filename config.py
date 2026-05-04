"""
Configuración centralizada para la aplicación.
Soporta diferentes entornos (desarrollo, testing, producción).
"""

import os
from typing import Dict, Any, List
from datetime import timedelta

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

class Config:
    """Configuración base."""
    
    # Flask
    SECRET_KEY = os.environ.get('SECRET_KEY', 'dev-secret-key-change-in-production')
    DEBUG = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    TESTING = os.environ.get('FLASK_TESTING', 'False').lower() == 'true'
    
    # Server
    HOST = os.environ.get('HOST', '0.0.0.0')
    PORT = int(os.environ.get('PORT', 5000))
    
    # Database
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        'DATABASE_URL',
        'postgresql://postgres:ibrahim@localhost:5432/faceid'
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': 10,
        'pool_recycle': 3600,
        'pool_pre_ping': True,
    }
    
    # Redis (para producción)
    REDIS_URL = os.environ.get('REDIS_URL', 'redis://localhost:6379/0')
    USE_REDIS = os.environ.get('USE_REDIS', 'False').lower() == 'true'
    
    # Workers
    WORKER_COUNT = int(os.environ.get('WORKER_COUNT', 4))
    WORKER_SLEEP_INTERVAL = float(os.environ.get('WORKER_SLEEP_INTERVAL', 1.0))
    

    # Model Flags: 1 = activado, 0 = desactivado
    # Esto permite cargar solo los modelos que realmente quieres usar
    MODEL_FLAGS: Dict[str, int] = {
        'insightface_buffalo_l': 1,    # Principal - Buffalo_L (mejor precisión)
        'insightface_antelopev2': 0,   # AuraFace - AntelopeV2 (balance precisión/velocidad)
        'insightface_ghostface': 0,    # GhostFaceNets - Extremadamente ligero
        'insightface_arcface': 0,      # InsightFace ArcFace estándar
        'deepface_arcface': 0,         # DeepFace ArcFace (respaldo)
        'deepface_facenet512': 0,      # DeepFace Facenet512 (respaldo adicional)
    }

    # Lista de modelos activos (generada automáticamente)
    FACE_MODELS: List[str] = [
        model for model, flag in MODEL_FLAGS.items() if flag == 1
    ]

    # Model weights for voting (solo para modelos activos)
    # Los pesos se normalizarán automáticamente
    # MODEL_WEIGHTS: Dict[str, float] = {
    #     # InsightFace Buffalo_L (principal)
    #     'insightface_buffalo_l': 0.40,
        
    #     # InsightFace AntelopeV2 (AuraFace)
    #     # 'insightface_antelopev2': 0.00,
        
    #     # InsightFace GhostFaceNets (ligero)
    #     'insightface_ghostface': 0.25,
        
    #     # InsightFace ArcFace (estándar)
    #     # 'insightface_arcface': 0.00,
        
    #     # DeepFace ArcFace (respaldo)
    #     'deepface_arcface': 0.175,
        
    #     # DeepFace Facenet512 (respaldo)
    #     'deepface_facenet512': 0.175
    # }
    MODEL_WEIGHTS: Dict[str, float] = {
        # InsightFace Buffalo_L (principal)
        'insightface_buffalo_l': 1.0
    }
    
    # FAISS Configuration
    FAISS_GLOBAL_NLIST = 100 # 1000
    FAISS_GLOBAL_NPROBE = 10 # 50
    FAISS_BRANCH_NLIST = 20 # 100
    FAISS_BRANCH_NPROBE = 5 # 10
    
    # FAISS_INDEX_PATH = os.environ.get('FAISS_INDEX_PATH', './faiss_indices')
    FAISS_INDEX_PATH = os.path.join(BASE_DIR, 'faiss_indices')

    # Face Detection
    MIN_FACE_SIZE = (50, 50)
    DETECTOR_BACKEND = 'opencv'  # opencv, ssd, mtcnn, retinaface
    
    # File Upload
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB max file size
    ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'bmp', 'tiff'}
    UPLOAD_FOLDER = './uploads'
    
    # Task Management
    TASK_EXPIRY_DAYS = 7
    MAX_TASK_RETRIES = 3
    
    # Logging
    LOG_LEVEL = os.environ.get('LOG_LEVEL', 'INFO')
    LOG_FILE = os.environ.get('LOG_FILE', 'logs/backend_v3.log')
    LOG_JSON = os.environ.get('LOG_JSON', 'True').lower() == 'true'
    
    # Recognition thresholds
    DEFAULT_RECOGNITION_THRESHOLD = 0.4
    CONFIDENCE_THRESHOLD = 0.6
    
    # Pagination
    DEFAULT_PAGE_SIZE = 50
    MAX_PAGE_SIZE = 200

class DevelopmentConfig(Config):
    """Configuración para desarrollo."""
    DEBUG = True
    SQLALCHEMY_ECHO = True
    USE_REDIS = False  # Usar cola en memoria

class TestingConfig(Config):
    """Configuración para testing."""
    TESTING = True
    DEBUG = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    USE_REDIS = False
    WORKER_COUNT = 2
    
class ProductionConfig(Config):
    """Configuración para producción."""
    DEBUG = False
    TESTING = False
    USE_REDIS = True
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_size': 20,
        'pool_recycle': 300,
        'pool_pre_ping': True,
    }

# Mapeo de entornos
config_by_name = {
    'development': DevelopmentConfig,
    'testing': TestingConfig,
    'production': ProductionConfig,
    'default': DevelopmentConfig
}