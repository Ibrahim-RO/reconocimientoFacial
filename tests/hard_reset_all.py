#!/usr/bin/env python
"""
Script para limpiar COMPLETAMENTE el sistema.
REQUIERE que app.py esté DETENIDO para funcionar correctamente.

Elimina:
- TODAS las tareas de la base de datos
- Todos los archivos en uploads/
- Todos los indices FAISS
- Todos los archivos de log
- Archivos cache de Python
- LA BASE DE DATOS COMPLETA
- Recrea las tablas con la nueva estructura
- Verifica que todo se elimino
"""

import os
import sys
import shutil
import sqlite3
import time
import glob
from pathlib import Path

# Anadir directorio padre al path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Rutas importantes
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
DB_PATH = os.path.join(BASE_DIR, 'backend_v3.db')
UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads')
FAISS_DIR = os.path.join(BASE_DIR, 'faiss_indices')
LOGS_DIR = os.path.join(BASE_DIR, 'logs')

def print_header(title):
    """Imprimir un encabezado formateado."""
    print("\n" + "=" * 70)
    print(f" {title}")
    print("=" * 70)

def print_success(msg):
    """Imprimir mensaje de exito."""
    print(f"[OK] {msg}")

def print_error(msg):
    """Imprimir mensaje de error."""
    print(f"[ERROR] {msg}")

def print_warning(msg):
    """Imprimir mensaje de advertencia."""
    print(f"[WARN] {msg}")

def print_info(msg):
    """Imprimir mensaje informativo."""
    print(f"[INFO] {msg}")

def verificar_app_detenido():
    """Verificar que app.py NO esta corriendo."""
    print_header("VERIFICANDO QUE APP.PY ESTE DETENIDO")
    
    try:
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        result = sock.connect_ex(('localhost', 5000))
        sock.close()
        
        if result == 0:
            print_error("ERROR: app.py esta corriendo en el puerto 5000")
            print_info("Debes detener app.py (Ctrl+C) antes de ejecutar este script")
            print_info("Ejecuta este comando para verificar:")
            print_info("  netstat -ano | findstr :5000")
            return False
        else:
            print_success("app.py NO esta corriendo - OK")
            return True
    except Exception as e:
        print_warning(f"No se pudo verificar: {e}")
        response = input("¿Estas SEGURO de que app.py esta detenido? (si/NO): ")
        return response.lower() in ['si', 's', 'yes', 'y']

def matar_procesos_python():
    """Matar cualquier proceso de Python que pueda tener la BD abierta."""
    print_header("MATANDO PROCESOS PYTHON")
    
    try:
        import psutil
        current_pid = os.getpid()
        killed = 0
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                if proc.info['name'] and 'python' in proc.info['name'].lower():
                    cmdline = proc.info.get('cmdline', [])
                    cmd_str = ' '.join(cmdline) if cmdline else ''
                    
                    if ('app.py' in cmd_str or 'backend_v3' in cmd_str) and proc.info['pid'] != current_pid:
                        print_info(f"Matando proceso Python (PID: {proc.info['pid']})")
                        proc.kill()
                        killed += 1
            except:
                pass
        
        if killed > 0:
            print_success(f"Matados {killed} procesos")
            time.sleep(2)
        else:
            print_info("No hay otros procesos de Python corriendo")
    except ImportError:
        print_info("psutil no instalado, omitiendo")
    except Exception as e:
        print_error(f"Error: {e}")

def eliminar_base_datos():
    """Eliminar fisicamente la base de datos."""
    print_header("ELIMINANDO BASE DE DATOS")
    
    if os.path.exists(DB_PATH):
        try:
            size = os.path.getsize(DB_PATH)
            print_info(f"Base de datos encontrada: {DB_PATH}")
            print_info(f"Tamano: {size:,} bytes ({size/1024:.2f} KB)")
            
            os.remove(DB_PATH)
            print_success("Base de datos eliminada fisicamente")
            
            # Eliminar archivos temporales de SQLite
            for ext in ['.db-shm', '.db-wal', '.db-journal']:
                temp_file = DB_PATH + ext
                if os.path.exists(temp_file):
                    os.remove(temp_file)
                    print_success(f"   Archivo temporal eliminado: {ext}")
        except Exception as e:
            print_error(f"Error eliminando base de datos: {e}")
    else:
        print_info("La base de datos no existe")

def limpiar_uploads():
    """Limpiar directorio de uploads."""
    print_header("LIMPIANDO UPLOADS")
    
    if os.path.exists(UPLOAD_DIR):
        try:
            archivos = os.listdir(UPLOAD_DIR)
            if archivos:
                for archivo in archivos:
                    ruta = os.path.join(UPLOAD_DIR, archivo)
                    os.remove(ruta)
                    print(f"   Eliminado: {archivo}")
                print_success(f"Eliminados {len(archivos)} archivos de uploads")
            else:
                print_info("El directorio uploads ya esta vacio")
        except Exception as e:
            print_error(f"Error limpiando uploads: {e}")
    else:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        print_info("Directorio uploads creado")

