#!/usr/bin/env python
"""
Script para insertar/crear una nueva sucursal en el sistema.
Version actualizada: El ID de la sucursal es definido por el administrador.

El sistema usa ID numerico como llave principal.
El administrador debe especificar el ID al crear la sucursal.
"""

import os
import sys
import json
import argparse
import requests
from datetime import datetime

# Anadir directorio padre al path para importaciones relativas
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

def print_color(text, color='white'):
    """Imprimir texto con color en terminal."""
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

def create_branch_via_api(branch_id, name, code, address=None, metadata=None, base_url="http://localhost:5000"):
    """
    Crear sucursal usando la API REST con ID especifico.
    
    Args:
        branch_id: ID numerico de la sucursal (definido por el administrador)
        name: Nombre de la sucursal
        code: Codigo unico de la sucursal (identificador amigable)
        address: Direccion (opcional)
        metadata: Metadatos adicionales (opcional)
        base_url: URL base de la API
    
    Returns:
        dict: Respuesta de la API
    """
    url = f"{base_url}/api/branch"
    
    payload = {
        "id": branch_id,
        "name": name,
        "code": code
    }
    
    if address:
        payload["address"] = address
    
    if metadata:
        if isinstance(metadata, str):
            try:
                payload["metadata"] = json.loads(metadata)
            except:
                payload["metadata"] = {"description": metadata}
        else:
            payload["metadata"] = metadata
    
    headers = {
        "Content-Type": "application/json"
    }
    
    try:
        print_color(f"[SEND] Enviando peticion a {url}", 'cyan')
        print_color(f"[PAYLOAD] Payload: {json.dumps(payload, indent=2, ensure_ascii=False)}", 'yellow')
        
        response = requests.post(url, json=payload, headers=headers)
        
        if response.status_code == 201:
            data = response.json()
            branch = data.get('branch', {})
            print_color(f"\n[OK] Sucursal creada con ID: {branch.get('id')}", 'green')
            print_color(f"   Codigo: {branch.get('code')}", 'green')
            print_color(f"   Nombre: {branch.get('name')}", 'green')
            return {"success": True, "data": data, "status_code": response.status_code}
        else:
            return {"success": False, "data": response.json(), "status_code": response.status_code}
            
    except requests.exceptions.ConnectionError:
        return {"success": False, "error": f"No se pudo conectar a {base_url}. El servidor esta corriendo?"}
    except Exception as e:
        return {"success": False, "error": str(e)}

def create_branch_direct(branch_id, name, code, address=None, metadata=None):
    """
    Crear sucursal directamente en la base de datos (sin API) con ID especifico.
    """
    try:
        from models.database import db_session, Branch
    except ImportError as e:
        return {"success": False, "error": f"Error importando modelos: {e}"}
    
    try:
        # Verificar si ya existe por ID
        existing_by_id = db_session.query(Branch).filter_by(id=branch_id).first()
        if existing_by_id:
            return {"success": False, "error": f"Ya existe una sucursal con ID {branch_id} (Codigo: {existing_by_id.code})"}
        
        # Verificar si ya existe por codigo
        existing_by_code = db_session.query(Branch).filter_by(code=code).first()
        if existing_by_code:
            return {"success": False, "error": f"Ya existe una sucursal con el codigo '{code}' (ID: {existing_by_code.id})"}
        
        # Crear nueva sucursal con el ID especificado
        branch = Branch(
            id=branch_id,
            name=name,
            code=code,
            address=address,
            extra_data=metadata or {}
        )
        
        db_session.add(branch)
        db_session.commit()
        
        return {
            "success": True, 
            "data": {
                "branch": branch.to_dict(),
                "message": f"Sucursal '{name}' creada exitosamente con ID: {branch_id}"
            }
        }
        
    except Exception as e:
        db_session.rollback()
        return {"success": False, "error": str(e)}
    finally:
        db_session.remove()

