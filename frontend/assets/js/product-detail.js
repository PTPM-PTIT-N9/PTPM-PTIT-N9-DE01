import { catalogHref, formatPrice, isPositiveId, readStoreData, showInventory, showProductImage } from "./storefront.js?v=shopping-address-2";

const query = new URLSearchParams(window.location.search);
const id = query.get("id");
const panel = document.getElementById("product-detail");
const status = document.getElementById("detail-status");
const retry = document.getElementById("detail-retry");
const stockRetry = document.getElementById("stock-retry");
const stock = panel.querySelector("[data-stock]");
const addForm = document.getElementById("add-to-cart");
const addQuantity = document.getElementById("add-quantity");
const addButton = addForm.querySelector("button");
const addMessage = document.getElementById("add-cart-message");
const viewCart = document.getElementById("view-cart");

document.getElementById("catalog-back").href = catalogHref(query);

async function loadCategory(categoryId) {
  try {
    const category = await readStoreData(`categories/${encodeURIComponent(categoryId)}`);
    if (!category.is_active) return;
    const link = panel.querySelector("[data-category]");
    link.textContent = category.name;
    link.href = catalogHref(new URLSearchParams({ category_id: String(category.id) }));
    link.hidden = false;
  } catch {
    // The product can still be viewed when its category cannot be loaded.
  }
}

async function loadStock() {
  stockRetry.hidden = true;
  addForm.hidden = true;
  const available = await showInventory(stock, id);
  stockRetry.hidden = available !== null;
  if (available > 0) {
    addQuantity.max = available;
    if (Number(addQuantity.value) > available) addQuantity.value = available;
    addForm.hidden = false;
  }
}

addForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (addButton.disabled || addForm.hidden) return;
  if (!getAccessToken()) {
    window.location.assign(loginUrl("required"));
    return;
  }
  const quantity = addQuantity.valueAsNumber;
  if (!Number.isInteger(quantity) || quantity < 1 || quantity > Number(addQuantity.max)) return;
  addButton.disabled = true;
  addQuantity.disabled = true;
  addMessage.hidden = true;
  try {
    const { message } = await apiFetch("/api/v1/carts/items", { method: "POST", json: { product_id: id, quantity } });
    addMessage.textContent = message;
    addMessage.dataset.state = "success";
    viewCart.hidden = false;
  } catch (error) {
    addMessage.textContent = error.message;
    addMessage.dataset.state = "error";
    if ([404, 409].includes(error.status)) void loadStock();
  } finally {
    addMessage.hidden = false;
    addButton.disabled = false;
    addQuantity.disabled = false;
  }
});

async function loadProduct() {
  retry.hidden = true;
  status.hidden = false;
  status.textContent = "Đang tải sản phẩm…";
  try {
    const product = await readStoreData(`products/${encodeURIComponent(id)}`);
    panel.querySelector("[data-name]").textContent = product.name;
    panel.querySelector("[data-sku]").textContent = product.sku;
    panel.querySelector("[data-price]").textContent = formatPrice(product.price);
    panel.querySelector("[data-description]").textContent = product.description || "Sản phẩm chưa có mô tả.";
    showProductImage(panel.querySelector("[data-product-media]"), product, product.name);
    document.title = `${product.name} · SOA Store`;
    status.hidden = true;
    panel.hidden = false;
    void loadCategory(product.category_id);
    void loadStock();
  } catch (error) {
    status.textContent = error.status === 404 ? "Không tìm thấy sản phẩm." : error.message || "Chưa tải được sản phẩm.";
    retry.hidden = error.status === 404;
  }
}

retry.addEventListener("click", loadProduct);
stockRetry.addEventListener("click", loadStock);
window.addEventListener("pageshow", (event) => {
  if (event.persisted && !panel.hidden) void loadStock();
});

if (isPositiveId(id)) {
  void loadProduct();
} else {
  status.textContent = "Đường dẫn sản phẩm không hợp lệ.";
}
