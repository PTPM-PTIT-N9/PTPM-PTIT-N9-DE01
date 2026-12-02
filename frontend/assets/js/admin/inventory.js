import {
  byId, createListing, formatDate, formatQuantity, isPositiveId, labeledCell, makeButton, pageSize, recordPath,
  request, showMessage, startAdmin, tableRow,
} from "./admin.js";

const movements = { IMPORT: "Nhập kho", RESERVE: "Giữ hàng", DEDUCT: "Trừ kho", RELEASE: "Hoàn kho" };
const maxStock = 4_294_967_295;
const stockBatchSize = 4;
const stockBatchInterval = 450;

function readInventory(productId) {
  return request("inventories?" + new URLSearchParams({ product_id: productId }));
}

function renderRowStock(row, inventory) {
  row.cells[1].textContent = formatQuantity(inventory.available_qty);
  row.cells[2].textContent = formatQuantity(inventory.reserved_qty);
  delete row.dataset.stockPending;
}

async function loadRowStock(row) {
  let inventory;
  let errorStatus;
  try {
    inventory = await readInventory(row.dataset.productId);
  } catch (error) {
    errorStatus = error.status;
  }
  if (!row.isConnected || row.dataset.stockPending === undefined) return;

  if (inventory) {
    renderRowStock(row, inventory);
  } else {
    row.cells[1].textContent = errorStatus === 404 ? "Chưa có bản ghi" : "Chưa tải được";
    delete row.dataset.stockPending;
  }
}

async function setup() {
  const lookup = byId("inventory-lookup");
  const search = byId("inventory-search");
  const rows = byId("list-rows");
  const importForm = byId("stock-import");
  const importButton = importForm.querySelector('button[type="submit"]');
  const lookupButton = lookup.querySelector('button[type="submit"]');
  const stock = byId("inventory-stock");
  const logs = byId("inventory-logs");
  const stockMessage = byId("stock-message");
  const importMessage = byId("import-message");
  const logsMessage = byId("logs-message");
  const refreshLogs = byId("logs-refresh");
  let keyword = "";
  let selection;
  let stockRequest = 0;
  let logsRequest = 0;
  let importing = false;
  const pendingRows = [];
  let loadingRows = false;

  async function loadPendingRows() {
    while (pendingRows.length) {
      const batch = pendingRows.splice(0, stockBatchSize).filter((row) =>
        row.isConnected && row.dataset.stockPending !== undefined,
      );
      if (!batch.length) continue;
      await Promise.all([
        ...batch.map(loadRowStock),
        new Promise((resolve) => setTimeout(resolve, stockBatchInterval)),
      ]);
    }
    loadingRows = false;
  }

  const loadCatalog = createListing({
    fetchPage: async (page) => {
      const query = new URLSearchParams({ keyword, page, page_size: pageSize });
      const data = await request("products?" + query);
      return { items: data.items, totalPages: data.total_pages, hasNext: page < data.total_pages };
    },
    renderItem: (product) => {
      const productId = String(product.id);
      const skuAndId = product.sku + " · ID " + productId;
      const detail = makeButton("Xem & nhập kho", () => {
        if (importing) return;
        lookup.elements.product_id.value = productId;
        void loadStock(productId, product.name + " · " + skuAndId);
      });
      detail.setAttribute("aria-label", "Xem và nhập kho " + product.name);
      const row = tableRow(labeledCell(product.name, skuAndId), "Đang tải…", "—", detail);
      row.dataset.productId = productId;
      row.dataset.stockPending = "";
      pendingRows.push(row);
      if (!loadingRows) {
        loadingRows = true;
        queueMicrotask(loadPendingRows);
      }
      return row;
    },
    empty: "Không tìm thấy sản phẩm. Bạn có thể tra theo ID.",
  });

  async function loadLogs() {
    const current = selection;
    if (!current) return;
    const ticket = ++logsRequest;
    refreshLogs.disabled = true;
    showMessage(logsMessage, "Đang tải nhật ký…");
    try {
      const entries = await request(recordPath("inventories", current.inventory.id) + "/logs");
      if (ticket !== logsRequest) return;
      byId("logs-rows").replaceChildren(...entries.map((entry) => tableRow(
        formatDate(entry.created_at),
        movements[entry.change_type] ?? entry.change_type,
        formatQuantity(entry.quantity),
        entry.order_id === null ? "—" : "#" + entry.order_id,
        entry.note ?? "—",
      )));
      showMessage(logsMessage, entries.length ? "" : "Chưa có giao dịch kho.");
    } catch (error) {
      if (ticket === logsRequest) showMessage(logsMessage, error.message, "error");
    } finally {
      if (ticket === logsRequest) refreshLogs.disabled = false;
    }
  }

  function renderStock() {
    const { inventory, label, productId } = selection;
    byId("stock-product").textContent = label;
    byId("stock-available").textContent = formatQuantity(inventory.available_qty);
    byId("stock-reserved").textContent = formatQuantity(inventory.reserved_qty);
    importForm.elements.quantity.max = maxStock - inventory.available_qty;
    stock.hidden = logs.hidden = false;
    const row = rows.querySelector(`[data-product-id="${productId}"]`);
    if (row) renderRowStock(row, inventory);
  }

  async function loadStock(productId, label = "Sản phẩm #" + productId) {
    if (importing) return;
    const ticket = ++stockRequest;
    ++logsRequest;
    selection = undefined;
    byId("stock-panel").hidden = false;
    stock.hidden = logs.hidden = true;
    byId("logs-rows").replaceChildren();
    importForm.reset();
    showMessage(importMessage);
    showMessage(stockMessage, "Đang kiểm tra tồn kho…");
    byId("stock-title").focus();
    try {
      const inventory = await readInventory(productId);
      if (ticket !== stockRequest) return;
      selection = { inventory, productId, label };
      renderStock();
      showMessage(stockMessage);
      await loadLogs();
    } catch (error) {
      if (ticket === stockRequest) showMessage(stockMessage, error.message, "error");
    }
  }

  lookup.addEventListener("submit", (event) => {
    event.preventDefault();
    void loadStock(lookup.elements.product_id.value);
  });
  search.addEventListener("submit", (event) => {
    event.preventDefault();
    keyword = search.elements.keyword.value.trim();
    void loadCatalog(1);
  });
  byId("inventory-refresh").addEventListener("click", () => void loadCatalog());
  refreshLogs.addEventListener("click", () => void loadLogs());

  importForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!selection || importing) return;
    importing = true;
    importButton.disabled = lookupButton.disabled = true;
    showMessage(importMessage, "Đang nhập kho…");
    try {
      selection.inventory = await request("inventories", {
        method: "POST",
        json: {
          product_id: selection.productId,
          quantity: importForm.elements.quantity.valueAsNumber,
          note: importForm.elements.note.value.trim() || null,
        },
      });
      importForm.reset();
      renderStock();
      showMessage(importMessage, "Đã nhập kho.", "success");
      void loadLogs();
    } catch (error) {
      showMessage(importMessage, error.message, "error");
    } finally {
      importing = false;
      importButton.disabled = lookupButton.disabled = false;
    }
  });

  await loadCatalog();
  const productId = new URLSearchParams(window.location.search).get("product_id");
  if (isPositiveId(productId)) {
    lookup.elements.product_id.value = productId;
    return loadStock(productId);
  }
}

void startAdmin(setup);
