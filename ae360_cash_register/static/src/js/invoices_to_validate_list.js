/** @odoo-module **/

import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";
import { registry } from "@web/core/registry";
import { useState } from "@odoo/owl";
import { formatMonetary } from "@web/views/fields/formatters";

export class InvoicesToValidateListController extends ListController {
    static template = "ae360_cash_register.InvoicesToValidateListView";

    setup() {
        super.setup();
        this.panelState = useState({
            selectedMoveId: null,
            selectedMoveName: "",
            lines: [],
            loadingLines: false,
            currencyId: null,
        });
    }

    formatAmount(value) {
        if (value == null || Number.isNaN(Number(value))) {
            return "—";
        }
        return formatMonetary(value, {
            currencyId: this.panelState.currencyId,
        });
    }

    _clearRowHighlight() {
        const root = this.rootRef.el;
        if (!root) {
            return;
        }
        root.querySelectorAll(".o_ae360_row_selected").forEach((el) => {
            el.classList.remove("o_ae360_row_selected");
        });
    }

    _highlightRow(record) {
        const root = this.rootRef.el;
        if (!root) {
            return;
        }
        const row = root.querySelector(`tr[data-id="${record.id}"]`);
        if (row) {
            row.classList.add("o_ae360_row_selected");
        }
    }

    async openRecord(record) {
        if (this.panelState.selectedMoveId === record.resId) {
            this.panelState.selectedMoveId = null;
            this.panelState.selectedMoveName = "";
            this.panelState.lines = [];
            this.panelState.currencyId = null;
            this._clearRowHighlight();
            return;
        }

        this._clearRowHighlight();
        this.panelState.selectedMoveId = record.resId;
        this.panelState.selectedMoveName = record.data.name || "";
        this.panelState.currencyId = record.data.currency_id
            ? record.data.currency_id[0]
            : null;
        this.panelState.loadingLines = true;
        this._highlightRow(record);

        try {
            const lines = await this.orm.searchRead(
                "account.move.line",
                [
                    ["move_id", "=", record.resId],
                    ["display_type", "=", "product"],
                ],
                [
                    "product_id",
                    "name",
                    "quantity",
                    "product_uom_id",
                    "price_unit",
                    "price_subtotal",
                    "price_total",
                ],
                { order: "sequence, id" }
            );
            this.panelState.lines = lines.map((line) => ({
                id: line.id,
                product: line.product_id ? line.product_id[1] : line.name || "",
                quantity: line.quantity,
                uom: line.product_uom_id ? line.product_uom_id[1] : "",
                price_unit: line.price_unit,
                price_subtotal: line.price_subtotal,
                price_total: line.price_total,
            }));
        } finally {
            this.panelState.loadingLines = false;
        }
    }
}

export const invoicesToValidateListView = {
    ...listView,
    Controller: InvoicesToValidateListController,
};

registry.category("views").add("ae360_invoices_to_validate_list", invoicesToValidateListView);
