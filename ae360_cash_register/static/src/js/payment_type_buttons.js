/** @odoo-module **/

import { Component, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useRecordObserver } from "@web/model/relational_model/utils";
import { standardWidgetProps } from "@web/views/widgets/standard_widget_props";

export class PaymentTypeButtonsWidget extends Component {
    static template = "ae360_cash_register.PaymentTypeButtons";
    static props = {
        ...standardWidgetProps,
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.state = useState({ types: [], loading: true });

        useRecordObserver(() => {
            this.loadTypes();
        });
    }

    get usedTypeIds() {
        const lines = this.props.record.data.line_ids;
        if (!lines || !lines.records) {
            return new Set();
        }
        const ids = new Set();
        for (const line of lines.records) {
            if (line.data.payment_type_id) {
                ids.add(line.data.payment_type_id[0]);
            }
        }
        return ids;
    }

    isTypeUsed(typeId) {
        return this.usedTypeIds.has(typeId);
    }

    async loadTypes() {
        this.state.loading = true;
        try {
            const wizardId = this.props.record.resId;
            const moveId = this.props.record.data.move_id?.[0];
            this.state.types = await this.orm.call(
                "ae360.invoice.payment.wizard",
                "ae360_payment_type_options",
                [],
                { wizard_id: wizardId || false, move_id: moveId || false }
            );
        } catch (e) {
            this.state.types = [];
            this.notification.add(
                e.message || "No se pudieron cargar los medios de pago.",
                { type: "danger" }
            );
        }
        this.state.loading = false;
    }

    async onSelectType(typeId) {
        if (this.isTypeUsed(typeId)) {
            return;
        }
        try {
            // Persist line edits (e.g. reduced cash amount) before adding another medium.
            await this.props.record.save();
            const wizardId = this.props.record.resId;
            if (!wizardId) {
                this.notification.add(
                    "No se pudo guardar el asistente. Cierre y vuelva a abrirlo.",
                    { type: "warning" }
                );
                return;
            }
            await this.orm.call(
                "ae360.invoice.payment.wizard",
                "action_add_payment_line",
                [[wizardId]],
                { payment_type_id: typeId }
            );
            await this.props.record.load();
        } catch (e) {
            this.notification.add(e.message || "No se pudo agregar el medio de pago.", {
                type: "danger",
            });
        }
    }
}

export const paymentTypeButtonsWidget = {
    component: PaymentTypeButtonsWidget,
};

registry.category("view_widgets").add("ae360_payment_type_buttons", paymentTypeButtonsWidget);
