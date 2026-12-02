import { formatPrice } from "./storefront.js?v=shopping-address-2";

const page = document.querySelector("[data-purchase]").dataset.purchase;
const byId = (id) => document.getElementById(id);
const layout = byId("purchase-layout");
const status = byId("purchase-status");
const retry = byId("purchase-retry");
const items = byId("purchase-items");
const itemTemplate = byId("purchase-item-template");
const message = byId("purchase-message");
const voucherForm = byId("voucher-form");
const voucherInput = byId("voucher-code");
const voucherMessage = byId("voucher-message");
const clearVoucher = byId("voucher-clear");
const checkoutForm = byId("checkout-form");
const checkoutLink = byId("checkout-link");
const submitOrder = byId("place-order");
const refreshCheckout = byId("checkout-refresh");
const maxOrderAmount = 999_999_999_999_999n;
const maxOrderProducts = 100;

let basket;
let busy = false;
let needsRefresh = false;
let canPlaceOrder = true;
let voucher;
let voucherTimer;
let voucherRequest;

function toCents(value) {
  const [whole, fraction = ""] = String(value).split(".");
  return BigInt(whole) * 100n + BigInt(fraction.padEnd(2, "0"));
}

function decimalAmount(cents) {
  return `${cents / 100n}.${String(cents % 100n).padStart(2, "0")}`;
}

function money(cents) {
  return cents <= maxOrderAmount ? formatPrice(decimalAmount(cents)) : "—";
}

function showMessage(element, text = "", state = "") {
  element.textContent = text;
  element.hidden = !text;
  element.dataset.state = state;
}

function requireSession() {
  if (getAccessToken()) return true;
  window.location.replace(loginUrl("required"));
  return false;
}

async function readBasket(cart) {
  cart ??= (await apiFetch("/api/v1/carts", { cache: "no-store" })).data;
  const productIds = [...new Set(cart.items.map((item) => item.product_id))];
  const products = new Map();
  for (let i = 0; i < productIds.length; i += maxOrderProducts) {
    const { data } = await apiFetch("/api/v1/products/batch", {
      method: "POST", json: { product_ids: productIds.slice(i, i + maxOrderProducts) },
    });
    for (const product of data.products) products.set(product.id, product);
  }

  let total = 0n;
  const lines = cart.items.map((item) => {
    const product = products.get(item.product_id);
    const active = product?.status === "ACTIVE";
    const unit = active ? toCents(product.price) : 0n;
    const amount = unit * BigInt(item.quantity);
    total += amount;
    return { item, product, active, unit, amount };
  });
  return { owner: cart.user_id, lines, total };
}

function basketIssue() {
  if (!basket?.lines.length) return "Giỏ hàng đang trống.";
  if (basket.lines.some((line) => !line.active)) return "Hãy xóa sản phẩm không còn bán khỏi giỏ hàng trước khi đặt hàng.";
  if (basket.lines.length > maxOrderProducts) return "Mỗi đơn hàng có thể chứa tối đa 100 loại sản phẩm.";
  if (basket.total > maxOrderAmount) return "Tổng giá trị vượt giới hạn của một đơn hàng. Hãy giảm số lượng trong giỏ.";
  if (!canPlaceOrder) return "Hãy đăng nhập bằng tài khoản khách hàng để đặt hàng.";
  return "";
}

function voucherCode() {
  return voucherInput.value.trim().toUpperCase();
}

function voucherKey() {
  return `soa_store_cart_voucher_${basket.owner}`;
}

function updateActions() {
  const blockBasket = busy || needsRefresh;
  const issue = basketIssue();
  const code = voucherCode();
  const canContinue = !blockBasket && !issue && (!code || voucher?.code === code);
  voucherForm.querySelectorAll("input, button").forEach((control) => { control.disabled = blockBasket || Boolean(issue); });
  for (const control of items.querySelectorAll("input, button")) {
    control.disabled = blockBasket || control.hasAttribute("data-unavailable");
  }
  if (checkoutLink) {
    checkoutLink.hidden = false;
    checkoutLink.setAttribute("aria-disabled", String(!canContinue));
    checkoutLink.tabIndex = canContinue ? 0 : -1;
  }
  if (submitOrder) submitOrder.disabled = !canContinue;
  layout.setAttribute("aria-busy", String(busy));
}

function updateTotals() {
  const amount = basket.total;
  const discount = voucher ? toCents(voucher.discount_amount) : 0n;
  const final = voucher ? toCents(voucher.final_amount) : amount;
  byId("subtotal").textContent = money(amount);
  byId("discount").textContent = discount > 0n ? `−${money(discount)}` : money(0n);
  byId("total").textContent = money(final);
  updateActions();
}

