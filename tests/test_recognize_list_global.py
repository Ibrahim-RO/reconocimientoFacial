#!/usr/bin/env python
"""
Script de pruebas para reconocimiento facial en lote.
Procesa una lista de imágenes consultando SOLO el índice GLOBAL.

IMPORTANTE: Usa una sucursal EXISTENTE (como branch_id=7) para la petición,
pero el resultado se toma solo de la parte GLOBAL de la respuesta.
"""

import os
import sys
import json
import time
import argparse
import requests
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from config import Config

BASE_URL = "http://localhost:5000"
TIMEOUT = 30
DELAY_BETWEEN_IMAGES = 0.5

# ============================================================================
# LISTA INTERNA DE IMAGENES - MODIFICA AQUI TUS RUTAS
# ============================================================================
# Formato: (ruta_imagen, branch_id_existente)
# El branch_id debe ser una sucursal que EXISTE en tu sistema
IMAGES_LIST = [
    # Will Smith
    (r"C:\Users\iab27\Downloads\willSmith01.jpg", 7),
    (r"C:\Users\iab27\Downloads\willSmith04.jpg", 7),
    (r"C:\Users\iab27\Downloads\willSmith05.jpg", 7),
    
    # Julio Cesar Chavez
    (r"C:\Users\iab27\Downloads\juliocesarChavez01.jpg", 7),
    (r"C:\Users\iab27\Downloads\juliocesarChavez06.jpg", 7),
    (r"C:\Users\iab27\Downloads\juliocesarChavez07.jpg", 7),
    
    # Robbie Margot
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

def get_existing_branch_id():
    """Obtener un ID de sucursal existente."""
    try:
        response = requests.get(f"{BASE_URL}/api/branch")
        if response.status_code == 200:
            branches = response.json().get('branches', [])
            if branches:
                return branches[0]['id']
    except:
        pass
    return None

def recognize_face_global_only(image_path, branch_id, threshold=0.4):
    """
    Realizar reconocimiento facial y extraer SOLO el resultado GLOBAL.
    """
    if not os.path.exists(image_path):
        return {'success': False, 'error': 'Archivo no existe', 'image_path': image_path}
    
    try:
        with open(image_path, 'rb') as img:
            files = {'image': img}
            data = {
                'branch_id': 'global',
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
                # Extraer solo la parte GLOBAL
                global_result = result.get('global', {})
                return {
                    'success': True,
                    'image_path': image_path,
                    'global': global_result,
                    'original_response': result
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
                    'image_path': image_path
                }
            
    except requests.exceptions.Timeout:
        return {'success': False, 'error': 'Timeout', 'image_path': image_path}
    except requests.exceptions.ConnectionError:
        return {'success': False, 'error': f'No se pudo conectar a {BASE_URL}', 'image_path': image_path}
    except Exception as e:
        return {'success': False, 'error': str(e), 'image_path': image_path}

def process_results(results):
    """Procesar y mostrar resultados - enfocado en el indice GLOBAL."""
    stats = {
        'total': len(results),
        'success': 0,
        'failed': 0,
        'found_in_global': 0,
        'not_found': 0,
        'errors': []
    }
    
    # Diccionario para contar personas encontradas
    person_counts = {}
    
    print_header("RESULTADOS - BUSQUEDA EN INDICE GLOBAL")
    print()
    
    for i, result in enumerate(results, 1):
        filename = os.path.basename(result.get('image_path', 'desconocida'))
        print(f"[{i}/{len(results)}] {filename}")
        
        if not result.get('success'):
            stats['failed'] += 1
            stats['errors'].append({'image': filename, 'error': result.get('error')})
            print_error(f"   Error: {result.get('error')}")
            continue
        
        stats['success'] += 1
        global_result = result.get('global', {})
        
        person_id = global_result.get('person_id')
        external_id = global_result.get('external_id')
        score = global_result.get('score', 0)
        
        if person_id:
            stats['found_in_global'] += 1
            person_counts[external_id] = person_counts.get(external_id, 0) + 1
            
            print_success(f"   ENCONTRADO EN GLOBAL")
            print_info(f"      Persona ID interna: {person_id}")
            print_info(f"      External ID: {external_id}")
            print_info(f"      Score: {score:.2%}")
            print_info(f"      Votos: {global_result.get('votes_count', 0)}")
        else:
            stats['not_found'] += 1
            print_warning(f"   NO ENCONTRADO EN SISTEMA")
        
        print()
    
    # Resumen
    print_header("RESUMEN DE RESULTADOS - BUSQUEDA EN INDICE GLOBAL")
    print_info(f"Total imagenes procesadas: {stats['total']}")
    print_success(f"Peticiones exitosas: {stats['success']}")
    print_error(f"Peticiones fallidas: {stats['failed']}")
    
    if stats['success'] > 0:
        print_success(f"\nENCONTRADOS EN GLOBAL: {stats['found_in_global']} ({stats['found_in_global']/stats['success']*100:.1f}%)")
        print_warning(f"NO ENCONTRADOS: {stats['not_found']} ({stats['not_found']/stats['success']*100:.1f}%)")
    
    # Mostrar conteo por persona
    if person_counts:
        print_header("PERSONAS ENCONTRADAS")
        for external_id, count in sorted(person_counts.items(), key=lambda x: x[1], reverse=True):
            print_info(f"   - External ID {external_id}: {count} veces")
    
    if stats['errors']:
        print_header("ERRORES")
        for err in stats['errors'][:10]:
            print_error(f"   {err['image']}: {err['error']}")
    
    return stats

def run_global_test(threshold, delay):
    """Ejecutar prueba con lista interna de imagenes (solo global)."""
    print_header("EJECUTANDO PRUEBA - BUSQUEDA EN INDICE GLOBAL")
    print_info(f"Umbral: {threshold}")
    print_info(f"Delay entre imagenes: {delay}s")
    print()
    
    # Validar que las imagenes existen
    valid_items = []
    for img_path, branch_id in IMAGES_LIST:
        if os.path.exists(img_path):
            valid_items.append((img_path, branch_id))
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
        
        result = recognize_face_global_only(image_path, branch_id, threshold)
        results.append(result)
        
        # Mostrar resultado rapido
        if result.get('success'):
            global_result = result.get('global', {})
            external_id = global_result.get('external_id')
            score = global_result.get('score', 0)
            if external_id:
                print_success(f"   -> ENCONTRADO: External ID {external_id} (score: {score:.2%})")
            else:
                print_warning(f"   -> NO ENCONTRADO en sistema")
        else:
            print_error(f"   -> Error: {result.get('error')}")
        
        if i < len(valid_items):
            time.sleep(delay)
    
    elapsed_time = time.time() - start_time
    print_info(f"\nTiempo total: {elapsed_time:.2f}s ({elapsed_time/len(valid_items):.2f}s por imagen)")
    
    # Procesar y mostrar resultados
    process_results(results)

def main():
    """Funcion principal."""
    parser = argparse.ArgumentParser(
        description='Reconocimiento facial en lote - Buscar en indice GLOBAL',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
EJEMPLOS DE USO:
  # Usar lista interna (imagenes definidas en IMAGES_LIST)
  python tests/test_recognize_list_global.py

  # Con umbral personalizado
  python tests/test_recognize_list_global.py --threshold 0.5

  # Con delay personalizado
  python tests/test_recognize_list_global.py --delay 1.0
        """
    )
    
    # Argumentos
    parser.add_argument('--threshold', '-t', type=float, default=0.4,
                       help='Umbral de confianza (0-1, default: 0.4)')
    parser.add_argument('--delay', '-d', type=float, default=0.5,
                       help='Delay entre imagenes (segundos)')
    parser.add_argument('--url', '-u', default='http://localhost:5000',
                       help='URL del servidor')
    
    args = parser.parse_args()
    
    global BASE_URL
    BASE_URL = args.url
    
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
    
    # Verificar que exista al menos una sucursal
    branch_id = get_existing_branch_id()
    if not branch_id:
        print_error("No hay sucursales registradas. Crea una primero.")
        print_info("Ejecuta: python tests/insert_branch.py --id 7 --name Centro --code CENTRO")
        return
    
    print_info(f"Sucursal existente encontrada: ID {branch_id}")
    print_info(f"Modelos activos: {len(Config.FACE_MODELS)}")
    
    # Ejecutar prueba
    run_global_test(args.threshold, args.delay)

if __name__ == '__main__':
    main()