export { formatPrice, isPositiveId } from "../storefront.js?v=shopping-address-2";

export const byId = (id) => document.getElementById(id);
export const pageSize = 15;
const integerFormat = new Intl.NumberFormat("vi-VN");
export const formatQuantity = (value) => integerFormat.format(value);
const dateFormat = new Intl.DateTimeFormat("vi-VN", { dateStyle: "short", timeStyle: "short" });

const sections = [
  { key: "dashboard", href: "/admin/", label: "Doanh thu", role: "ADMIN" },
  { key: "categories", href: "/admin/categories.html", label: "Danh mục", role: "MANAGER" },
  { key: "products", href: "/admin/products.html", label: "Sản phẩm", role: "MANAGER" },
  { key: "inventory", href: "/admin/inventory.html", label: "Kho hàng", role: "ADMIN" },
  { key: "orders", href: "/admin/orders.html", label: "Đơn hàng", role: "ADMIN" },
  { key: "vouchers", href: "/admin/vouchers.html", label: "Voucher", role: "ADMIN" },
];

export function formatDate(value) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : dateFormat.format(date);
}

export function makeElement(tag, className, content) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (content !== undefined) element.textContent = content;
  return element;
}

export function makeButton(text, handler, variant = "") {
  const button = makeElement("button", ["admin-button", variant].filter(Boolean).join(" "), text);
  button.type = "button";
  button.addEventListener("click", handler);
  return button;
}

function makeLink(href, text, className) {
  const link = makeElement("a", className, text);
  link.href = href;
  return link;
}

function renderShell(user, navigation, page) {
  const sidebar = makeElement("aside", "admin-sidebar");
  const brand = makeLink(navigation[0]?.href || "/", "SOA Store", "admin-brand");
  brand.append(makeElement("span", "", "Quản trị cửa hàng"));
  const nav = makeElement("nav", "admin-links");
  nav.setAttribute("aria-label", "Điều hướng quản trị");
  for (const section of navigation) {
    const link = makeLink(section.href, section.label);
    if (section.key === page) link.setAttribute("aria-current", "page");
    nav.append(link);
  }
  sidebar.append(brand, nav);
  document.body.prepend(sidebar);

  const header = makeElement("header", "admin-topbar");
  const role = { ADMIN: "Quản trị viên", MANAGER: "Quản lý sản phẩm", CUSTOMER: "Khách hàng" };
  const signOut = makeButton("Đăng xuất", () => {
    clearAccessToken();
    window.location.replace(loginUrl("required"));
  });
  header.append(
    makeElement("span", "", role[user.role] + " · " + user.email),
    makeLink("/", "Về cửa hàng", "admin-button"),
    signOut,
  );
  byId("admin-main").prepend(header);
}

export async function request(resource, options) {
  const { data } = await apiFetch("/api/v1/" + resource, { cache: "no-store", ...options });
  return data;
}

export async function startAdmin(initialize) {
  if (!getAccessToken()) {
    window.location.replace(loginUrl("required"));
    return;
  }

  const guard = byId("admin-access");
  const content = byId("admin-content");
  const page = document.body.dataset.adminPage;
  try {
    const user = await request("auth/me");
    const navigation = sections.filter((section) => section.role === user.role);
    if (user.role === "MANAGER" && page === "dashboard") {
      window.location.replace("/admin/products.html");
      return;
    }
    renderShell(user, navigation, page);
    const requiredRole = sections.find((section) => section.key === page)?.role;
    if (!requiredRole || user.role !== requiredRole) {
      guard.textContent = "Tài khoản hiện tại không có quyền truy cập trang này.";
      if (requiredRole) {
        const name = requiredRole === "MANAGER" ? "Manager" : "Admin";
        guard.append(makeElement("p", "admin-muted", `Trang này dành cho tài khoản ${name}.`));
      }
      const actions = makeElement("div", "admin-access-actions");
      actions.append(makeLink(loginUrl("required"), "Đổi tài khoản", "admin-button admin-primary"));
      if (navigation.length) {
        actions.append(makeLink(navigation[0].href, "Mở trang được cấp quyền", "admin-button"));
      } else {
        actions.append(makeLink("/", "Về cửa hàng", "admin-button"));
      }
      guard.append(actions);
      return;
    }
    content.hidden = false;
    guard.hidden = true;
    await initialize();
  } catch (error) {
    guard.replaceChildren(makeElement("p", "admin-message", error.message),
      makeButton("Thử lại", () => window.location.reload()));
    content.hidden = true;
    guard.hidden = false;
  }
}

window.addEventListener("storage", (event) => {
  if (event.key === ACCESS_TOKEN_KEY || event.key === null) window.location.reload();
});
window.addEventListener("pageshow", (event) => {
  if (event.persisted) window.location.reload();
});

export function showMessage(element, text = "", tone = "") {
  element.textContent = text;
  element.dataset.state = tone;
  element.hidden = !text;
}

export function badge(text, tone = "") {
  const element = makeElement("span", "admin-badge", text);
  element.dataset.tone = tone;
  return element;
}

export function labeledCell(label, subtext) {
  const cell = makeElement("div");
  cell.append(makeElement("strong", "admin-cell-main", label));
  if (subtext) cell.append(makeElement("span", "admin-cell-sub", subtext));
  return cell;
}

