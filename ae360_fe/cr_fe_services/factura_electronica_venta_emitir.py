# -*- coding: utf-8 -*-
"""Emisión automática FE v4.4: factura (01), nota débito (02), nota crédito (03) + Hacienda."""

from __future__ import annotations

import base64
import logging
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from odoo import _, fields
from odoo.exceptions import UserError

from .decimal_hacienda_cr import formato_monto_xml_cr
from .hacienda_client import HaciendaClient
from .key_generator import KeyGenerator
from .xml_signer import XMLSigner

_logger = logging.getLogger(__name__)

_ZONA_CR = ZoneInfo("America/Costa_Rica")

_CONFIG_TIPO_COMPROBANTE: dict[str, dict[str, Any]] = {
    "01": {
        "etiqueta_raiz": "FacturaElectronica",
        "namespace": "https://cdn.comprobanteselectronicos.go.cr/xml-schemas/v4.4/facturaElectronica",
        "etiqueta_resumen": "ResumenFactura",
        "requiere_referencia": False,
        "actividad_emisor_obligatoria": True,
    },
    "02": {
        "etiqueta_raiz": "NotaDebitoElectronica",
        "namespace": "https://cdn.comprobanteselectronicos.go.cr/xml-schemas/v4.4/notaDebitoElectronica",
        "etiqueta_resumen": "ResumenFactura",
        "requiere_referencia": True,
        "actividad_emisor_obligatoria": False,
    },
    "03": {
        "etiqueta_raiz": "NotaCreditoElectronica",
        "namespace": "https://cdn.comprobanteselectronicos.go.cr/xml-schemas/v4.4/notaCreditoElectronica",
        "etiqueta_resumen": "ResumenFactura",
        "requiere_referencia": True,
        "actividad_emisor_obligatoria": False,
    },
}

_TIPOS_EMISION_AUTOMATICA = frozenset(_CONFIG_TIPO_COMPROBANTE.keys())

_ESTADOS_FE_SIN_REEMISION = frozenset({"aceptado", "aceptado_par", "enviado", "procesando", "rechazado"})


def _solo_digitos(valor: str) -> str:
    return re.sub(r"[^0-9]", "", valor or "")


def _monto_positivo(valor: Decimal | str | float) -> Decimal:
    return abs(Decimal(str(valor)))


def _subelemento_texto(padre: ET.Element, nombre: str, texto: str | int | float | Decimal) -> None:
    elemento = ET.SubElement(padre, nombre)
    elemento.text = str(texto).strip()


def _ubicacion_xml(
    padre: ET.Element,
    provincia: str,
    canton: str,
    distrito: str,
    barrio: str | None,
    otras_senas: str,
) -> None:
    ubicacion = ET.SubElement(padre, "Ubicacion")
    _subelemento_texto(ubicacion, "Provincia", str(int(provincia)))
    _subelemento_texto(ubicacion, "Canton", str(int(canton)).zfill(2))
    _subelemento_texto(ubicacion, "Distrito", str(int(distrito)).zfill(2))
    if barrio and len(barrio.strip()) >= 5:
        _subelemento_texto(ubicacion, "Barrio", barrio.strip()[:50])
    senas = (otras_senas or "").strip()
    if len(senas) < 5:
        senas = "Dirección registrada"
    _subelemento_texto(ubicacion, "OtrasSenas", senas[:250])


def _emisor_xml(compania, partner_compania) -> ET.Element:
    emisor = ET.Element("Emisor")
    nombre = (compania.name or "Emisor").strip()
    if len(nombre) < 5:
        nombre = nombre.ljust(5, "-")
    _subelemento_texto(emisor, "Nombre", nombre[:100])
    identificacion = ET.SubElement(emisor, "Identificacion")
    _subelemento_texto(identificacion, "Tipo", (compania.l10n_cr_fe_cedula_tipo or "02").strip()[:2])
    _subelemento_texto(identificacion, "Numero", _solo_digitos(compania.vat or "")[:12])
    _ubicacion_xml(
        emisor,
        (compania.l10n_cr_provincia or "1").strip(),
        (compania.l10n_cr_canton or "01").strip(),
        (compania.l10n_cr_distrito or "01").strip(),
        (compania.l10n_cr_barrio or "").strip() or None,
        (partner_compania.street or partner_compania.city or "Costa Rica")[:250],
    )
    correo = (compania.email or partner_compania.email or "").strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", correo):
        correo = "facturacion@ae360.pro"
    _subelemento_texto(emisor, "CorreoElectronico", correo[:160])
    return emisor


