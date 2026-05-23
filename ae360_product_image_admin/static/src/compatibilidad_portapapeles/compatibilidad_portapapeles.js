/** @odoo-module **/

import { browser } from "@web/core/browser/browser";
import { ErrorDialog, RPCErrorDialog } from "@web/core/errors/error_dialogs";
import { patch } from "@web/core/utils/patch";

function obtenerPortapapeles() {
    return browser.navigator?.clipboard || null;
}

async function copiarTextoSeguro(texto) {
    const portapapeles = obtenerPortapapeles();
    if (!portapapeles || typeof portapapeles.writeText !== "function") {
        throw new Error("Portapapeles no disponible en este contexto del navegador.");
    }
    await portapapeles.writeText(texto);
}

patch(ErrorDialog.prototype, {
    async onClickClipboard() {
        try {
            await copiarTextoSeguro(
                `${this.props.name}\n\n${this.props.message}\n\n${this.contextDetails}\n\n${this.props.traceback}`
            );
            this.showTooltip();
        } catch (error) {
            browser.console.warn("No se pudo copiar el error al portapapeles.", error);
        }
    },
});

patch(RPCErrorDialog.prototype, {
    async onClickClipboard() {
        try {
            await copiarTextoSeguro(
                `${this.props.name}\n\n${this.props.message}\n\n${this.contextDetails}\n\n${this.traceback}`
            );
            this.showTooltip();
        } catch (error) {
            browser.console.warn("No se pudo copiar el error RPC al portapapeles.", error);
        }
    },
});
