#!/usr/bin/env python
"""
Script de pruebas para reconocimiento facial en lote.
Procesa una lista de imagenes consultando el indice LOCAL de una sucursal especifica.

Formato de lista interna: (ruta_imagen, branch_id_local)
- branch_id_local: ID de la sucursal cuyo indice LOCAL se consultara
- El sistema buscara SOLO en el indice local de esa sucursal
- Mostrara si la persona esta registrada en esa sucursal o no
"""

import os
import sys
import json
import time
import argparse
import requests
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from config import Config

BASE_URL = "http://localhost:5000"
TIMEOUT = 30
DELAY_BETWEEN_IMAGES = 0.5

# ============================================================================
# LISTA INTERNA DE IMAGENES - MODIFICA AQUI TUS RUTAS
# ============================================================================
# Formato: (ruta_imagen, branch_id_local)
# branch_id_local: ID de la sucursal cuyo indice LOCAL se consultara
IMAGES_LIST = [
    # Will Smith - buscar en indice local de sucursal 7
    (r"C:\Users\iab27\Downloads\willSmith01.jpg", 7),
    (r"C:\Users\iab27\Downloads\willSmith04.jpg", 7),
    (r"C:\Users\iab27\Downloads\willSmith05.jpg", 7),
    
    # Julio Cesar Chavez - buscar en indice local de sucursal 7
    (r"C:\Users\iab27\Downloads\juliocesarChavez01.jpg", 7),
    (r"C:\Users\iab27\Downloads\juliocesarChavez06.jpg", 7),
    (r"C:\Users\iab27\Downloads\juliocesarChavez07.jpg", 7),
    
    # Robbie Margot - buscar en indice local de sucursal 7
    (r"C:\Users\iab27\Downloads\robbieMargot01.jpg", 7),
    (r"C:\Users\iab27\Downloads\robbieMargot08.jpg", 7),
    (r"C:\Users\iab27\Downloads\robbieMargot09.jpg", 7),
]

# ============================================================================
# FUNCIONES
# ============================================================================

def print_header(text):
    print("\n" + "=" * 80)
    print(f" {text}")
    print("=" * 80)

def print_success(text):
    print(f"[OK] {text}")

def print_error(text):
    print(f"[ERROR] {text}")

def print_info(text):
    print(f"[INFO] {text}")

def print_warning(text):
    print(f"[WARN] {text}")

def get_branch_by_id(branch_id):
    """Obtener informacion de una sucursal por su ID."""
    try:
        response = requests.get(f"{BASE_URL}/api/branch")
        if response.status_code == 200:
            branches = response.json().get('branches', [])
            for branch in branches:
                if branch['id'] == branch_id:
                    return branch
        return None
    except Exception as e:
        return None

def list_branches():
    """Listar todas las sucursales disponibles."""
    try:
        response = requests.get(f"{BASE_URL}/api/branch")
        if response.status_code == 200:
            branches = response.json().get('branches', [])
            if branches:
                print("\n[LIST] SUCURSALES DISPONIBLES:")
                print("   ID | Codigo | Nombre")
                print("   " + "-" * 50)
                for branch in branches:
                    print(f"   {branch['id']} | {branch['code']} | {branch['name']}")
            else:
                print_warning("No hay sucursales registradas")
            return branches
    except Exception as e:
        print_error(f"Error: {e}")
        return []

def recognize_face_local_only(image_path, branch_id, threshold=0.4):
    """
    Realizar reconocimiento facial SOLO en el indice LOCAL de la sucursal.
    No consulta el indice global.
    """
    if not os.path.exists(image_path):
        return {'success': False, 'error': 'Archivo no existe', 'image_path': image_path}
    
    try:
        with open(image_path, 'rb') as img:
            files = {'image': img}
            data = {
                'branch_id': str(branch_id),
                'threshold': str(threshold)
            }
            
            response = requests.post(
                f"{BASE_URL}/api/recognize", 
                files=files, 
                data=data, 
                timeout=TIMEOUT
            )
            
            if response.status_code == 200:
                result = response.json()
                return {
                    'success': True,
                    'status_code': response.status_code,
                    'data': result,
                    'image_path': image_path,
                    'branch_id_used': branch_id
                }
            else:
                try:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', response.text)
                except:
                    error_msg = response.text
                return {
                    'success': False, 
                    'error': error_msg, 
                    'image_path': image_path,
                    'status_code': response.status_code
                }
            
    except requests.exceptions.Timeout:
        return {'success': False, 'error': 'Timeout', 'image_path': image_path}
    except requests.exceptions.ConnectionError:
        return {'success': False, 'error': f'No se pudo conectar a {BASE_URL}', 'image_path': image_path}
    except Exception as e:
        return {'success': False, 'error': str(e), 'image_path': image_path}

