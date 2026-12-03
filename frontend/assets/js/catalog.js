import { catalogHref, catalogQuery, formatPrice, isPositiveId, readStoreData, showInventory, showProductImage } from "./storefront.js?v=shopping-address-2";

const pageSize = 9;
const inventoryBatchSize = 3;
const searchDelay = 300;
const priceCeiling = 100_000_000;
// Give lower prices more room on the track, while keeping its full range.
const pricePoints = [0, 1_000_000, 10_000_000, priceCeiling];
const sliderPoints = [0, 500, 800, 1000];
const form = document.getElementById("catalog-filters");
const keyword = document.getElementById("catalog-keyword");
const category = document.getElementById("catalog-category");
const minPrice = document.getElementById("catalog-min-price");
const maxPrice = document.getElementById("catalog-max-price");
const priceRange = document.getElementById("catalog-price-range");
const priceTrack = priceRange.querySelector(".catalog-price-track");
const minPriceValue = document.getElementById("catalog-min-value");
const maxPriceValue = document.getElementById("catalog-max-value");
const grid = document.getElementById("product-grid");
const template = document.getElementById("product-card-template");
const count = document.getElementById("catalog-count");
const status = document.getElementById("catalog-status");
const retry = document.getElementById("catalog-retry");
const pagination = document.getElementById("catalog-pagination");
const previousPage = document.getElementById("catalog-prev");
const nextPage = document.getElementById("catalog-next");

const categoryNames = new Map();
const featuredCategories = document.getElementById("featured-categories");
let activeRequest;
let searchTimer;
let categoryLoadFailed = false;
let criteria = readCriteria();
let selectedMin = criteria.min_price;
let selectedMax = criteria.max_price;

function readPrice(value, fallback) {
  if (!/^\d+(?:[.,]\d{1,2})?$/.test(value ?? "")) return fallback;
  return Math.min(Number(value.replace(",", ".")), priceCeiling);
}

function interpolate(value, from, to) {
  const end = from.findIndex((point, index) => index > 0 && value <= point);
  const fraction = (value - from[end - 1]) / (from[end] - from[end - 1]);
  return to[end - 1] + fraction * (to[end] - to[end - 1]);
}

function readCriteria() {
  const query = new URLSearchParams(window.location.search);
  const page = Number(query.get("page"));
  const categoryId = query.get("category_id");
  let minimum = readPrice(query.get("min_price"), 0);
  let maximum = readPrice(query.get("max_price"), priceCeiling);
  if (minimum > maximum) {
    minimum = 0;
    maximum = priceCeiling;
  }
  return {
    keyword: (query.get("keyword") ?? "").trim().slice(0, 200),
    category_id: isPositiveId(categoryId) ? categoryId : "",
    min_price: minimum,
    max_price: maximum,
    page: Number.isSafeInteger(page) && page > 0 && page <= Math.floor(Number.MAX_SAFE_INTEGER / pageSize) ? page : 1,
  };
}

function buildQuery(filters) {
  const query = catalogQuery(new URLSearchParams(filters));
  if (filters.min_price === 0) query.delete("min_price");
  if (filters.max_price === priceCeiling) query.delete("max_price");
  if (filters.page === 1) query.delete("page");
  return query;
}

function updateCategoryOptions() {
  category.replaceChildren(new Option("Tất cả danh mục", ""));
  for (const [id, name] of categoryNames) category.add(new Option(name, id));
  if (criteria.category_id && !categoryNames.has(criteria.category_id)) {
    category.add(new Option("Danh mục đã chọn", criteria.category_id));
  }
  category.value = criteria.category_id;
}