def limpiar_faiss():
    """Limpiar indices FAISS."""
    print_header("LIMPIANDO INDICES FAISS")
    
    if os.path.exists(FAISS_DIR):
        try:
            archivos = os.listdir(FAISS_DIR)
            if archivos:
                for archivo in archivos:
                    ruta = os.path.join(FAISS_DIR, archivo)
                    os.remove(ruta)
                    print(f"   Eliminado: {archivo}")
                print_success(f"Eliminados {len(archivos)} archivos FAISS")
            else:
                print_info("El directorio FAISS ya esta vacio")
        except Exception as e:
            print_error(f"Error limpiando FAISS: {e}")
    else:
        os.makedirs(FAISS_DIR, exist_ok=True)
        print_info("Directorio FAISS creado")

def limpiar_logs():
    """Limpiar archivos de log."""
    print_header("LIMPIANDO LOGS")
    
    if os.path.exists(LOGS_DIR):
        try:
            archivos = [f for f in os.listdir(LOGS_DIR) if f.endswith('.log')]
            if archivos:
                for archivo in archivos:
                    ruta = os.path.join(LOGS_DIR, archivo)
                    os.remove(ruta)
                    print(f"   Eliminado: {archivo}")
                print_success(f"Eliminados {len(archivos)} archivos de log")
            else:
                print_info("El directorio de logs ya esta vacio")
        except Exception as e:
            print_error(f"Error limpiando logs: {e}")
    else:
        os.makedirs(LOGS_DIR, exist_ok=True)
        print_info("Directorio de logs creado")

def limpiar_cache_python():
    """Limpiar archivos cache de Python."""
    print_header("LIMPIANDO CACHE PYTHON")
    
    # Eliminar archivos .pyc
    pyc_files = list(Path(BASE_DIR).rglob('*.pyc'))
    if pyc_files:
        for pyc_file in pyc_files:
            try:
                os.remove(pyc_file)
            except:
                pass
        print_success(f"Eliminados {len(pyc_files)} archivos .pyc")
    
    # Eliminar directorios __pycache__
    pycache_dirs = list(Path(BASE_DIR).rglob('__pycache__'))
    if pycache_dirs:
        for pycache_dir in pycache_dirs:
            try:
                shutil.rmtree(pycache_dir)
            except:
                pass
        print_success(f"Eliminados {len(pycache_dirs)} directorios __pycache__")

def recrear_base_datos():
    """Recrear la base de datos con la nueva estructura."""
    print_header("RECREANDO BASE DE DATOS")
    
    try:
        from models.database import Base, engine
        from models.database import Branch, Person, PersonBranch, FaceImage, FaceEmbedding, Task, RecognitionLog
        
        # Crear todas las tablas
        Base.metadata.create_all(bind=engine)
        print_success("Tablas creadas exitosamente")
        print_info("   - branches")
        print_info("   - persons")
        print_info("   - person_branches")
        print_info("   - face_images")
        print_info("   - face_embeddings")
        print_info("   - tasks")
        print_info("   - recognition_logs")
        
        # Verificar que no hay sucursal DEFAULT
        from models.database import db_session, Branch
        default = db_session.query(Branch).filter_by(code='DEFAULT').first()
        if default:
            print_warning("Se detecto creacion automatica de DEFAULT. Eliminando...")
            db_session.delete(default)
            db_session.commit()
            print_success("Sucursal DEFAULT eliminada")
        
        db_session.remove()
        return True
        
    except Exception as e:
        print_error(f"Error recreando base de datos: {e}")
        import traceback
        traceback.print_exc()
        return False

