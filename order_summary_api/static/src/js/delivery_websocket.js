/** @odoo-module **/

import { registry } from "@web/core/registry";
import { Component, onWillStart, onWillUnmount, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

export class DeliveryUpdatesManager extends Component {
    setup() {
        this.bus = this.env.services.bus_service;
        this.notification = useService("notification");

        this.state = useState({
            subscribedDeliveries: new Set(),
            token: localStorage.getItem("api_token"),
            popupOpen: false,
        });

        onWillStart(() => {
            this.bus.start();
            this.bus.addEventListener("notification", this._handleNotifications);
        });

        onWillUnmount(() => {
            this.bus.removeEventListener("notification", this._handleNotifications);
        });
    }

    subscribeToDeliveries(deliveryIds) {
        deliveryIds.forEach((id) => this.state.subscribedDeliveries.add(id));

        const channels = deliveryIds.map((id) => `delivery_update_${id}`);
        channels.push("delivery_updates_all");

        channels.forEach((ch) => this.bus.addChannel(ch));
    }

    _handleNotifications = (ev) => {
        for (const notif of ev.detail) {
            const channel = notif[0];        // e.g. delivery_update_123
            const type = notif[1];           // "delivery_notification"
            const payload = notif[2];        // { type: "delivery_update", data: {...} }

            if (type === "delivery_notification" && payload.type === "delivery_update") {
                this._processDeliveryUpdate(payload.data);
            }
        }
    };

    _processDeliveryUpdate(updateData) {
        console.log("Delivery update received:", updateData);

        if (this.state.popupOpen) {
            this._updatePopupTable(updateData);
        }

        this._showUpdateNotification(updateData);

        // Let other components react
        this.env.bus.trigger("delivery_updated", updateData);
    }

    _updatePopupTable(updateData) {
        const deliveryId = updateData.delivery_id;
        const updatedProducts = updateData.updated_products;

        updatedProducts.forEach((product) => {
            const rowSelector = `.delivery-row[data-delivery-id="${deliveryId}"][data-product-id="${product.product_id}"]`;
            const $row = $(rowSelector);
            if ($row.length) {
                $row.find(".delivered-qty").text(product.quantity_done);
                $row.find(".pending-qty").text(product.product_uom_qty - product.quantity_done);
                $row.find(".state").text(product.state);

                $row.addClass("updated-row").fadeIn();
                setTimeout(() => $row.removeClass("updated-row"), 3000);
            }
        });
    }

    _showUpdateNotification(updateData) {
        const msg = `Delivery ${updateData.delivery_name} has been updated`;
        this.notification.add(msg, {
            title: "Delivery Update",
            type: "info",
        });
    }

    setPopupOpen(isOpen) {
        this.state.popupOpen = isOpen;
    }

    async makeAuthenticatedRequest(url, data) {
        try {
            const response = await fetch(url, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    Authorization: "Bearer " + this.state.token,
                },
                body: JSON.stringify(data),
            });

            if (response.status === 401) {
                this._handleAuthError();
                return null;
            }

            const json = await response.json();
            if (json.error) {
                console.error("API Error:", json.error);
            }
            return json;
        } catch (err) {
            console.error("Request failed:", err);
            return null;
        }
    }

    _handleAuthError() {
        localStorage.removeItem("api_token");
        window.location.href = "/web/login";
    }

    async refreshDeliveryData(filters) {
        return this.makeAuthenticatedRequest("/api/v1/order-summary", filters);
    }
}
registry.category("actions").add("delivery_updates_manager", DeliveryUpdatesManager);
