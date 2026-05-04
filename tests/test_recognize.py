#!/usr/bin/env python
"""
Script de pruebas para el endpoint de reconocimiento facial.
Version actualizada para la nueva estructura.
"""

import os
import sys
import json
import time
import argparse
import requests
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

BASE_URL = "http://localhost:5000"

def print_header(text):
    print("\n" + "=" * 70)
    print(f" {text}")
    print("=" * 70)

def print_success(text):
    print(f"[OK] {text}")

def print_error(text):
    print(f"[ERROR] {text}")

def print_info(text):
    print(f"[INFO] {text}")

def print_warning(text):
    print(f"[WARN] {text}")

def print_color(text, color='white'):
    colors = {
        'red': '\033[91m',
        'green': '\033[92m',
        'yellow': '\033[93m',
        'blue': '\033[94m',
        'purple': '\033[95m',
        'cyan': '\033[96m',
        'white': '\033[0m',
        'bold': '\033[1m'
    }
    end_color = '\033[0m'
    print(f"{colors.get(color, colors['white'])}{text}{end_color}")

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
        print_error(f"Error obteniendo sucursal: {e}")
        return None

def list_branches():
    """Listar todas las sucursales disponibles."""
    try:
        response = requests.get(f"{BASE_URL}/api/branch")
        if response.status_code == 200:
            branches = response.json().get('branches', [])
            if branches:
                print_color("\n[LIST] SUCURSALES DISPONIBLES:", 'bold')
                print("   ID | Codigo | Nombre")
                print("   " + "-" * 50)
                for branch in branches:
                    print(f"   {branch['id']} | {branch['code']} | {branch['name']}")
            else:
                print_warning("No hay sucursales registradas")
            return branches
        else:
            print_error(f"Error obteniendo sucursales: {response.text}")
            return []
    except Exception as e:
        print_error(f"Error: {e}")
        return []

def recognize_face(image_path, branch_id, threshold=0.4, async_mode=False):
    """Realizar reconocimiento facial."""
    if not os.path.exists(image_path):
        return {'success': False, 'error': f'La imagen no existe: {image_path}'}
    
    try:
        with open(image_path, 'rb') as img:
            files = {'image': img}
            data = {
                'branch_id': str(branch_id),
                'threshold': str(threshold),
                'async': 'true' if async_mode else 'false'
            }
            
            print_info(f"[SEND] Enviando peticion a {BASE_URL}/api/recognize")
            print_info(f"   Imagen: {image_path}")
            print_info(f"   Sucursal ID: {branch_id}")
            print_info(f"   Umbral: {threshold}")
            
            response = requests.post(f"{BASE_URL}/api/recognize", files=files, data=data)
            
            print_info(f"[STATUS] Status Code: {response.status_code}")
            
            if response.status_code == 200:
                return {
                    'success': True,
                    'status_code': response.status_code,
                    'data': response.json(),
                    'async': async_mode
                }
            else:
                try:
                    error_data = response.json()
                    error_msg = error_data.get('error', {}).get('message', response.text)
                except:
                    error_msg = response.text
                
                return {
                    'success': False,
                    'status_code': response.status_code,
                    'error': error_msg,
                    'data': response.text
                }
            
    except requests.exceptions.ConnectionError:
        return {'success': False, 'error': f'No se pudo conectar a {BASE_URL}'}
    except Exception as e:
        return {'success': False, 'error': str(e)}

def print_recognition_result(result):
    """Imprimir el resultado del reconocimiento."""
    if not result.get('success'):
        print_error(f"Error: {result.get('error', 'Desconocido')}")
        return
    
    data = result.get('data', {})
    
    print_header("RESULTADO DEL RECONOCIMIENTO")
    
    # Resultado GLOBAL
    global_res = data.get('global', {})
    print("\n[GLOBAL] RESULTADO GLOBAL (indice global):")
    if global_res.get('person_id'):
        print_success(f"   Persona: {global_res.get('person_id')}")
        print_info(f"   Score: {global_res.get('score', 0):.2%}")
        print_info(f"   Votos: {global_res.get('votes_count', 0)}")
    else:
        print_warning("   No reconocido")
    
    # Resultado LOCAL
    local_res = data.get('local', {})
    print("\n[LOCAL] RESULTADO LOCAL (sucursal):")
    if local_res.get('person_id'):
        print_success(f"   Persona: {local_res.get('person_id')}")
        print_info(f"   Score: {local_res.get('score', 0):.2%}")
        print_info(f"   Votos: {local_res.get('votes_count', 0)}")
    else:
        print_warning("   No reconocido")
    
    # Resultado FINAL
    final_res = data.get('final', {})
    print("\n[FINAL] RESULTADO FINAL (votacion combinada):")
    if final_res.get('person_id'):
        print_success(f"   Persona: {final_res.get('person_id')}")
        print_info(f"   Score: {final_res.get('score', 0):.2%}")
        print_info(f"   Votos totales: {final_res.get('votes_count', 0)}")
        print_info(f"   Votos locales: {final_res.get('local_votes', 0)}")
        print_info(f"   Votos globales: {final_res.get('global_votes', 0)}")
    else:
        print_warning("   No reconocido")
    
    # Resultados por modelo
    model_results = data.get('model_results', {})
    if model_results:
        print("\n[MODELS] RESULTADOS POR MODELO:")
        print(f"{'Modelo':<35} {'GLOBAL':<20} {'LOCAL':<20}")
        print("-" * 75)
        for model_name, model_res in model_results.items():
            global_res = model_res.get('global', {})
            local_res = model_res.get('local', {})
            global_str = f"{global_res.get('person_id', 'None')} ({global_res.get('confidence', 0):.2%})" if global_res.get('confidence') else "N/A"
            local_str = f"{local_res.get('person_id', 'None')} ({local_res.get('confidence', 0):.2%})" if local_res.get('confidence') else "N/A"
            print(f"{model_name:<35} {global_str:<20} {local_str:<20}")
    
    print_info(f"\n[TIME] Tiempo de procesamiento: {data.get('processing_time_ms', 0)} ms")

def main():
    parser = argparse.ArgumentParser(description='Reconocimiento facial')
    parser.add_argument('--image', '-i', required=True, help='Ruta a la imagen')
    parser.add_argument('--branch-id', '-b', type=int, required=True, help='ID de la sucursal')
    parser.add_argument('--threshold', '-t', type=float, default=0.4, help='Umbral de confianza')
    parser.add_argument('--list-branches', '-l', action='store_true', help='Listar sucursales')
    parser.add_argument('--url', '-u', default='http://localhost:5000', help='URL del servidor')
    
    args = parser.parse_args()
    
    global BASE_URL
    BASE_URL = args.url
    
    if args.list_branches:
        list_branches()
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
        return
    
    # Verificar sucursal
    branch = get_branch_by_id(args.branch_id)
    if not branch:
        print_error(f"No existe sucursal con ID {args.branch_id}")
        print_info("\nSucursales disponibles:")
        list_branches()
        return
    
    print_success(f"Sucursal: {branch['code']} - {branch['name']}")
    
    # Realizar reconocimiento
    result = recognize_face(args.image, args.branch_id, args.threshold)
    print_recognition_result(result)

if __name__ == '__main__':
    main()