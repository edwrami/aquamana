"""Datos de la app Android «Recolectores Aquamaná» (app_recoleccion/). La huella es la del certificado con que se
firma el APK (pública; la llave privada está en Escritorio/SIAA_Archivos/firma_android y no va en git)."""
import os

PAQUETE = "co.aquamana.recolectores"
HUELLAS = [h.strip() for h in os.environ.get(
    "ANDROID_APP_SHA256",
    "E2:EB:09:DC:C1:98:6B:48:2B:4F:99:53:39:C1:A2:BE:D1:61:63:09:41:25:4B:F3:D1:0E:21:67:7C:31:C8:B1").split(",")
    if h.strip()]


def assetlinks(request):
    """Digital Asset Links: Android abre la app a pantalla completa solo si el sitio la reconoce."""
    from django.http import JsonResponse
    return JsonResponse([{"relation": ["delegate_permission/common.handle_all_urls"],
                          "target": {"namespace": "android_app", "package_name": PAQUETE,
                                     "sha256_cert_fingerprints": HUELLAS}}], safe=False)
