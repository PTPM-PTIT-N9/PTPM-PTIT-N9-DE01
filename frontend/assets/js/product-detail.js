import { catalogHref, formatPrice, isPositiveId, readStoreData, showInventory, showProductImage } from "./storefront.js";

const query = new URLSearchParams(window.location.search);
const id = query.get("id");
const panel = document.getElementById("product-detail");
const status = document.getElementById("detail-status");
const retry = document.getElementById("detail-retry");
const stockRetry = document.getElementById("stock-retry");
const stock = panel.querySelector("[data-stock]");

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
  const loaded = await showInventory(stock, id);
  stockRetry.hidden = loaded;
}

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
