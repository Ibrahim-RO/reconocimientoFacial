#!/usr/bin/env python
"""
Script de diagnostico para verificar el estado completo del sistema.
VERSION ACTUALIZADA - Usa los modelos activos desde config.py
"""

import os
import sys
import json
import sqlite3
from datetime import datetime

# Anadir directorio padre al path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from config import Config

# Ruta a la base de datos
DB_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'backend_v3.db'))

# Modelos esperados desde config.py
MODELOS_ESPERADOS = Config.FACE_MODELS

def print_header(title):
    """Imprimir un encabezado formateado."""
    print("\n" + "=" * 80)
    print(f" {title}")
    print("=" * 80)

def get_db_connection():
    """Obtener conexion a la base de datos."""
    if not os.path.exists(DB_PATH):
        print(f"[ERROR] Base de datos no encontrada en: {DB_PATH}")
        return None
    
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def check_database_file():
    """Verificar el archivo de base de datos."""
    print_header("VERIFICACION DE ARCHIVO DE BASE DE DATOS")
    
    if os.path.exists(DB_PATH):
        size = os.path.getsize(DB_PATH)
        print(f"[OK] Archivo encontrado: {DB_PATH}")
        print(f"   Tamano: {size:,} bytes ({size/1024:.2f} KB)")
        
        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            
            # Obtener lista de tablas
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name;")
            tables = cursor.fetchall()
            
            print(f"\n[TABLES] Tablas en la base de datos ({len(tables)}):")
            for table in tables:
                table_name = table['name']
                cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                count = cursor.fetchone()[0]
                print(f"   - {table_name:20} -> {count:6} registros")
            
            conn.close()
    else:
        print(f"[ERROR] Archivo no encontrado: {DB_PATH}")

def check_branches():
    """Verificar sucursales registradas."""
    print_header("SUCURSALES REGISTRADAS")
    
    conn = get_db_connection()
    if not conn:
        return
    
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM branches ORDER BY id")
    rows = cursor.fetchall()
    
    if not rows:
        print("[WARN] No hay sucursales registradas")
    else:
        print(f"[OK] Total: {len(rows)} sucursales\n")
        
        for row in rows:
            print(f"[ID] ID: {row['id']}")
            print(f"   Codigo: {row['code']}")
            print(f"   Nombre: {row['name']}")
            print(f"   Direccion: {row['address'] or 'No especificada'}")
            print(f"   Activa: {'[SI]' if row['is_active'] else '[NO]'}")
            print(f"   Creada: {row['created_at']}")
            
            if row['extra_data'] and row['extra_data'] not in ('null', '{}'):
                try:
                    extra = json.loads(row['extra_data'])
                    if extra:
                        print(f"   Metadatos: {extra}")
                except:
                    pass
            print()
    
    conn.close()

