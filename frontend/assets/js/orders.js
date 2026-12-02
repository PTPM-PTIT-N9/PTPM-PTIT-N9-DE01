import { formatPrice } from "./storefront.js?v=shopping-address-2";

const byId = (id) => document.getElementById(id);
const list = byId("orders-list");
const retryList = byId("orders-retry");
const refreshList = byId("orders-refresh");
const previousPage = byId("orders-prev");
const nextPage = byId("orders-next");
const dialog = byId("order-dialog");
const detail = byId("order-detail");
const detailMessage = byId("order-detail-message");
const retryDetail = byId("order-detail-retry");
const closeDialog = byId("order-dialog-close");
const cancelButton = byId("order-cancel");
const confirmation = byId("order-cancel-confirmation");
const keepButton = byId("order-keep");
const submitCancel = byId("order-cancel-submit");
const actionMessage = byId("order-action-message");

const pageSize = 10;
const statusLabels = {
  PENDING_PAYMENT: "Chờ thanh toán",
  CONFIRMED: "Đã xác nhận",
  SHIPPING: "Đang giao hàng",
  COMPLETED: "Đã hoàn thành",
  CANCELLED: "Đã hủy",
  FAILED: "Thất bại",
};
const cancellableStatuses = new Set(["PENDING_PAYMENT", "CONFIRMED"]);
const dateFormat = new Intl.DateTimeFormat("vi-VN", { dateStyle: "medium", timeStyle: "short" });
const quantityFormat = new Intl.NumberFormat("vi-VN");

let offset = 0;
let retryOffset = 0;
let totalOrders = 0;
let loadingList = false;
let activeOrderId;
let detailRequest;
let cancelling = false;
const orderCards = new Map();

function renderDate(element, timestamp) {
  const date = new Date(timestamp);
  element.dateTime = timestamp;
  element.textContent = Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
}

function renderBadge(element, status) {
  element.dataset.orderStatus = status;
  element.textContent = statusLabels[status] ?? "Chưa rõ trạng thái";
}

function renderCard(card, order) {
  const quantity = order.items.reduce((sum, item) => sum + item.quantity, 0);
  card.querySelector("[data-order-code]").textContent = order.order_code;
  renderDate(card.querySelector("time"), order.created_at);
  card.querySelector("[data-item-count]").textContent = `${quantityFormat.format(quantity)} sản phẩm`;
  renderBadge(card.querySelector("[data-order-status]"), order.status);
  card.querySelector("[data-order-total]").textContent = formatPrice(order.final_amount);
  card.querySelector("[data-order-detail]").setAttribute("aria-label", `Xem chi tiết đơn ${order.order_code}`);
}

function createCard(order) {
  const card = byId("order-card-template").content.firstElementChild.cloneNode(true);
  renderCard(card, order);
  card.querySelector("[data-order-detail]").addEventListener("click", () => openOrder(order));
  orderCards.set(order.id, card);
  return card;
}

function setListMessage(text, { retry = false, empty = false } = {}) {
  byId("orders-message").textContent = text;
  byId("orders-state").hidden = !text;
  retryList.hidden = !retry;
  byId("orders-shop").hidden = !empty;
}

function updateListControls() {
  list.setAttribute("aria-busy", String(loadingList));
  refreshList.disabled = loadingList;
  previousPage.disabled = loadingList || offset === 0;
  nextPage.disabled = loadingList || offset + pageSize >= totalOrders;
  for (const card of orderCards.values()) {
    card.querySelector("[data-order-detail]").disabled = loadingList;
  }
}

async function loadOrders(nextOffset = offset, { focusResults = false } = {}) {
  if (loadingList) return;
  loadingList = true;
  retryOffset = nextOffset;
  updateListControls();
  setListMessage("Đang tải đơn hàng…");
  try {
    const query = new URLSearchParams({ skip: nextOffset, limit: pageSize });
    const { data } = await apiFetch(`/api/v1/orders/my-orders?${query}`, { cache: "no-store" });
    offset = data.skip;
    totalOrders = data.total;
    orderCards.clear();
    list.replaceChildren(...data.items.map(createCard));
    const count = byId("orders-count");
    count.textContent = `${quantityFormat.format(totalOrders)} đơn hàng`;
    const pageCount = Math.ceil(totalOrders / pageSize);
    byId("orders-pagination").hidden = pageCount <= 1;
    byId("orders-page").textContent = `Trang ${Math.floor(offset / pageSize) + 1} / ${pageCount}`;
    setListMessage(totalOrders === 0 ? "Bạn chưa có đơn hàng nào." : "", { empty: totalOrders === 0 });
    if (focusResults) count.focus();
  } catch (error) {
    setListMessage(error.message, { retry: error.status !== 403 });
  } finally {
    loadingList = false;
    updateListControls();
  }
}

function orderPath() {
  return `/api/v1/orders/${encodeURIComponent(activeOrderId)}`;
}