def _receptor_xml(partner) -> ET.Element:
    receptor = ET.Element("Receptor")
    nombre = (partner.commercial_company_name or partner.name or "Cliente").strip()
    if len(nombre) < 3:
        nombre = nombre.ljust(3, "-")
    _subelemento_texto(receptor, "Nombre", nombre[:100])
    identificacion = ET.SubElement(receptor, "Identificacion")
    _subelemento_texto(identificacion, "Tipo", (partner.l10n_cr_cedula_tipo or "02").strip()[:2])
    numero = _solo_digitos(partner.vat or "")[:12]
    if len(numero) < 9:
        raise UserError(_("El receptor debe tener identificación fiscal válida (VAT)."))
    _subelemento_texto(identificacion, "Numero", numero)
    if (partner.l10n_cr_provincia or "").strip():
        _ubicacion_xml(
            receptor,
            (partner.l10n_cr_provincia or "1").strip(),
            (partner.l10n_cr_canton or "01").strip(),
            (partner.l10n_cr_distrito or "01").strip(),
            (partner.l10n_cr_barrio or "").strip() or None,
            (partner.street or partner.city or "Costa Rica")[:250],
        )
    if partner.email:
        _subelemento_texto(receptor, "CorreoElectronico", partner.email.strip()[:160])
    return receptor


def _impuesto_linea_xml(monto_impuesto: Decimal, impuesto) -> ET.Element:
    nodo = ET.Element("Impuesto")
    codigo = (impuesto.l10n_cr_codigo_impuesto or "01").strip()
    _subelemento_texto(nodo, "Codigo", codigo)
    if codigo in ("01", "07"):
        tarifa_cod = (impuesto.l10n_cr_codigo_tarifa or "08").strip()
        _subelemento_texto(nodo, "CodigoTarifaIVA", tarifa_cod)
        porcentaje = Decimal(str(impuesto.amount))
        _subelemento_texto(nodo, "Tarifa", formato_monto_xml_cr(abs(porcentaje)))
    _subelemento_texto(nodo, "Monto", formato_monto_xml_cr(monto_impuesto))
    return nodo


def _fecha_a_datetime_cr(fecha_base) -> datetime:
    if isinstance(fecha_base, datetime):
        return (
            fecha_base.replace(tzinfo=_ZONA_CR)
            if fecha_base.tzinfo is None
            else fecha_base.astimezone(_ZONA_CR)
        )
    return datetime.combine(fecha_base, datetime.min.time()).replace(
        hour=12, minute=0, second=0, tzinfo=_ZONA_CR
    )


def _movimiento_documento_referencia(movimiento):
    if movimiento.move_type == "out_refund":
        return movimiento.reversed_entry_id
    if movimiento.move_type == "out_invoice" and "debit_origin_id" in movimiento._fields:
        origen = movimiento.debit_origin_id
        if origen:
            return origen
    return movimiento.env["account.move"]


def _informacion_referencia_xml(movimiento, documento_origen) -> ET.Element:
    if not documento_origen:
        raise UserError(
            _("La nota de crédito o débito debe estar vinculada al documento original (factura de referencia).")
        )
    numero_ref = (documento_origen.l10n_cr_fe_clave or "").strip()
    if not numero_ref:
        numero_ref = (documento_origen.l10n_cr_fe_consecutivo or documento_origen.name or "").strip()
    if len(numero_ref) < 1:
        raise UserError(
            _("El documento de referencia «%s» no tiene clave FE ni consecutivo para InformacionReferencia.")
            % documento_origen.display_name
        )
    fecha_origen = documento_origen.invoice_date or documento_origen.date
    if not fecha_origen:
        raise UserError(
            _("El documento de referencia «%s» no tiene fecha de emisión.")
            % documento_origen.display_name
        )
    fecha_ir = _fecha_a_datetime_cr(fecha_origen).isoformat(timespec="seconds")
    referencia = ET.Element("InformacionReferencia")
    tipo_doc = (movimiento.l10n_cr_tipo_doc_referencia or "01").strip()[:2]
    _subelemento_texto(referencia, "TipoDocIR", tipo_doc)
    _subelemento_texto(referencia, "Numero", numero_ref[:50])
    _subelemento_texto(referencia, "FechaEmisionIR", fecha_ir)
    codigo_ref = (movimiento.l10n_cr_codigo_referencia or "01").strip()[:2]
    if codigo_ref:
        _subelemento_texto(referencia, "Codigo", codigo_ref)
    razon = (movimiento.ref or movimiento.name or _("Referencia al documento original")).strip()
    if len(razon) >= 3:
        _subelemento_texto(referencia, "Razon", razon[:180])
    return referencia


