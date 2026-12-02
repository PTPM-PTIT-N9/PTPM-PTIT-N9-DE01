const catalogKeys = ["keyword", "category_id", "min_price", "max_price", "page"];
const currency = new Intl.NumberFormat("vi-VN", {
  style: "currency",
  currency: "VND",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});
const quantityFormat = new Intl.NumberFormat("vi-VN");

export function isPositiveId(value) {
  return /^[1-9]\d{0,19}$/.test(value ?? "");
}

export function catalogQuery(source) {
  const query = new URLSearchParams();
  for (const key of catalogKeys) {
    const value = source.get(key);
    if (value) query.set(key, value);
  }
  return query;
}

export function catalogHref(source = new URLSearchParams()) {
  const query = catalogQuery(source).toString();
  return `/${query ? `?${query}` : ""}#catalog`;
}

export async function readStoreData(path, options = {}) {
  const read = () => apiFetch(`/api/v1/${path}`, { ...options, auth: false, cache: "no-store" });
  try {
    return (await read()).data;
  } catch (error) {
    if (error.status !== 429 || options.signal?.aborted) throw error;
    await new Promise((resolve) => setTimeout(resolve, 500));
    if (options.signal?.aborted) throw error;
    return (await read()).data;
  }
}

export function formatPrice(value) {
  return currency.format(Number(value));
}

export function showProductImage(container, product, alt = "") {
  const image = container.querySelector("img");
  const placeholder = container.querySelector(".product-placeholder");
  const source = product.image_url?.trim();
  if (!source) return;

  let url;
  try {
    url = new URL(source, window.location.origin);
  } catch {
    return;
  }
  if (url.protocol !== "http:" && url.protocol !== "https:") return;

  image.addEventListener("load", () => {
    container.dataset.imageReady = "true";
    placeholder.hidden = true;
  }, { once: true });
  image.addEventListener("error", () => { image.hidden = true; }, { once: true });
  image.alt = alt;
  image.referrerPolicy = "no-referrer";
  image.src = url.href;
  image.hidden = false;
}

export async function showInventory(element, productId, { signal } = {}) {
  element.dataset.stockState = "loading";
  element.textContent = "Đang kiểm tra tồn kho…";
  try {
    const data = await readStoreData(`inventories?product_id=${encodeURIComponent(productId)}`, { signal });
    if (signal?.aborted) return null;
    const quantity = data?.available_qty;
    if (!Number.isSafeInteger(quantity) || quantity < 0) throw new Error("Invalid inventory quantity");
    element.dataset.stockState = quantity > 0 ? "available" : "sold-out";
    element.textContent = quantity > 0 ? `Còn ${quantityFormat.format(quantity)} sản phẩm` : "Hết hàng";
    return quantity;
  } catch (error) {
    if (signal?.aborted) return null;
    element.dataset.stockState = "unknown";
    element.textContent = error.status === 404 ? "Chưa có dữ liệu tồn kho" : "Chưa kiểm tra được tồn kho";
    return null;
  }
}