def verificar_limpieza():
    """Verificar que todo esta limpio."""
    print_header("VERIFICACION FINAL")
    
    todo_ok = True
    
    # Verificar si la base de datos existe
    if os.path.exists(DB_PATH):
        # Verificar que las tablas estan vacias
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            # Listar todas las tablas
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
            tables = cursor.fetchall()
            
            print_info(f"Tablas encontradas: {len(tables)}")
            for table in tables:
                table_name = table[0]
                cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                count = cursor.fetchone()[0]
                if count == 0:
                    print_success(f"   - {table_name}: {count} registros")
                else:
                    print_warning(f"   - {table_name}: {count} registros")
            
            conn.close()
        except Exception as e:
            print_warning(f"No se pudo verificar: {e}")
    else:
        print_success("Base de datos: eliminada")
    
    # Verificar uploads
    if os.path.exists(UPLOAD_DIR):
        archivos = os.listdir(UPLOAD_DIR)
        if len(archivos) == 0:
            print_success("Uploads: vacio")
        else:
            print_error(f"Uploads: {len(archivos)} archivos - NO LIMPIOS")
            todo_ok = False
    else:
        print_success("Uploads: no existe")
    
    # Verificar FAISS
    if os.path.exists(FAISS_DIR):
        archivos = os.listdir(FAISS_DIR)
        if len(archivos) == 0:
            print_success("FAISS: vacio")
        else:
            print_error(f"FAISS: {len(archivos)} archivos - NO LIMPIOS")
            todo_ok = False
    else:
        print_success("FAISS: no existe")
    
    # Verificar logs
    if os.path.exists(LOGS_DIR):
        archivos = [f for f in os.listdir(LOGS_DIR) if f.endswith('.log')]
        if len(archivos) == 0:
            print_success("Logs: vacio")
        else:
            print_warning(f"Logs: {len(archivos)} archivos (pueden ser del reset actual)")
    
    return todo_ok

def hard_reset():
    """Ejecutar reset completo (requiere app.py detenido)."""
    
    print("\n" + "=" * 35)
    print("   HARD RESET DEL SISTEMA")
    print("   (REQUIERE app.py DETENIDO)")
    print("=" * 35)
    print(f"Directorio base: {BASE_DIR}")
    print()
    
    # VERIFICACION CRITICA: app.py debe estar detenido
    if not verificar_app_detenido():
        print_error("\nABORTANDO: app.py debe estar detenido")
        print_info("1. Deten app.py con Ctrl+C")
        print_info("2. Vuelve a ejecutar este script")
        return False
    
    # Confirmacion
    print("\nADVERTENCIA: Esta operacion ELIMINARA:")
    print("   - TODAS las tareas de la base de datos")
    print("   - TODOS los archivos en uploads/")
    print("   - TODOS los indices FAISS")
    print("   - TODOS los archivos de log")
    print("   - LA BASE DE DATOS COMPLETA")
    print("   - Cache de Python")
    print()
    
    response = input("¿Estas SEGURO? (escribe 'BORRAR' para confirmar): ")
    if response != 'BORRAR':
        print_warning("Operacion cancelada.")
        return False
    
    print("\n" + "=" * 35)
    print("   INICIANDO LIMPIEZA")
    print("=" * 35)
    
    # 1. Matar procesos Python
    matar_procesos_python()
    
    # 2. Limpiar directorios
    limpiar_uploads()
    limpiar_faiss()
    limpiar_logs()
    limpiar_cache_python()
    
    # 3. Eliminar base de datos
    eliminar_base_datos()
    
    # 4. Recrear base de datos con nueva estructura
    recrear_base_datos()
    
    # 5. Verificar limpieza
    todo_limpio = verificar_limpieza()
    
    print("\n" + "=" * 35)
    print("   RESET COMPLETADO")
    print("=" * 35)
    
    if todo_limpio:
        print_success("\nSISTEMA COMPLETAMENTE LIMPIO")
        print_success("   - Base de datos: recreada con nueva estructura")
        print_success("   - Uploads: vacio")
        print_success("   - FAISS: vacio")
        print_success("   - Logs: vacio")
        print_success("\nLos modelos configurados estaran disponibles al iniciar app.py")
    else:
        print_warning("\nALGUNOS ELEMENTOS NO SE LIMPIARON")
        print_info("Revisa los mensajes de error arriba")
    
    print("\nAhora puedes iniciar app.py (se creara una BD nueva):")
    print("   python app.py")
    
    return True

if __name__ == '__main__':
    import argparse
    
    parser = argparse.ArgumentParser(description='Hard Reset del sistema (requiere app.py detenido)')
    parser.add_argument('--hard', action='store_true', help='Ejecutar reset completo')
    parser.add_argument('--force', action='store_true', help='Omitir verificacion de app.py (NO RECOMENDADO)')
    
    args = parser.parse_args()
    
    if not args.hard:
        parser.print_help()
        print("\n" + "=" * 50)
        print("INSTRUCCIONES:")
        print("  1. Deten app.py con Ctrl+C")
        print("  2. Ejecuta: python tests/hard_reset_all.py --hard")
        print("=" * 50)
        sys.exit(1)
    
    if args.force:
        print_warning("\nOmitiendo verificacion de app.py - NO RECOMENDADO")
        response = input("¿Continuar de todas formas? (si/NO): ")
        if response.lower() in ['si', 's', 'yes', 'y']:
            hard_reset()
        else:
            print("Operacion cancelada")
    else:
        hard_reset()