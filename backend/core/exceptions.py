import logging

from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger(__name__)


def api_exception_handler(exc, context):
    """Always return a small JSON error payload for API calls.

    DRF normally returns HTML for unhandled exceptions while DEBUG is enabled.
    That HTML was previously rendered inside the red error box in the frontend.
    """
    response = exception_handler(exc, context)
    if response is not None:
        return response

    request = context.get('request')
    view = context.get('view')
    logger.exception(
        'Unhandled SmartBiz API error on %s %s in %s',
        getattr(request, 'method', '?'),
        getattr(request, 'path', '?'),
        view.__class__.__name__ if view else 'unknown-view',
        exc_info=exc,
    )
    return Response(
        {
            'detail': (
                "Une erreur interne a empêché l'opération. "
                "La transaction a été annulée automatiquement."
            ),
            'code': 'internal_error',
        },
        status=500,
    )