function showActionMessage(text = "", state = "") {
  actionMessage.textContent = text;
  actionMessage.dataset.state = state;
  actionMessage.hidden = !text;
}

function renderItem(item) {
  const row = byId("order-item-template").content.firstElementChild.cloneNode(true);
  row.querySelector("[data-product-name]").textContent = item.product_name;
  row.querySelector("[data-item-price]").textContent = `${quantityFormat.format(item.quantity)} × ${formatPrice(item.unit_price)}`;
  row.querySelector("[data-item-subtotal]").textContent = formatPrice(item.subtotal);
  return row;
}

function renderDetail(order) {
  const card = orderCards.get(order.id);
  if (card) renderCard(card, order);
  byId("order-dialog-code").textContent = order.order_code;
  renderBadge(byId("order-detail-badge"), order.status);
  renderDate(byId("order-detail-date"), order.created_at);
  byId("order-address").textContent = order.shipping_address;
  byId("order-phone").textContent = order.receiver_phone;
  byId("order-items").replaceChildren(...order.items.map(renderItem));
  byId("order-subtotal").textContent = formatPrice(order.total_amount);
  const discount = formatPrice(order.discount_amount);
  byId("order-discount").textContent = Number(order.discount_amount) > 0 ? `−${discount}` : discount;
  byId("order-total").textContent = formatPrice(order.final_amount);
  detail.hidden = false;
  cancelButton.hidden = !cancellableStatuses.has(order.status);
}

async function loadDetail({ checkingCancellation = false } = {}) {
  detailRequest?.abort();
  const request = new AbortController();
  detailRequest = request;
  retryDetail.hidden = true;
  detail.hidden = true;
  cancelButton.hidden = true;
  detailMessage.textContent = "Đang tải chi tiết đơn hàng…";
  detailMessage.hidden = false;
  try {
    const { data } = await apiFetch(orderPath(), { cache: "no-store", signal: request.signal });
    if (request.signal.aborted) return;
    renderDetail(data);
    detailMessage.hidden = true;
    if (checkingCancellation && data.status === "CANCELLED") {
      showActionMessage("Đã hủy đơn hàng.", "success");
    }
  } catch (error) {
    if (request.signal.aborted) return;
    detailMessage.textContent = error.message;
    retryDetail.hidden = false;
  }
}

function openOrder(order) {
  activeOrderId = order.id;
  byId("order-dialog-code").textContent = order.order_code;
  showActionMessage();
  confirmation.hidden = true;
  void loadDetail();
  dialog.showModal();
}

function setCancelling(value) {
  cancelling = value;
  closeDialog.disabled = value;
  keepButton.disabled = value;
  submitCancel.disabled = value;
  submitCancel.textContent = value ? "Đang hủy…" : "Xác nhận hủy";
}

async function cancelOrder() {
  if (cancelling || confirmation.hidden) return;
  setCancelling(true);
  showActionMessage("Đang hủy đơn hàng…");
  let refreshDetail = false;
  try {
    const { data } = await apiFetch(`${orderPath()}/cancel`, { method: "PATCH" });
    renderDetail(data);
    showActionMessage("Đã hủy đơn hàng.", "success");
  } catch (error) {
    showActionMessage(error.message, "error");
    refreshDetail = !error.status || [404, 409].includes(error.status) || error.status >= 500;
    if (!refreshDetail) cancelButton.hidden = false;
  } finally {
    setCancelling(false);
    confirmation.hidden = true;
    actionMessage.focus();
  }
  if (refreshDetail && getAccessToken()) void loadDetail({ checkingCancellation: true });
}

refreshList.addEventListener("click", () => void loadOrders());
retryList.addEventListener("click", () => void loadOrders(retryOffset, { focusResults: true }));
previousPage.addEventListener("click", () => void loadOrders(offset - pageSize, { focusResults: true }));
nextPage.addEventListener("click", () => void loadOrders(offset + pageSize, { focusResults: true }));
closeDialog.addEventListener("click", () => dialog.close());
retryDetail.addEventListener("click", () => void loadDetail());
cancelButton.addEventListener("click", () => {
  showActionMessage();
  cancelButton.hidden = true;
  confirmation.hidden = false;
  keepButton.focus();
});
keepButton.addEventListener("click", () => {
  confirmation.hidden = true;
  cancelButton.hidden = false;
  cancelButton.focus();
});
submitCancel.addEventListener("click", () => void cancelOrder());
dialog.addEventListener("cancel", (event) => {
  if (cancelling) event.preventDefault();
});
dialog.addEventListener("close", () => {
  if (dialog.open) return;
  detailRequest?.abort();
  activeOrderId = undefined;
});

window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});
window.addEventListener("storage", (event) => {
  if (event.key === ACCESS_TOKEN_KEY || event.key === null) window.location.reload();
});

if (getAccessToken()) void loadOrders();
else window.location.replace(loginUrl("required"));