function applyVoucher({ immediate = false } = {}) {
  clearTimeout(voucherTimer);
  voucherRequest?.abort();
  voucher = null;
  const code = voucherCode();
  clearVoucher.hidden = !code;
  sessionStorage.removeItem(voucherKey());
  showMessage(voucherMessage);
  updateTotals();
  if (!code || basketIssue()) return;
  if ([...code].length > 30) {
    showMessage(voucherMessage, "Mã giảm giá tối đa 30 ký tự.", "error");
    return;
  }
  showMessage(voucherMessage, "Đang kiểm tra mã giảm giá…");

  const validate = async () => {
    const request = new AbortController();
    voucherRequest = request;
    try {
      const { data } = await apiFetch("/api/v1/vouchers/validate", {
        method: "POST", json: { code, order_amount: decimalAmount(basket.total) }, signal: request.signal,
      });
      if (request.signal.aborted) return;
      voucher = data;
      sessionStorage.setItem(voucherKey(), voucher.code);
      showMessage(voucherMessage, `Đã áp dụng mã ${voucher.code}.`, "success");
    } catch (error) {
      if (request.signal.aborted) return;
      showMessage(voucherMessage, error.message, "error");
    }
    updateTotals();
  };
  if (immediate) void validate();
  else voucherTimer = setTimeout(validate, 350);
}

function renderLine({ item, product, active, unit, amount }) {
  const row = itemTemplate.content.firstElementChild.cloneNode(true);
  const name = row.querySelector("[data-name]");
  const title = product?.name || `Sản phẩm #${item.product_id}`;
  name.textContent = title;
  row.querySelector("[data-note]").textContent = active
    ? page === "cart" ? `${product.sku} · ${money(unit)} / sản phẩm` : `${item.quantity} × ${money(unit)}`
    : "Sản phẩm không còn bán";
  row.querySelector("[data-line-total]").textContent = active ? money(amount) : "—";

  if (page === "cart") {
    row.dataset.itemId = item.id;
    const quantity = row.querySelector("[data-quantity]");
    const update = row.querySelector("[data-update]");
    const remove = row.querySelector("[data-remove]");
    quantity.value = item.quantity;
    quantity.setAttribute("aria-label", `Số lượng của ${title}`);
    update.setAttribute("aria-label", `Cập nhật số lượng của ${title}`);
    remove.setAttribute("aria-label", `Xóa ${title} khỏi giỏ hàng`);
    if (active) name.href = `/product-detail.html?id=${encodeURIComponent(item.product_id)}`;
    else {
      name.classList.remove("purchase-link");
      quantity.setAttribute("data-unavailable", "");
      update.setAttribute("data-unavailable", "");
    }
    const saveQuantity = () => {
      if (!quantity.checkValidity()) {
        showMessage(message, "Nhập số lượng là số nguyên lớn hơn 0 và trong giới hạn cho phép.", "error");
        quantity.focus();
        return;
      }
      if (quantity.valueAsNumber !== item.quantity) void mutateCart(item.id, "PATCH", { quantity: quantity.valueAsNumber });
    };
    update.addEventListener("click", saveQuantity);
    quantity.addEventListener("keydown", (event) => {
      if (event.key !== "Enter") return;
      event.preventDefault();
      saveQuantity();
    });
    remove.addEventListener("click", () => void mutateCart(item.id, "DELETE"));
  }
  return row;
}

function renderBasket() {
  if (!basket.lines.length) {
    clearTimeout(voucherTimer);
    voucherRequest?.abort();
    voucher = null;
    voucherInput.value = "";
    sessionStorage.removeItem(voucherKey());
    layout.hidden = true;
    status.hidden = false;
    status.textContent = "Giỏ hàng đang trống.";
    return;
  }
  const units = basket.lines.reduce((sum, line) => sum + line.item.quantity, 0);
  byId("item-count").textContent = `${units.toLocaleString("vi-VN")} sản phẩm`;
  items.replaceChildren(...basket.lines.map(renderLine));
  status.hidden = true;
  layout.hidden = false;
  showMessage(message, basketIssue(), "error");
  applyVoucher({ immediate: true });
}

