/** @odoo-module **/

import { PaymentProgressModal } from "./payment_progress_modal";

export function openPaymentProgressDialog(env, params) {
    const { dialog } = env.services;
    return new Promise((resolve) => {
        dialog.add(
            PaymentProgressModal,
            {
                moveId: params.move_id,
                moveName: params.move_name || "",
                modo: params.modo || "cobro",
                needsConfirm: Boolean(params.needs_confirm),
                onFinished: async (result) => {
                    resolve(result);
                },
            },
            { onClose: () => resolve({ ok: false }) }
        );
    });
}
