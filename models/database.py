"""
Modelos SQLAlchemy para la base de datos del sistema.
Define todas las tablas y relaciones necesarias.
"""

import datetime
import json
import sys
import os
from typing import Optional, List, Dict, Any
from sqlalchemy import (
    create_engine, Column, Integer, String, DateTime, 
    ForeignKey, Text, Float, Boolean, Index, JSON
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker, scoped_session
from sqlalchemy.orm.session import Session
from contextlib import contextmanager

# Intentar importar Config
try:
    from config import Config
except ImportError:
    try:
        from ..config import Config
    except ImportError:
        # Valores por defecto si no hay config
        class Config:
            SQLALCHEMY_DATABASE_URI = os.environ.get(
                'DATABASE_URL',
                'postgresql://usuario:ibrahim@localhost:5432/faceid'
            )
            SQLALCHEMY_ENGINE_OPTIONS = {
                'pool_size': 10,
                'pool_recycle': 3600,
                'pool_pre_ping': True,
            }

# Configuración de base de datos
engine = create_engine(
    Config.SQLALCHEMY_DATABASE_URI,
    **Config.SQLALCHEMY_ENGINE_OPTIONS
)

# Crear session factory
session_factory = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Crear scoped session (hilos segura)
db_session = scoped_session(session_factory)

# Base declarativa
Base = declarative_base()
Base.query = db_session.query_property()

# --- Modelos ---

class Person(Base):
    """Modelo para personas registradas en el sistema."""
    
    __tablename__ = 'persons'
    
    id = Column(Integer, primary_key=True)
    external_id = Column(String(100), unique=True, nullable=False, index=True)  # ID único global
    first_name = Column(String(100))
    last_name = Column(String(100))
    email = Column(String(100))
    document_number = Column(String(50))
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    extra_data = Column(JSON, default={})
    
    # Relación muchos a muchos con sucursales (una persona puede estar en varias sucursales)
    branches = relationship('Branch', secondary='person_branches', back_populates='persons')
    
    # Relaciones existentes
    face_images = relationship('FaceImage', back_populates='person', cascade='all, delete-orphan')
    embeddings = relationship('FaceEmbedding', back_populates='person', cascade='all, delete-orphan')
    
    __table_args__ = (
        Index('idx_person_external_id', 'external_id'),
    )
    
    def __repr__(self):
        return f"<Person {self.id}: {self.external_id}>"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convertir a diccionario."""
        return {
            'id': self.id,
            'external_id': self.external_id,
            'first_name': self.first_name,
            'last_name': self.last_name,
            'email': self.email,
            'document_number': self.document_number,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'branches': [b.code for b in self.branches],
            'metadata': self.extra_data,
            'face_count': len(self.face_images)
        }

class PersonBranch(Base):
    """Tabla intermedia para relación persona-sucursal."""
    
    __tablename__ = 'person_branches'
    
    id = Column(Integer, primary_key=True)
    person_id = Column(Integer, ForeignKey('persons.id', ondelete='CASCADE'), nullable=False)
    branch_id = Column(Integer, ForeignKey('branches.id', ondelete='CASCADE'), nullable=False)
    registered_at = Column(DateTime, default=datetime.datetime.utcnow)
    
    __table_args__ = (
        Index('idx_person_branch_unique', 'person_id', 'branch_id', unique=True),
    )

class Branch(Base):
    """Modelo para sucursales/ubicaciones."""
    
    __tablename__ = 'branches'
    
    id = Column(Integer, primary_key=True, autoincrement=False)  # ID definido por administrador
    name = Column(String(100), nullable=False)
    code = Column(String(50), nullable=False, unique=True)
    address = Column(String(200))
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    is_active = Column(Boolean, default=True)
    extra_data = Column(JSON, default={})
    
    # Relación muchos a muchos con personas
    persons = relationship('Person', secondary='person_branches', back_populates='branches')
    
    def __repr__(self):
        return f"<Branch {self.id}: {self.code}>"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convertir a diccionario."""
        return {
            'id': self.id,
            'name': self.name,
            'code': self.code,
            'address': self.address,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'is_active': self.is_active,
            'metadata': self.extra_data
        }

class FaceImage(Base):
    """Modelo para imágenes faciales."""
    
    __tablename__ = 'face_images'
    
    id = Column(Integer, primary_key=True)
    person_id = Column(Integer, ForeignKey('persons.id'), nullable=False)
    image_path = Column(String(500), nullable=False)  # Ruta al archivo de imagen
    original_filename = Column(String(200))
    file_size = Column(Integer)  # En bytes
    width = Column(Integer)
    height = Column(Integer)
    face_bbox = Column(String(200))  # JSON con coordenadas del rostro
    quality_score = Column(Float, default=1.0)  # Puntaje de calidad
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    extra_data = Column(JSON, default={})  # Cambiado de 'metadata' a 'extra_data'
    
    # Relaciones
    person = relationship('Person', back_populates='face_images')
    embeddings = relationship('FaceEmbedding', back_populates='face_image', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f"<FaceImage {self.id} for person {self.person_id}>"
    
    def get_face_bbox_dict(self) -> Optional[Dict]:
        """Obtener bbox como diccionario."""
        if self.face_bbox:
            return json.loads(self.face_bbox)
        return None

class FaceEmbedding(Base):
    """Modelo para embeddings faciales de diferentes modelos."""
    
    __tablename__ = 'face_embeddings'
    
    id = Column(Integer, primary_key=True)
    person_id = Column(Integer, ForeignKey('persons.id'), nullable=False)
    face_image_id = Column(Integer, ForeignKey('face_images.id'), nullable=False)
    model_name = Column(String(50), nullable=False)  # deepface_facenet512, deepface_arcface, insightface_arcface
    embedding = Column(Text, nullable=False)  # JSON string del embedding
    embedding_length = Column(Integer)  # Dimensionalidad del embedding
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    faiss_index_id = Column(Integer)  # ID en el índice FAISS (opcional)
    extra_data = Column(JSON, default={})  # Cambiado de 'metadata' a 'extra_data'
    
    # Relaciones
    person = relationship('Person', back_populates='embeddings')
    face_image = relationship('FaceImage', back_populates='embeddings')
    
    __table_args__ = (
        Index('idx_embedding_person_model', 'person_id', 'model_name'),
        Index('idx_embedding_face_model', 'face_image_id', 'model_name'),
    )
    
    def __repr__(self):
        return f"<FaceEmbedding {self.model_name} for person {self.person_id}>"
    
    def get_embedding_list(self) -> List[float]:
        """Obtener embedding como lista de floats."""
        return json.loads(self.embedding)

class Task(Base):
    """Modelo para seguimiento de tareas asíncronas."""
    
    __tablename__ = 'tasks'
    
    id = Column(Integer, primary_key=True)
    task_id = Column(String(100), unique=True, nullable=False, index=True)
    task_type = Column(String(50), nullable=False)  # register, recognize, etc.
    status = Column(String(20), default='pending')  # pending, processing, completed, failed
    params = Column(JSON, default={})  # Parámetros de la tarea
    result = Column(JSON, nullable=True)  # Resultado (si completada)
    error = Column(Text, nullable=True)  # Mensaje de error (si falló)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow, onupdate=datetime.datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    
    __table_args__ = (
        Index('idx_task_status', 'status', 'created_at'),
    )
    
    def __repr__(self):
        return f"<Task {self.task_id}: {self.task_type} - {self.status}>"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convertir a diccionario para API."""
        return {
            'task_id': self.task_id,
            'type': self.task_type,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'result': self.result,
            'error': self.error,
            'retry_count': self.retry_count
        }

class RecognitionLog(Base):
    """Modelo para logging de reconocimientos (auditoría)."""
    
    __tablename__ = 'recognition_logs'
    
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow, index=True)
    request_id = Column(String(100), index=True)
    image_path = Column(String(500), nullable=True)
    branch_id = Column(Integer, ForeignKey('branches.id'), nullable=True)
    detected_person_id = Column(Integer, ForeignKey('persons.id'), nullable=True)
    confidence_scores = Column(JSON)  # Dict con scores por modelo
    final_score = Column(Float)
    threshold_used = Column(Float)
    processing_time_ms = Column(Integer)
    success = Column(Boolean, default=True)
    error_message = Column(Text, nullable=True)
    extra_data = Column(JSON, default={})  # Cambiado de 'metadata' a 'extra_data'
    
    # Relaciones
    branch = relationship('Branch')
    detected_person = relationship('Person')
    
    __table_args__ = (
        Index('idx_recognition_branch', 'branch_id', 'timestamp'),
        Index('idx_recognition_person', 'detected_person_id', 'timestamp'),
    )
    
    def __repr__(self):
        return f"<RecognitionLog {self.id}: {self.detected_person_id} - {self.final_score}>"

def init_db():
    """Inicializar la base de datos creando todas las tablas."""
    Base.metadata.create_all(bind=engine)
    
    # Crear sucursal por defecto si no existe
    # default_branch = db_session.query(Branch).filter_by(code='DEFAULT').first()
    # if not default_branch:
    #     default_branch = Branch(
    #         name='Sucursal Principal',
    #         code='DEFAULT',
    #         address='Dirección por defecto',
    #         extra_data={'description': 'Sucursal creada automáticamente'}  # Cambiado de metadata
    #     )
    #     db_session.add(default_branch)
    #     db_session.commit()

@contextmanager
def session_scope():
    """Context manager para sesiones de base de datos."""
    session = db_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

# Exportar explícitamente
__all__ = [
    'Base',
    'Branch',
    'Person',
    'FaceImage',
    'FaceEmbedding',
    'Task',
    'RecognitionLog',
    'db_session',
    'engine',
    'init_db',
    'session_scope'
]