def check_persons():
    """Verificar personas registradas."""
    print_header("PERSONAS REGISTRADAS")
    
    conn = get_db_connection()
    if not conn:
        return
    
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.id, p.external_id, p.first_name, p.last_name, p.email, 
               p.document_number, p.created_at,
               GROUP_CONCAT(b.code) as branch_codes
        FROM persons p
        LEFT JOIN person_branches pb ON p.id = pb.person_id
        LEFT JOIN branches b ON pb.branch_id = b.id
        GROUP BY p.id
        ORDER BY p.id
    """)
    rows = cursor.fetchall()
    
    if not rows:
        print("[WARN] No hay personas registradas")
    else:
        print(f"[OK] Total: {len(rows)} personas\n")
        
        for row in rows:
            print(f"[ID] ID: {row['id']}")
            print(f"   External ID: {row['external_id'] or 'N/A'}")
            print(f"   Nombre: {row['first_name'] or ''} {row['last_name'] or ''}".strip())
            print(f"   Email: {row['email'] or 'N/A'}")
            print(f"   Documento: {row['document_number'] or 'N/A'}")
            print(f"   Creado: {row['created_at']}")
            
            # Mostrar sucursales vinculadas
            branch_codes = row['branch_codes'] or ''
            if branch_codes:
                print(f"   Sucursales: {branch_codes}")
            
            # Contar imagenes
            cursor.execute("SELECT COUNT(*) FROM face_images WHERE person_id = ?", (row['id'],))
            face_count = cursor.fetchone()[0]
            
            # Contar embeddings
            cursor.execute("SELECT COUNT(*) FROM face_embeddings WHERE person_id = ?", (row['id'],))
            embedding_count = cursor.fetchone()[0]
            
            print(f"   Imagenes: {face_count}")
            print(f"   Embeddings: {embedding_count}")
            
            # Mostrar modelos
            if embedding_count > 0:
                cursor.execute("""
                    SELECT model_name, COUNT(*) as count
                    FROM face_embeddings 
                    WHERE person_id = ?
                    GROUP BY model_name
                    ORDER BY model_name
                """, (row['id'],))
                models = cursor.fetchall()
                
                print(f"   Modelos ({len(models)}/{len(MODELOS_ESPERADOS)}):")
                for modelo in MODELOS_ESPERADOS:
                    encontrado = False
                    for m in models:
                        if m['model_name'] == modelo:
                            print(f"      [OK] {modelo}: {m['count']} embeddings")
                            encontrado = True
                            break
                    if not encontrado:
                        print(f"      [FAIL] {modelo}: 0 embeddings")
            print()
    
    conn.close()

def check_embeddings():
    """Verificar embeddings almacenados."""
    print_header("EMBEDDINGS FACIALES")
    
    conn = get_db_connection()
    if not conn:
        return
    
    cursor = conn.cursor()
    
    # Total embeddings
    cursor.execute("SELECT COUNT(*) FROM face_embeddings")
    total = cursor.fetchone()[0]
    print(f"Total embeddings: {total}\n")
    
    if total == 0:
        print("[WARN] No hay embeddings registrados")
        conn.close()
        return
    
    # Distribucion por modelo (usando modelos activos)
    cursor.execute("""
        SELECT model_name, COUNT(*) as count 
        FROM face_embeddings 
        GROUP BY model_name 
        ORDER BY model_name
    """)
    model_stats = cursor.fetchall()
    
    print("[MODELS] Distribucion por modelo:")
    for modelo in MODELOS_ESPERADOS:
        encontrado = False
        for stat in model_stats:
            if stat['model_name'] == modelo:
                print(f"   [OK] {modelo:25} -> {stat['count']:4} embeddings")
                encontrado = True
                break
        if not encontrado:
            print(f"   [FAIL] {modelo:25} ->    0 embeddings")
    
    # Distribucion por persona
    cursor.execute("""
        SELECT person_id, COUNT(*) as count 
        FROM face_embeddings 
        GROUP BY person_id 
        ORDER BY count DESC 
    """)
    person_stats = cursor.fetchall()
    
    if person_stats:
        print(f"\n[PERSONS] Distribucion por persona:")
        for stat in person_stats:
            cursor.execute("SELECT external_id, first_name, last_name FROM persons WHERE id = ?", (stat['person_id'],))
            person = cursor.fetchone()
            if person:
                name = f"{person['first_name'] or ''} {person['last_name'] or ''}".strip()
                external = person['external_id'] or 'N/A'
                print(f"   - Persona {stat['person_id']} (Ext: {external}, Nom: {name[:20]}): {stat['count']} embeddings")
                
                # Mostrar cuantos de cada modelo tiene esta persona
                cursor.execute("""
                    SELECT model_name, COUNT(*) as c 
                    FROM face_embeddings 
                    WHERE person_id = ?
                    GROUP BY model_name
                """, (stat['person_id'],))
                person_models = cursor.fetchall()
                for pm in person_models:
                    print(f"        - {pm['model_name']}: {pm['c']}")
    
    conn.close()

def check_tasks():
    """Verificar tareas en base de datos."""
    print_header("TAREAS EN BASE DE DATOS")
    
    conn = get_db_connection()
    if not conn:
        return
    
    cursor = conn.cursor()
    
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='tasks'")
    if not cursor.fetchone():
        print("[WARN] La tabla 'tasks' no existe")
        conn.close()
        return
    
    cursor.execute("SELECT COUNT(*) FROM tasks")
    total = cursor.fetchone()[0]
    
    if total == 0:
        print("[OK] No hay tareas registradas")
    else:
        print(f"[INFO] Total de tareas: {total}")
        
        cursor.execute("""
            SELECT status, COUNT(*) as count 
            FROM tasks 
            GROUP BY status
        """)
        status_stats = cursor.fetchall()
        
        for stat in status_stats:
            print(f"   - {stat['status']}: {stat['count']}")
    
    conn.close()

def check_faiss():
    """Verificar indices FAISS."""
    print_header("INDICES FAISS")
    
    faiss_dir = os.path.join(os.path.dirname(DB_PATH), 'faiss_indices')
    if os.path.exists(faiss_dir):
        files = os.listdir(faiss_dir)
        faiss_files = [f for f in files if f.endswith('.faiss')]
        mapping_files = [f for f in files if f.endswith('.pkl')]
        
        print(f"[DIR] Directorio: {faiss_dir}")
        print(f"   Archivos FAISS: {len(faiss_files)}")
        print(f"   Archivos de mapeo: {len(mapping_files)}")
        
        if faiss_files:
            print("\n   [INDEX] Indices FAISS por modelo y tipo:")
            
            for modelo in MODELOS_ESPERADOS:
                global_files = [f for f in faiss_files if f.startswith(modelo) and 'global' in f]
                branch_files = [f for f in faiss_files if f.startswith(modelo) and 'branch' in f]
                
                if global_files or branch_files:
                    print(f"\n   [MODEL] {modelo}:")
                    for gf in global_files:
                        size = os.path.getsize(os.path.join(faiss_dir, gf))
                        print(f"      [GLOBAL] {gf} ({size/1024:.2f} KB)")
                    for bf in branch_files:
                        size = os.path.getsize(os.path.join(faiss_dir, bf))
                        print(f"      [LOCAL] {bf} ({size/1024:.2f} KB)")
    else:
        print(f"[WARN] Directorio {faiss_dir} no existe")

def main():
    """Funcion principal."""
    print("\n" + "=" * 40)
    print("   DIAGNÓSTICO COMPLETO DEL SISTEMA")
    print("=" * 40)
    print(f"Fecha y hora: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Base de datos: {DB_PATH}")
    print(f"Modelos activos ({len(MODELOS_ESPERADOS)}): {', '.join(MODELOS_ESPERADOS)}\n")
    
    check_database_file()
    check_branches()
    check_persons()
    check_embeddings()
    check_tasks()
    check_faiss()
    
    print_header("DIAGNÓSTICO COMPLETADO")

if __name__ == '__main__':
    main()