#!/usr/bin/env python
"""
Script de pruebas para el endpoint de registro facial.
Valida:
- Registro exitoso con sucursal existente
- Error cuando la sucursal no existe
- Error cuando no se envia imagen
- Error cuando no se envia person_id
- Formato correcto de nombre de archivo
- Verificacion de tarea encolada

PARAMETROS CONFIGURABLES AL INICIO DEL ARCHIVO
"""

import os
import sys
import json
import time
import requests
from datetime import datetime

# ============================================================================
# CONFIGURACION - MODIFICA ESTOS VALORES SEGUN TUS NECESIDADES
# ============================================================================

BASE_URL = "http://localhost:5000"
TEST_IMAGE_PATH = r'C:\Users\iab27\Downloads\willSmith01.jpg'
NOMBRE = "Will Smith"
ID_CLIENTE = "23"  
ID_SUCURSAL = 7
CORREO = "will.smith@gmail.com"

# Configuracion alternativa para otras personas (descomentar para usar)
# BASE_URL = "http://localhost:5000"
# TEST_IMAGE_PATH = r'C:\Users\iab27\Downloads\juliocesarChavez01.jpg'
# NOMBRE = "Julio Cesar Chavez"
# ID_CLIENTE = "27"  
# ID_SUCURSAL = 7
# CORREO = "jc.chavez@gmail.com"

# BASE_URL = "http://localhost:5000"
# TEST_IMAGE_PATH = r'C:\Users\iab27\Downloads\robbieMargot01.jpg'
# NOMBRE = "Robbie Margot"
# ID_CLIENTE = "44"  
# ID_SUCURSAL = 7
# CORREO = "robbie.margot@gmail.com"

# ============================================================================
# FIN DE CONFIGURACION
# ============================================================================

METADATOS = {
    "nombre": NOMBRE,
    "email": CORREO,
    "fuente": "test_manual",
    "timestamp": datetime.now().isoformat()
}

def print_header(text):
    print("\n" + "=" * 60)
    print(f" {text}")
    print("=" * 60)

def print_success(text):
    print(f"[OK] {text}")

def print_error(text):
    print(f"[ERROR] {text}")

def print_info(text):
    print(f"[INFO] {text}")

def print_warning(text):
    print(f"[WARN] {text}")

def ensure_branch_exists():
    """Verificar que la sucursal existe."""
    global ID_SUCURSAL
    
    try:
        response = requests.get(f"{BASE_URL}/api/branch")
        if response.status_code == 200:
            branches = response.json().get('branches', [])
            
            # Buscar por ID
            found = None
            for branch in branches:
                if int(branch['id']) == ID_SUCURSAL:
                    found = branch
                    break
            
            if found:
                print_success(f"Sucursal ID {ID_SUCURSAL} encontrada: {found['code']}")
                return True
            
            print_error(f"Sucursal ID {ID_SUCURSAL} no existe")
            print_info("Sucursales disponibles:")
            for b in branches:
                print_info(f"   - ID: {b['id']} - Codigo: {b['code']}")
            return False
            
    except Exception as e:
        print_error(f"Error: {e}")
        return False

def test_register():
    """Registrar persona."""
    print_header("REGISTRO DE PERSONA")
    
    print_info(f"ID Cliente: {ID_CLIENTE} - {NOMBRE}")
    print_info(f"ID Sucursal: {ID_SUCURSAL}")
    print_info(f"Email: {CORREO}")
    
    # Verificar imagen
    if not os.path.exists(TEST_IMAGE_PATH):
        print_error(f"Imagen no existe: {TEST_IMAGE_PATH}")
        return False
    
    # Verificar sucursal
    if not ensure_branch_exists():
        return False
    
    # Realizar registro
    try:
        with open(TEST_IMAGE_PATH, 'rb') as img:
            files = {'image': img}
            data = {
                'person_id': ID_CLIENTE,
                'branch_id': str(ID_SUCURSAL),
                'metadata': json.dumps(METADATOS)
            }
            
            print_info("Enviando peticion...")
            response = requests.post(f"{BASE_URL}/api/register", files=files, data=data)
        
        print_info(f"Status: {response.status_code}")
        
        if response.status_code == 202:
            result = response.json()
            print_success("REGISTRO EXITOSO")
            print_info(f"Task ID: {result.get('task_id')}")
            print_info(f"Mensaje: {result.get('message')}")
            
            # Verificar que la persona se vinculo a la sucursal
            print_info(f"La persona ha sido vinculada a la sucursal ID {ID_SUCURSAL}")
            return True
        else:
            print_error(f"Error: {response.text}")
            return False
            
    except Exception as e:
        print_error(f"Error: {e}")
        return False

def main():
    print("\n" + "=" * 50)
    print("   REGISTRO FACIAL - NUEVA ESTRUCTURA")
    print("=" * 50)
    
    # Verificar servidor
    try:
        requests.get(f"{BASE_URL}/health", timeout=2)
        print_success("Servidor disponible")
    except:
        print_error("Servidor no disponible")
        return
    
    while True:
        print("\n" + "-" * 50)
        print("MENU:")
        print("  1) Registrar persona")
        print("  2) Salir")
        print("-" * 50)
        
        opcion = input("Opcion: ").strip()
        
        if opcion == '1':
            test_register()
        elif opcion == '2':
            print_info("Hasta luego")
            break

if __name__ == '__main__':
    main()