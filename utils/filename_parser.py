"""
Utilidad para parsear nombres de archivo y extraer información estructurada.
Soporta formatos como: ID_DOCUMENTO_NOMBRE_APELLIDO_FECHA.jpg
"""

import re
import logging
from typing import Dict, Any, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

def parse_filename(filename: str) -> Dict[str, Any]:
    """
    Parsear nombre de archivo para extraer información estructurada.
    
    Formatos soportados:
    - {id}_{documento}_{nombre}_{apellido}_{fecha}.jpg
    - {id}_{documento}_{nombre}_{apellido}.jpg
    - {id}_{documento}.jpg
    - Cualquier combinación con guiones bajos
    
    Args:
        filename: Nombre del archivo (sin ruta)
    
    Returns:
        Diccionario con campos extraídos
    """
    result = {
        'original_filename': filename,
        'parsed': False
    }
    
    # Eliminar extensión
    base_name = filename.rsplit('.', 1)[0] if '.' in filename else filename
    
    # Dividir por guiones bajos
    parts = base_name.split('_')
    
    if len(parts) >= 2:
        result['parsed'] = True
        
        # Primer parte suele ser ID
        result['parsed_id'] = parts[0]
        
        # Segunda parte puede ser documento
        if len(parts) >= 2:
            result['parsed_document'] = parts[1]
        
        # Tercera parte puede ser nombre
        if len(parts) >= 3:
            result['parsed_first_name'] = parts[2]
        
        # Cuarta parte puede ser apellido
        if len(parts) >= 4:
            result['parsed_last_name'] = parts[3]
        
        # Quinta parte puede ser fecha
        if len(parts) >= 5:
            date_str = parts[4]
            # Intentar parsear fecha en formato YYYYMMDD o DDMMYYYY
            try:
                if len(date_str) == 8:
                    # Intentar YYYYMMDD
                    year = int(date_str[0:4])
                    month = int(date_str[4:6])
                    day = int(date_str[6:8])
                    if 1900 <= year <= 2100 and 1 <= month <= 12 and 1 <= day <= 31:
                        result['parsed_date'] = f"{year:04d}-{month:02d}-{day:02d}"
                    else:
                        # Intentar DDMMYYYY
                        day = int(date_str[0:2])
                        month = int(date_str[2:4])
                        year = int(date_str[4:8])
                        if 1900 <= year <= 2100 and 1 <= month <= 12 and 1 <= day <= 31:
                            result['parsed_date'] = f"{year:04d}-{month:02d}-{day:02d}"
            except (ValueError, IndexError):
                pass
    
    # Buscar patrones de fecha en el nombre completo
    date_patterns = [
        (r'(\d{4})-(\d{2})-(\d{2})', 'YYYY-MM-DD'),
        (r'(\d{2})-(\d{2})-(\d{4})', 'DD-MM-YYYY'),
        (r'(\d{8})', 'YYYYMMDD'),
        (r'(\d{2})(\d{2})(\d{4})', 'DDMMYYYY')
    ]
    
    for pattern, format_name in date_patterns:
        match = re.search(pattern, base_name)
        if match:
            try:
                if format_name == 'YYYY-MM-DD':
                    year, month, day = match.groups()
                elif format_name == 'DD-MM-YYYY':
                    day, month, year = match.groups()
                elif format_name == 'YYYYMMDD':
                    date_str = match.group(1)
                    year = date_str[0:4]
                    month = date_str[4:6]
                    day = date_str[6:8]
                elif format_name == 'DDMMYYYY':
                    date_str = match.group(1)
                    day = date_str[0:2]
                    month = date_str[2:4]
                    year = date_str[4:8]
                
                result['detected_date'] = f"{year}-{month}-{day}"
                result['date_format'] = format_name
                break
            except (ValueError, IndexError):
                pass
    
    # Buscar números de documento (patrones comunes)
    doc_patterns = [
        r'\b\d{7,8}\b',  # 7-8 dígitos (DNI)
        r'\b\d{1,2}\.\d{3}\.\d{3}\b',  # Formato con puntos
        r'\b[A-Z]{1,2}\d{6,8}\b'  # Letras + números (pasaporte)
    ]
    
    for pattern in doc_patterns:
        match = re.search(pattern, base_name)
        if match:
            result['detected_document'] = match.group(0)
            break
    
    # Buscar nombres (palabras con mayúscula inicial)
    name_parts = re.findall(r'[A-Z][a-záéíóúñ]+', base_name)
    if len(name_parts) >= 2:
        result['detected_names'] = name_parts
    
    logger.debug(f"Nombre parseado: {filename} -> {result}")
    
    return result

def extract_person_info_from_filename(filename: str) -> Dict[str, Any]:
    """
    Extraer información de persona específica del nombre de archivo.
    
    Args:
        filename: Nombre del archivo
    
    Returns:
        Diccionario con campos de persona
    """
    parsed = parse_filename(filename)
    
    person_info = {}
    
    # Mapear campos parseados a campos de persona
    if 'parsed_id' in parsed:
        person_info['external_id'] = parsed['parsed_id']
    
    if 'parsed_document' in parsed:
        person_info['document_number'] = parsed['parsed_document']
    elif 'detected_document' in parsed:
        person_info['document_number'] = parsed['detected_document']
    
    if 'parsed_first_name' in parsed:
        person_info['first_name'] = parsed['parsed_first_name']
    
    if 'parsed_last_name' in parsed:
        person_info['last_name'] = parsed['parsed_last_name']
    
    if 'parsed_date' in parsed or 'detected_date' in parsed:
        person_info['birth_date'] = parsed.get('parsed_date') or parsed.get('detected_date')
    
    return person_info

