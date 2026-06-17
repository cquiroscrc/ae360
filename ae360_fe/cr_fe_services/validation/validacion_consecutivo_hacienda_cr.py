# -*- coding: utf-8 -*-
"""Hacienda CR v4.4 — NumeroConsecutivo (condition 1, all document types)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from odoo import _

from ._base_validacion_hacienda_cr import (
    ErrorValidacionReglasHacienda,
    _hijos_directos_texto,
    _nombre_local,
    mapeo_raiz_a_tipo_documento,
)

if TYPE_CHECKING:
    from lxml.etree import _Element

# 20-digit consecutive: branch(3) + terminal(5) + type(2) + number(10)
# Positions inside 50-char Clave: [21:41]
_POS_CONSECUTIVO_EN_CLAVE = slice(21, 41)


def aplicar_validacion_consecutivo_v44(raiz: _Element) -> None:
    """
    NumeroConsecutivo: condition 1 for all types.
    - Exactly 20 digits.
    - Must match the consecutive embedded in Clave (positions 21–40, note 4.1).
    """
    tipo = mapeo_raiz_a_tipo_documento.get(_nombre_local(raiz))
    if not tipo:
        return

    hijos = _hijos_directos_texto(raiz)
    consecutivo = hijos.get("NumeroConsecutivo", "")

    if not consecutivo:
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «NumeroConsecutivo» is missing (condition 1: mandatory).") % {"doc": tipo}
        )
    if len(consecutivo) != 20 or not consecutivo.isdigit():
        raise ErrorValidacionReglasHacienda(
            _("[%(doc)s] «NumeroConsecutivo» must be exactly 20 digits (received: %(val)r).")
            % {"doc": tipo, "val": consecutivo}
        )

    clave = hijos.get("Clave", "")
    if len(clave) == 50:
        consecutivo_en_clave = clave[_POS_CONSECUTIVO_EN_CLAVE]
        if consecutivo_en_clave != consecutivo:
            raise ErrorValidacionReglasHacienda(
                _(
                    "[%(doc)s] «NumeroConsecutivo» (%(num)s) does not match the consecutive "
                    "embedded in «Clave» at positions 21–40 (%(emb)s)."
                )
                % {"doc": tipo, "num": consecutivo, "emb": consecutivo_en_clave}
            )
