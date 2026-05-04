"""
Endpoint para consultar recomendaciones de cliente desde Oracle Integration Cloud.
Utiliza el PartyNumber obtenido del servicio de miembros de lealtad.
"""

import logging
import requests
from flask import Blueprint, jsonify

from api.party_number import _fetch_member
from utils.error_handler import handle_errors, NotFoundError, ValidationError
from utils.logger_config import get_request_id

logger = logging.getLogger(__name__)
recommendations_bp = Blueprint('recommendations', __name__)

OIC_BASE_URL = (
    "https://grg-oic-dev-toksopc-px.integration.us-phoenix-1.ocp.oraclecloud.com"
    "/ic/api/integration/v2/flows/rest/project/UNITY_CUSTOMER_360"
    "/VIEW_360_TOKS_RECOMMEN/1.0/Recommendations"
)
OIC_AUTH = ("OICINST-DEV_BASICAUTH", "0b7e6534-14ca-4d6d-9cdb-db58a490ea6c")


def _fetch_recommendations(party_number: str) -> dict:
    """
    Realiza la petición GET al endpoint de recomendaciones en Oracle Integration Cloud.

    Args:
        party_number: PartyNumber del miembro a consultar

    Returns:
        Datos de recomendaciones como dict

    Raises:
        NotFoundError: Si no se encuentran recomendaciones (404)
        ValidationError: Si ocurre un error de conexión o inesperado
    """
    url = f"{OIC_BASE_URL}/{party_number}"

    try:
        response = requests.get(
            url,
            auth=OIC_AUTH,
            headers={"Accept": "application/json"},
            timeout=10,
        )

        if response.status_code == 404:
            raise NotFoundError(f"Recomendaciones no encontradas para PartyNumber: {party_number}")

        response.raise_for_status()
        return response.json()

    except NotFoundError:
        raise
    except requests.exceptions.Timeout:
        logger.error("Timeout al consultar OIC Recommendations", extra={'party_number': party_number})
        raise ValidationError("Tiempo de espera agotado al conectar con Oracle Integration Cloud")
    except requests.exceptions.ConnectionError:
        logger.error("Error de conexión con OIC Recommendations", extra={'party_number': party_number})
        raise ValidationError("No se pudo conectar con Oracle Integration Cloud")
    except requests.exceptions.RequestException as e:
        logger.error("Error inesperado al consultar OIC Recommendations", extra={
            'party_number': party_number,
            'error': str(e)
        })
        raise ValidationError(f"Error al consultar recomendaciones: {str(e)}")


@recommendations_bp.route('/<member_number>', methods=['GET'])
@handle_errors
def get_recommendations(member_number: str):
    """
    Obtener recomendaciones de un miembro usando su número de miembro.
    Internamente obtiene el PartyNumber del servicio de lealtad y lo usa
    para consultar las recomendaciones en Oracle Integration Cloud.

    Args:
        member_number: Número de miembro (ej. 0000458904)

    Returns:
        Recomendaciones del cliente
    """
    request_id = get_request_id()

    # Paso 1: Obtener PartyNumber desde el servicio de lealtad
    member_data = _fetch_member(member_number)

    # party_number = member_data.get("PartyNumber")
    # if not party_number:
    #     raise NotFoundError(f"PartyNumber no encontrado para el miembro: {member_number}")

    # logger.info("PartyNumber obtenido, consultando recomendaciones", extra={
    #     'request_id': request_id,
    #     'member_number': member_number,
    #     'party_number': party_number,
    # })
    
    party_number = 140583

    # Paso 2: Consultar recomendaciones usando el PartyNumber
    recommendations = _fetch_recommendations(party_number)

    logger.info("Recomendaciones consultadas exitosamente", extra={
        'request_id': request_id,
        'member_number': member_number,
        'party_number': party_number,
    })

    return jsonify({
        'success': True,
        'member_number': member_number,
        'party_number': party_number,
        'recommendations': recommendations,
    })