/** @odoo-module **/

import { patch } from "@web/core/utils/patch";
import { FormController } from "@web/views/form/form_controller";
import { openPaymentProgressDialog } from "./payment_progress_service";

const COBRO_INVOICE_TYPES = new Set(["out_invoice", "out_receipt"]);

function isCobroCajeroDraftConfirm(record, clickParams) {
    return (
        clickParams?.name === "action_post"
        && record.resModel === "account.move"
        && record.data.state === "draft"
        && record.data.ae360_flujo_facturacion === "cobro_cajero"
        && COBRO_INVOICE_TYPES.has(record.data.move_type)
    );
}

patch(FormController.prototype, {
    async beforeExecuteActionButton(clickParams) {
        const record = this.model.root;
        if (isCobroCajeroDraftConfirm(record, clickParams)) {
            if (!record.data.ae360_cobro_payment_type_id) {
                return super.beforeExecuteActionButton(...arguments);
            }
            const saved = await super.beforeExecuteActionButton(...arguments);
            if (saved === false) {
                return false;
            }
            const result = await openPaymentProgressDialog(this.env, {
                move_id: record.resId,
                move_name: record.data.name || record.data.display_name || "",
                modo: "cobro",
                needs_confirm: true,
            });
            await record.load();
            return false;
        }
        return super.beforeExecuteActionButton(...arguments);
    },
});