def _agregar_condicion_y_medio_pago(raiz: ET.Element, movimiento, fecha_base) -> None:
    condicion = (movimiento.l10n_cr_condicion_venta or "01").strip()[:2]
    _subelemento_texto(raiz, "CondicionVenta", condicion)
    if condicion in ("02", "10"):
        fecha_vencimiento = movimiento.invoice_date_due
        if isinstance(fecha_vencimiento, datetime):
            fecha_vencimiento = fecha_vencimiento.date()
        if isinstance(fecha_base, datetime):
            fecha_ini = fecha_base.date()
        else:
            fecha_ini = fecha_base
        if fecha_vencimiento and isinstance(fecha_ini, date):
            plazo = max(1, (fecha_vencimiento - fecha_ini).days)
        else:
            plazo = 30
        _subelemento_texto(raiz, "PlazoCredito", str(plazo))
    medio = (movimiento.l10n_cr_medio_pago or "01").strip()[:2]
    nodo_medio = ET.SubElement(raiz, "MedioPago")
    _subelemento_texto(nodo_medio, "TipoMedioPago", medio)


def _construir_detalle_y_resumen(raiz: ET.Element, movimiento, config: dict[str, Any]) -> None:
    detalle_servicio = ET.SubElement(raiz, "DetalleServicio")
    numero_linea = 0
    total_serv_gravado = Decimal("0")
    total_merc_gravada = Decimal("0")
    total_impuesto = Decimal("0")
    for linea in movimiento.invoice_line_ids.filtered(lambda l: l.display_type == "product" and l.product_id):
        numero_linea += 1
        producto = linea.product_id
        plantilla = producto.product_tmpl_id
        cabys = (plantilla.l10n_cr_cabys or "").strip()
        if len(cabys) != 13 or not cabys.isdigit():
            raise UserError(
                _("La línea «%s» no tiene código CABYS de 13 dígitos en el producto.")
                % (linea.name or producto.display_name)
            )
        linea_xml = ET.SubElement(detalle_servicio, "LineaDetalle")
        _subelemento_texto(linea_xml, "NumeroLinea", str(numero_linea))
        _subelemento_texto(linea_xml, "CodigoCABYS", cabys)
        codigo_comercial = ET.SubElement(linea_xml, "CodigoComercial")
        _subelemento_texto(codigo_comercial, "Tipo", (plantilla.l10n_cr_tipo_codigo_producto or "01").strip()[:2])
        _subelemento_texto(codigo_comercial, "Codigo", (producto.default_code or str(producto.id))[:20])
        cantidad = _monto_positivo(linea.quantity or 0)
        _subelemento_texto(linea_xml, "Cantidad", formato_monto_xml_cr(cantidad))
        _subelemento_texto(linea_xml, "UnidadMedida", (plantilla.l10n_cr_unidad_medida or "Sp").strip()[:5])
        if movimiento.l10n_cr_tipo_transaccion:
            _subelemento_texto(
                linea_xml, "TipoTransaccion", str(movimiento.l10n_cr_tipo_transaccion).strip()[:2]
            )
        detalle = (linea.name or producto.display_name or "Detalle").strip()
        if len(detalle) < 3:
            detalle = detalle.ljust(3, "-")
        _subelemento_texto(linea_xml, "Detalle", detalle[:200])
        precio_unitario = _monto_positivo(linea.price_unit)
        subtotal = _monto_positivo(linea.price_subtotal)
        monto_total_linea = cantidad * precio_unitario
        _subelemento_texto(linea_xml, "PrecioUnitario", formato_monto_xml_cr(precio_unitario))
        _subelemento_texto(linea_xml, "MontoTotal", formato_monto_xml_cr(monto_total_linea))
        descuento_pct = Decimal(str(linea.discount or 0))
        if descuento_pct > 0:
            monto_descuento = monto_total_linea - subtotal
            if monto_descuento > 0:
                desc = ET.SubElement(linea_xml, "Descuento")
                _subelemento_texto(desc, "MontoDescuento", formato_monto_xml_cr(monto_descuento))
                _subelemento_texto(desc, "CodigoDescuento", "06")
                _subelemento_texto(desc, "NaturalezaDescuento", "Descuento comercial"[:80])
        _subelemento_texto(linea_xml, "SubTotal", formato_monto_xml_cr(subtotal))
        _subelemento_texto(linea_xml, "BaseImponible", formato_monto_xml_cr(subtotal))
        impuestos_linea = linea.tax_ids.filtered(lambda t: t.amount_type != "group")
        if not impuestos_linea:
            raise UserError(_("La línea «%s» no tiene impuestos configurados.") % linea.name)
        impuesto_principal = impuestos_linea[0]
        monto_iva_linea = _monto_positivo(Decimal(str(linea.price_total)) - Decimal(str(linea.price_subtotal)))
        linea_xml.append(_impuesto_linea_xml(monto_iva_linea, impuesto_principal))
        if plantilla.type == "service":
            total_serv_gravado += subtotal
        else:
            total_merc_gravada += subtotal
        total_impuesto += monto_iva_linea

    total_gravado = total_serv_gravado + total_merc_gravada
    total_venta = total_gravado
    total_venta_neta = total_gravado
    total_comprobante = total_venta_neta + total_impuesto

    resumen = ET.SubElement(raiz, config["etiqueta_resumen"])
    tipo_moneda = ET.SubElement(resumen, "CodigoTipoMoneda")
    _subelemento_texto(tipo_moneda, "CodigoMoneda", "CRC")
    _subelemento_texto(tipo_moneda, "TipoCambio", "1")
    if total_serv_gravado > 0:
        _subelemento_texto(resumen, "TotalServGravados", formato_monto_xml_cr(total_serv_gravado))
    if total_merc_gravada > 0:
        _subelemento_texto(resumen, "TotalMercanciasGravadas", formato_monto_xml_cr(total_merc_gravada))
    if total_gravado > 0:
        _subelemento_texto(resumen, "TotalGravado", formato_monto_xml_cr(total_gravado))
    _subelemento_texto(resumen, "TotalVenta", formato_monto_xml_cr(total_venta))
    _subelemento_texto(resumen, "TotalVentaNeta", formato_monto_xml_cr(total_venta_neta))
    if total_impuesto > 0:
        _subelemento_texto(resumen, "TotalImpuesto", formato_monto_xml_cr(total_impuesto))
    _subelemento_texto(resumen, "TotalComprobante", formato_monto_xml_cr(total_comprobante))