function renderFeaturedCategories() {
  if (!featuredCategories) return;
  featuredCategories.replaceChildren();
  if (categoryNames.size === 0) {
    const empty = document.createElement("p");
    empty.className = "category-empty";
    empty.textContent = categoryLoadFailed
      ? "Chưa tải được danh mục. Bạn vẫn có thể tìm sản phẩm ở bên dưới."
      : "Chưa có danh mục để hiển thị. Bạn vẫn có thể tìm sản phẩm ở bên dưới.";
    featuredCategories.append(empty);
    return;
  }

  for (const [id, name] of [...categoryNames].slice(0, 8)) {
    const tile = document.createElement("button");
    tile.className = "category-tile";
    tile.type = "button";
    tile.setAttribute("aria-label", `Xem sản phẩm thuộc danh mục ${name}`);

    const icon = document.createElement("span");
    icon.className = "category-tile-icon";
    icon.setAttribute("aria-hidden", "true");
    icon.textContent = name.trim().charAt(0).toLocaleUpperCase("vi-VN");

    const copy = document.createElement("span");
    copy.className = "category-tile-copy";
    const title = document.createElement("strong");
    title.textContent = name;
    const action = document.createElement("small");
    action.textContent = "Khám phá sản phẩm";
    copy.append(title, action);

    const arrow = document.createElement("span");
    arrow.className = "category-tile-arrow";
    arrow.setAttribute("aria-hidden", "true");
    arrow.textContent = "→";
    tile.append(icon, copy, arrow);
    tile.addEventListener("click", () => {
      category.value = id;
      form.requestSubmit();
      document.getElementById("catalog").scrollIntoView({ behavior: "smooth", block: "start" });
    });
    featuredCategories.append(tile);
  }
}

function syncForm() {
  keyword.value = criteria.keyword;
  selectedMin = criteria.min_price;
  selectedMax = criteria.max_price;
  syncPriceControls();
  updateCategoryOptions();
}

function syncPriceControls() {
  const minPosition = Math.round(interpolate(selectedMin, pricePoints, sliderPoints));
  const maxPosition = Math.round(interpolate(selectedMax, pricePoints, sliderPoints));
  minPrice.value = minPosition;
  maxPrice.value = maxPosition;
  priceRange.style.setProperty("--range-start", `${minPosition / 10}%`);
  priceRange.style.setProperty("--range-end", `${maxPosition / 10}%`);
  priceRange.classList.toggle("min-thumb-on-top", minPosition === 1000 && maxPosition === 1000);
  minPriceValue.textContent = formatPrice(selectedMin);
  maxPriceValue.textContent = formatPrice(selectedMax);
  minPrice.setAttribute("aria-valuetext", minPriceValue.textContent);
  maxPrice.setAttribute("aria-valuetext", maxPriceValue.textContent);
}

function updatePriceRange(input) {
  const price = Math.round(interpolate(Number(input.value), sliderPoints, pricePoints));
  if (input === minPrice) selectedMin = Math.min(price, selectedMax);
  else selectedMax = Math.max(price, selectedMin);
  syncPriceControls();
}

async function loadCategories() {
  try {
    const categories = await readStoreData("categories");
    for (const item of categories) {
      if (item.is_active) categoryNames.set(String(item.id), item.name);
    }
    updateCategoryOptions();
    renderFeaturedCategories();
  } catch {
    categoryLoadFailed = true;
    const message = document.getElementById("category-message");
    message.textContent = "Chưa tải được danh mục.";
    message.hidden = false;
  } finally {
    category.disabled = false;
    if (categoryNames.size === 0) renderFeaturedCategories();
  }
}

function createCard(product, filters) {
  const card = template.content.firstElementChild.cloneNode(true);
  const query = new URLSearchParams({ id: String(product.id) });
  for (const [name, value] of filters) query.set(name, value);
  card.querySelector("a").href = `/product-detail.html?${query}`;
  card.querySelector("[data-name]").textContent = product.name;
  card.querySelector("[data-price]").textContent = formatPrice(product.price);
  const categoryName = categoryNames.get(String(product.category_id));
  if (categoryName) {
    const label = card.querySelector("[data-category]");
    label.textContent = categoryName;
    label.hidden = false;
  }
  showProductImage(card.querySelector("[data-product-media]"), product);
  return card;
}

async function loadStocks(cards, products, signal) {
  for (let i = 0; i < cards.length && !signal.aborted; i += inventoryBatchSize) {
    const batch = cards.slice(i, i + inventoryBatchSize);
    await Promise.all(batch.map((card, index) => showInventory(card.querySelector("[data-stock]"), products[i + index].id, { signal })));
  }
}

function setStatus(message) {
  status.textContent = message;
  status.hidden = !message;
}

function updatePagination(result) {
  pagination.hidden = result.total_pages <= 1;
  previousPage.disabled = result.page <= 1;
  nextPage.disabled = result.page >= result.total_pages;
  document.getElementById("catalog-page").textContent = `Trang ${result.page} / ${result.total_pages}`;
}

