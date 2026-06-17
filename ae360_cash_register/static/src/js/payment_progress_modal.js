/** @odoo-module **/

import { Component, onMounted, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { Dialog } from "@web/core/dialog/dialog";
import { useService } from "@web/core/utils/hooks";
import {
    buildInitialProgressSteps,
    runPaymentProgressPipeline,
    stepClassName,
} from "./payment_progress_pipeline";

export class PaymentProgressModal extends Component {
    static template = "ae360_cash_register.PaymentProgressModal";
    static components = { Dialog };
    static props = {
        close: Function,
        moveId: Number,
        moveName: { type: String, optional: true },
        modo: { type: String, optional: true },
        needsConfirm: { type: Boolean, optional: true },
        onFinished: { type: Function, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.modo = this.props.modo || "cobro";
        this.state = useState({
            steps: buildInitialProgressSteps(this.modo, {
                needsConfirm: Boolean(this.props.needsConfirm),
            }),
            error: "",
            finished: false,
            canClose: false,
            moveName: this.props.moveName || "",
        });
        onMounted(() => this._run());
    }

    _setStep(id, status, detail = "") {
        const step = this.state.steps.find((item) => item.id === id);
        if (step) {
            step.status = status;
            step.detail = detail;
        }
    }

    stepClass(step) {
        return stepClassName(step);
    }

    get title() {
        const prefix = this.modo === "cobro" ? _t("Procesando cobro") : _t("Procesando pago");
        const name = this.state.moveName || this.props.moveName;
        return name ? `${prefix} — ${name}` : prefix;
    }

    async _run() {
        const result = await runPaymentProgressPipeline({
            orm: this.orm,
            notification: this.notification,
            moveId: this.props.moveId,
            needsConfirm: Boolean(this.props.needsConfirm),
            setStep: (id, status, detail) => this._setStep(id, status, detail),
            setError: (message) => {
                this.state.error = message;
                const active = this.state.steps.find((s) => s.status === "active");
                if (active) {
                    active.status = "error";
                    active.detail = message;
                }
            },
            onMoveName: (name) => {
                this.state.moveName = name;
            },
        });
        this.state.finished = true;
        this.state.canClose = true;
        if (this.props.onFinished) {
            await this.props.onFinished(result);
        }
    }

    onCloseClick() {
        if (this.state.finished || this.state.canClose) {
            this.props.close();
        }
    }
}