export function tableRow(...cells) {
  const row = document.createElement("tr");
  for (const cell of cells) {
    const column = document.createElement("td");
    column.append(cell ?? "—");
    row.append(column);
  }
  return row;
}

export function actionGroup(...buttons) {
  const group = makeElement("div", "admin-actions");
  group.append(...buttons);
  return group;
}

export function createListing({ fetchPage, renderItem, empty }) {
  const rows = byId("list-rows");
  const feedback = byId("list-message");
  const pagination = document.querySelector(".admin-pagination");
  const previous = pagination?.querySelector("[data-prev]");
  const next = pagination?.querySelector("[data-next]");
  const pageLabel = pagination?.querySelector("[data-page]");
  let page = 1;
  let latestRequest = 0;
  let hasNext = false;

  previous?.addEventListener("click", () => void load(page - 1));
  next?.addEventListener("click", () => void load(page + 1));

  async function load(target = page) {
    const requestId = ++latestRequest;
    rows.setAttribute("aria-busy", "true");
    rows.inert = true;
    if (previous) previous.disabled = next.disabled = true;
    showMessage(feedback, "Đang tải dữ liệu…");
    try {
      let result = await fetchPage(target);
      if (latestRequest !== requestId) return;
      if (target > 1 && result.items.length === 0) {
        target = 1;
        result = await fetchPage(target);
        if (latestRequest !== requestId) return;
      }
      rows.replaceChildren(...result.items.map(renderItem));
      page = target;
      hasNext = Boolean(result.hasNext);
      if (pagination) {
        pagination.hidden = page === 1 && !hasNext;
        pageLabel.textContent = "Trang " + page + (result.totalPages ? " / " + result.totalPages : "");
      }
      showMessage(feedback, result.items.length ? "" : empty);
    } catch (error) {
      if (latestRequest !== requestId) return;
      showMessage(feedback, error.message, "error");
      feedback.append(" ", makeButton("Thử lại", () => void load(target)));
    } finally {
      if (latestRequest === requestId) {
        rows.setAttribute("aria-busy", "false");
        rows.inert = false;
        if (previous) {
          previous.disabled = page <= 1;
          next.disabled = !hasNext;
        }
      }
    }
  }
  return load;
}

export async function confirmAction(title, description, actionLabel) {
  const dialog = makeElement("dialog", "admin-dialog");
  dialog.setAttribute("aria-labelledby", "admin-confirm-title");
  const heading = makeElement("h2", "", title);
  heading.id = "admin-confirm-title";
  const form = makeElement("form", "admin-dialog-actions");
  form.method = "dialog";
  const keep = makeElement("button", "admin-button", "Quay lại");
  keep.value = "back";
  keep.autofocus = true;
  const accept = makeElement("button", "admin-button admin-danger", actionLabel);
  accept.value = "confirm";
  form.append(keep, accept);
  dialog.append(heading, makeElement("p", "", description), form);
  document.body.append(dialog);
  const confirmed = new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), { once: true });
  });
  dialog.showModal();
  const result = await confirmed;
  dialog.remove();
  return result;
}

export function createEditor({ fill, save, savedMessage, reload, onSaved }) {
  const dialog = byId("editor");
  const form = byId("editor-form");
  const fields = form.querySelector(".admin-form-grid");
  const close = dialog.querySelector("[data-close]");
  const submit = form.querySelector('button[type="submit"]');
  const feedback = dialog.querySelector("[data-feedback]");
  let record;
  let saving = false;

  close.addEventListener("click", () => dialog.close());
  dialog.addEventListener("cancel", (event) => {
    if (saving) event.preventDefault();
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (saving) return;
    saving = true;
    close.disabled = submit.disabled = true;
    fields.inert = true;
    showMessage(feedback, "Đang lưu…");
    try {
      const saved = await save(record, form.elements);
      dialog.close();
      showMessage(byId("operation-message"), savedMessage, "success");
      onSaved?.(saved, record);
      void reload();
    } catch (error) {
      showMessage(feedback, error.message, "error");
    } finally {
      saving = false;
      close.disabled = submit.disabled = false;
      fields.inert = false;
    }
  });

  return (title, value = null) => {
    form.reset();
    record = value;
    byId("editor-title").textContent = title;
    showMessage(feedback);
    fill(record, form.elements);
    dialog.showModal();
    form.querySelector("input:not([type=hidden]), select")?.focus();
  };
}

export function deleteButton({ label = "Xóa", title, description, resource, success, reload }) {
  return makeButton(label, async (event) => {
    const button = event.currentTarget;
    button.disabled = true;
    const feedback = byId("operation-message");
    try {
      if (!await confirmAction(title, description, label)) return;
      showMessage(feedback, "Đang cập nhật…");
      await request(resource, { method: "DELETE" });
      showMessage(feedback, success, "success");
      void reload();
    } catch (error) {
      showMessage(feedback, error.message, "error");
    } finally {
      button.disabled = false;
      if (button.isConnected && !button.closest("[inert]")) button.focus();
    }
  }, "admin-danger");
}

export function recordPath(resource, id) {
  return id === undefined ? resource : resource + "/" + encodeURIComponent(id);
}
