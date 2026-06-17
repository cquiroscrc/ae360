/** @odoo-module **/

import { Component, onMounted, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import {
    buildInitialProgressSteps,
    runPaymentProgressPipeline,
    stepClassName,
} from "./payment_progress_pipeline";
import { openPaymentProgressDialog } from "./payment_progress_service";

export class PaymentProgress extends Component {
    static template = "ae360_cash_register.PaymentProgress";
    static props = {
        action: Object,
        actionId: { type: Number, optional: true },
        className: { type: String, optional: true },
        globalState: { type: Object, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.actionService = useService("action");
        this.notification = useService("notification");
        const params = this.props.action.params || {};
        this.moveId = params.move_id;
        this.modo = params.modo || "pago";
        this.moveName = params.move_name || "";
        this.useModal = Boolean(params.use_modal);
        this.needsConfirm = Boolean(params.needs_confirm);

        this.state = useState({
            steps: buildInitialProgressSteps(this.modo, { needsConfirm: this.needsConfirm }),
            error: "",
            finished: false,
            moveName: this.moveName,
        });

        onMounted(() => {
            if (this.useModal) {
                openPaymentProgressDialog(this.env, {
                    move_id: this.moveId,
                    move_name: this.moveName,
                    modo: this.modo,
                    needs_confirm: this.needsConfirm,
                }).then((result) => {
                    if (result?.ok !== false) {
                        this.actionService.doAction(
                            {
                                type: "ir.actions.act_window",
                                res_model: "account.move",
                                res_id: this.moveId,
                                views: [[false, "form"]],
                                target: "current",
                            },
                            { stackPosition: "replaceCurrentAction" }
                        );
                    }
                });
                return;
            }
            this._runPipeline();
        });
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

    async _runPipeline() {
        const result = await runPaymentProgressPipeline({
            orm: this.orm,
            notification: this.notification,
            moveId: this.moveId,
            needsConfirm: this.needsConfirm,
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
        if (!result.ok) {
            return;
        }
        this.state.finished = true;
        await this.actionService.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "account.move",
                res_id: this.moveId,
                views: [[false, "form"]],
                target: "current",
            },
            { stackPosition: "replaceCurrentAction" }
        );
    }
}

registry.category("actions").add("ae360_cash_register.PaymentProgress", PaymentProgress);
