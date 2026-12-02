import {
  actionGroup, badge, byId, createEditor, createListing, deleteButton, formatPrice, isPositiveId,
  labeledCell, makeButton, pageSize, recordPath, request, startAdmin, tableRow,
} from "./admin.js";

const categoryPage = document.body.dataset.adminPage === "categories";

function setupCategories() {
  const load = createListing({
    fetchPage: async () => ({ items: await request("categories") }),
    renderItem: (category) => tableRow(
      labeledCell(category.name, "#" + category.id + (category.description ? " · " + category.description : "")),
      category.slug,
      category.is_active ? badge("Đang hoạt động", "green") : badge("Đã ẩn"),
      actionGroup(
        makeButton("Sửa", () => openEditor("Sửa danh mục", category)),
        deleteButton({
          title: "Xóa danh mục", description: "Xóa danh mục " + category.name + "?",
          resource: recordPath("categories", category.id), success: "Đã xóa danh mục.", reload: load,
        }),
      ),
    ),
    empty: "Chưa có danh mục.",
  });

  const openEditor = createEditor({
    fill: (category, fields) => {
      byId("category-state").hidden = !category;
      if (!category) return;
      fields.name.value = category.name;
      fields.slug.value = category.slug;
      fields.description.value = category.description ?? "";
      fields.is_active.checked = category.is_active;
    },
    save: (category, fields) => {
      const name = fields.name.value.trim();
      if (!name) throw new Error("Nhập tên danh mục.");
      const json = { name, slug: fields.slug.value.trim(), description: fields.description.value.trim() || null };
      if (category) json.is_active = fields.is_active.checked;
      return request(recordPath("categories", category?.id), { method: category ? "PUT" : "POST", json });
    },
    savedMessage: "Đã lưu danh mục.", reload: load,
  });

  byId("add-record").addEventListener("click", () => openEditor("Thêm danh mục"));
  return load();
}

async function setupProducts() {
  const pageUrl = new URL(window.location.href);
  const fromInventory = pageUrl.searchParams.get("from") === "inventory";
  const intakeMessage = byId("stock-intake-message");
  const nextIntake = byId("stock-intake-next");
  const categories = await request("categories");
  const categoryById = new Map(categories.map((category) => [String(category.id), category]));
  const activeCategories = categories.filter((category) => category.is_active);
  function showIntakeLink(productId) {
    const next = "/admin/inventory.html?" + new URLSearchParams({ product_id: productId });
    intakeMessage.textContent = "Sản phẩm #" + productId + " đã sẵn sàng để nhập kho.";
    nextIntake.href = "/login.html?" + new URLSearchParams({ reason: "required", next });
    nextIntake.hidden = false;
  }

  const filter = byId("product-filter");
  for (const category of categories) {
    filter.elements.category_id.add(new Option(category.name, category.id));
  }

  let filters = new URLSearchParams();
  const load = createListing({
    fetchPage: async (page) => {
      const query = new URLSearchParams(filters);
      query.set("include_inactive", "true");
      query.set("page", page);
      query.set("page_size", pageSize);
      const data = await request("products?" + query);
      return { items: data.items, totalPages: data.total_pages, hasNext: page < data.total_pages };
    },
    renderItem: (product) => tableRow(
      labeledCell(product.name, "ID " + product.id + " · " + product.sku),
      categoryById.get(String(product.category_id))?.name ?? "#" + product.category_id,
      formatPrice(product.price),
      product.status === "ACTIVE" ? badge("Đang bán", "green") : badge("Ngừng bán"),
      actionGroup(
        makeButton("Sửa", () => openEditor("Sửa sản phẩm", product)),
        ...(product.status === "ACTIVE" ? [deleteButton({
          label: "Ngừng bán", title: "Ngừng bán sản phẩm", description: "Ngừng bán " + product.name + "?",
          resource: recordPath("products", product.id), success: "Đã ngừng bán sản phẩm.", reload: load,
        })] : []),
      ),
    ),
    empty: "Không tìm thấy sản phẩm.",
  });

  const openEditor = createEditor({
    fill: (product, fields) => {
      const categories = fields.category_id;
      categories.replaceChildren(new Option(activeCategories.length ? "Chọn danh mục" : "Chưa có danh mục đang hoạt động", ""),
        ...activeCategories.map((category) => new Option(category.name, category.id)));
      if (!product) return;
      for (const key of ["name", "sku", "price", "status", "image_url", "description"]) {
        fields[key].value = product[key] ?? "";
      }
      const current = categoryById.get(String(product.category_id));
      if (!current?.is_active) {
        const option = new Option(current?.name ?? "#" + product.category_id, product.category_id);
        option.textContent += " (chọn danh mục đang hoạt động)";
        option.disabled = true;
        categories.add(option);
      }
      categories.value = product.category_id;
    },
    save: (product, fields) => {
      const name = fields.name.value.trim();
      const sku = fields.sku.value.trim();
      const category = categoryById.get(fields.category_id.value);
      if (!name) throw new Error("Nhập tên sản phẩm.");
      if (!/^[a-zA-Z0-9._-]+$/.test(sku)) throw new Error("SKU chỉ dùng chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang.");
      if (!category?.is_active) throw new Error("Chọn danh mục đang hoạt động.");
      return request(recordPath("products", product?.id), {
        method: product ? "PUT" : "POST",
        json: {
          name, sku, category_id: category.id, price: fields.price.value, status: fields.status.value,
          image_url: fields.image_url.value.trim() || null, description: fields.description.value.trim() || null,
        },
      });
    },
    savedMessage: "Đã lưu sản phẩm.", reload: load,
    onSaved: (saved, previous) => {
      if (!fromInventory || previous) return;
      pageUrl.searchParams.set("product_id", saved.id);
      window.history.replaceState(window.history.state, "", pageUrl);
      showIntakeLink(saved.id);
      nextIntake.focus();
    },
  });

  filter.addEventListener("submit", (event) => {
    event.preventDefault();
    filters = new URLSearchParams();
    const keyword = filter.elements.keyword.value.trim();
    const categoryId = filter.elements.category_id.value;
    if (keyword) filters.set("keyword", keyword);
    if (categoryId) filters.set("category_id", categoryId);
    void load(1);
  });
  byId("add-record").addEventListener("click", () => openEditor("Thêm sản phẩm"));
  if (fromInventory) {
    byId("stock-intake").hidden = false;
    const productId = pageUrl.searchParams.get("product_id");
    if (isPositiveId(productId)) {
      showIntakeLink(productId);
    } else if (activeCategories.length) {
      intakeMessage.textContent = "Tạo sản phẩm, sau đó chuyển sang tài khoản Admin để nhập số lượng.";
      openEditor("Thêm sản phẩm");
    } else {
      intakeMessage.textContent = "Tạo danh mục đang hoạt động trước khi thêm sản phẩm.";
    }
  }
  await load();
}

void startAdmin(categoryPage ? setupCategories : setupProducts);
