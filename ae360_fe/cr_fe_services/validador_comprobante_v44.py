# -*- coding: utf-8 -*-
"""
Punto de entrada único para validaciones de reglas de negocio Hacienda CR v4.4.

Llama a todos los validadores de la nota técnica en el orden en que aparecen
en la tabla de campos. Agregar nuevas secciones aquí sin tocar xsd_validator.py.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .contexto_validacion_fe_v44 import (
    ContextoValidacionFeV44,
    asignar_contexto_validacion_fe_v44,
    restablecer_contexto_validacion_fe_v44,
)
from ._base_validacion_hacienda_cr import mapeo_raiz_a_tipo_documento
from .validacion_condicion_venta_hacienda_cr import aplicar_validacion_condicion_venta_v44
from .validacion_consecutivo_hacienda_cr import aplicar_validacion_consecutivo_v44
from .validacion_contacto_emisor_hacienda_cr import aplicar_validacion_contacto_emisor_v44
from .validacion_contacto_receptor_hacienda_cr import aplicar_validacion_contacto_receptor_v44
from .validacion_otros_cargos_nota_16_hacienda_cr import aplicar_validacion_otros_cargos_nota_16_v44
from .validacion_detalle_servicio_hacienda_cr import aplicar_validacion_detalle_servicio_v44
from .validacion_linea_detalle_campos_producto_hacienda_cr import (
    aplicar_validacion_linea_detalle_campos_producto_v44,
)
from .validacion_linea_detalle_p28_hacienda_cr import aplicar_validacion_linea_detalle_p28_hacienda_v44
from .validacion_linea_detalle_p29_hacienda_cr import aplicar_validacion_linea_detalle_p29_hacienda_v44
from .validacion_linea_detalle_pp35_pp36_hacienda_cr import aplicar_validacion_linea_detalle_pp35_pp36_hacienda_v44
from .validacion_linea_detalle_pp37_40_hacienda_cr import aplicar_validacion_linea_detalle_pp37_40_hacienda_v44
from .validacion_linea_detalle_pp45_47_hacienda_cr import aplicar_validacion_linea_detalle_pp45_47_hacienda_v44
from .validacion_emisor_hacienda_cr import aplicar_validacion_emisor_v44
from .validacion_encabezado_hacienda_cr import aplicar_validacion_encabezado_tabla_v44
from .validacion_fecha_emision_hacienda_cr import aplicar_validacion_fecha_emision_v44
from .validacion_receptor_hacienda_cr import aplicar_validacion_receptor_v44
from .validacion_ubicacion_emisor_hacienda_cr import aplicar_validacion_ubicacion_emisor_v44
from .validacion_ubicacion_receptor_hacienda_cr import aplicar_validacion_ubicacion_receptor_v44

if TYPE_CHECKING:
    from lxml.etree import _Element

raices_validacion_comprobante_v44: frozenset[str] = frozenset(mapeo_raiz_a_tipo_documento.keys())


def aplicar_todas_validaciones_hacienda_v44(
    raiz: _Element,
    contexto: ContextoValidacionFeV44,
) -> None:
    """
    Ejecuta todos los validadores de reglas de negocio Hacienda v4.4 en orden.

    ``contexto`` debe construirse en Odoo (p. ej. ``ae360.fe.validacion.contexto``) para
    reglas que dependen de catálogo CABYS / forma farmacéutica (Opción A).

    Orden de la tabla de campos (nota técnica; referencias de página al PDF tabulado v4.4):
    1. Encabezado: Clave, ProveedorSistemas, CodigoActividad (pp. 18–22)
    2. NumeroConsecutivo
    3. FechaEmision
    4. Emisor: Nombre, Identificacion/Tipo+Numero, RegistroFiscal8707, NombreComercial
    5. Emisor/Ubicacion: Provincia, Canton, Distrito, Barrio, OtrasSenas
    6. Emisor: OtrasSenasExtranjero, Telefono, CorreoElectronico
    7. Receptor: Nombre, Identificacion/Tipo+Numero, CorreoElectronico, NombreComercial
    8. Receptor/Ubicacion: Provincia, Canton, Distrito, Barrio, OtrasSenas (nota 14)
    9. Receptor contacto: OtrasSenasExtranjero, Telefono, CorreoElectronico
    10. CondicionVenta (nota 5)
    10b. OtrosCargos / TipoDocumentoOC (nota 16)
    11. DetalleServicio / LineaDetalle (anexo p. 26)
    12. Línea de detalle: Cantidad, UnidadMedida, CodigoComercial (anexo p. 27)
    13. Línea de detalle: TipoTransaccion … RegistroMedicamento (anexo p. 28)
    14. Línea de detalle: FormaFarmaceutica, DetalleSurtido, CodigoCABYSSurtido (anexo p. 29)
    15. Componente surtido: cantidad, unidad Nota 15, detalle, precio, monto, descuentos (anexo p. 30);
        subtotal, base, IVA fábrica Nota 21, ImpuestoSurtido Notas 8 y 8.1 (anexo pp. 31–34)
    16. Línea de detalle: PrecioUnitario, MontoTotal, Descuento (Nota 20), SubTotal, IVACobradoFabrica (Nota 21; anexo pp. 35–36)
    17. Línea de detalle: BaseImponible, Impuesto (Notas 8, 8.1), datos de impuestos específicos (anexo pp. 37–40)
    18. Línea de detalle: «Exoneracion», «ImpuestoAsumidoEmisorFabrica», «ImpuestoNeto», «MontoTotalLinea» (anexo pp. 45–47)
    """
    token = asignar_contexto_validacion_fe_v44(contexto)
    try:
        _aplicar_cadena_validadores_v44(raiz)
    finally:
        restablecer_contexto_validacion_fe_v44(token)


def _aplicar_cadena_validadores_v44(raiz: _Element) -> None:
    aplicar_validacion_encabezado_tabla_v44(raiz)
    aplicar_validacion_consecutivo_v44(raiz)
    aplicar_validacion_fecha_emision_v44(raiz)
    aplicar_validacion_emisor_v44(raiz)
    aplicar_validacion_ubicacion_emisor_v44(raiz)
    aplicar_validacion_contacto_emisor_v44(raiz)
    aplicar_validacion_receptor_v44(raiz)
    aplicar_validacion_ubicacion_receptor_v44(raiz)
    aplicar_validacion_contacto_receptor_v44(raiz)
    aplicar_validacion_condicion_venta_v44(raiz)
    aplicar_validacion_otros_cargos_nota_16_v44(raiz)
    aplicar_validacion_detalle_servicio_v44(raiz)
    aplicar_validacion_linea_detalle_campos_producto_v44(raiz)
    aplicar_validacion_linea_detalle_p28_hacienda_v44(raiz)
    aplicar_validacion_linea_detalle_p29_hacienda_v44(raiz)
    aplicar_validacion_linea_detalle_pp35_pp36_hacienda_v44(raiz)
    aplicar_validacion_linea_detalle_pp37_40_hacienda_v44(raiz)
    aplicar_validacion_linea_detalle_pp45_47_hacienda_v44(raiz)