async function loadBasket() {
  if (!requireSession() || busy) return;
  retry.hidden = true;
  status.hidden = false;
  status.textContent = "Đang tải giỏ hàng…";
  layout.hidden = true;
  busy = true;
  try {
    const nextBasket = await readBasket();
    if (basket?.owner !== nextBasket.owner) {
      voucherInput.value = sessionStorage.getItem(`soa_store_cart_voucher_${nextBasket.owner}`) || "";
    }
    basket = nextBasket;
    needsRefresh = false;
    if (refreshCheckout) refreshCheckout.hidden = true;
    renderBasket();
  } catch (error) {
    status.textContent = error.message;
    retry.hidden = false;
  } finally {
    busy = false;
    if (basket?.lines.length && !layout.hidden) updateActions();
  }
}

async function mutateCart(id, method, json) {
  if (busy || needsRefresh || !requireSession()) return;
  busy = true;
  updateActions();
  showMessage(message);
  let updated = false;
  try {
    const response = await apiFetch(`/api/v1/carts/items/${encodeURIComponent(id)}`, { method, json });
    updated = true;
    basket = await readBasket(response.data);
    renderBasket();
    if (!basketIssue()) showMessage(message, response.message, "success");
  } catch (error) {
    showMessage(message, error.message, "error");
    if (updated || !error.status || error.status === 404 || error.status >= 500) {
      needsRefresh = true;
      retry.hidden = false;
    }
  } finally {
    busy = false;
    updateActions();
    if (method === "PATCH" && !needsRefresh) {
      const row = [...items.children].find((node) => node.dataset.itemId === String(id));
      const confirmed = basket.lines.find(({ item }) => item.id === id);
      if (row && confirmed) {
        const quantity = row.querySelector("[data-quantity]");
        quantity.value = confirmed.item.quantity;
        quantity.focus();
      }
    }
  }
}

function purchaseSnapshot(value) {
  return value.lines.map(({ item, active, unit }) => `${item.id}:${item.product_id}:${item.quantity}:${active}:${unit}`).sort().join("|");
}

function sandboxUrl({ payment_url, transaction_code }) {
  if (payment_url) {
    try {
      const url = new URL(payment_url, window.location.origin);
      if (url.pathname === "/payment-sandbox.html" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)) {
        return `${url.pathname}${url.search}`;
      }
      if (["http:", "https:"].includes(url.protocol)) return url.href;
    } catch {
      // A transaction code can still open the store's Sandbox page.
    }
  }
  return transaction_code ? `/payment-sandbox.html?${new URLSearchParams({ transaction_code })}` : null;
}

function confirmOrder(result, method) {
  sessionStorage.removeItem(voucherKey());
  layout.hidden = true;
  const confirmation = byId("order-confirmation");
  byId("confirmation-code").textContent = result.order.order_code;
  byId("confirmation-total").textContent = formatPrice(result.order.final_amount);
  confirmation.hidden = false;
  byId("confirmation-title").focus();
  if (method === "COD") {
    byId("confirmation-message").textContent = "Bạn sẽ thanh toán khi nhận hàng.";
    return;
  }
  const paymentUrl = sandboxUrl(result);
  if (paymentUrl) {
    const link = byId("continue-payment");
    link.href = paymentUrl;
    link.hidden = false;
    byId("confirmation-message").textContent = "Đang chuyển đến trang thanh toán Sandbox…";
    window.location.assign(paymentUrl);
  } else {
    byId("confirmation-message").textContent = "Đơn đã được tạo. Chưa nhận được đường dẫn Sandbox.";
  }
}

