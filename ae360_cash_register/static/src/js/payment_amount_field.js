/** @odoo-module **/

import { FloatField, floatField } from "@web/views/fields/float/float_field";
import { formatFloat } from "@web/views/fields/formatters";
import { registry } from "@web/core/registry";

export class PaymentAmountField extends FloatField {
    get formattedValue() {
        if (!this.props.formatNumber) {
            return this.value;
        }
        if (this.value === false || this.value === undefined) {
            return "";
        }
        return formatFloat(this.value, {
            digits: this.props.digits,
            minDigits: this.props.minDigits,
            field: this.props.record.fields[this.props.name],
            trailingZeros: this.props.trailingZeros,
            humanReadable: false,
        });
    }
}

export const paymentAmountField = {
    ...floatField,
    component: PaymentAmountField,
};

registry.category("fields").add("ae360_payment_amount", paymentAmountField);
