/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";

export const PAYMENT_PROGRESS_STEPS = {
    cobro: [
        { id: "registro", label: _t("Confirmando factura") },
        { id: "imprimir", label: _t("Imprimiendo comprobante") },
        { id: "hacienda", label: _t("Envío a Hacienda (segundo plano)") },
        { id: "fin", label: _t("Finalizando") },
    ],
    pago: [
        { id: "registro", label: _t("Registrando pago") },
        { id: "imprimir", label: _t("Imprimiendo comprobante") },
        { id: "hacienda", label: _t("Envío a Hacienda (segundo plano)") },
        { id: "fin", label: _t("Finalizando") },
    ],
};

export function buildInitialProgressSteps(modo, { needsConfirm = false } = {}) {
    const steps = PAYMENT_PROGRESS_STEPS[modo] || PAYMENT_PROGRESS_STEPS.pago;
    return steps.map((step) => ({
        ...step,
        status: needsConfirm || step.id !== "registro" ? "pending" : "done",
        detail: needsConfirm || step.id !== "registro" ? "" : _t("Completado"),
    }));
}

export function stepClassName(step) {
    if (step.status === "active") {
        return "o_ae360_progress_step o_ae360_progress_step--active";
    }
    if (step.status === "done") {
        return "o_ae360_progress_step o_ae360_progress_step--done";
    }
    if (step.status === "error") {
        return "o_ae360_progress_step o_ae360_progress_step--error";
    }
    return "o_ae360_progress_step";
}

export async function runPaymentProgressPipeline({
    orm,
    notification,
    moveId,
    needsConfirm = false,
    setStep,
    setError,
    onMoveName,
}) {
    try {
        if (needsConfirm) {
            setStep("registro", "active", _t("En curso…"));
            const confirm = await orm.call(
                "account.move",
                "ae360_tramite_confirmar_cobro",
                [[moveId]]
            );
            if (!confirm?.ok) {
                setStep(
                    "registro",
                    "error",
                    confirm?.mensaje || _t("No se pudo confirmar la factura")
                );
                notification.add(confirm?.mensaje || _t("No se pudo confirmar"), {
                    type: confirm?.tipo || "danger",
                    title: _t("Confirmar factura"),
                });
                return { ok: false, error: confirm?.mensaje };
            }
            if (confirm.move_name && onMoveName) {
                onMoveName(confirm.move_name);
            }
            setStep("registro", "done", confirm.mensaje || _t("Factura confirmada"));
        } else {
            setStep("registro", "done", _t("Completado"));
        }

        setStep("imprimir", "active", _t("En curso…"));
        const impresion = await orm.call(
            "account.move",
            "ae360_tramite_post_registro_imprimir",
            [[moveId]]
        );
        if (impresion?.ok) {
            setStep("imprimir", "done", impresion.mensaje || _t("Impresión enviada"));
        } else {
            setStep(
                "imprimir",
                impresion?.omitido ? "done" : "error",
                impresion?.mensaje || _t("No se pudo imprimir")
            );
            if (!impresion?.omitido && impresion?.mensaje) {
                notification.add(impresion.mensaje, {
                    type: impresion.tipo || "warning",
                    title: _t("Impresión"),
                });
            }
        }

        setStep(
            "hacienda",
            "done",
            _t("Programado en segundo plano; el sistema lo enviará automáticamente.")
        );
        setStep("fin", "done", _t("Listo"));
        return { ok: true };
    } catch (error) {
        const message = error?.data?.message || error?.message || _t("Error inesperado");
        setError(message);
        notification.add(message, { type: "danger", title: _t("Cobro / Pago AE360") });
        return { ok: false, error: message };
    }
}