def process_results(results, branch_ids):
    """Procesar y mostrar resultados - enfocado en el indice LOCAL."""
    stats = {
        'total': len(results),
        'success': 0,
        'failed': 0,
        'found_in_local': 0,
        'not_found_in_local': 0,
        'found_in_global_only': 0,
        'errors': []
    }
    
    # Diccionario para contar personas encontradas en local
    person_counts = {}
    
    print_header("RESULTADOS - BUSQUEDA EN INDICE LOCAL POR SUCURSAL")
    print()
    
    for i, (result, branch_id) in enumerate(zip(results, branch_ids), 1):
        filename = os.path.basename(result.get('image_path', 'desconocida'))
        print(f"[{i}/{len(results)}] {filename}")
        print_info(f"   Consultando indice LOCAL de sucursal ID: {branch_id}")
        
        if not result.get('success'):
            stats['failed'] += 1
            stats['errors'].append({'image': filename, 'error': result.get('error')})
            print_error(f"   Error: {result.get('error')}")
            continue
        
        stats['success'] += 1
        data = result.get('data', {})
        
        # Obtener resultados especificos
        local_result = data.get('local', {})
        global_result = data.get('global', {})
        final_result = data.get('final', {})
        
        local_person = local_result.get('person_id')
        local_score = local_result.get('score', 0)
        global_person = global_result.get('person_id')
        
        if local_person:
            # Encontrado en el indice LOCAL de esta sucursal
            stats['found_in_local'] += 1
            person_counts[local_person] = person_counts.get(local_person, 0) + 1
            
            print_success(f"   ENCONTRADO EN INDICE LOCAL")
            print_info(f"      Persona ID: {local_person}")
            print_info(f"      Score: {local_score:.2%}")
            print_info(f"      Votos locales: {local_result.get('votes_count', 0)}")
            
            if global_person:
                print_info(f"      Tambien encontrado en global (persona {global_person})")
            else:
                print_info(f"      No encontrado en global (coherente)")
        else:
            # No encontrado en el indice LOCAL
            stats['not_found_in_local'] += 1
            
            if global_person:
                stats['found_in_global_only'] += 1
                print_warning(f"   NO ENCONTRADO EN INDICE LOCAL")
                print_info(f"      Pero SI encontrado en GLOBAL (persona {global_person})")
                print_info(f"      Esto significa que la persona existe en el sistema")
                print_info(f"      pero NO esta registrada en esta sucursal")
            else:
                print_warning(f"   NO ENCONTRADO EN INDICE LOCAL")
                print_info(f"      Tampoco encontrado en GLOBAL")
                print_info(f"      La persona no esta registrada en el sistema")
        
        print()
    
    # Resumen
    print_header("RESUMEN DE RESULTADOS - BUSQUEDA EN INDICE LOCAL")
    print_info(f"Total imagenes procesadas: {stats['total']}")
    print_success(f"Peticiones exitosas: {stats['success']}")
    print_error(f"Peticiones fallidas: {stats['failed']}")
    
    if stats['success'] > 0:
        print_success(f"\nENCONTRADOS EN INDICE LOCAL: {stats['found_in_local']} ({stats['found_in_local']/stats['success']*100:.1f}%)")
        print_warning(f"NO ENCONTRADOS EN INDICE LOCAL: {stats['not_found_in_local']} ({stats['not_found_in_local']/stats['success']*100:.1f}%)")
        
        if stats['found_in_global_only'] > 0:
            print_info(f"   De los no encontrados, {stats['found_in_global_only']} estaban en GLOBAL")
    
    # Mostrar conteo por persona (solo las encontradas en local)
    if person_counts:
        print_header("PERSONAS ENCONTRADAS EN INDICE LOCAL")
        for person_id, count in sorted(person_counts.items(), key=lambda x: x[1], reverse=True):
            print_info(f"   - Persona {person_id}: {count} veces")
    
    if stats['errors']:
        print_header("ERRORES")
        for err in stats['errors'][:10]:
            print_error(f"   {err['image']}: {err['error']}")

