# -*- coding: utf-8 -*-
"""Firma XML enveloped (RSA-SHA256) con certificado .p12."""

from __future__ import annotations

import base64
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, pkcs12


class XMLSigner:
    """Carga p12 y firma el documento con ``signxml`` (instalar dependencia)."""

    def __init__(self, clave_privada_pem: bytes, certificado_pem: bytes) -> None:
        self._clave_pem = clave_privada_pem
        self._cert_pem = certificado_pem

    @classmethod
    def from_p12_bytes(cls, p12_bytes: bytes, pin: str | None) -> XMLSigner:
        pin_bytes = (pin or "").encode("utf-8")
        clave_privada, certificado, _adicional = pkcs12.load_key_and_certificates(
            p12_bytes,
            pin_bytes,
            default_backend(),
        )
        if clave_privada is None or certificado is None:
            raise ValueError("No se pudo leer la clave o el certificado del archivo p12.")
        clave_pem = clave_privada.private_bytes(
            Encoding.PEM,
            PrivateFormat.PKCS8,
            NoEncryption(),
        )
        cert_pem = certificado.public_bytes(Encoding.PEM)
        return cls(clave_pem, cert_pem)

    def firmar(self, xml_bytes: bytes) -> bytes:
        try:
            from lxml import etree
            from signxml import XMLSigner as SignxmlSigner
            from signxml import methods
        except ImportError as exc:
            raise ImportError(
                "Instale los paquetes Python 'signxml' y 'lxml' en el entorno de Odoo "
                "(declarados en external_dependencies del módulo ae360_fe)."
            ) from exc

        raiz = etree.fromstring(xml_bytes)
        firmador = SignxmlSigner(
            method=methods.enveloped,
            signature_algorithm="rsa-sha256",
            digest_algorithm="sha256",
        )
        firmado = firmador.sign(raiz, key=self._clave_pem, cert=self._cert_pem)
        return etree.tostring(
            firmado,
            xml_declaration=True,
            encoding="UTF-8",
            pretty_print=False,
        )

    @staticmethod
    def a_base64(xml_bytes: bytes) -> str:
        return base64.b64encode(xml_bytes).decode("ascii")