def _construir_xml_comprobante_sin_firmar(movimiento) -> tuple[bytes, str, str, str, str]:
    """Devuelve (xml_bytes, clave, consecutivo, fecha_emision_iso, etiqueta_raiz_xsd)."""
    compania = movimiento.company_id
    partner_compania = compania.partner_id.sudo()
    partner = movimiento.partner_id.commercial_partner_id
    if movimiento.currency_id.name != "CRC":
        raise UserError(_("La emisión automática FE solo está implementada para moneda CRC."))
    tipo_doc = (movimiento.l10n_cr_fe_tipo_comprobante or "").strip()
    if tipo_doc not in _TIPOS_EMISION_AUTOMATICA:
        raise UserError(
            _("Tipo de comprobante FE «%s» no soportado en emisión automática (01, 02 o 03).") % tipo_doc
        )
    config = _CONFIG_TIPO_COMPROBANTE[tipo_doc]
    if config["requiere_referencia"]:
        doc_ref = _movimiento_documento_referencia(movimiento)
        if not doc_ref:
            etiqueta = _("nota de crédito") if tipo_doc == "03" else _("nota de débito")
            raise UserError(
                _("La %s debe enlazar el documento original (reversed_entry_id o debit_origin_id).")
                % etiqueta
            )

    numero_secuencial = int(compania.sudo()._l10n_cr_fe_next_sequence(tipo_doc))
    fecha_base = movimiento.invoice_date or movimiento.date or fields.Date.context_today(movimiento)
    fecha_cr = _fecha_a_datetime_cr(fecha_base)
    generador = KeyGenerator()
    clave, consecutivo = generador.generar(
        _solo_digitos(compania.vat or ""),
        tipo_doc,
        numero_secuencial,
        fecha=fecha_cr,
        sucursal=int(compania.l10n_cr_fe_sucursal or 1),
        terminal=int(compania.l10n_cr_fe_terminal or 1),
        tipo_cedula_emisor=compania.l10n_cr_fe_cedula_tipo or "02",
    )
    fecha_emision_iso = fecha_cr.isoformat(timespec="seconds")

    etiqueta_raiz = config["etiqueta_raiz"]
    raiz = ET.Element(etiqueta_raiz)
    raiz.set("xmlns", config["namespace"])
    _subelemento_texto(raiz, "Clave", clave)
    proveedor = (_solo_digitos(compania.vat or "")[:12]).zfill(12)[:20]
    _subelemento_texto(raiz, "ProveedorSistemas", proveedor or "000000000000")
    actividad = (compania.l10n_cr_fe_actividad or "").strip()
    if config["actividad_emisor_obligatoria"]:
        if len(actividad) != 6 or not actividad.isdigit():
            raise UserError(_("Configure el código de actividad económica (6 dígitos CIIU) en la compañía."))
        _subelemento_texto(raiz, "CodigoActividadEmisor", actividad)
    elif actividad and len(actividad) == 6 and actividad.isdigit():
        _subelemento_texto(raiz, "CodigoActividadEmisor", actividad)
    _subelemento_texto(raiz, "NumeroConsecutivo", consecutivo)
    _subelemento_texto(raiz, "FechaEmision", fecha_emision_iso)
    raiz.append(_emisor_xml(compania, partner_compania))
    raiz.append(_receptor_xml(partner))
    _agregar_condicion_y_medio_pago(raiz, movimiento, fecha_base)
    if config["requiere_referencia"]:
        raiz.append(_informacion_referencia_xml(movimiento, _movimiento_documento_referencia(movimiento)))
    _construir_detalle_y_resumen(raiz, movimiento, config)

    xml_bytes = ET.tostring(raiz, encoding="utf-8", xml_declaration=True)
    if not xml_bytes.startswith(b"<?xml"):
        xml_bytes = b'<?xml version="1.0" encoding="UTF-8"?>\n' + xml_bytes
    return xml_bytes, clave, consecutivo, fecha_emision_iso, etiqueta_raiz