def run_internal_test(threshold, delay):
    """Ejecutar prueba con lista interna de imagenes."""
    print_header("EJECUTANDO PRUEBA - BUSQUEDA EN INDICE LOCAL")
    print_info(f"Umbral: {threshold}")
    print_info(f"Delay entre imagenes: {delay}s")
    print()
    
    # Validar que las imagenes existen y extraer branch_ids
    valid_items = []
    branch_ids = []
    
    for img_path, branch_id in IMAGES_LIST:
        if os.path.exists(img_path):
            valid_items.append((img_path, branch_id))
            branch_ids.append(branch_id)
        else:
            print_warning(f"Imagen no encontrada: {img_path}")
    
    if not valid_items:
        print_error("No hay imagenes validas para procesar")
        return
    
    print_info(f"Imagenes validas: {len(valid_items)} de {len(IMAGES_LIST)}")
    print()
    
    # Procesar imagenes
    results = []
    start_time = time.time()
    
    for i, (image_path, branch_id) in enumerate(valid_items, 1):
        filename = os.path.basename(image_path)
        print(f"[{i}/{len(valid_items)}] Procesando: {filename}")
        print_info(f"   Consultando indice LOCAL de sucursal ID: {branch_id}")
        
        result = recognize_face_local_only(image_path, branch_id, threshold)
        results.append(result)
        
        # Mostrar resultado rapido
        if result.get('success'):
            data = result.get('data', {})
            local_result = data.get('local', {})
            person = local_result.get('person_id')
            score = local_result.get('score', 0)
            if person:
                print_success(f"   -> ENCONTRADO: Persona {person} (score: {score:.2%})")
            else:
                print_warning(f"   -> NO ENCONTRADO en indice local")
        else:
            print_error(f"   -> Error: {result.get('error')}")
        
        if i < len(valid_items):
            time.sleep(delay)
    
    elapsed_time = time.time() - start_time
    print_info(f"\nTiempo total: {elapsed_time:.2f}s ({elapsed_time/len(valid_items):.2f}s por imagen)")
    
    # Procesar y mostrar resultados
    process_results(results, branch_ids)

def main():
    """Funcion principal."""
    parser = argparse.ArgumentParser(
        description='Reconocimiento facial en lote - Buscar en indice LOCAL de sucursal',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
EJEMPLOS DE USO:
  # Usar lista interna (imagenes definidas en IMAGES_LIST)
  python tests/test_recognize_list.py --internal

  # Con umbral personalizado
  python tests/test_recognize_list.py --internal --threshold 0.5

  # Con delay personalizado
  python tests/test_recognize_list.py --internal --delay 1.0

  # Listar sucursales
  python tests/test_recognize_list.py --list-branches
        """
    )
    
    # Argumentos
    parser.add_argument('--internal', '-i', action='store_true', 
                       help='Usar lista interna de imagenes (definida en IMAGES_LIST)')
    parser.add_argument('--threshold', '-t', type=float, default=0.4,
                       help='Umbral de confianza (0-1, default: 0.4)')
    parser.add_argument('--delay', '-d', type=float, default=0.5,
                       help='Delay entre imagenes (segundos)')
    parser.add_argument('--list-branches', '-l', action='store_true',
                       help='Listar sucursales disponibles')
    parser.add_argument('--url', '-u', default='http://localhost:5000',
                       help='URL del servidor')
    
    args = parser.parse_args()
    
    global BASE_URL
    BASE_URL = args.url
    
    # Modo listar sucursales
    if args.list_branches:
        list_branches()
        return
    
    # Validar que se uso --internal
    if not args.internal:
        parser.print_help()
        print_error("\nUsa --internal para ejecutar con lista interna")
        print_info("Ejemplo: python tests/test_recognize_list.py --internal")
        return
    
    # Verificar servidor
    try:
        response = requests.get(f"{BASE_URL}/health", timeout=2)
        if response.status_code != 200:
            print_error(f"Servidor responde con codigo {response.status_code}")
            return
        print_success("Servidor disponible")
    except:
        print_error(f"No se puede conectar a {BASE_URL}")
        print_info("Ejecutaste 'python app.py' primero?")
        return
    
    # Mostrar info de sucursales
    print_info(f"Modelos activos: {len(Config.FACE_MODELS)}")
    
    # Ejecutar prueba
    run_internal_test(args.threshold, args.delay)

if __name__ == '__main__':
    main()