def list_branches_via_api(base_url="http://localhost:5000"):
    """Listar sucursales usando la API."""
    url = f"{base_url}/api/branch"
    
    try:
        response = requests.get(url)
        if response.status_code == 200:
            data = response.json()
            branches = data.get('branches', [])
            print_color(f"\n[LIST] SUCURSALES DISPONIBLES:", 'bold')
            print_color("   ID | Codigo | Nombre", 'cyan')
            print_color("   " + "-" * 50, 'cyan')
            for branch in branches:
                print(f"   {branch['id']} | {branch['code']} | {branch['name']}")
            return {"success": True, "data": data}
        else:
            return {"success": False, "data": response.json(), "status_code": response.status_code}
    except Exception as e:
        return {"success": False, "error": str(e)}

def list_branches_direct():
    """Listar sucursales directamente desde la base de datos."""
    try:
        from models.database import db_session, Branch
        
        branches = db_session.query(Branch).all()
        print_color(f"\n[LIST] SUCURSALES DISPONIBLES:", 'bold')
        print_color("   ID | Codigo | Nombre", 'cyan')
        print_color("   " + "-" * 50, 'cyan')
        for branch in branches:
            print(f"   {branch.id} | {branch.code} | {branch.name}")
        return {
            "success": True,
            "data": {
                "branches": [b.to_dict() for b in branches],
                "total": len(branches)
            }
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
    finally:
        db_session.remove()

def get_branch_by_id(branch_id, base_url="http://localhost:5000"):
    """Obtener una sucursal por su ID."""
    try:
        response = requests.get(f"{base_url}/api/branch")
        if response.status_code == 200:
            branches = response.json().get('branches', [])
            for branch in branches:
                if branch['id'] == branch_id:
                    return branch
        return None
    except:
        return None

def main():
    """Funcion principal."""
    parser = argparse.ArgumentParser(
        description="Crear una nueva sucursal en el sistema de reconocimiento facial",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
EJEMPLOS DE USO:
  # Crear sucursal con ID especifico (definido por administrador)
  python tests/insert_branch.py --id 7 --name "Sucursal Centro" --code CENTRO --address "Av. Principal 123"

  # Con metadatos
  python tests/insert_branch.py --id 10 --name "Sucursal Norte" --code NORTE --metadata '{"ciudad":"Monterrey"}'

  # Insercion directa (sin API)
  python tests/insert_branch.py --id 15 --name "Sucursal Sur" --code SUR --direct

  # Listar sucursales (ver IDs)
  python tests/insert_branch.py --list

  # Listar sucursales directamente
  python tests/insert_branch.py --list --direct

  # Ver detalles de una sucursal por ID
  python tests/insert_branch.py --get-id 7
        """
    )
    
    # Argumentos para crear sucursal
    parser.add_argument('--id', '-i', type=int, required=False, 
                       help='ID numerico de la sucursal (definido por el administrador)')
    parser.add_argument('--name', '-n', required=False, help='Nombre de la sucursal')
    parser.add_argument('--code', '-c', required=False, help='Codigo unico de la sucursal')
    parser.add_argument('--address', '-a', help='Direccion de la sucursal (opcional)')
    parser.add_argument('--metadata', '-m', help='Metadatos en formato JSON (opcional)')
    
    # Opciones de modo
    parser.add_argument('--direct', '-d', action='store_true', 
                       help='Insertar directamente en BD (sin usar API)')
    parser.add_argument('--list', '-l', action='store_true',
                       help='Listar sucursales existentes (ver IDs)')
    parser.add_argument('--get-id', '-g', type=int,
                       help='Obtener detalles de una sucursal por su ID')
    parser.add_argument('--url', '-u', default='http://localhost:5000',
                       help='URL base de la API (default: http://localhost:5000)')
    parser.add_argument('--force', '-f', action='store_true',
                       help='Forzar creacion incluso si existe (no recomendado)')
    
    args = parser.parse_args()
    
    # Modo listar sucursales
    if args.list:
        if args.direct:
            result = list_branches_direct()
        else:
            result = list_branches_via_api(args.url)
        
        if not result['success']:
            print_color(f"[ERROR] Error: {result.get('error', 'Desconocido')}", 'red')
        return
    
    # Modo obtener por ID
    if args.get_id:
        print_color(f"\n[SEARCH] Buscando sucursal con ID: {args.get_id}", 'bold')
        if args.direct:
            try:
                from models.database import db_session, Branch
                branch = db_session.query(Branch).filter_by(id=args.get_id).first()
                if branch:
                    print_color(f"\n[OK] Sucursal encontrada:", 'green')
                    print(f"   ID: {branch.id}")
                    print(f"   Codigo: {branch.code}")
                    print(f"   Nombre: {branch.name}")
                    print(f"   Direccion: {branch.address or 'No especificada'}")
                    print(f"   Activa: {'Si' if branch.is_active else 'No'}")
                    if branch.extra_data:
                        print(f"   Metadatos: {branch.extra_data}")
                else:
                    print_color(f"[ERROR] No existe sucursal con ID {args.get_id}", 'red')
                db_session.remove()
            except Exception as e:
                print_color(f"[ERROR] Error: {e}", 'red')
        else:
            branch = get_branch_by_id(args.get_id, args.url)
            if branch:
                print_color(f"\n[OK] Sucursal encontrada:", 'green')
                print(f"   ID: {branch['id']}")
                print(f"   Codigo: {branch['code']}")
                print(f"   Nombre: {branch['name']}")
                print(f"   Direccion: {branch.get('address', 'No especificada')}")
            else:
                print_color(f"[ERROR] No existe sucursal con ID {args.get_id}", 'red')
        return
    
    # Validar argumentos para crear
    if args.id is None:
        parser.print_help()
        print_color("\n[ERROR] Error: Se requiere --id (ID numerico definido por el administrador)", 'red')
        print_color("\n[EXAMPLE] Ejemplo: python tests/insert_branch.py --id 5 --name 'Sucursal Centro' --code CENTRO", 'yellow')
        return
    
    if not args.name or not args.code:
        parser.print_help()
        print_color("\n[ERROR] Error: Se requiere --name y --code", 'red')
        return
    
    print_color("\n[BRANCH] CREANDO NUEVA SUCURSAL", 'bold')
    print_color("=" * 50, 'bold')
    print_color(f"ID: {args.id} (definido por el administrador)", 'cyan')
    print_color(f"Nombre: {args.name}", 'cyan')
    print_color(f"Codigo: {args.code}", 'cyan')
    if args.address:
        print_color(f"Direccion: {args.address}", 'cyan')
    if args.metadata:
        print_color(f"Metadatos: {args.metadata}", 'cyan')
    print()
    
    # Crear sucursal
    if args.direct:
        print_color("[MODE] Modo: Insercion directa en BD", 'yellow')
        result = create_branch_direct(args.id, args.name, args.code, args.address, args.metadata)
    else:
        print_color(f"[MODE] Modo: API ({args.url})", 'yellow')
        result = create_branch_via_api(args.id, args.name, args.code, args.address, args.metadata, args.url)
    
    # Mostrar resultado
    if result['success']:
        print_color("\n[OK] SUCURSAL CREADA EXITOSAMENTE", 'green')
        if 'data' in result:
            data = result['data']
            if 'branch' in data:
                branch = data['branch']
                print_color(f"\n[DETAILS] Detalles:", 'cyan')
                print(f"   ID: {branch.get('id')} (USA ESTE ID PARA REGISTRAR PERSONAS)")
                print(f"   Codigo: {branch.get('code')}")
                print(f"   Nombre: {branch.get('name')}")
                print(f"   Direccion: {branch.get('address', 'No especificada')}")
            elif 'message' in data:
                print(f"\n[MESSAGE] {data.get('message')}")
        
        # Mostrar recordatorio
        print_color("\n[REMINDER] RECORDATORIO:", 'yellow')
        print_color("   Para registrar una persona, usa el ID de esta sucursal (numero)", 'yellow')
        print_color(f"   Ejemplo: branch_id={args.id}", 'yellow')
    else:
        print_color(f"\n[ERROR] ERROR: {result.get('error', 'Desconocido')}", 'red')
        
        if 'data' in result and result['data']:
            error_data = result['data']
            if isinstance(error_data, dict) and 'error' in error_data:
                print_color(f"   {error_data['error'].get('message', error_data['error'])}", 'red')
        
        if not args.direct and 'Connection refused' in str(result.get('error', '')):
            print_color("\n[SUGGESTION] Sugerencia: El servidor esta corriendo?", 'yellow')
            print_color("   Inicia el servidor con: python app.py", 'yellow')
            print_color("   O usa --direct para insercion directa en BD", 'yellow')

if __name__ == '__main__':
    main()