def _tipo_comprobante_soportado_en_movimiento(movimiento) -> bool:
    tipo = (movimiento.l10n_cr_fe_tipo_comprobante or "").strip()
    if tipo not in _TIPOS_EMISION_AUTOMATICA:
        return False
    if movimiento.move_type == "out_refund":
        return tipo == "03"
    if movimiento.move_type == "out_invoice":
        return tipo in ("01", "02")
    return False


def emitir_factura_electronica_venta_pagada(movimiento) -> None:
    """Genera XML, valida, firma y envía a Hacienda; actualiza campos FE del movimiento."""
    movimiento.ensure_one()
    if movimiento.move_type not in ("out_invoice", "out_refund"):
        return
    compania = movimiento.company_id.sudo()
    if not compania.l10n_cr_fe_habilitado:
        return
    if movimiento.state != "posted" or movimiento.payment_state != "paid":
        return
    if movimiento.l10n_cr_fe_estado in _ESTADOS_FE_SIN_REEMISION:
        return
    if not _tipo_comprobante_soportado_en_movimiento(movimiento):
        movimiento.write(
            {
                "l10n_cr_fe_estado": "error",
                "l10n_cr_fe_mensaje_hacienda": _(
                    "Emisión automática: tipo de comprobante o tipo de documento Odoo no compatible."
                ),
            }
        )
        return
    errores = []
    if not (compania.vat or "").strip():
        errores.append(_("La compañía no tiene NIT/cédula."))
    if not compania.l10n_cr_fe_usuario_atv or not compania.l10n_cr_fe_contrasena_atv:
        errores.append(_("Faltan credenciales ATV en la compañía."))
    if not compania._l10n_cr_fe_certificado_raw_para_crypto() or not compania.l10n_cr_fe_pin_certificado:
        errores.append(_("Falta certificado .p12 o PIN en la compañía."))
    if errores:
        movimiento.write(
            {
                "l10n_cr_fe_estado": "error",
                "l10n_cr_fe_mensaje_hacienda": "\n".join(errores),
            }
        )
        return

    movimiento.write({"l10n_cr_fe_estado": "en_cola", "l10n_cr_fe_mensaje_hacienda": ""})
    try:
        movimiento._l10n_cr_fe_generar_pdf_correo_tras_publicacion()
    except Exception:  # noqa: BLE001
        _logger.debug("PDF FE al emitir: se omite error previo", exc_info=True)

    try:
        xml_sin_firma, clave, consecutivo, fecha_emision_iso, etiqueta_raiz = (
            _construir_xml_comprobante_sin_firmar(movimiento)
        )
    except UserError as exc:
        movimiento.write({"l10n_cr_fe_estado": "error", "l10n_cr_fe_mensaje_hacienda": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        _logger.exception("ae360_fe: error construyendo XML FE")
        movimiento.write({"l10n_cr_fe_estado": "error", "l10n_cr_fe_mensaje_hacienda": str(exc)})
        return

    if compania.l10n_cr_fe_validar_xml_xsd:
        try:
            from lxml.etree import DocumentInvalid, XMLSyntaxError

            from odoo.addons.ae360_fe.cr_fe_services.xsd_validator import validar_xml_contra_xsd_por_raiz

            contexto = movimiento.env["ae360.fe.validacion.contexto"].construir_contexto_validacion_fe_v44()
            validar_xml_contra_xsd_por_raiz(
                xml_sin_firma,
                etiqueta_raiz,
                obligatorio=True,
                contexto_validacion_fe=contexto,
            )
        except FileNotFoundError as exc:
            movimiento.write(
                {
                    "l10n_cr_fe_estado": "error",
                    "l10n_cr_fe_mensaje_hacienda": str(exc),
                }
            )
            return
        except (DocumentInvalid, XMLSyntaxError, ValueError) as exc:
            movimiento.write(
                {
                    "l10n_cr_fe_estado": "error",
                    "l10n_cr_fe_mensaje_hacienda": _("Validación XSD / reglas Hacienda: %s") % exc,
                }
            )
            return

    try:
        p12_bytes = compania.env["res.company"]._l10n_cr_fe_certificado_p12_bytes(
            compania._l10n_cr_fe_certificado_raw_para_crypto(),
        )
        firmador = XMLSigner.from_p12_bytes(
            p12_bytes,
            compania.l10n_cr_fe_pin_certificado,
        )
        xml_firmado = firmador.firmar(xml_sin_firma)
        xml_b64 = XMLSigner.a_base64(xml_firmado)
    except Exception as exc:  # noqa: BLE001
        movimiento.write(
            {
                "l10n_cr_fe_estado": "error",
                "l10n_cr_fe_mensaje_hacienda": _("Error al firmar el XML: %s") % exc,
            }
        )
        return

    cliente = HaciendaClient(
        usuario=compania.l10n_cr_fe_usuario_atv,
        contrasena=compania.l10n_cr_fe_contrasena_atv,
        ambiente=compania.l10n_cr_fe_ambiente,
        timeout=int(compania.l10n_cr_fe_timeout or 30),
        cookie_header=compania.l10n_cr_fe_waf_cookie,
    )
    partner = movimiento.partner_id.commercial_partner_id
    receptor_tipo = (partner.l10n_cr_cedula_tipo or "02").strip()[:2]
    receptor_numero = _solo_digitos(partner.vat or "")
    respuesta = cliente.enviar(
        clave=clave,
        fecha_emision=fecha_emision_iso,
        emisor_cedula_tipo=compania.l10n_cr_fe_cedula_tipo or "02",
        emisor_cedula_numero=_solo_digitos(compania.vat or ""),
        receptor_cedula_tipo=receptor_tipo,
        receptor_cedula_numero=receptor_numero,
        xml_b64=xml_b64,
        move_factura=movimiento,
        xml_texto_envio_hacienda=xml_firmado,
    )
    valores: dict[str, Any] = {
        "l10n_cr_fe_clave": clave,
        "l10n_cr_fe_consecutivo": consecutivo,
        "l10n_cr_fe_fecha_envio": fields.Datetime.now(),
    }
    if respuesta.exitoso:
        valores["l10n_cr_fe_estado"] = "enviado"
        valores["l10n_cr_fe_mensaje_hacienda"] = (respuesta.mensaje_hacienda or "")[:10000]
    else:
        valores["l10n_cr_fe_estado"] = "rechazado"
        valores["l10n_cr_fe_mensaje_hacienda"] = (respuesta.mensaje_hacienda or _("Rechazado por Hacienda."))[:10000]
    movimiento.write(valores)
