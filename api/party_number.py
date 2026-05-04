"""
Endpoint para consultar miembros del programa de lealtad en Oracle CRM.
"""

import logging
import requests
from flask import Blueprint, jsonify

from utils.error_handler import handle_errors, NotFoundError, ValidationError
from utils.logger_config import get_request_id

logger = logging.getLogger(__name__)
loy_member_bp = Blueprint('loy_member', __name__)

ORACLE_BASE_URL = "https://eioq.fa.us2.oraclecloud.com/crmRestApi/resources/latest/loyMembers"
ORACLE_AUTH = ("manager", "M@nag3r02") 


def _fetch_member(member_number: str) -> dict:
    """
    Realiza la petición GET al endpoint de Oracle CRM.

    Args:
        member_number: Número de miembro a consultar

    Returns:
        Datos del miembro como dict

    Raises:
        NotFoundError: Si el miembro no existe (404)
        ValidationError: Si la respuesta no contiene datos esperados
    """
    url = f"{ORACLE_BASE_URL}/{member_number}"

    try:
        response = requests.get(
            url,
            auth=ORACLE_AUTH,
            headers={"Accept": "application/json"},
            timeout=10,
        )

        if response.status_code == 404:
            raise NotFoundError(f"Miembro no encontrado: {member_number}")

        response.raise_for_status()
        return response.json()

    except NotFoundError:
        raise
    except requests.exceptions.Timeout:
        logger.error("Timeout al consultar Oracle CRM", extra={'member_number': member_number})
        raise ValidationError("Tiempo de espera agotado al conectar con Oracle CRM")
    except requests.exceptions.ConnectionError:
        logger.error("Error de conexión con Oracle CRM", extra={'member_number': member_number})
        raise ValidationError("No se pudo conectar con Oracle CRM")
    except requests.exceptions.RequestException as e:
        logger.error("Error inesperado al consultar Oracle CRM", extra={
            'member_number': member_number,
            'error': str(e)
        })
        raise ValidationError(f"Error al consultar Oracle CRM: {str(e)}")


@loy_member_bp.route('/<member_number>', methods=['GET'])
@handle_errors
def get_party_number(member_number: str):
    """
    Obtener el PartyNumber de un miembro del programa de lealtad.

    Args:
        member_number: Número de miembro a consultar (ej. 0000458904)

    Returns:
        PartyNumber del miembro
    """
    request_id = get_request_id()

    data = _fetch_member(member_number)

    party_number = data.get("PartyNumber")
    member_name = data.get("MemberName")

    if not party_number:
        raise NotFoundError(f"PartyNumber no encontrado para el miembro: {member_number}")

    logger.info("PartyNumber consultado exitosamente", extra={
        'request_id': request_id,
        'member_number': member_number,
        'party_number': party_number,
        'member_name': member_name
    })

    return jsonify({        
        'party_number': party_number
    })