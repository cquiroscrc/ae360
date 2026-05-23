# -*- coding: utf-8 -*-
"""Hacienda CR v4.4 — Receptor node (p. 22)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from odoo import _

from ._base_validacion_hacienda_cr import (
    ErrorValidacionReglasHacienda,
    _hijos_directos_por_nombre,
    _hijos_directos_texto,
    _nombre_local,
    _primer_hijo_elemento,
    mapeo_raiz_a_tipo_documento,
)
from .validacion_numero_identificacion_hacienda_cr import validar_numero_por_tipo_identificacion

if TYPE_CHECKING:
    from lxml.etree import _Element

_COND_RECEPTOR: dict[str, int] = {
    "FE": 1,
    "FEE": 2,
    "FEC": 1,
    "TE": 2,
    "NC": 2,
    "ND": 2,
    "REP": 1,
}
_COND_ID_RECEPTOR: dict[str, int] = {
    "FE": 1,
    "FEE": 1,
    "FEC": 1,
    "TE": 2,
    "NC": 2,
    "ND": 2,
    "REP": 1,
}
_COND_NOMBRE_COMERCIAL_RECEPTOR: dict[str, int] = {
    "FE": 3,
    "FEE": 3,
    "FEC": 3,
    "TE": 3,
    "NC": 3,
    "ND": 3,
    "REP": 4,
}
_TIPOS_ID_RECEPTOR_VALIDOS = frozenset({"01", "02", "03", "04", "05", "06"})
_TIPOS_PERMITIDOS_05_RECEPTOR = frozenset({"FE", "TE", "NC", "ND"})


def _validar_referencia_respaldo_para_receptor_05_fe(raiz: _Element) -> None:
    """FE with receptor type 05: at least one InformacionReferencia with non-empty Numero."""
    referencias = _hijos_directos_por_nombre(raiz, "InformacionReferencia")
    if not referencias:
        raise ErrorValidacionReglasHacienda(
            _(
                "[FE] Receptor type 05 requires at least one «InformacionReferencia» node "
                "with supporting document data."
            )
        )
    for referencia in referencias:
        numero = _hijos_directos_texto(referencia).get("Numero", "")
        if numero:
            return
    raise ErrorValidacionReglasHacienda(
        _("[FE] Receptor type 05 requires a non-empty «InformacionReferencia/Numero».")
    )


def _validar_tipo_receptor_05(raiz: _Element, tipo_doc: str, tipo_id: str) -> None:
    if tipo_id != "05":
        return
    if tipo_doc not in _TIPOS_PERMITIDOS_05_RECEPTOR:
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «Receptor/Identificacion/Tipo» code 05 is not allowed for this document type.")
            % {"doc": tipo_doc}
        )
    if tipo_doc == "FE":
        condicion_venta = _hijos_directos_texto(raiz).get("CondicionVenta", "")
        if condicion_venta != "12":
            raise ErrorValidacionReglasHacienda(
                _(
                    "[FE] «Receptor/Identificacion/Tipo» code 05 requires «CondicionVenta» = '12' "
                    "(sale of non-nationalized goods)."
                )
            )
        _validar_referencia_respaldo_para_receptor_05_fe(raiz)


def _validar_nombre_comercial_receptor(hijos_receptor: dict[str, str], tipo_doc: str) -> None:
    cond = _COND_NOMBRE_COMERCIAL_RECEPTOR[tipo_doc]
    presente = "NombreComercial" in hijos_receptor
    if cond == 4 and presente:
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «Receptor/NombreComercial» must not be present (condition 4: not applicable).")
            % {"doc": tipo_doc}
        )
    if cond == 3 and presente:
        nombre = hijos_receptor.get("NombreComercial", "")
        if not (3 <= len(nombre) <= 80):
            raise ErrorValidacionReglasHacienda(
                _("[%(doc)s] «Receptor/NombreComercial» must be between 3 and 80 characters.")
                % {"doc": tipo_doc}
            )


def aplicar_validacion_receptor_v44(raiz: _Element) -> None:
    """Validates Receptor, Nombre, Identificacion/Tipo+Numero per document condition table."""
    tipo_doc = mapeo_raiz_a_tipo_documento.get(_nombre_local(raiz))
    if not tipo_doc:
        return

    receptor = _primer_hijo_elemento(raiz, "Receptor")
    cond_receptor = _COND_RECEPTOR[tipo_doc]
    if cond_receptor == 1 and receptor is None:
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «Receptor» node is missing (condition 1: mandatory).") % {"doc": tipo_doc}
        )
    if receptor is None:
        return

    hijos = _hijos_directos_texto(receptor)
    nombre = hijos.get("Nombre", "")
    if not nombre:
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «Receptor/Nombre» is missing (condition 1: mandatory).") % {"doc": tipo_doc}
        )
    if not (3 <= len(nombre) <= 100):
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «Receptor/Nombre» must be between 3 and 100 characters.") % {"doc": tipo_doc}
        )

    cond_id = _COND_ID_RECEPTOR[tipo_doc]
    nodo_id = _primer_hijo_elemento(receptor, "Identificacion")
    if cond_id == 1 and nodo_id is None:
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «Receptor/Identificacion» is missing (condition 1: mandatory).") % {"doc": tipo_doc}
        )
    if nodo_id is not None:
        hijos_id = _hijos_directos_texto(nodo_id)
        tipo_id = hijos_id.get("Tipo", "")
        if not tipo_id:
            raise ErrorValidacionReglasHacienda(
                _("[%(doc)s] «Receptor/Identificacion/Tipo» is missing.") % {"doc": tipo_doc}
            )
        if len(tipo_id) != 2 or tipo_id not in _TIPOS_ID_RECEPTOR_VALIDOS:
            raise ErrorValidacionReglasHacienda(
                _("[%(doc)s] «Receptor/Identificacion/Tipo» is invalid: %(val)r.") % {"doc": tipo_doc, "val": tipo_id}
            )
        _validar_tipo_receptor_05(raiz, tipo_doc, tipo_id)

        numero = hijos_id.get("Numero", "")
        validar_numero_por_tipo_identificacion(numero, tipo_id, tipo_doc, prefijo_campo="Receptor")

    _validar_nombre_comercial_receptor(hijos, tipo_doc)