async function loadProducts() {
  activeRequest?.abort();
  const request = new AbortController();
  activeRequest = request;
  const { signal } = request;
  const filters = buildQuery(criteria);
  const query = new URLSearchParams(filters);
  query.set("page_size", String(pageSize));
  query.set("max_price", String(criteria.max_price));

  grid.replaceChildren();
  count.textContent = "";
  pagination.hidden = true;
  retry.hidden = true;
  setStatus("Đang tải sản phẩm…");
  try {
    const [result] = await Promise.all([readStoreData(`products?${query}`, { signal }), categoriesReady]);
    if (signal.aborted) return;
    if (result.total_pages > 0 && criteria.page > result.total_pages) {
      applyCriteria({ ...criteria, page: result.total_pages }, { replace: true });
      return;
    }

    count.textContent = `${result.total.toLocaleString("vi-VN")} sản phẩm`;
    if (result.items.length === 0) {
      setStatus(filters.size > 0 ? "Không tìm thấy sản phẩm phù hợp." : "Chưa có sản phẩm trong khoảng giá này.");
      return;
    }

    const cards = result.items.map((product) => createCard(product, filters));
    grid.replaceChildren(...cards);
    setStatus("");
    updatePagination(result);
    void loadStocks(cards, result.items, signal);
  } catch (error) {
    if (signal.aborted) return;
    setStatus(error.message || "Chưa tải được danh sách sản phẩm.");
    retry.hidden = false;
  }
}

function applyCriteria(next, { replace = false, updateForm = true } = {}) {
  clearTimeout(searchTimer);
  criteria = next;
  const url = catalogHref(buildQuery(criteria));
  if (url !== `${window.location.pathname}${window.location.search}${window.location.hash}`) {
    if (replace) history.replaceState(null, "", url);
    else history.pushState(null, "", url);
  }
  if (updateForm) syncForm();
  void loadProducts();
}

function readForm() {
  return { keyword: keyword.value.trim(), category_id: category.value, min_price: selectedMin, max_price: selectedMax, page: 1 };
}

function scheduleSearch() {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    const next = readForm();
    if (buildQuery({ ...next, page: criteria.page }).toString() === buildQuery(criteria).toString()) return;
    applyCriteria(next, { replace: true, updateForm: false });
  }, searchDelay);
}

function goToPage(page) {
  applyCriteria({ ...criteria, page });
  document.getElementById("catalog-heading").scrollIntoView();
}

keyword.addEventListener("compositionstart", () => clearTimeout(searchTimer));
keyword.addEventListener("compositionend", scheduleSearch);
keyword.addEventListener("input", (event) => {
  if (!event.isComposing) scheduleSearch();
});
form.addEventListener("submit", (event) => {
  event.preventDefault();
  applyCriteria(readForm());
});

for (const input of [minPrice, maxPrice]) {
  input.addEventListener("input", () => updatePriceRange(input));
  input.addEventListener("change", scheduleSearch);
}
priceRange.addEventListener("pointerdown", (event) => {
  if (event.button !== 0 || event.target instanceof HTMLInputElement) return;
  const track = priceTrack.getBoundingClientRect();
  const fraction = Math.max(0, Math.min(1, (event.clientX - track.left) / track.width));
  const position = Math.round(fraction * Number(maxPrice.max));
  const midpoint = (Number(minPrice.value) + Number(maxPrice.value)) / 2;
  const input = position < midpoint ? minPrice : maxPrice;
  input.value = position;
  updatePriceRange(input);
  input.focus();
  scheduleSearch();
});

category.addEventListener("change", () => form.requestSubmit());
document.getElementById("catalog-clear").addEventListener("click", () => {
  applyCriteria({ keyword: "", category_id: "", min_price: 0, max_price: priceCeiling, page: 1 });
});
previousPage.addEventListener("click", () => goToPage(criteria.page - 1));
nextPage.addEventListener("click", () => goToPage(criteria.page + 1));
retry.addEventListener("click", loadProducts);
window.addEventListener("popstate", () => {
  clearTimeout(searchTimer);
  const next = readCriteria();
  if (buildQuery(next).toString() === buildQuery(criteria).toString()) return;
  criteria = next;
  syncForm();
  void loadProducts();
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) void loadProducts();
});

syncForm();
const categoriesReady = loadCategories();
void loadProducts();
