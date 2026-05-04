# tests/test_recognition_separated.py
"""
Script para probar el reconocimiento con resultados separados (GLOBAL, LOCAL, FINAL)
"""

import os
import sys
import json
import requests

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

BASE_URL = "http://localhost:5000"

def print_section(title):
    print("\n" + "="*80)
    print(f" {title}")
    print("="*80)

def print_result(label, result):
    if result.get('person_id'):
        print(f"   [OK] {label}: Persona {result.get('person_id')} (score: {result.get('score', 0):.2%})")
        print(f"      Votos: {result.get('votes_count', 0)}")
        if result.get('details'):
            print(f"      Detalles por modelo:")
            for model, conf in result.get('details', {}).items():
                print(f"         - {model}: {conf:.2%}")
    else:
        print(f"   [FAIL] {label}: No reconocido")

def test_recognition(image_path, branch_id=7, threshold=0.4):
    """Probar reconocimiento con resultados separados."""
    
    if not os.path.exists(image_path):
        print(f"[ERROR] Imagen no encontrada: {image_path}")
        return
    
    print_section(f"RECONOCIMIENTO: {os.path.basename(image_path)}")
    print(f"   Sucursal: {branch_id}")
    print(f"   Umbral: {threshold}")
    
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
                timeout=30
            )
        
        if response.status_code == 200:
            result = response.json()
            
            print_section("RESULTADOS")
            
            # 1. Resultado GLOBAL
            print("\n[GLOBAL] RESULTADO GLOBAL (solo indice global):")
            print_result("GLOBAL", result.get('global', {}))
            
            # 2. Resultado LOCAL
            print("\n[LOCAL] RESULTADO LOCAL (solo indice de la sucursal):")
            print_result("LOCAL", result.get('local', {}))
            
            # 3. Resultado FINAL
            print("\n[FINAL] RESULTADO FINAL (votacion combinada):")
            print_result("FINAL", result.get('final', {}))
            
            # 4. Resultados por modelo
            print_section("RESULTADOS POR MODELO")
            model_results = result.get('model_results', {})
            
            print(f"\n{'Modelo':<35} {'GLOBAL Persona':<15} {'GLOBAL Conf':<12} {'LOCAL Persona':<15} {'LOCAL Conf':<12}")
            print("-"*90)
            
            for model_name, model_result in model_results.items():
                global_res = model_result.get('global', {})
                local_res = model_result.get('local', {})
                
                global_person = global_res.get('person_id', 'None')
                global_conf = global_res.get('confidence', 0)
                local_person = local_res.get('person_id', 'None')
                local_conf = local_res.get('confidence', 0)
                
                global_conf_str = f"{global_conf:.2%}" if global_conf > 0 else "N/A"
                local_conf_str = f"{local_conf:.2%}" if local_conf > 0 else "N/A"
                
                print(f"{model_name:<35} {str(global_person):<15} {global_conf_str:<12} {str(local_person):<15} {local_conf_str:<12}")
            
            print_section("TIEMPO DE PROCESAMIENTO")
            print(f"   {result.get('processing_time_ms', 0)} ms")
            
        else:
            print(f"[ERROR] Error: {response.status_code}")
            print(response.text)
            
    except Exception as e:
        print(f"[ERROR] Excepcion: {e}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='Probar reconocimiento con resultados separados')
    parser.add_argument('--image', '-i', required=True, help='Ruta de la imagen')
    parser.add_argument('--branch-id', '-b', type=int, default=7, help='ID de sucursal')
    parser.add_argument('--threshold', '-t', type=float, default=0.4, help='Umbral de confianza')
    
    args = parser.parse_args()
    
    test_recognition(args.image, args.branch_id, args.threshold)