function initializeCheckout() {
  const phone = byId("receiver-phone");
  const deliveryAddress = byId("delivery-address");
  const addressOptions = byId("address-options");
  const addressFields = byId("address-fields");
  const useSavedAddress = byId("use-saved-address");
  const addressInputs = [...addressFields.querySelectorAll("[data-address-part]")];
  const payment = byId("payment-fields");
  const shipping = byId("shipping-fields");
  const sandboxHint = byId("sandbox-hint");
  let savedAddress = "";

  const setFieldError = (input, error) => {
    showMessage(byId(input.getAttribute("aria-describedby")), error, "error");
    if (error) input.setAttribute("aria-invalid", "true");
    else input.removeAttribute("aria-invalid");
  };
  const updateAddressMode = () => { addressFields.hidden = Boolean(savedAddress && useSavedAddress.checked); };

  function readAddress() {
    if (savedAddress && useSavedAddress.checked) return { destination: savedAddress };
    let firstInvalid;
    const parts = {};
    for (const input of addressInputs) {
      const key = input.dataset.addressPart;
      const value = normalizeAddressText(input.value);
      let error = value ? "" : addressPartRequiredMessages[key] || "";
      if ([...value].length > input.maxLength) error = `Nhập tối đa ${input.maxLength} ký tự.`;
      setFieldError(input, error);
      if (error) firstInvalid ??= input;
      parts[key] = value;
    }
    return { destination: formatAddressParts(parts), firstInvalid };
  }

  phone.addEventListener("input", () => setFieldError(phone, ""));
  for (const input of addressInputs) input.addEventListener("input", () => setFieldError(input, ""));
  addressOptions.addEventListener("change", updateAddressMode);
  payment.addEventListener("change", () => {
    sandboxHint.hidden = checkoutForm.elements.payment_method.value === "COD";
  });
  refreshCheckout.addEventListener("click", loadBasket);

  checkoutForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submitOrder.disabled || !requireSession()) return;
    const recipient = phone.value.trim();
    const { destination, firstInvalid } = readAddress();
    const phoneError = /^0[0-9]{9}$/.test(recipient) ? "" : "Nhập số điện thoại gồm 10 chữ số, bắt đầu bằng 0.";
    setFieldError(phone, phoneError);
    if (phoneError || firstInvalid) {
      (phoneError ? phone : firstInvalid).focus();
      return;
    }

    const method = checkoutForm.elements.payment_method.value;
    const code = voucher?.code;
    busy = true;
    updateActions();
    phone.disabled = true;
    deliveryAddress.disabled = true;
    payment.disabled = true;
    shipping.setAttribute("aria-busy", "true");
    showMessage(message, "Đang kiểm tra giỏ hàng…");
    let creatingOrder = false;
    try {
      const freshBasket = await readBasket();
      if (freshBasket.owner !== basket.owner || purchaseSnapshot(freshBasket) !== purchaseSnapshot(basket)) {
        if (freshBasket.owner !== basket.owner) voucherInput.value = "";
        basket = freshBasket;
        renderBasket();
        if (!basketIssue()) showMessage(message, "Giỏ hàng đã thay đổi. Vui lòng kiểm tra lại trước khi đặt hàng.", "error");
        return;
      }

      creatingOrder = true;
      showMessage(message, "Đang tạo đơn hàng…");
      const { data } = await apiFetch("/api/v1/orders", {
        method: "POST",
        json: {
          shipping_address: destination,
          receiver_phone: recipient,
          payment_method: method,
          voucher_code: code || null,
        },
      });
      confirmOrder(data, method);
    } catch (error) {
      needsRefresh = creatingOrder && (!error.status || error.status >= 500);
      refreshCheckout.hidden = !needsRefresh;
      if (creatingOrder && code && error.status === 400) applyVoucher({ immediate: true });
      showMessage(message, needsRefresh
        ? "Chưa nhận được xác nhận đơn hàng. Hãy kiểm tra lại giỏ hàng trước khi gửi lại."
        : error.message, "error");
    } finally {
      busy = false;
      phone.disabled = false;
      deliveryAddress.disabled = false;
      payment.disabled = false;
      shipping.setAttribute("aria-busy", "false");
      updateActions();
    }
  });

  void apiFetch("/api/v1/users/profile", { cache: "no-store" }).then(({ data }) => {
    if (!phone.value) phone.value = data.phone || "";
    savedAddress = formatProfileAddress(data.address);
    if (savedAddress) {
      byId("saved-address-preview").textContent = savedAddress;
      addressOptions.hidden = false;
      useSavedAddress.checked = !addressInputs.some((input) => input.value.trim());
      updateAddressMode();
    }
    canPlaceOrder = data.role === "CUSTOMER";
    if (basket && !canPlaceOrder) {
      showMessage(message, basketIssue(), "error");
      updateActions();
    }
  }).catch(() => { /* The customer can enter delivery information manually. */ });
}

retry.addEventListener("click", loadBasket);
voucherInput.addEventListener("input", () => applyVoucher());
voucherForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (!busy && basket) applyVoucher({ immediate: true });
});
clearVoucher.addEventListener("click", () => {
  voucherInput.value = "";
  applyVoucher();
  voucherInput.focus();
});
checkoutLink?.addEventListener("click", (event) => {
  if (checkoutLink.getAttribute("aria-disabled") === "true") event.preventDefault();
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});
window.addEventListener("storage", (event) => {
  if (event.key === ACCESS_TOKEN_KEY || event.key === null) window.location.reload();
});

if (requireSession()) {
  if (checkoutForm) initializeCheckout();
  void loadBasket();
}
