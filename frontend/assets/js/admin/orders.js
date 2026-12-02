import {
  badge, byId, confirmAction, createListing, formatDate, formatPrice, formatQuantity, labeledCell,
  makeButton, pageSize, recordPath, request, showMessage, startAdmin, tableRow,
} from "./admin.js";

const orderStates = {
  PENDING_PAYMENT: ["Chờ thanh toán", "amber"],
  CONFIRMED: ["Đã xác nhận", "blue"],
  SHIPPING: ["Đang giao hàng", "purple"],
  COMPLETED: ["Đã hoàn thành", "green"],
  CANCELLED: ["Đã hủy", ""],
  FAILED: ["Thất bại", "red"],
};
const nextAction = {
  PENDING_PAYMENT: ["Duyệt đơn", "CONFIRMED"],
  CONFIRMED: ["Bắt đầu giao", "SHIPPING"],
  SHIPPING: ["Hoàn tất đơn", "COMPLETED"],
};
const canCancel = new Set(["PENDING_PAYMENT", "CONFIRMED"]);

function orderBadge(status) {
  return badge(...(orderStates[status] ?? ["Chưa rõ"]));
}

function setup() {
  const dialog = byId("order-dialog");
  const close = dialog.querySelector("[data-close]");
  const detail = byId("order-detail");
  const feedback = byId("order-feedback");
  const retry = byId("order-retry");
  const actions = byId("order-actions");
  let selectedId;
  let latestRequest = 0;
  let processing = false;

  const load = createListing({
    fetchPage: async (page) => {
      const query = new URLSearchParams({ skip: (page - 1) * pageSize, limit: pageSize });
      const data = await request("orders?" + query);
      const totalPages = Math.ceil(data.total / pageSize);
      return { items: data.items, totalPages, hasNext: page < totalPages };
    },
    renderItem: (order) => {
      const open = makeButton("Xem chi tiết", () => {
        selectedId = order.id;
        byId("order-code").textContent = order.order_code;
        void loadDetail();
        dialog.showModal();
      });
      open.setAttribute("aria-haspopup", "dialog");
      open.setAttribute("aria-label", "Xem chi tiết đơn " + order.order_code);
      return tableRow(
        labeledCell(order.order_code, formatDate(order.created_at)),
        "#" + order.user_id,
        formatPrice(order.final_amount),
        orderBadge(order.status),
        open,
      );
    },
    empty: "Chưa có đơn hàng.",
  });

  function renderDetail(order) {
    byId("order-code").textContent = order.order_code;
    byId("order-status").replaceChildren(orderBadge(order.status));
    byId("order-customer").textContent = "#" + order.user_id;
    byId("order-created").textContent = formatDate(order.created_at);
    byId("order-address").textContent = order.shipping_address;
    byId("order-phone").textContent = order.receiver_phone;
    byId("order-items").replaceChildren(...order.items.map((item) => tableRow(
      item.product_name, formatQuantity(item.quantity), formatPrice(item.unit_price), formatPrice(item.subtotal),
    )));
    byId("order-subtotal").textContent = formatPrice(order.total_amount);
    byId("order-discount").textContent = formatPrice(order.discount_amount);
    byId("order-total").textContent = formatPrice(order.final_amount);
    actions.replaceChildren();
    if (canCancel.has(order.status)) {
      actions.append(makeButton("Hủy đơn", () => void changeStatus("CANCELLED", order.order_code), "admin-danger"));
    }
    const next = nextAction[order.status];
    if (next) actions.append(makeButton(next[0], () => void changeStatus(next[1], order.order_code), "admin-primary"));
    detail.hidden = false;
  }

  async function loadDetail() {
    const ticket = ++latestRequest;
    detail.hidden = true;
    retry.hidden = true;
    showMessage(feedback, "Đang tải đơn hàng…");
    try {
      const order = await request(recordPath("orders", selectedId));
      if (ticket !== latestRequest) return;
      renderDetail(order);
      showMessage(feedback);
    } catch (error) {
      if (ticket !== latestRequest) return;
      showMessage(feedback, error.message, "error");
      retry.hidden = false;
    }
  }

  async function changeStatus(status, orderCode) {
    if (processing) return;
    processing = true;
    try {
      if (status === "CANCELLED" && !await confirmAction("Hủy đơn hàng", "Bạn muốn hủy đơn " + orderCode + "?", "Hủy đơn")) return;
      close.disabled = true;
      actions.inert = true;
      showMessage(feedback, "Đang cập nhật đơn hàng…");
      const order = await request(recordPath("orders", selectedId) + "/status", { method: "PATCH", json: { status } });
      renderDetail(order);
      showMessage(feedback, "Đã cập nhật trạng thái đơn hàng.", "success");
      showMessage(byId("operation-message"), "Đã cập nhật đơn " + order.order_code + ".", "success");
      void load();
    } catch (error) {
      if (error.status === 409 || !error.status || error.status >= 500) {
        await loadDetail();
        void load();
      }
      showMessage(feedback, error.message, "error");
    } finally {
      close.disabled = false;
      actions.inert = false;
      processing = false;
    }
  }

  close.addEventListener("click", () => dialog.close());
  retry.addEventListener("click", () => void loadDetail());
  dialog.addEventListener("cancel", (event) => {
    if (processing) event.preventDefault();
  });
  dialog.addEventListener("close", () => {
    if (!dialog.open) ++latestRequest;
  });
  byId("refresh-orders").addEventListener("click", () => void load());
  return load();
}

void startAdmin(setup);
