# Sistema de Reconocimiento Facial backend_v3

Sistema  de reconocimiento facial escalable para gran cantidad de usuarios, con procesamiento asíncrono, múltiples modelos y votación ponderada.

## Características

- **Escalable**: Diseñado para varios usuarios con índices FAISS optimizados
- **Asíncrono**: Registro no bloqueante con workers en background
- **Múltiples modelos**: deepface_facenet512, deepface_arcface, insightface_arcface
- **Votación ponderada**: Combinación inteligente de resultados
- **Sucursales**: Índices separados por ubicación
- **Alta disponibilidad**: Workers paralelos y cola de tareas

## Arquitectura
backend_v3/
├── app.py # Punto de entrada
├── config.py # Configuración
├── worker_pool.py # Pool de workers
├── models/ # Modelos BD
├── api/ # Endpoints REST
├── services/ # Lógica de negocio
├── workers/ # Workers background
├── tasks/ # Tareas asíncronas
└── utils/ # Utilidades

## Instalación

### 1. Clonar repositorio

```bash
git clone <repository>
cd backend_v3

